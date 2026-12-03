"""Win-probability model and leverage.

Usage: python3 scripts/wp_model.py

Reads data/possessions.parquet, fits a logistic regression that predicts whether the team with
the ball wins the game, and writes back three columns:
- wp_start: the offense's win probability at the start of the possession
- wp_end:   the same team's win probability when the possession is over
            (taken from the next possession's start; the game result for the last possession)
- leverage: how much the offense's win probability differs between scoring and not scoring on
            this possession, scaled so the average regular-season possession is 1

Trained on regular season + In-Season Tournament. Tested with 5-fold cross-validation split by game, never by row.
Also writes outputs/wp_model.json (coefficients and held-out scores), outputs/wp_calibration.csv,
outputs/figs/wp_calibration.png and outputs/wp_grid.csv (lookup table for the app's situation picker).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, cross_val_predict

ROOT = Path(__file__).resolve().parents[1]
POSS = ROOT / "data" / "possessions.parquet"
OUT = ROOT / "outputs"
TRAIN_TYPES = ["regular", "ist"]
REG_SEC = 2880.0
EPS = 0.01          # caps the late-game multiplier at 10x (reached in the last ~30 seconds)
POSS_SEC = 14.0     # average possession length, used to step the clock for leverage
FEATURES = ["margin", "margin x time_left", "margin x late", "home", "home x time_left", "late"]


def features(margin, sec_left, home):
    """margin = offense minus defense; sec_left = seconds left in regulation (or in this overtime);
    home = True when the offense is the home team. The intercept is the value of having the ball."""
    margin = np.asarray(margin, dtype=float)
    tf = np.clip(np.asarray(sec_left, dtype=float), 0, REG_SEC) / REG_SEC
    late = 1 / np.sqrt(tf + EPS)  # grows as time runs out, so a point matters more late
    h = np.where(np.asarray(home, dtype=bool), 1.0, -1.0)
    return np.column_stack([margin, margin * tf, margin * late, h, h * tf, late])


def win_prob(model, margin, sec_left, home):
    return model.predict_proba(features(margin, sec_left, home))[:, 1]


def raw_leverage(model, margin, sec_left, home, score_pts):
    """Offense's win probability if it scores minus if it doesn't. Either way the other team
    gets the ball about one possession later."""
    nxt = np.maximum(np.asarray(sec_left, dtype=float) - POSS_SEC, 0)
    away = ~np.asarray(home, dtype=bool)
    margin = np.asarray(margin, dtype=float)
    scored = 1 - win_prob(model, -(margin + score_pts), nxt, away)
    empty = 1 - win_prob(model, -margin, nxt, away)
    return scored - empty


def fit(p):
    return LogisticRegression(C=1e4, max_iter=5000).fit(
        features(p["margin_start"], p["sec_left_game"], p["home_off"]), p["off_won"].astype(int))


def scores(y, pred):
    return {"log_loss": round(log_loss(y, pred), 4), "brier": round(brier_score_loss(y, pred), 4),
            "auc": round(roc_auc_score(y, pred), 4), "possessions": int(len(y))}


def calibration(y, pred):
    bins = np.minimum((pred * 10).astype(int), 9)
    d = pd.DataFrame({"bin": bins, "pred": pred, "won": y}).groupby("bin").agg(
        predicted=("pred", "mean"), actual=("won", "mean"), possessions=("won", "size")).reset_index()
    d["bin_lo"], d["bin_hi"] = d["bin"] / 10, d["bin"] / 10 + 0.1
    return d[["bin_lo", "bin_hi", "predicted", "actual", "possessions"]].round(4)


def calibration_png(cal, test, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 6), dpi=160)
    ax.plot([0, 1], [0, 1], color="#B8B1A5", lw=1, ls="--", label="Perfect calibration")
    ax.plot(cal["predicted"], cal["actual"], color="#9B1B30", marker="o", lw=2, label="Model (held-out predictions)")
    ax.set(xlabel="Predicted win probability", ylabel="Share of those possessions the team went on to win",
           xlim=(0, 1), ylim=(0, 1), title="Win-probability model: calibration on games it never saw")
    ax.text(0.97, 0.05, f"Log loss {test['log_loss']:.3f}   Brier {test['brier']:.3f}\n"
            f"{test['games']} games, each scored by a model that never saw it",
            ha="right", va="bottom", transform=ax.transAxes, fontsize=9, color="#6B665C")
    ax.grid(color="#DDD6C8", lw=0.5)
    ax.legend(loc="upper left", frameon=False)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)


def main():
    p = pd.read_parquet(POSS).sort_values(["game_id", "poss_num"]).reset_index(drop=True)
    train_all = p[p["game_type"].isin(TRAIN_TYPES)]

    # Honest test: 5 folds split by game. Every game is scored by a model that never saw it.
    X, y, groups = features(train_all["margin_start"], train_all["sec_left_game"], train_all["home_off"]), \
        train_all["off_won"].astype(int).to_numpy(), train_all["game_id"].to_numpy()
    new_model = lambda: LogisticRegression(C=1e4, max_iter=5000)
    cv = GroupKFold(n_splits=5)
    pred = cross_val_predict(new_model(), X, y, groups=groups, cv=cv, method="predict_proba")[:, 1]
    test = {**scores(y, pred), "games": int(train_all["game_id"].nunique()), "folds": 5}
    # Reference point: the same model without the margin x time terms.
    no_interaction = scores(y, cross_val_predict(new_model(), X[:, [0, 3]], y, groups=groups, cv=cv, method="predict_proba")[:, 1])
    cal = calibration(y, pred)
    print(f"Held-out scores ({test['games']} regular-season + IST games, 5 folds split by game, each game scored by a model that never saw it):")
    print(f"  log loss {test['log_loss']:.4f}   Brier {test['brier']:.4f}   AUC {test['auc']:.4f}")
    print(f"  without margin x time: log loss {no_interaction['log_loss']:.4f}, Brier {no_interaction['brier']:.4f}"
          f"   (coin flip: log loss 0.6931, Brier 0.2500)")
    print("Calibration (held-out predictions):")
    print(cal.to_string(index=False))
    print(f"  largest gap between predicted and actual: {(cal['predicted'] - cal['actual']).abs().max():.3f}")

    # Final model: refit on every regular-season + IST game, then score every possession.
    model = fit(train_all)
    po = p[p["game_type"].isin(["playin", "playoffs"])]
    post = scores(po["off_won"].astype(int), win_prob(model, po["margin_start"], po["sec_left_game"], po["home_off"]))
    print(f"Play-in + playoff games (never trained on): log loss {post['log_loss']:.4f}, Brier {post['brier']:.4f}")

    p["wp_start"] = win_prob(model, p["margin_start"], p["sec_left_game"], p["home_off"])
    nxt = p["wp_start"].shift(-1)
    same_game = (p["game_id"] == p["game_id"].shift(-1)).fillna(False).to_numpy(bool)
    same_team = (p["offense"] == p["offense"].shift(-1)).fillna(False).to_numpy(bool)
    p["wp_end"] = np.where(same_game, np.where(same_team, nxt, 1 - nxt), p["off_won"].astype(float))
    score_pts = float(train_all.loc[train_all["points"] > 0, "points"].mean())
    raw = raw_leverage(model, p["margin_start"], p["sec_left_game"], p["home_off"], score_pts)
    scale = raw[p["game_type"].isin(TRAIN_TYPES).to_numpy()].mean()
    p["leverage"] = raw / scale
    p.to_parquet(POSS, index=False)

    # Sanity check: leverage should peak in close, late games and vanish in blowouts.
    t = p[p["game_type"].isin(TRAIN_TYPES)]
    mb = pd.cut(t["margin_start"].abs(), [-1, 2, 5, 10, 20, 99], labels=["0-2", "3-5", "6-10", "11-20", "21+"])
    tb = np.select([t["period"] <= 2, t["period"] == 3, t["sec_left_game"] > 360, t["sec_left_game"] > 120],
                   ["1st half", "Q3", "Q4 12-6 min", "Q4 6-2 min"], "last 2 min / OT")
    tab = t.groupby([mb, tb], observed=True)["leverage"].mean().unstack().reindex(
        columns=["1st half", "Q3", "Q4 12-6 min", "Q4 6-2 min", "last 2 min / OT"])
    print(f"\nLeverage (average possession = 1; a scoring possession is worth {score_pts:.2f} points).")
    print("Mean leverage by score gap (rows) and time (columns):")
    print(tab.round(2).to_string())
    print(f"Leverage percentiles: " + ", ".join(f"p{q}={np.percentile(t['leverage'], q):.2f}" for q in [10, 50, 90, 99]) +
          f", max={t['leverage'].max():.1f}")
    show = ["date", "offense", "defense", "period", "sec_left_period", "margin_start", "wp_start", "leverage"]
    print("Highest-leverage possessions:")
    print(t.nlargest(5, "leverage")[show].round(3).to_string(index=False))
    print("Blowout examples (lowest leverage):")
    print(t.nsmallest(3, "leverage")[show].round(4).to_string(index=False))
    home_wp = np.where(p["home_off"], p["wp_start"], 1 - p["wp_start"])
    first = p["poss_num"].eq(1)
    print(f"Home win probability at tip-off: {home_wp[first.to_numpy()].mean():.3f}  (home teams actually won "
          f"{np.where(p['home_off'], p['off_won'], ~p['off_won'].astype(bool))[first.to_numpy()].mean():.3f})")

    OUT.joinpath("figs").mkdir(parents=True, exist_ok=True)
    cal.to_csv(OUT / "wp_calibration.csv", index=False)
    calibration_png(cal, test, OUT / "figs" / "wp_calibration.png")
    json.dump({"features": FEATURES, "intercept": float(model.intercept_[0]),
               "coefficients": dict(zip(FEATURES, map(float, model.coef_[0]))),
               "eps": EPS, "leverage_scale": float(scale), "score_points": score_pts,
               "held_out": test, "without_margin_x_time": no_interaction, "playoffs": post},
              open(OUT / "wp_model.json", "w"), indent=2)

    # Lookup table for the app: a team's win probability and leverage by margin, time and home/away,
    # averaged over which team has the ball.
    mg, sec, home = [a.ravel() for a in np.meshgrid(np.arange(-30, 31), np.arange(0, 2881, 30), [True, False], indexing="ij")]
    wp = (win_prob(model, mg, sec, home) + 1 - win_prob(model, -mg, sec, ~home)) / 2
    lev = (raw_leverage(model, mg, sec, home, score_pts) + raw_leverage(model, -mg, sec, ~home, score_pts)) / (2 * scale)
    pd.DataFrame({"margin": mg, "sec_left": sec, "home": home, "wp": wp.round(4), "leverage": lev.round(3)}).to_csv(
        OUT / "wp_grid.csv", index=False)
    print("\nWrote wp_start, wp_end, leverage to data/possessions.parquet; outputs/wp_model.json, "
          "wp_calibration.csv, wp_grid.csv, figs/wp_calibration.png")


if __name__ == "__main__":
    main()
