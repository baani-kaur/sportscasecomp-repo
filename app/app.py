"""Bench Deployment Map: Streamlit dashboard.

Run from the repo root:  streamlit run app/app.py

Everything shown is precomputed by the scripts (see run_all.sh) and read from outputs/*.csv, or
outputs/playoffs/*.csv when "Include playoffs" is on. The app only filters and draws.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1  # noqa: F401  (st.components.v1.html)

sys.path.insert(0, str(Path(__file__).parent))  # so `import theme` works however the app is started
import theme  # noqa: E402
from theme import ACCENT, COLD, HOT, INK, MUTED, PANEL, PAPER, QUAD, RULE, SMALL

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

QUADRANTS = ["Go-To Closer", "Lead Protector", "Comeback Catalyst", "Situational"]
QUAD_HELP = {
    "Go-To Closer": "adds win probability both when ahead and when behind",
    "Lead Protector": "adds win probability when his team is ahead",
    "Comeback Catalyst": "adds win probability when his team is behind",
    "Situational": "below the average player in both states",
}
MARGIN_ORDER = ["Down 10+", "Down 6-9", "Down 3-5", "Within 2", "Up 3-5", "Up 6-9", "Up 10+"]
TIME_ORDER = ["Q1", "Q2", "Q3", "Q4 12-6 min", "Q4 last 6 / OT"]
UNIT_ORDER = ["starter-heavy", "mixed", "bench-heavy"]
UNIT_HELP = {"starter-heavy": "4-5 opposing starters", "mixed": "2-3 opposing starters", "bench-heavy": "0-1 opposing starters"}
UNIT = "win-probability points per 100 possessions"

st.set_page_config(page_title="Bench Deployment Map", layout="wide")
theme.apply()


@st.cache_data
def load(name, playoffs):
    return pd.read_csv((OUT / "playoffs" if playoffs else OUT) / f"{name}.csv", dtype={"game_id": str})


@st.cache_data
def load_json(name, playoffs=False):
    return json.load(open((OUT / "playoffs" if playoffs else OUT) / f"{name}.json"))


@st.cache_data
def game_timeline(game_id):
    p = pd.read_parquet(ROOT / "data" / "possessions.parquet", filters=[("game_id", "==", game_id)],
                        columns=["period", "sec_left_period", "home_off", "wp_start", "leverage"])
    elapsed = np.where(p["period"] <= 4, (p["period"] - 1) * 720, 2880 + (p["period"] - 5) * 300) + \
        np.where(p["period"] <= 4, 720, 300) - p["sec_left_period"]
    return pd.DataFrame({"minute": elapsed / 60, "home_wp": np.where(p["home_off"], p["wp_start"], 1 - p["wp_start"]),
                         "leverage": p["leverage"]})


def DOT(share):
    return 8 + 10 * share.clip(0, 1)  # 8 to 18px: enough to rank by eye without burying the middle of the map


def margin_bucket(m):
    return MARGIN_ORDER[int(np.digitize(m, [-10, -6, -3, 2, 5, 9], right=True))]


def time_bucket(min_left):
    if min_left > 36:
        return "Q1"
    if min_left > 24:
        return "Q2"
    if min_left > 12:
        return "Q3"
    return "Q4 12-6 min" if min_left > 6 else "Q4 last 6 / OT"


def bar_chart(d, labels, height):
    fig = go.Figure(go.Bar(x=d["impact"], y=labels, orientation="h", customdata=d["poss"],
                           marker=dict(color=[HOT if v >= 0 else COLD for v in d["impact"]]),
                           text=[f"{v:+.1f}" for v in d["impact"]], textposition="outside", cliponaxis=False,
                           textfont=dict(size=SMALL, color=INK),
                           hovertemplate="%{y}: %{x:+.1f} per 100 (%{customdata:,.0f} possessions)<extra></extra>"))
    lim = max(d["impact"].abs().max() * 1.7, 1)  # room for the value label outside the bar
    # Every bar prints its value, so the axis ticks and gridlines would only repeat it.
    fig.update_layout(height=height, bargap=0.45, yaxis=dict(autorange="reversed", tickfont=dict(color=INK)),
                      xaxis=dict(range=[-lim, lim], showgrid=False, showticklabels=False, zeroline=True))
    return fig


# ---------------- Sidebar filters ----------------
st.sidebar.header("Filters")
playoffs = st.sidebar.toggle("Include playoffs", value=False,
                             help="Off: regular season + In-Season Tournament (what the models are trained on). "
                                  "On: play-in and playoff games are added to the ratings.")
ratings = load("player_ratings", playoffs)
heat, matchup, pace = load("heatmap_cells", playoffs), load("matchup_split", playoffs), load("pace_split", playoffs)
synergy, games, game_bench = load("synergy", playoffs), load("games", playoffs), load("game_bench", playoffs)
wp_grid = load("wp_grid", False)

teams = sorted(ratings["team"].unique())
team = st.sidebar.selectbox("Team", ["All teams"] + teams)
g = games if team == "All teams" else games[(games["home_team"] == team) | (games["away_team"] == team)]
game_ids = {f"{row.date}  {row.away_team} {row.away_score} at {row.home_team} {row.home_score}": row.game_id
            for row in g.sort_values("date", ascending=False).itertuples()}
game_label = st.sidebar.selectbox("Game", ["All games"] + list(game_ids),
                                  help="Pick a game to see only the reserves who came off the bench in it.")
game_id = game_ids.get(game_label)
min_minutes = st.sidebar.slider("Minimum bench minutes", 150, 1500, 500, step=50,
                                help="Quadrant labels need 500 bench minutes. Below that a reserve is shown in pale grey.")
show_ci = st.sidebar.checkbox("Show 95% ranges", value=False)

view = ratings[ratings["bench_min"] >= min_minutes]
if team != "All teams":
    view = view[view["team"] == team]
if game_id:
    view = view[view["player"].isin(game_bench.loc[game_bench["game_id"] == game_id, "player"])]

# ---------------- Header ----------------
st.title("Bench Deployment Map")
st.caption("Which reserve goes in when you are protecting a lead, and which when you are chasing one?")

tab_map, tab_pick, tab_method = st.tabs(["Deployment map", "Situation picker", "Methodology"])

# ---------------- Quadrant map ----------------
with tab_map:
    map_col, key_col = st.columns([7, 2])
    key_col.markdown(
        "**Each dot is a reserve**\n\n"
        "**Right**: adds win probability when his team is **ahead**.\n\n"
        "**Up**: adds it when his team is **behind**.\n\n"
        "**Bigger dot**: on the floor for more of his team's high-leverage minutes.\n\n"
        "**Ringed dot**: **underused**. Strong scores, small share of the big moments.\n\n"
        "**Faded dot**: his 95% range includes zero on both axes.")
    key_col.caption(f"Scores are {UNIT}. Zero is an average player.")
    fig = go.Figure()
    # Underused reserves get a ring drawn outside the dot, so it shows on any fill colour and without colour vision.
    u = view[view["underused"]]
    fig.add_trace(go.Scatter(x=u["lead_impact"], y=u["trail_impact"], mode="markers", hoverinfo="skip", showlegend=False,
                             marker=dict(symbol="circle-open", size=DOT(u["big_moment_share"]) + 10, color=ACCENT,
                                         line=dict(width=2.5))))
    for q in QUADRANTS + ["Under 500 minutes"]:
        d = view[view["quadrant"] == q]
        if d.empty:
            continue
        err = {}
        if show_ci:
            err = dict(error_x=dict(type="data", symmetric=False, array=d["lead_hi"] - d["lead_impact"],
                                    arrayminus=d["lead_impact"] - d["lead_lo"], color=RULE, thickness=1, width=0),
                       error_y=dict(type="data", symmetric=False, array=d["trail_hi"] - d["trail_impact"],
                                    arrayminus=d["trail_impact"] - d["trail_lo"], color=RULE, thickness=1, width=0))
        fig.add_trace(go.Scatter(
            x=d["lead_impact"], y=d["trail_impact"], mode="markers", name=q,
            customdata=d[["player", "team", "bench_min", "big_moment_share", "recommendation"]],
            marker=dict(size=DOT(d["big_moment_share"]), color=QUAD[q], opacity=np.where(d["confident"], 0.9, 0.45),
                        line=dict(color=QUAD["Situational"] if q == "Under 500 minutes" else PANEL, width=0.75)),
            hovertemplate="<b>%{customdata[0]}</b> %{customdata[1]}<br>Protecting a lead %{x:+.1f}<br>"
                          "Chasing a comeback %{y:+.1f}<br>Bench minutes %{customdata[2]:,.0f}<extra></extra>",
            **err))
    # Label a few notable reserves so the chart reads without hovering.
    qual = view[view["quadrant"].isin(QUADRANTS)]
    score = qual["lead_impact"] + qual["trail_impact"]
    notable = list(qual[qual["underused"]].assign(s=score).nlargest(3, "s")["player"])
    for q, key in [("Go-To Closer", score), ("Lead Protector", qual["lead_impact"]), ("Comeback Catalyst", qual["trail_impact"])]:
        d = qual[(qual["quadrant"] == q) & qual["confident"] & ~qual["player"].isin(notable)]
        if len(d):
            notable.append(d.loc[key[d.index].idxmax(), "player"])
    for _, r in view[view["player"].isin(notable)].iterrows():
        ring = 5 if r["underused"] else 0
        fig.add_annotation(x=r["lead_impact"], y=r["trail_impact"], text=r["player"], showarrow=False,
                           yshift=DOT(pd.Series([r["big_moment_share"]]))[0] / 2 + ring + 11,
                           font=dict(size=SMALL, color=INK), bgcolor=PANEL, borderpad=1)
    lim = 1.15 * max(view[["lead_impact", "trail_impact"]].abs().max().max() if len(view) else 5, 5)
    for x, y, text in [(lim, lim, "Go-To Closers"), (lim, -lim, "Lead Protectors"),
                       (-lim, lim, "Comeback Catalysts"), (-lim, -lim, "Situational")]:
        fig.add_annotation(x=x, y=y, text=f"<b>{text}</b>", showarrow=False, font=dict(size=14, color=MUTED),
                           xanchor="right" if x > 0 else "left", yanchor="top" if y > 0 else "bottom")
    fig.add_hline(y=0, line=dict(color=MUTED, width=1))
    fig.add_vline(x=0, line=dict(color=MUTED, width=1))
    # No legend: the corner labels name the quadrants and position already says which one a dot is in.
    fig.update_layout(height=540, showlegend=False, dragmode="pan",
                      xaxis=dict(title="Impact when his team is ahead", range=[-lim, lim], zeroline=False),
                      yaxis=dict(title="Impact when his team is behind", range=[-lim, lim], zeroline=False))
    with map_col:
        event = theme.chart(fig, on_select="rerun", selection_mode="points", key="quad")

    names = view.sort_values("player")["player"].tolist()
    clicked = None
    if event and event.get("selection", {}).get("points"):
        clicked = (event["selection"]["points"][0].get("customdata") or [None])[0]
    if clicked and clicked != st.session_state.get("last_click"):
        st.session_state["last_click"] = st.session_state["player"] = clicked
    if st.session_state.get("player") not in names:
        st.session_state["player"] = None
    player = st.selectbox("Click a dot, or choose a reserve, for his deployment card", names, index=None,
                          placeholder="Choose a reserve", key="player")

    # ---------------- Game view ----------------
    if game_id:
        gm = games.set_index("game_id").loc[game_id]
        with st.expander(f"Game view: {game_label}", expanded=player is None):
            t = game_timeline(game_id)
            line = go.Figure(go.Scatter(x=t["minute"], y=100 * t["home_wp"], mode="lines", line=dict(color=INK, width=2),
                                        customdata=t["leverage"],
                                        hovertemplate="Minute %{x:.1f}: " + gm["home_team"] + " %{y:.0f}% to win, leverage %{customdata:.1f}<extra></extra>"))
            line.add_hline(y=50, line=dict(color=MUTED, width=1))
            line.update_layout(height=260, xaxis=dict(title="Game minute"),
                               yaxis=dict(title=f"{gm['home_team']} win probability (%)", range=[0, 100]))
            theme.chart(line)
            gb = game_bench[game_bench["game_id"] == game_id].sort_values("wpa_pp", ascending=False)
            st.caption("Reserves in this game. Win probability gained is the team's total change while he was on the floor "
                       "(not adjusted for teammates), so read it as what happened, not as a rating.")
            st.dataframe(gb[["player", "team", "min", "poss", "wpa_pp", "avg_leverage"]].rename(columns={
                "player": "Reserve", "team": "Team", "min": "Minutes", "poss": "Possessions",
                "wpa_pp": "Win probability gained on court (points)", "avg_leverage": "Average leverage"}).style.format({
                    "Minutes": "{:.1f}", "Possessions": "{:,.0f}", "Win probability gained on court (points)": "{:+.1f}",
                    "Average leverage": "{:.1f}"}), hide_index=True, width="stretch")

    # ---------------- Player card ----------------
    if player:
        r = ratings.set_index("player").loc[player]
        st.divider()
        st.subheader(player)
        st.caption(f"{r['team']} reserve, {r['quadrant']}" + (", underused" if r["underused"] else ""))
        st.markdown(f"**{r['recommendation']}**")
        stats = [("When ahead", f"{r['lead_impact']:+.1f}", f"95% range {r['lead_lo']:+.1f} to {r['lead_hi']:+.1f}"),
                 ("When behind", f"{r['trail_impact']:+.1f}", f"95% range {r['trail_lo']:+.1f} to {r['trail_hi']:+.1f}"),
                 ("Bench minutes", f"{r['bench_min']:,.0f}", f"{r['bench_games']:.0f} games off the bench"),
                 ("Share of big moments", f"{r['big_moment_share']:.0%}", "of his team's high-leverage minutes")]
        for col, (label, value, note) in zip(st.columns(4), stats):
            col.metric(label, value)
            col.caption(note)
        st.caption(f"Scores are {UNIT}, weighted by leverage and adjusted for the other nine players on the floor. "
                   "Zero is an average player."
                   + ("" if r["confident"] else " Both of his ranges include zero, so treat the scores as a lean."))

        left, right = st.columns([3, 2])
        with left:
            st.markdown("**When he helps most: score and time**")
            h = heat[heat["player"] == player]
            z = h.pivot_table(index="margin_bucket", columns="time_bucket", values="impact").reindex(index=MARGIN_ORDER, columns=TIME_ORDER)
            n = h.pivot_table(index="margin_bucket", columns="time_bucket", values="poss").reindex(index=MARGIN_ORDER, columns=TIME_ORDER).fillna(0)
            lim_h = max(np.nanmax(np.abs(z.to_numpy())), 1)
            text = [[("" if np.isnan(v) else f"<b>{v:+.1f}</b><br>{c:,.0f} poss") for v, c in zip(zr, nr)]
                    for zr, nr in zip(z.to_numpy(), n.to_numpy())]
            hm = go.Figure(go.Heatmap(
                z=z.to_numpy(), x=TIME_ORDER, y=MARGIN_ORDER, zmin=-lim_h, zmax=lim_h, xgap=2, ygap=2,
                colorscale=[[0, COLD], [0.5, PAPER], [1, HOT]], text=text, texttemplate="%{text}",
                textfont=dict(size=SMALL), showscale=False,  # every cell prints its value, so no colour bar
                customdata=n.to_numpy(),
                hovertemplate="%{y}, %{x}<br>%{z:+.1f} per 100<br>%{customdata:,.0f} possessions<extra></extra>"))
            hm.update_layout(height=440, xaxis=dict(side="top", showgrid=False, tickfont=dict(color=INK)),
                             yaxis=dict(showgrid=False, tickfont=dict(color=INK)))
            theme.chart(hm)
            st.caption("Each cell is his adjusted impact in that situation, pulled toward his overall score when the "
                       "cell has few possessions. Red is where he helps most, blue where he helps least.")
        with right:
            for title, df, order, note in [("Against which opposing unit", matchup, UNIT_ORDER, UNIT_HELP),
                                           ("Game pace", pace, ["slow", "fast"], {"slow": "below-median pace", "fast": "above-median pace"})]:
                st.markdown(f"**{title}**")
                d = df[df["player"] == player].set_index("split_level").reindex(order).dropna(subset=["impact"])
                if d.empty:
                    st.caption("No qualifying sample.")
                    continue
                labels = [f"{lvl} ({note[lvl]}, {d.loc[lvl, 'poss']:,.0f} poss)" for lvl in d.index]
                theme.chart(bar_chart(d, labels, 40 + 40 * len(d)))
            st.markdown("**Teammates he plays best and worst with**")
            d = synergy[synergy["player"] == player]
            if d.empty:
                st.caption("No teammate with 100+ shared minutes.")
            else:
                st.dataframe(d.assign(kind=d["kind"].str.capitalize())[["kind", "teammate", "shared_min", "impact"]].rename(columns={
                    "kind": "", "teammate": "Teammate", "shared_min": "Shared minutes", "impact": "His impact together"}).style.format({
                        "Shared minutes": "{:,.0f}", "His impact together": "{:+.1f}"}), hide_index=True, width="stretch")

    with st.expander("Table of all reserves shown"):
        cols = ["player", "team", "quadrant", "underused", "lead_impact", "lead_lo", "lead_hi", "trail_impact", "trail_lo",
                "trail_hi", "bench_min", "big_moment_share", "hi_lev_share", "recommendation"]
        st.dataframe(view[cols].round(2), hide_index=True, width="stretch")

# ---------------- Situation picker ----------------
with tab_pick:
    st.markdown("Set the game situation. The picker ranks the team's reserves for that exact moment.")
    a, b, c, d_, e = st.columns([1.2, 1.6, 1.6, 1, 1.4])
    pick_team = a.selectbox("Your team", teams, index=teams.index(team) if team in teams else 0, key="pick_team")
    margin = b.slider("Score margin (your team)", -20, 20, 5)
    min_left = c.slider("Minutes left in the game", 0.0, 48.0, 5.0, step=0.5)
    home = d_.radio("Court", ["Home", "Away"], horizontal=True) == "Home"
    opp_unit = e.selectbox("Opponent's unit on the floor", ["Any"] + UNIT_ORDER,
                           help="Starter-heavy: 4-5 of their starters on the floor. Mixed: 2-3. Bench-heavy: 0-1.")
    mb, tb = margin_bucket(margin), time_bucket(min_left)
    state_col, state_word = ("lead_impact", "ahead") if margin > 0 else ("trail_impact", "behind") if margin < 0 else (None, "tied")

    now = wp_grid[(wp_grid["margin"] == margin) & (wp_grid["sec_left"] == int(round(min_left * 2)) * 30) & (wp_grid["home"] == home)].iloc[0]
    st.markdown(f"**{mb}, {tb}.** Win probability right now: **{now['wp']:.0%}**. "
                f"This possession matters **{now['leverage']:.1f}x** as much as an average one.")

    roster = ratings[(ratings["team"] == pick_team) & (ratings["bench_min"] >= min_minutes)].copy()
    if roster.empty:
        roster = ratings[ratings["team"] == pick_team].copy()
    roster["overall"] = roster[state_col] if state_col else (roster["lead_impact"] + roster["trail_impact"]) / 2
    cell = heat[(heat["margin_bucket"] == mb) & (heat["time_bucket"] == tb)][["player", "poss", "impact"]]
    roster = roster.merge(cell, on="player", how="left")
    roster["poss"] = roster["poss"].fillna(0)
    roster["estimate"] = roster["impact"].fillna(roster["overall"])  # no possessions in this cell: use the overall score
    if opp_unit != "Any":
        mu = matchup[matchup["player"].isin(roster["player"])]
        avg = (mu["impact"] * mu["poss"]).groupby(mu["player"]).sum() / mu.groupby("player")["poss"].sum()
        level = mu[mu["split_level"] == opp_unit].set_index("player")["impact"]
        roster["unit_adj"] = roster["player"].map(level - avg).fillna(0)
        roster["estimate"] += roster["unit_adj"]
    roster = roster.sort_values("estimate", ascending=False).reset_index(drop=True)

    if roster.empty:
        st.info("No rated reserves for this team.")
    else:
        top = roster.iloc[0]
        reason = (f"In {top['poss']:,.0f} possessions like this ({mb.lower()}, {tb}) his adjusted impact is "
                  f"{top['impact']:+.1f} per 100" if top["poss"] > 0 else "He has no possessions in exactly this situation, so this uses his overall score")
        reason += f"; when {state_word} overall he is {top['overall']:+.1f}"
        if state_col:
            lo, hi = top[state_col.replace("impact", "lo")], top[state_col.replace("impact", "hi")]
            reason += f" (95% range {lo:+.1f} to {hi:+.1f})"
        if opp_unit != "Any":
            reason += f"; against {opp_unit} units he moves by {top['unit_adj']:+.1f}"
        reason += f". He is on the floor for {top['big_moment_share']:.0%} of the team's high-leverage minutes."
        with st.container(border=True, key="pick"):
            st.subheader(f"Send in {top['player']}")
            st.markdown(f"Expected **{top['estimate']:+.1f}** {UNIT}. {reason}")
        if len(roster) > 1 and top["estimate"] - roster.iloc[1]["estimate"] < 0.5:
            st.caption(f"It is close: {roster.iloc[1]['player']} is within half a point.")
        out = roster[["player", "estimate", "poss", "overall", "quadrant", "underused", "bench_min", "big_moment_share"]].rename(columns={
            "player": "Reserve", "estimate": "Expected impact here", "poss": "Possessions in this situation",
            "overall": f"Overall when {state_word}", "quadrant": "Quadrant", "underused": "Underused",
            "bench_min": "Bench minutes", "big_moment_share": "Share of big moments"})
        out.index = out.index + 1
        out["Underused"] = out["Underused"].map({True: "Yes", False: ""})
        st.dataframe(out.style.format({"Expected impact here": "{:+.1f}", "Possessions in this situation": "{:,.0f}",
                                       f"Overall when {state_word}": "{:+.1f}", "Bench minutes": "{:,.0f}",
                                       "Share of big moments": "{:.0%}"}), width="stretch")
        st.caption(f"Impact is in {UNIT}, adjusted for the other nine players. Situations with few possessions are pulled "
                   "toward the reserve's overall score, so the ranking never rests on a handful of plays.")

# ---------------- Methodology ----------------
with tab_method:
    wp, meta = load_json("wp_model"), load_json("ratings_meta", playoffs)
    cal = load("wp_calibration", False)
    left, right = st.columns([2, 3])
    with left:
        st.markdown("**Is the win-probability model right?**")
        cf = go.Figure()
        cf.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color=MUTED, dash="dash", width=1), name="Perfect"))
        cf.add_trace(go.Scatter(x=cal["predicted"], y=cal["actual"], mode="lines+markers", name="Model",
                                line=dict(color=ACCENT, width=2), marker=dict(size=8), customdata=cal["possessions"],
                                hovertemplate="Predicted %{x:.0%}, actually won %{y:.0%}<br>%{customdata:,.0f} possessions<extra></extra>"))
        cf.update_layout(height=420, showlegend=False,
                         xaxis=dict(title="Predicted win probability", tickformat=".0%", range=[0, 1]),
                         yaxis=dict(title="How often that team actually won", tickformat=".0%", range=[0, 1]))
        theme.chart(cf)
        ho = wp["held_out"]
        st.caption(f"Calibration on games the model never saw ({ho['games']:,} games, {ho['folds']} folds split by game). "
                   f"Log loss {ho['log_loss']:.3f}, Brier score {ho['brier']:.3f} (a coin flip scores 0.693 and 0.250). "
                   f"When the model says 70%, teams win about 70% of the time.")
    with right:
        sh = meta["split_half"]
        st.markdown(f"""
