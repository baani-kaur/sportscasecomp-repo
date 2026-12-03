# Judge Q&A prep

Short answers first, then the number to quote. Every number comes from the reports in `outputs/` (`wp_model_report.txt`, `ratings_report.txt`, `labels_report.txt`), built from the regular season and In-Season Tournament.

## The four we expect

### "Isn't this just plus/minus?"

No, in three ways.

1. **It separates a player from the other nine.** Plus/minus gives a reserve credit for sharing the floor with the starters. Our ridge regression solves for every player at once across 46,980 stint rows, so his score is what is left after his four teammates and five opponents are accounted for.
2. **It measures win probability, not points.** A basket when you are up 25 moves win probability by nothing. The same basket in a tied game with a minute left moves it a lot.
3. **It weights by leverage.** Possessions in the last two minutes of a one-possession game carry about 6 times the average weight. A 20-point fourth quarter carries about zero. Garbage time cannot make or break a rating.

And we split it by game state (ahead or behind), which plain plus/minus never does.

### "One season is a small sample."

Agreed, and the tool is built around that.

- **Shrinkage.** The ridge penalty (4,000, chosen by cross-validation) pulls every score toward average unless the data pushes back.
- **Ranges.** Each score has a 95% range from 200 bootstrap resamples of whole games. A reserve whose range includes zero on both axes is faded on the map. Only 47 of 195 qualified reserves clear that bar, and we say so.
- **Minimum minutes.** Quadrant labels need 500 bench minutes.
- **We measured it.** Ratings from odd-numbered games and even-numbered games correlate 0.19 for a reserve's combined score. That is low, and it is what honest one-season adjusted plus-minus looks like. We present a deployment guide with uncertainty, not a ranking.

### "How do you know the win-probability model is right?"

Two checks, both on games the model never saw.

- **Calibration.** We split the 1,231 games into 5 folds **by game** and scored each fold with a model trained on the other four. When the model says 70%, teams win about 70% of the time. The largest gap in any of the ten bins is 1.7 percentage points.
- **Scores.** Log loss 0.481 and Brier 0.164, against 0.693 and 0.250 for a coin flip. Without the margin × time terms it is 0.499 and 0.168, so those terms matter. On the play-in and playoff games, which were never used for training, it scores 0.500 and 0.167.

It is a deliberately simple model (six terms). It does not know which team is better, only the score, clock, possession and home court.

### "Did you use outside data?"

No. Every number comes from the provided `2025-2026_combined_stats.csv`. No other seasons, no box scores, no tracking data, no betting lines, no rosters or salaries. Starters are read from each game's opening lineup in the file. `run_all.sh` rebuilds everything from that one file.

## The three hardest questions we would ask ourselves

### 1. "Is 'Lead Protector' versus 'Comeback Catalyst' a real skill, or noise?"

Honest answer: in one season we cannot show it is a stable skill.

We tested it. We fit the model on odd-numbered games and on even-numbered games and compared. A reserve's **combined** score repeats modestly (correlation 0.19). The **gap** between his ahead score and his behind score does not repeat at all (correlation 0.00).

So we frame the map as a description of how each reserve's minutes have gone this season, with ranges, and not as a personality type. The parts we would act on are the ones with ranges clear of zero: for example Sidy Cissoko (−4.6 ahead, range −8.0 to −0.8; +5.7 behind, range +1.0 to +10.8) and Jordan Clarkson (−5.8 ahead, +3.8 behind). With more seasons, which the rules do not allow here, the gap could be tested properly.

### 2. "You weight by leverage. Doesn't a handful of last-minute possessions then decide everything?"

It did in our first version, and we caught it.

Win probability added already grows with leverage. Weighting it by leverage again counts leverage twice, and the split-half correlation of that version was 0.01: pure noise decided by a few possessions. The fix was to divide each stint's win probability added by its leverage (giving value per possession of average importance) and then weight by leverage. Leverage is counted once. Reliability rose from 0.01 to 0.19.

Leverage itself is not extreme: the 99th percentile possession is 4 times the average, and the maximum is 11.

### 3. "You call a player 'underused'. Maybe the coach knows something your model doesn't."

He probably does, and the flag is a prompt for a conversation, not a verdict.

What the flag means: top-quarter combined score, a range above zero on at least one axis, and on the floor for a smaller share of his team's high-leverage minutes than the median qualified reserve (45%). Eleven reserves meet it.

What it cannot see: injuries, foul trouble, matchups against a specific star, conditioning, or that a reserve looks good **because** the coach picks his spots. If he only plays in favourable situations, more minutes may not bring the same return. The adjustment for the other nine players and the opposing-unit split reduce that problem but do not remove it.

One design choice matters here. We first measured "trust" as the share of a player's own minutes that were high-leverage. That turned out to track how close his team's games are (correlation 0.86), not what his coach thinks of him. Payton Pritchard looked untrusted simply because Boston wins big. We switched to the share of the **team's** high-leverage minutes he is on the floor for, which is a coach's choice.

## Quick facts

| Item | Value |
|---|---|
| Games (regular season + IST) | 1,231 (1,322 with play-in and playoffs) |
| Possessions | 250,152 (267,985 with play-in and playoffs) |
| Score check | 1,322 of 1,322 games match the final score |
| Win-probability model, held out | log loss 0.481, Brier 0.164, largest calibration gap 1.7 points |
| Ridge penalty | 4,000, 5-fold cross-validation split by game |
| Bootstrap | 200 resamples of whole games |
| Qualified reserves (500+ bench minutes) | 195 |
| Quadrants | 63 Two-Way Closers, 34 Lead Protectors, 36 Comeback Catalysts, 62 Situational |
| Range clear of zero on at least one axis | 47 of 195 |
| Underused | 11 |
| Split-half reliability | combined 0.19, ahead 0.12, behind 0.10, ahead minus behind 0.00 |
