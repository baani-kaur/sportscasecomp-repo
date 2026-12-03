"""Bench Deployment Map: Streamlit dashboard.

Run from the repo root:  streamlit run app/app.py

Reads outputs/<name>.csv (the team's model outputs). Any file that isn't there yet falls back to
outputs/preview/<name>.csv, built by scripts/preview_outputs.py from the possession table, and the
app says so at the top.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

QUADRANTS = ["Two-Way Closer", "Lead Protector", "Comeback Catalyst", "Situational"]
QUAD_COLORS = {"Two-Way Closer": "#257de0", "Lead Protector": "#f47230",
               "Comeback Catalyst": "#00b894", "Situational": "#9c9c9c"}
QUAD_HELP = {
    "Two-Way Closer": "helps both protecting a lead and chasing one",
    "Lead Protector": "helps most when the team is ahead",
    "Comeback Catalyst": "helps most when the team is behind",
    "Situational": "below the average reserve in both states",
}
MARGIN_ORDER = ["Down 10+", "Down 6-9", "Down 3-5", "Within 2", "Up 3-5", "Up 6-9", "Up 10+"]
TIME_ORDER = ["Q1", "Q2", "Q3", "Q4 12-6 min", "Q4 last 6 / OT"]
PICKER_SHRINK = 400  # possessions of the player's overall lead/trail rating blended into a heatmap cell
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

st.set_page_config(page_title="Bench Deployment Map", layout="wide")


@st.cache_data
def load(name):
    for path, preview in [(OUT / f"{name}.csv", False), (OUT / "preview" / f"{name}.csv", True)]:
        if path.exists():
            return pd.read_csv(path), preview
    return None, True


def margin_bucket(m):
    bins = [-np.inf, -10, -6, -3, 2, 5, 9, np.inf]
    return MARGIN_ORDER[int(np.digitize(m, bins[1:-1], right=True))]


def time_bucket(min_left):
    if min_left > 36:
        return "Q1"
    if min_left > 24:
        return "Q2"
    if min_left > 12:
        return "Q3"
    return "Q4 12-6 min" if min_left > 6 else "Q4 last 6 / OT"


ratings, r_prev = load("player_ratings")
heat, h_prev = load("heatmap_cells")
matchup, m_prev = load("matchup_split")
pace, p_prev = load("pace_split")
synergy, s_prev = load("synergy")

if ratings is None:
    st.error("No player ratings yet. Run `python3 scripts/preview_outputs.py` (or the full pipeline) first.")
    st.stop()

# ---------------- Sidebar ----------------
st.sidebar.title("Filters")
teams = sorted(ratings["team"].dropna().unique())
team = st.sidebar.selectbox("Team", ["All teams"] + teams)
max_min = int(ratings["bench_min"].max())
min_minutes = st.sidebar.slider("Minimum bench minutes", 0, max_min, min(300, max_min), step=25)
show_ci = st.sidebar.checkbox("Show 95% intervals", value=False)
loaded = [("player ratings", ratings, r_prev), ("heatmap", heat, h_prev), ("matchup split", matchup, m_prev),
          ("pace split", pace, p_prev), ("teammate pairs", synergy, s_prev)]
preview_files = [n for n, df, f in loaded if df is not None and f]
missing_files = [n for n, df, _ in loaded if df is None]
if missing_files:
    st.sidebar.info("Not built yet: " + ", ".join(missing_files) + ".")
if preview_files:
    st.sidebar.warning("Preview numbers for: " + ", ".join(preview_files) + ". These are shrunk on-court "
                       "net points per 100 possessions, not yet the ridge-adjusted, leverage-weighted model.")

view = ratings[ratings["bench_min"] >= min_minutes]
if team != "All teams":
    view = view[view["team"] == team]

# ---------------- Header ----------------
st.title("Bench Deployment Map")
st.caption("Which reserve should go in when you're protecting a lead, and which when you're chasing one? "
           "Each dot is a reserve. Right means better when leading, up means better when trailing, "
           "and a bigger dot means more late, close-game minutes from the coach. "
           "Impact is per 100 possessions, relative to the average reserve.")

tab_map, tab_pick = st.tabs(["Quadrant map", "Situation picker"])

# ---------------- Quadrant ----------------
with tab_map:
    c1, c2, c3, c4 = st.columns(4)
    for col, q in zip([c1, c2, c3, c4], QUADRANTS):
        col.metric(q, int((view["quadrant"] == q).sum()), help=QUAD_HELP[q])

    fig = go.Figure()
    size_ref = max(ratings["hi_lev_share"].max(), 1e-9)
    for q in QUADRANTS:
        d = view[view["quadrant"] == q]
        if d.empty:
            continue
        err = {}
        if show_ci:
            err = dict(error_x=dict(type="data", symmetric=False, array=d["lead_hi"] - d["lead_impact"],
                                    arrayminus=d["lead_impact"] - d["lead_lo"], color=GRID, thickness=1, width=0),
                       error_y=dict(type="data", symmetric=False, array=d["trail_hi"] - d["trail_impact"],
                                    arrayminus=d["trail_impact"] - d["trail_lo"], color=GRID, thickness=1, width=0))
        fig.add_trace(go.Scatter(
            x=d["lead_impact"], y=d["trail_impact"], mode="markers", name=q,
            customdata=d[["player", "team", "bench_min", "hi_lev_share", "recommendation"]],
            marker=dict(size=8 + 22 * np.sqrt(d["hi_lev_share"] / size_ref), color=QUAD_COLORS[q],
                        opacity=0.85, line=dict(color="#ffffff", width=2)),
            hovertemplate="<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                          "Leading: %{x:+.1f} · Trailing: %{y:+.1f} per 100<br>"
                          "Bench minutes: %{customdata[2]:,.0f} · late/close share: %{customdata[3]:.1%}<br>"
                          "%{customdata[4]}<extra></extra>",
            **err))
    # Label the most extreme few so the chart reads without hovering.
    if not view.empty:
        score = view["lead_impact"].abs() + view["trail_impact"].abs()
        for _, r in view.loc[score.nlargest(8 if team == "All teams" else 15).index].iterrows():
            fig.add_annotation(x=r["lead_impact"], y=r["trail_impact"], text=r["player"], showarrow=False,
                               yshift=12, font=dict(size=11, color=INK2))
    lim_x = max(view["lead_impact"].abs().max() if not view.empty else 5, 5) * 1.15
    lim_y = max(view["trail_impact"].abs().max() if not view.empty else 5, 5) * 1.15
    for x, y, text in [(lim_x, lim_y, "Two-Way Closers"), (lim_x, -lim_y, "Lead Protectors"),
                       (-lim_x, lim_y, "Comeback Catalysts"), (-lim_x, -lim_y, "Situational")]:
        fig.add_annotation(x=x, y=y, text=f"<b>{text}</b>", showarrow=False, font=dict(size=13, color=INK2),
                           xanchor="right" if x > 0 else "left", yanchor="top" if y > 0 else "bottom")
    fig.add_hline(y=0, line=dict(color=AXIS, width=1))
    fig.add_vline(x=0, line=dict(color=AXIS, width=1))
    fig.update_layout(
        height=620, plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", font=dict(color=INK),
        xaxis=dict(title="Lead-protection impact (per 100 possessions when leading)", range=[-lim_x, lim_x],
                   gridcolor=GRID, zeroline=False, color=INK2),
        yaxis=dict(title="Comeback impact (per 100 possessions when trailing)", range=[-lim_y, lim_y],
                   gridcolor=GRID, zeroline=False, color=INK2),
        legend=dict(orientation="h", y=1.06, x=0), margin=dict(l=10, r=10, t=40, b=10), dragmode="pan")
    event = st.plotly_chart(fig, use_container_width=True, on_select="rerun", selection_mode="points",
                            key="quad")

    # ---------------- Player panel ----------------
    clicked = None
    if event and event.get("selection", {}).get("points"):
        clicked = event["selection"]["points"][0]["customdata"][0]
    names = view.sort_values("bench_min", ascending=False)["player"].tolist()
    if not names:
        st.info("No reserves match these filters.")
        st.stop()
    idx = names.index(clicked) if clicked in names else 0
    player = st.selectbox("Player detail (or click a dot)", names, index=idx)
    r = ratings.set_index("player").loc[player]

    st.subheader(f"{player} · {r['team']}")
    m1, m2, m3, m4 = st.columns(4)
    m1.markdown(f"Quadrant  \n**{r['quadrant']}**")
    m2.metric("When leading", f"{r['lead_impact']:+.1f}", help=f"95% interval {r['lead_lo']:+.1f} to {r['lead_hi']:+.1f}")
    m3.metric("When trailing", f"{r['trail_impact']:+.1f}", help=f"95% interval {r['trail_lo']:+.1f} to {r['trail_hi']:+.1f}")
    m4.metric("Bench minutes", f"{r['bench_min']:,.0f}", help=f"{r['hi_lev_share']:.1%} of them late in close games")
    st.markdown(f"**Recommendation:** {r['recommendation']}")

    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Impact by score and time** (per 100 possessions; blue = better than the average reserve)")
        if heat is not None and (heat["player"] == player).any():
            h = heat[heat["player"] == player]
            mo = [m for m in MARGIN_ORDER if m in set(h["margin_bucket"])] or sorted(h["margin_bucket"].unique())
            to = [t for t in TIME_ORDER if t in set(h["time_bucket"])] or sorted(h["time_bucket"].unique())
            z = h.pivot_table(index="margin_bucket", columns="time_bucket", values="impact").reindex(index=mo, columns=to)
            n = h.pivot_table(index="margin_bucket", columns="time_bucket", values="poss").reindex(index=mo, columns=to)
            lim = max(np.nanmax(np.abs(z.to_numpy())), 1)
            hm = go.Figure(go.Heatmap(
                z=z.to_numpy(), x=to, y=mo, zmin=-lim, zmax=lim, xgap=2, ygap=2,
                colorscale=[[0, "#ec4647"], [0.5, "#efefef"], [1, "#257de0"]],
                customdata=n.fillna(0).to_numpy(),
                hovertemplate="%{y}, %{x}<br>Impact %{z:+.1f} per 100<br>%{customdata:,.0f} possessions<extra></extra>",
                colorbar=dict(title="per 100", thickness=10)))
            hm.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10), plot_bgcolor="#ffffff",
                             xaxis=dict(color=INK2), yaxis=dict(color=INK2))
            st.plotly_chart(hm, use_container_width=True)
        else:
            st.info("No heatmap data for this player yet.")
    with right:
        for title, df, order in [("Against which opposing unit", matchup, ["bench-heavy", "mixed", "starter-heavy"]),
                                 ("Game pace", pace, ["slow", "fast"])]:
            st.markdown(f"**{title}**")
            d = None if df is None else df[df["player"] == player]
            if d is None or d.empty:
                st.caption("No qualifying sample.")
                continue
            d = d.set_index("split_level").reindex([o for o in order if o in d["split_level"].values])
            bar = go.Figure(go.Bar(x=d["impact"], y=d.index, orientation="h",
                                   marker=dict(color=["#257de0" if v >= 0 else "#ec4647" for v in d["impact"]]),
                                   customdata=d["poss"],
                                   hovertemplate="%{y}: %{x:+.1f} per 100 (%{customdata:,.0f} poss)<extra></extra>"))
            bar.update_layout(height=60 + 34 * len(d), margin=dict(l=10, r=10, t=0, b=10), plot_bgcolor="#ffffff",
                              xaxis=dict(gridcolor=GRID, zeroline=True, zerolinecolor=AXIS, color=INK2),
                              yaxis=dict(color=INK2), bargap=0.45)
            st.plotly_chart(bar, use_container_width=True)
        st.markdown("**Best and worst teammates**")
        d = None if synergy is None else synergy[synergy["player"] == player]
        if d is None or d.empty:
            st.caption("No qualifying sample.")
        else:
            st.dataframe(d[["teammate", "shared_min", "impact"]].round(1), hide_index=True, use_container_width=True)

    with st.expander("Table view of all reserves shown"):
        st.dataframe(view.round(2), hide_index=True, use_container_width=True)

# ---------------- Situation picker ----------------
with tab_pick:
    st.markdown("Pick a game state and see which reserves have done best in it.")
    a, b, c = st.columns(3)
    pick_team = a.selectbox("Team", teams, key="pick_team")
    margin = b.slider("Score margin (your team)", -20, 20, 5)
    min_left = c.slider("Minutes left in the game", 0.0, 48.0, 5.0, step=0.5)
    mb, tb = margin_bucket(margin), time_bucket(min_left)
    st.caption(f"Using the **{mb}**, **{tb}** cell, blended with each player's overall "
               f"{'leading' if margin > 0 else 'trailing' if margin < 0 else 'average'} rating when the cell is thin.")
    roster = ratings[(ratings["team"] == pick_team) & (ratings["bench_min"] >= min_minutes)].copy()
    prior = (roster["lead_impact"] if margin > 0 else roster["trail_impact"] if margin < 0
             else (roster["lead_impact"] + roster["trail_impact"]) / 2)
    cell = pd.DataFrame(columns=["player", "poss", "impact"]) if heat is None else \
        heat[(heat["margin_bucket"] == mb) & (heat["time_bucket"] == tb)][["player", "poss", "impact"]]
    roster = roster.merge(cell, on="player", how="left")
    roster["poss"] = roster["poss"].fillna(0)
    roster["impact"] = roster["impact"].fillna(0)
    roster["estimate"] = (roster["poss"] * roster["impact"] + PICKER_SHRINK * prior.to_numpy()) / (roster["poss"] + PICKER_SHRINK)
    roster = roster.sort_values("estimate", ascending=False)
    out = roster[["player", "estimate", "poss", "quadrant", "bench_min", "recommendation"]].rename(columns={
        "player": "Player", "estimate": "Expected impact per 100", "poss": "Possessions in this state",
        "quadrant": "Quadrant", "bench_min": "Bench minutes", "recommendation": "Recommendation"})
    if out.empty:
        st.info("No rated reserves for this team.")
    else:
        top = out.iloc[0]
        st.success(f"**Send in {top['Player']}** ({top['Expected impact per 100']:+.1f} per 100 vs the average reserve).")
        st.dataframe(out.round(1), hide_index=True, use_container_width=True)
