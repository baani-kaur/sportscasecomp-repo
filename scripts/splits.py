"""Build reserve matchup, pace, and teammate detail for the deployment map."""

import argparse
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd


HOME = [f"h{i}" for i in range(1, 6)]
AWAY = [f"a{i}" for i in range(1, 6)]
OFFENSE = [f"off{i}" for i in range(1, 6)]
DEFENSE = [f"def{i}" for i in range(1, 6)]
GAME_PERIOD = ["game_id", "period"]
LINEUP_TYPES = dict(enumerate(["bench-heavy"] * 2 + ["mixed"] * 2 + ["starter-heavy"] * 2))
WP_COLUMNS = ["wp_start", "wp_end", "leverage"]
MATCHUP_COLUMNS = ["player", "split_level", "poss", "impact"]
SYNERGY_COLUMNS = ["player", "teammate", "shared_min", "impact"]


def game_ids(values):
    # CSV and Parquet may store NBA IDs with different zero padding.
    ids = values.astype("string")
    if not ids.str.fullmatch(r"[0-9]+").fillna(False).all():
        raise ValueError("Game IDs must be NBA identifiers containing only digits.")
    return ids.str.lstrip("0")


def read_events(path, include_playoffs):
    columns = [
        *GAME_PERIOD, "play_id", "data_set", "home_team", "away_team", "event_type",
        "remaining_time", "team_possession", "home_score", "away_score", *HOME, *AWAY,
    ]
    events = pd.read_csv(path, usecols=columns, dtype={"game_id": "string"})
    in_scope = events["data_set"].str.endswith(("Regular Season", "In-Season Tournament"))
    if include_playoffs:
        in_scope |= events["data_set"].str.endswith("Playoffs")
    events = events.loc[in_scope.fillna(False)].copy()
    if events.empty:
        raise ValueError("No eligible games in the play-by-play file.")
    events["game_id"] = game_ids(events["game_id"])
    return events.sort_values([*GAME_PERIOD, "play_id"], kind="stable")


def game_context(events):
    tipoffs = events.loc[events["period"].eq(1) & events["event_type"].eq("start of period")]
    tipoffs = tipoffs.dropna(subset=HOME + AWAY).drop_duplicates("game_id").set_index("game_id")
    games = events.groupby("game_id").agg(
        home_team=("home_team", "first"), away_team=("away_team", "first"),
        last_period=("period", "max"),
    )
    for side, columns in [("home", HOME), ("away", AWAY)]:
        games[f"{side}_starters"] = tipoffs[columns].apply(frozenset, axis=1)
    if games[["home_starters", "away_starters"]].isna().any().any():
        raise ValueError("An eligible game has no complete opening lineup.")
    games["scheduled_minutes"] = 48 + 5 * (games["last_period"] - 4).clip(lower=0)
    return games


def pair_minutes(events, games):
    # The last event at a clock tick determines the lineup for the next interval.
    clock = pd.to_timedelta(events["remaining_time"]).dt.total_seconds()
    snapshots = events.assign(clock=clock).drop_duplicates([*GAME_PERIOD, "clock"], keep="last")
    next_clock = snapshots.groupby(GAME_PERIOD)["clock"].shift(-1)
    snapshots = snapshots.assign(seconds=(snapshots["clock"] - next_clock).clip(lower=0))
    pairs = []
    for columns, side in [(HOME, "home"), (AWAY, "away")]:
        valid = snapshots["seconds"].gt(0) & snapshots[columns].notna().all(axis=1)
        lineups = snapshots.loc[valid, ["game_id", "seconds"]].copy()
        lineups["lineup"] = list(map(tuple, np.sort(snapshots.loc[valid, columns].to_numpy(), axis=1)))
        totals = lineups.groupby(["game_id", "lineup"], as_index=False)["seconds"].sum()
        starters = games[f"{side}_starters"].to_dict()
        pairs.extend(
            (player, teammate, seconds)
            for game, lineup, seconds in totals.itertuples(index=False, name=None)
            for player in lineup if player not in starters[game]
            for teammate in lineup if teammate != player
        )
    totals = pd.DataFrame(pairs, columns=["player", "teammate", "seconds"])
    totals = totals.groupby(["player", "teammate"], as_index=False)["seconds"].sum()
    return totals.assign(shared_min=totals["seconds"] / 60).drop(columns="seconds")