**The method in plain English**

1. **Possessions.** The play-by-play is cut into {meta['possessions']:,} possessions. Each one knows the score, the clock and all ten players on the floor. Possession points add up to the final score in every game.
2. **Win probability.** A logistic regression predicts who wins from the score margin, time left, who has the ball and who is at home. Margin counts for more as time runs out.
3. **Leverage.** For every possession: how far would win probability move if the offense scores versus doesn't? The average possession is 1. The last two minutes of a one-possession game average about 6. A 20-point fourth quarter is about 0.
4. **Player scores.** A ridge regression on stretches with the same ten players asks how much win probability a team gains per 100 possessions with this player on the floor, **after accounting for the other nine**. Possessions are weighted by leverage, so garbage time barely counts. It is run for when the team is ahead and when it is behind, which gives the two axes. The ridge penalty ({meta['alpha']:,.0f}) was chosen by cross-validation split by game.
5. **Ranges.** The season is re-drawn {meta['n_boot']} times by resampling whole games. The middle 95% of the results is the range. A reserve whose range includes zero on both axes is faded on the map.
6. **Context.** The heatmap, opposing-unit, pace and teammate views use the same adjusted, leverage-weighted measure, pulled toward the reserve's overall score when a slice is thin.
7. **Reserve.** A player who did not start that game. Quadrant labels need 500 bench minutes.
8. **Underused.** Top-quarter combined score, a range above zero on at least one axis, and on the floor for a smaller share of his team's high-leverage minutes than the typical reserve.

