"""Builds docs/TEAM_PLAN.pdf (team work plan). Usage: python3 scripts/build_team_plan.py"""
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=18, spaceAfter=4, textColor=colors.HexColor("#7a0019"))
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12.5, spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#7a0019"))
H3 = ParagraphStyle("h3", parent=ss["Heading3"], fontSize=10.5, spaceBefore=6, spaceAfter=2)
B = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.2, leading=12)
SM = ParagraphStyle("sm", parent=B, fontSize=8.4, leading=10.5)
def P(t, s=B): return Paragraph(t, s)
def bullets(items): return [P("&bull; " + i, B) for i in items]
def table(rows, widths, head=True):
    t = Table([[P(c, SM) for c in r] for r in rows], colWidths=widths, repeatRows=1 if head else 0)
    st = [("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#bbbbbb")), ("VALIGN", (0,0), (-1,-1), "TOP"),
          ("LEFTPADDING", (0,0), (-1,-1), 4), ("RIGHTPADDING", (0,0), (-1,-1), 4)]
    if head: st.append(("BACKGROUND", (0,0), (-1,0), colors.HexColor("#f3e5e8")))
    t.setStyle(TableStyle(st)); return t

s = []
s.append(P("Bench Deployment Map: Team Plan", H1))
s.append(P("USC MSBA Sports Analytics Case Competition &middot; updated Tue Dec 1, 6 PM PT &middot; "
           "<b>Checkpoint meeting: Wed Dec 2, 9 PM PT</b> &middot; <b>Deck + GitHub lock: Thu Dec 3, 12 PM PT</b>", SM))

s.append(P("The one sharp thing", H2))
s.append(P("A four-quadrant chart of reserves. <b>x = lead-protection impact</b>, <b>y = comeback impact</b>: both are "
           "opponent-adjusted, leverage-weighted win probability added per 100 possessions. <b>Dot size</b> = how much "
           "high-leverage time coaches actually give the player. Quadrants: <b>Two-Way Closers</b> (top right), "
           "<b>Comeback Catalysts</b> (top left), <b>Lead Protectors</b> (bottom right), <b>Situational</b> (bottom left). "
           "Big value with a small dot means <b>underused</b>, which is the action item for a coach or GM."))
s.append(P("Click a player to open the drill-down: margin &times; time heatmap, vs-starters/vs-bench split, fast/slow pace "
           "split, best/worst teammate pairings, and a plain-English recommendation. The <b>situation picker</b> "
           "(team + score margin + time left) ranks that team's reserves for the moment. That's the live demo."))
s.append(P("<b>Data rule:</b> use only <font face='Courier'>2025-2026_combined_stats.csv</font>. No other seasons and no outside data. "
           "Use regular season + In-Season Tournament to train the models. Keep the playoffs as an optional filter.", B))

s.append(P("Timeline", H2))
s.append(table([
    ["Window", "Goal"],
    ["Tue night &rarr; Wed noon", "Foundation tables done (possessions/stints, WP model). Repo skeleton pushed."],
    ["Wed noon &rarr; Wed 9 PM", "Ratings, splits, quadrants, dashboard v1 deployed with real data, deck draft. <b>Checkpoint meeting.</b>"],
    ["Wed 9 PM &rarr; Thu 9 AM", "Fix what the checkpoint finds, polish visuals, finalize README, deck final."],
    ["Thu 9 AM &rarr; 12 PM", "Freeze: final rebuild from raw CSV, test the live URL, upload deck, submit the form. No new features."],
], [120, 400]))