def preview_possessions(events):
    """Approximate the team contract from raw possession tags for a points preview."""
    owner = events["team_possession"].where(
        events["team_possession"].eq(events["home_team"])
        | events["team_possession"].eq(events["away_team"])
    )
    period_keys = [events[column] for column in GAME_PERIOD]
    owner = owner.groupby(period_keys).ffill()
    has_started = owner.notna()
    # Attach pre-tip technical free throws to the period's first possession.
    owner = owner.groupby(period_keys).bfill()
    scores = events[["home_score", "away_score"]].groupby(events["game_id"]).ffill()
    score_change = scores.groupby(events["game_id"]).diff().fillna(0)
    events = events.assign(offense=owner, net_home=score_change["home_score"] - score_change["away_score"])
    events = events.loc[owner.notna()].copy()
    change = events[[*GAME_PERIOD, "offense"]].ne(events[[*GAME_PERIOD, "offense"]].shift())
    events["poss_num"] = change.any(axis=1).cumsum()
    net_home = events.groupby("poss_num")["net_home"].sum()
    starts = (events.loc[has_started.loc[events.index]].dropna(subset=HOME + AWAY)
              .drop_duplicates("poss_num").set_index("poss_num"))
    home_off = starts["offense"].eq(starts["home_team"])
    result = starts[GAME_PERIOD + ["offense"]].copy()
    result["defense"] = starts["away_team"].where(home_off, starts["home_team"])
    result["points"] = net_home.reindex(starts.index).where(home_off, -net_home.reindex(starts.index))
    result[OFFENSE] = np.where(home_off.to_numpy()[:, None], starts[HOME], starts[AWAY])
    result[DEFENSE] = np.where(home_off.to_numpy()[:, None], starts[AWAY], starts[HOME])
    return result.reset_index()


def prepare_possessions(possessions, games, points_preview):
    required = {"game_id", "offense", "defense", *OFFENSE, *DEFENSE}
    required.update(["points"] if points_preview else WP_COLUMNS)
    missing = required - set(possessions.columns)
    if missing:
        raise ValueError(f"Missing possession columns: {', '.join(sorted(missing))}.")
    possessions = possessions.assign(game_id=game_ids(possessions["game_id"]))
    possessions = possessions.loc[possessions["game_id"].isin(games.index)].copy()
    if possessions.empty:
        raise ValueError("No possession rows match the eligible play-by-play games.")

    context = games.loc[possessions["game_id"]].set_axis(possessions.index)
    home_off = possessions["offense"].eq(context["home_team"])
    valid_teams = (
        (home_off & possessions["defense"].eq(context["away_team"]))
        | (possessions["offense"].eq(context["away_team"]) & possessions["defense"].eq(context["home_team"]))
    )
    if not valid_teams.fillna(False).all():
        raise ValueError("Possession offense and defense must match the raw game's teams.")
    possessions["off_starters"] = context["home_starters"].where(home_off, context["away_starters"])
    possessions["def_starters"] = context["away_starters"].where(home_off, context["home_starters"])

    grouped = possessions.groupby("game_id")
    if "game_pace" in possessions:
        pace_values = grouped["game_pace"].agg(["first", "count", "nunique"])
        pace = pace_values["first"]
        if (
            pace_values["nunique"].ne(1).any() or pace_values["count"].ne(grouped.size()).any()
            or not np.isfinite(pace).all() or pace.le(0).any()
        ):
            raise ValueError("game_pace must be one positive finite value per game.")
    else:
        pace = grouped.size() * 24 / games.loc[grouped.size().index, "scheduled_minutes"]
    threshold = pace.median()
    possessions["pace"] = np.where(possessions["game_id"].map(pace).gt(threshold), "fast", "slow")

    metric = possessions[["points"] if points_preview else WP_COLUMNS].apply(pd.to_numeric)
    if not np.isfinite(metric.to_numpy()).all():
        raise ValueError("Impact inputs must be finite for each possession.")
    if points_preview:
        possessions["value"] = metric["points"]
        possessions["weight"] = 1.0
    else:
        if not metric["wp_start"].between(0, 1).all() or not metric["wp_end"].between(0, 1).all():
            raise ValueError("wp_start and wp_end must be probabilities between 0 and 1.")
        if metric["leverage"].lt(0).any():
            raise ValueError("Leverage weights must be nonnegative.")
        possessions["value"] = metric["wp_end"] - metric["wp_start"]
        possessions["weight"] = metric["leverage"]
    complete = possessions[OFFENSE + DEFENSE].notna().all(axis=1)
    if not complete.all():
        print(f"Excluded {(~complete).sum():,} possessions with incomplete lineups from player splits.")
    if not complete.any():
        raise ValueError("No possessions have complete lineups.")
    return possessions.loc[complete], threshold