**What this cannot tell you**

- **One season is a small sample.** Ratings from odd-numbered games and even-numbered games correlate {sh['overall']:.2f} for a reserve's combined score, and {sh['lead']:.2f} and {sh['trail']:.2f} for the ahead and behind scores on their own. That is normal for adjusted plus-minus over one season, and it is why every score comes with a range.
- **Ahead versus behind is a description, not a trait.** The gap between a reserve's two scores does not repeat from one half of the season to the other (correlation {sh['lead_minus_trail']:.2f}). Read a quadrant as "this is how his minutes have gone this season", and lean on the combined score and the ranges.
- **No tracking or box-score data.** The model sees who was on the floor and what happened to win probability. It does not know who took the shot or who guarded whom.
- **Coaches choose the minutes.** A reserve who only plays with the starters, or only in certain matchups, is harder to separate from his context, even after the adjustment.
- **Only the provided 2025-26 file is used.** No other seasons and no outside data. The models are trained on the regular season and In-Season Tournament. Playoffs are an optional filter.

**AI-use disclosure**

AI assistants (Anthropic's Claude, and OpenAI Codex for an early draft of the context splits) were used for data profiling, code drafting, checks and documentation. The team chose the framework, reviewed the method and results, and is responsible for every number shown.
""")

# Map hover card and hovered-dot highlight. Kept out of the page flow, so nothing on the page moves.
with st.container(key="hoverjs"):
    st.components.v1.html(theme.MAP_HOVER_JS, height=0)
