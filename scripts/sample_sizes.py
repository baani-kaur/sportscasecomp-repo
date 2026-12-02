"""Sample-size checks for candidate angles: head-to-head pair minutes, leverage/lead/deficit splits for reserves.
Usage: python3 scripts/sample_sizes.py "nba data/2025-2026_combined_stats.csv"
"""
import sys, itertools, collections, pandas as pd, numpy as np
A=["a1","a2","a3","a4","a5"]; H=["h1","h2","h3","h4","h5"]
df=pd.read_csv(sys.argv[1],dtype=str,usecols=["game_id","data_set","period","elapsed","remaining_time","home_score","away_score","event_type"]+A+H)
def sec(s):
    h,m,x=s.split(":"); return int(h)*3600+int(m)*60+float(x)
df["el"]=df.elapsed.map(sec); df["rem"]=df.remaining_time.map(sec)
df["per"]=df.period.astype(int)
df["dt"]=df.groupby(["game_id","per"])["el"].diff().shift(-1).fillna(0).clip(lower=0)
df=df[(df.dt>0)&df[A+H].notna().all(axis=1)].copy()
df["margin_home"]=df.home_score.astype(int)-df.away_score.astype(int)
# starters
first=pd.read_csv(sys.argv[1],dtype=str,usecols=["game_id","period"]+A+H)
first=first[first.period=="1"].groupby("game_id").first()
starters={(g,p) for g,r in first.iterrows() for p in r[A+H]}
# head-to-head opponent pair minutes
pair=collections.Counter()
for row in df[A+H+["dt"]].itertuples(index=False):
    a=row[:5]; h=row[5:10]; d=row[10]
    for x in a:
        for y in h: pair[(x,y) if x<y else (y,x)]+=d
pm=pd.Series(pair)/60
print("Opponent player pairs:",len(pm))
print("Shared minutes quantiles (all pairs):",pm.quantile([.25,.5,.75,.9,.99]).round(1).to_dict())
print("Pairs with >=100 shared min:",int((pm>=100).sum()),"  >=200:",int((pm>=200).sum()))
# player-level splits for reserves
recs=[]
for side,cols,sign in [("a",A,-1),("h",H,1)]:
    m=df.margin_home*sign
    clutch=(df.per>=4)&(df.rem<=300)&(m.abs()<=5)
    for c in cols:
        recs.append(pd.DataFrame({"game_id":df.game_id,"player":df[c],"dt":df.dt,"clutch":clutch,"lead":m>=6,"trail":m<=-6,"close":m.abs()<=5}))
L=pd.concat(recs)
L=L[[ (g,p) not in starters for g,p in zip(L.game_id,L.player)]]
agg=L.groupby("player").apply(lambda x: pd.Series({k:(x.dt*x[k]).sum()/60 for k in ["clutch","lead","trail","close"]}|{"total":x.dt.sum()/60}))
q=agg[agg.total>=500]
print("\nReserves with >=500 bench min:",len(q))
print("Bench-minute splits, median across them:",q.median().round(0).to_dict())
print("Reserves with >=30 clutch min:",int((q.clutch>=30).sum()),"  >=60:",int((q.clutch>=60).sum()))
print("Top clutch-minute reserves:\n",q.sort_values("clutch",ascending=False).head(10).round(0).to_string())