def reserve_exposures(possessions):
    parts = []
    for lineup, opposition, prefix, other_prefix, sign in [
        (OFFENSE, DEFENSE, "off", "def", 1), (DEFENSE, OFFENSE, "def", "off", -1),
    ]:
        opponent_counts = [
            sum(player in starters for player in players)
            for *players, starters in possessions[[*opposition, f"{other_prefix}_starters"]]
            .itertuples(index=False, name=None)
        ]
        side = possessions[["pace", "weight", *lineup]].copy()
        side["weighted_value"] = sign * possessions["value"] * possessions["weight"]
        side["matchup"] = pd.Series(opponent_counts, index=side.index).map(LINEUP_TYPES)
        starters = possessions[f"{prefix}_starters"]
        for slot in lineup:
            reserve = [player not in opening for player, opening in zip(side[slot], starters)]
            remaining = [other for other in lineup if other != slot]
            part = side.loc[reserve, ["pace", "weight", "weighted_value", "matchup", slot, *remaining]]
            parts.append(part.set_axis(
                ["pace", "weight", "weighted_value", "matchup", "player", "t1", "t2", "t3", "t4"], axis=1
            ))
    return pd.concat(parts, ignore_index=True)


def summarize(rows, keys):
    totals = rows.groupby(keys, as_index=False).agg(
        poss=("weight", "size"), weight=("weight", "sum"), weighted_value=("weighted_value", "sum")
    )
    totals["impact"] = 100 * totals["weighted_value"].div(totals["weight"].where(totals["weight"].gt(0)))
    return totals


def build_splits(exposures, minutes):
    matchup = summarize(exposures, ["player", "matchup"]).rename(columns={"matchup": "split_level"})
    pace = summarize(exposures, ["player", "pace"]).rename(columns={"pace": "split_level"})

    teammates = exposures.melt(
        id_vars=["player", "weight", "weighted_value"], value_vars=["t1", "t2", "t3", "t4"],
        value_name="teammate",
    )
    pairs = summarize(teammates, ["player", "teammate"]).merge(
        minutes.loc[minutes["shared_min"].ge(100)], on=["player", "teammate"], validate="one_to_one"
    ).dropna(subset="impact")
    strongest = pairs.sort_values(["player", "impact", "teammate"], ascending=[True, False, True])
    best = strongest.groupby("player").head(3)
    remaining = pairs.drop(index=best.index)
    worst = remaining.sort_values(["player", "impact", "teammate"]).groupby("player").head(3)
    synergy = pd.concat([best, worst]).sort_values("player", kind="stable")
    return {
        "matchup_split.csv": matchup[MATCHUP_COLUMNS],
        "pace_split.csv": pace[MATCHUP_COLUMNS],
        "synergy.csv": synergy[SYNERGY_COLUMNS],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/2025-2026_combined_stats.csv"))
    parser.add_argument("--possessions", type=Path, help="Possession Parquet (default: data/possessions.parquet).")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--points-preview", action="store_true", help="Use signed points instead of WPA.")
    parser.add_argument("--include-playoffs", action="store_true")
    args = parser.parse_args()
    output_dir = args.output_dir or Path("data/splits_preview" if args.points_preview else "outputs")
    if args.points_preview and output_dir.resolve() == Path("outputs").resolve():
        parser.error("Use a separate output directory for the points preview.")
    source = args.possessions or Path("data/possessions.parquet")
    if not args.points_preview or args.possessions is not None:
        if not source.is_file():
            parser.error(f"{source} is missing. Use --points-preview for a raw-data preview.")
        possessions = pd.read_parquet(source)
    else:
        possessions = None

    events = read_events(args.raw, args.include_playoffs)
    games = game_context(events)
    if possessions is None:
        possessions = preview_possessions(events)
    possessions, threshold = prepare_possessions(possessions, games, args.points_preview)
    minutes = pair_minutes(events.loc[events["game_id"].isin(possessions["game_id"])], games)
    exports = build_splits(reserve_exposures(possessions), minutes)
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"{possessions['game_id'].nunique():,} games, {len(possessions):,} possessions, median pace {threshold:.2f}.")
    print("Impact unit:", "net points per 100 possessions (preview)" if args.points_preview
          else "leverage-weighted win probability added per 100 possessions")
    for name, table in exports.items():
        table.to_csv(output_dir / name, index=False)
        print(f"{output_dir / name}: {len(table):,} rows")


if __name__ == "__main__":
    main()