s.append(P("Owners and what's due by the Wed 9 PM checkpoint", H2))
people = [
 ("Krrish: pipeline foundation + dashboard",
  ["<b>By Wed noon:</b> <font face='Courier'>scripts/build_possessions.py</font> &rarr; <font face='Courier'>data/possessions.parquet</font> "
   "(one row per possession; columns in the data contract below). Validate: team points per game match final scores.",
   "<b>By Wed noon:</b> group consecutive possessions with the same 10 players into stints &rarr; <font face='Courier'>data/stints.parquet</font> (with Stefan).",
   "<b>By Wed 9 PM (if time):</b> Streamlit app v1 in <font face='Courier'>app/</font>: quadrant landing view, team filter, minutes slider, "
   "click-through player panel, situation picker. Start against placeholder CSVs with the contract columns, then swap in real outputs as they land. "
   "Deploy to Streamlit Community Cloud. If you run short, Vishnu takes the app shell and you keep the data."]),
 ("Baani: win probability + leverage + heatmap",
  ["<b>By Wed noon:</b> <font face='Courier'>scripts/wp_model.py</font>: logistic regression (then GBM if time) on seconds left, margin, "
   "margin &times; time, possession, home. Leave-games-out CV, a calibration plot (<font face='Courier'>outputs/figs/wp_calibration.png</font>), "
   "and a saved model with <font face='Courier'>wp()</font> and <font face='Courier'>leverage()</font> functions.",
   "Add <font face='Courier'>wp_start</font>, <font face='Courier'>wp_end</font>, <font face='Courier'>leverage</font> to the possessions table "
   "(leverage = WP swing of a score vs a stop, normalized to mean 1).",
   "<b>By Wed 9 PM:</b> <font face='Courier'>outputs/heatmap_cells.csv</font> (player &times; margin bucket &times; time bucket: possessions, "
   "leverage-weighted impact), plus the heatmap component for the app."]),
 ("Stefan: adjusted ratings + reproducibility",
  ["<b>By Wed noon:</b> help Krrish finish stints. Set up <font face='Courier'>requirements.txt</font> and the "
   "<font face='Courier'>run_all.sh</font> rebuild script (raw CSV &rarr; every output).",
   "<b>By Wed 9 PM:</b> <font face='Courier'>scripts/ratings.py</font>: ridge regression on stints (+1 offense / &minus;1 defense columns), "
   "leverage-weighted, fit separately for <b>leading</b> and <b>trailing</b> states, &lambda; by CV. Bootstrap by game (~200) for 80% intervals. "
   "&rarr; <font face='Courier'>outputs/player_ratings.csv</font>.",
   "Write a one-paragraph methodology note for the README (the defensible Elo replacement)."]),
 ("Vishnu: context splits (matchups, pace, synergy)",
  ["<b>By Wed 9 PM:</b> <font face='Courier'>scripts/splits.py</font> &rarr;",
   "<font face='Courier'>outputs/matchup_split.csv</font>: tag each opposing five as starter-heavy (4&ndash;5 starters), mixed (2&ndash;3), or "
   "bench-heavy (0&ndash;1), and give each reserve's leverage-weighted impact against each.",
   "<font face='Courier'>outputs/pace_split.csv</font>: each reserve's impact in fast vs slow games (game pace above/below league median). "
   "Closes the pace gap in the rubric.",
   "<font face='Courier'>outputs/synergy.csv</font>: each reserve's top 3 and bottom 3 teammates by shared-minute impact "
   "(min 100 shared minutes). Closes the lineup-synergy gap.",
   "Backup owner for the app shell if Krrish runs short."]),
 ("Patrick: quadrants, story, deck",
  ["<b>By Wed 9 PM:</b> quadrant rules (fixed thresholds at the 0 line or the league median, plus minimum bench minutes, ~500) and the "
   "<b>plain-English recommendation template</b> for the player panel "
   "(e.g. &ldquo;Use when protecting a lead vs bench units in slow games&rdquo;) &rarr; columns <font face='Courier'>quadrant</font>, "
   "<font face='Courier'>recommendation</font> in the ratings file.",
   "Pick 3 case-study players (one per quadrant + one underused) and sanity-check them against the eye test.",
   "Deck draft (10&ndash;12 slides): problem &rarr; why box score / +/- fails &rarr; our metric &rarr; the quadrant &rarr; 3 player stories "
   "&rarr; the coaching decision &rarr; method and validation &rarr; limits. Leave placeholders for real charts.",
   "Draft the Q&amp;A answer sheet (see the last section)."]),
]
for name, items in people:
    s.append(KeepTogether([P(name, H3)] + bullets(items)))

