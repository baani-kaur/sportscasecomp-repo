"""Profile one season of play-by-play: schema, event types, feasibility checks, sanity stats.
Usage: python3 scripts/profile_season.py "nba data/2025-2026_combined_stats.csv"
"""
import sys, pandas as pd, numpy as np

path = sys.argv[1]
df = pd.read_csv(path, dtype=str, low_memory=False)
print("FILE", path, "rows", len(df), "cols", df.shape[1])
print("data_set values:", df["data_set"].value_counts().to_dict())
print("\nNon-null share per column:")
print((df.notna().mean().round(3)).to_string())
print("\nevent_type counts:\n", df["event_type"].value_counts().to_string())
print("\ntype (top 40):\n", df["type"].value_counts().head(40).to_string())

g = df["game_id"].nunique()
print("\nGAMES", g, "date range", df["date"].min(), df["date"].max())
teams = pd.unique(pd.concat([df["away_team"], df["home_team"]]).dropna()) if "home_team" in df else []
print("TEAMS", len(teams), sorted(teams))
lineup_cols = ["a1","a2","a3","a4","a5","h1","h2","h3","h4","h5"]
print("Games by data_set:", df.groupby("data_set")["game_id"].nunique().to_dict())
full = df[lineup_cols].notna().all(axis=1)
print("Missing-lineup rows by event_type:", df.loc[~full,"event_type"].value_counts().head(8).to_dict())
gfull = full.groupby(df["game_id"]).mean()
print("Games with <50% full-lineup rows:", int((gfull<0.5).sum()), " games with 100%:", int((gfull==1).sum()))
print("Rows with all 10 lineup slots filled:", round(df[lineup_cols].notna().all(axis=1).mean(), 4))
players = pd.unique(df[lineup_cols].values.ravel())
players = [p for p in players if isinstance(p, str)]
print("PLAYERS appearing on court", len(players))

# substitutions
subs = df[df["event_type"] == "substitution"]
print("\nSUBSTITUTIONS", len(subs), "per game", round(len(subs)/g, 1))
print(subs[["period","remaining_time","team","entered","left","description"]].head(5).to_string())

# periods and score/clock
print("\nperiod counts:", df["period"].value_counts().sort_index().to_dict())
for c in ["away_score","home_score","remaining_time","elapsed","possession","team_possession"]:
    if c in df: print(c, "null share", round(df[c].isna().mean(), 4))

# starters: lineup on first row of period 1 per game
first = df[df["period"] == "1"].groupby("game_id").first()
starters = set()
for gid, r in first.iterrows():
    for c in lineup_cols:
        starters.add((gid, r[c]))
# minutes per player per game from lineup columns and elapsed time deltas
def to_sec(s):
    try:
        h, m, sec = s.split(":"); return int(h)*3600 + int(m)*60 + float(sec)
    except Exception: return np.nan
df["el"] = df["elapsed"].map(to_sec)
df["per"] = pd.to_numeric(df["period"], errors="coerce")
df = df.sort_values(["game_id", "per"], kind="stable")
df["dt"] = df.groupby(["game_id","per"])["el"].diff().shift(-1).fillna(0).clip(lower=0)
# dt belongs to lineup of current row
long = df.melt(id_vars=["game_id","dt"], value_vars=lineup_cols, value_name="on_court").dropna(subset=["on_court"]).rename(columns={"on_court":"pl"})
mins = long.groupby(["game_id","pl"])["dt"].sum() / 60
mins = mins.reset_index().rename(columns={"pl":"player"})
mins["starter"] = [ (g_, p) in starters for g_, p in zip(mins["game_id"], mins["player"]) ]
tot = mins.groupby("starter")["dt"].sum()
print("\nMinutes: starters %.0f, reserves %.0f, reserve share %.3f" % (tot.get(True,0), tot.get(False,0), tot.get(False,0)/tot.sum()))
print("Team-game avg total on-court player-min:", round(mins["dt"].sum()/ (2*g), 1))
pg = mins.groupby(["player","starter"]).agg(games=("game_id","nunique"), minutes=("dt","sum")).reset_index()
bench = pg[~pg.starter]
startg = pg[pg.starter].set_index("player")["games"]
bench = bench.assign(start_games=bench["player"].map(startg).fillna(0))
print("Players with >=1 bench appearance:", len(bench))
print("Mostly-bench players (bench games > start games, >=20 bench games):", ((bench.games > bench.start_games) & (bench.games >= 20)).sum())
print("Bench players with >=500 bench minutes:", (bench.minutes >= 500).sum())
print("Top bench-minute players:\n", bench.sort_values("minutes", ascending=False).head(12).round(0).to_string(index=False))

# win-probability feasibility: final margins per game
last = df.groupby("game_id").last()
fm = pd.to_numeric(last["home_score"]) - pd.to_numeric(last["away_score"])
print("\nFinal home margin: ties", (fm == 0).sum(), "home win rate", round((fm > 0).mean(), 3))
print("Games where score ever decreases (data errors):",
      int((df.assign(hs=pd.to_numeric(df.home_score)).groupby("game_id")["hs"].diff() < 0).groupby(df.game_id).any().sum()))