s.append(P("Data contract (so everyone can work in parallel)", H2))
s.append(table([
    ["File", "Owner", "Key columns"],
    ["data/possessions.parquet", "Krrish", "game_id, period, poss_num, sec_left_game, offense, defense, off1&ndash;off5, def1&ndash;def5, "
     "margin_start (offense view), points, home_off, game_pace; + wp_start, wp_end, leverage (Baani)"],
    ["data/stints.parquet", "Krrish/Stefan", "stint_id, game_id, 10 player cols, possessions, pts_for/against per side, mean leverage, "
     "mean margin, state (lead/trail/close)"],
    ["outputs/player_ratings.csv", "Stefan (+Patrick cols)", "player, team, bench_min, bench_poss, lead_impact, lead_lo, lead_hi, trail_impact, "
     "trail_lo, trail_hi, hi_lev_share, quadrant, recommendation"],
    ["outputs/heatmap_cells.csv", "Baani", "player, margin_bucket, time_bucket, poss, impact"],
    ["outputs/matchup_split.csv, pace_split.csv, synergy.csv", "Vishnu", "player, split_level, poss, impact (synergy: teammate, shared_min, impact)"],
], [140, 75, 305]))
s.append(P("A reserve is a player who did not start that game (not in the lineup on the game's first row). "
           "Impact unit everywhere: WP added per 100 possessions, leverage-weighted. Players are named exactly as in the CSV.", SM))

s.append(P("Repo layout + rubric checklist", H2))
s.append(P("<font face='Courier'>README.md, requirements.txt, run_all.sh, scripts/, app/, outputs/ (small CSVs + figs), data/ (gitignored)</font>. "
           "The raw 4.3 GB CSVs are never committed. The README links the organizers' Drive and says where to put the file.", B))
s += bullets([
    "<b>Context (35%)</b>: margin, time, WP leverage, opponent unit, pace split, synergy, coach usage (dot size)",
    "<b>Clarity (30%)</b>: quadrant alone on the landing view; everything else behind a click",
    "<b>Actionability (20%)</b>: situation picker + plain-English recommendation + underused callout",
    "<b>Technical (15%)</b>: ridge, calibration plot, CV, bootstrap intervals, requirements.txt, run_all.sh, README method, <b>AI tool disclosure</b>",
])

s.append(P("Cut lines if we fall behind (in this order)", H2))
s += bullets(["Drop the synergy pairs", "Swap the bootstrap for a minimum-minutes filter",
              "Drop the matchup split", "Use net points &times; leverage instead of &Delta;WP",
              "<b>Never cut:</b> the quadrant, the situation picker, the WP calibration plot, the live URL"])

s.append(P("Q&amp;A prep (Patrick drafts, everyone learns)", H2))
s += bullets(["<i>&ldquo;Isn't this +/-?&rdquo;</i> No. It's ridge-adjusted for all 9 other players and weighted by WP leverage, so garbage time counts for almost nothing.",
              "<i>&ldquo;One season is noisy.&rdquo;</i> Shrinkage, 80% intervals, a minimum-minutes filter, and split-half reliability if there's time.",
              "<i>&ldquo;Is the WP model good?&rdquo;</i> Show the calibration plot and the CV log loss.",
              "<i>&ldquo;Outside data?&rdquo;</i> No. Only the provided 2025-26 file."])

SimpleDocTemplate("docs/TEAM_PLAN.pdf", pagesize=letter, leftMargin=46, rightMargin=46, topMargin=40, bottomMargin=40,
                  title="Bench Deployment Map: Team Plan").build(s)
print("ok")
