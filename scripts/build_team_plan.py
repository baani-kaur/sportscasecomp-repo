"""Builds docs/planning/TEAM_PLAN.pdf (plain-language team plan). Usage: python3 scripts/build_team_plan.py"""
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
                                KeepTogether, PageBreak, ListFlowable, ListItem)

ss = getSampleStyleSheet()
RED = colors.HexColor("#7a0019")
H1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=19, spaceAfter=2, textColor=RED)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=13, spaceBefore=12, spaceAfter=4, textColor=RED)
H3 = ParagraphStyle("h3", parent=ss["Heading3"], fontSize=11.5, spaceBefore=8, spaceAfter=3)
LB = ParagraphStyle("lb", parent=ss["BodyText"], fontSize=9.6, leading=13, spaceBefore=3, textColor=colors.HexColor("#444444"))
B = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9.8, leading=13.5)
SM = ParagraphStyle("sm", parent=B, fontSize=8.6, leading=11)
def P(t, s=B): return Paragraph(t, s)
def ul(items, st=B): return ListFlowable([ListItem(P(i, st), leftIndent=12) for i in items], bulletType="bullet", start="•", leftIndent=12)
def ol(items): return ListFlowable([ListItem(P(i), leftIndent=14) for i in items], bulletType="1", leftIndent=14)
def table(rows, widths):
    t = Table([[P(c, SM) for c in r] for r in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#bbbbbb")), ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#f3e5e8")), ("LEFTPADDING", (0,0), (-1,-1), 5), ("RIGHTPADDING", (0,0), (-1,-1), 5)]))
    return t

s = []
s.append(P("Bench Deployment Map: Team Plan", H1))
s.append(P("<b>Next meeting:</b> Wednesday Dec 2, 9 PM &nbsp;&middot;&nbsp; <b>Deck and GitHub due:</b> Thursday Dec 3, 12 PM (noon)", SM))

s.append(P("What we are building", H2))
s.append(P("We are building a website that helps a coach answer one question: <b>&ldquo;Which bench player should I put in right now?&rdquo;</b>"))
s.append(P("The main screen is one chart. Every bench player is a dot. Players further <b>right</b> are better at <b>protecting a lead</b>. "
           "Players further <b>up</b> are better at <b>coming back from behind</b>. That splits players into four groups: "
           "<b>Two-Way Closers</b> (good at both), <b>Comeback Catalysts</b>, <b>Lead Protectors</b>, and <b>Situational</b> players. "
           "The size of each dot shows how much the coach already trusts that player in big moments. A player with a strong score but a "
           "small dot is <b>underused</b>, and that is the headline insight for a coach or GM."))
s.append(P("Clicking a player shows <i>when</i> they help most (by score and time left), whether they do better against the other team's "
           "starters or its bench, in fast or slow games, and which teammates they pair well with, plus a one-sentence recommendation. "
           "A &ldquo;situation picker&rdquo; lets you enter a score and time (for example, up 6 with 4 minutes left) and ranks a team's bench "
           "players for that exact moment."))
s.append(P("<b>Why this scores well:</b> the judges penalize simple box-score stats and plain plus/minus. Our scores account for how much "
           "each moment matters to winning, and for who else was on the court, so a player isn't rewarded for garbage time or for great teammates."))
s.append(P("<b>One rule for everyone:</b> we only use the 2025-26 data file the organizers gave us. No other seasons and no outside data."))

s.append(P("How the pieces fit together", H2))
s.append(P("Each person builds one layer, and each layer feeds the next. Agreed file names (see the appendix) let everyone start now "
           "with sample data instead of waiting."))
s.append(table([
    ["Step", "Who", "What it produces", "Who uses it"],
    ["1. Clean the raw data into possessions", "Krrish (Stefan helps)", "A tidy table: one row per possession, with the score, time and all 10 players", "Everyone"],
    ["2. Win-probability model", "Baani", "For any moment: each team's chance of winning, and how much that moment matters", "Stefan, Vishnu, the dashboard"],
    ["3. Player scores", "Stefan", "Each bench player's lead-protection and comeback scores (the two chart axes)", "Patrick, the dashboard"],
    ["4. Extra context", "Vishnu", "Each player's split vs starters/bench, fast/slow games, and best teammates", "The dashboard"],
    ["5. Labels, story, deck", "Patrick", "Quadrant labels, one-sentence recommendations, the slide deck", "The dashboard, the presentation"],
    ["6. Dashboard", "Krrish (Vishnu backup)", "The live website that shows all of the above", "Judges"],
], [128, 82, 190, 120]))

s.append(P("Timeline", H2))
s.append(ul([
    "<b>Tonight to Wednesday noon:</b> the cleaned data (step 1) and the win-probability model (step 2) are done. These unblock everyone else.",
    "<b>Wednesday noon to 9 PM:</b> player scores, extra context, labels, a first working dashboard, and a draft deck. <b>We review it all at the 9 PM meeting.</b>",
    "<b>Wednesday night to Thursday 9 AM:</b> fix whatever the meeting finds, polish the visuals, finish the README and deck.",
    "<b>Thursday 9 AM to noon:</b> no new features. Re-run everything from scratch, test the website, upload the deck, submit the form.",
]))

s.append(P("What each person needs to do", H2))
s.append(P("Each section says what your job is, why it matters, the steps to do it, and what &ldquo;done&rdquo; looks like at the Wednesday 9 PM meeting."))

people = [
 ("Krrish: clean the data, then build the dashboard",
  "Turn the raw play-by-play into a clean table of possessions that everyone else builds on, then build the website that shows the results.",
  "Nothing else can be calculated until the data is organized by possession, and the dashboard is what the judges actually see and click on.",
  ["Load the 2025-26 file. Each row is one event (a shot, a foul, a substitution) and already lists all 10 players on the court.",
   "Group events into possessions: a new possession starts whenever the team with the ball changes. For each one, record the time left, the score, "
   "which team had the ball, the 10 players on court, and the points scored.",
   "Check your work: adding up each team's points per game should match the final scores in the data.",
   "With Stefan, group back-to-back possessions that have the same 10 players into &ldquo;stints&rdquo;. A stint is a stretch of play with no substitutions.",
   "Share both tables with the team (shared Drive folder, since data files are too big for GitHub) by <b>Wednesday noon</b>.",
   "<b>If you have time:</b> build the dashboard in Streamlit. Start with fake numbers in the agreed file format so you aren't waiting on anyone. "
   "Build the main chart first, then the click-to-see-a-player panel, then the situation picker. Put it online (Streamlit Community Cloud is free). "
   "If you run short on time, hand the dashboard to Vishnu and keep the data."],
  "Both tables are shared and the point totals match. Ideally, the dashboard is online with the main chart working, even if some numbers are placeholders."),
 ("Baani: the win-probability model",
  "Build a model that says, for any moment of a game, how likely each team is to win and how much that moment matters.",
  "This is what lets us weight a late, close-game basket far more than one in a blowout. It is the heart of what makes us better than plus/minus.",
  ["Use the possession table (start on sample rows if Krrish's isn't ready). For each moment you know the score difference, the time left, "
   "who has the ball, and who is at home. You also know who eventually won.",
   "Train a simple logistic regression that predicts the winner from those four things. A version that captures how score difference "
   "matters more as time runs out is enough. Try a fancier model only if there's time.",
   "Test it fairly by training on some games and checking on others. Make a <b>calibration chart</b>: when the model says 70%, the team should win about 70% of the time. "
   "Judges will ask about this chart.",
   "Add a &ldquo;how much this moment matters&rdquo; number (<i>leverage</i>) to each possession: how much the win chance would change if the "
   "offense scores versus doesn't. Scale it so the average moment is 1.",
   "<b>By Wednesday 9 PM:</b> build the data for the player heatmap: for each bench player, how they do in each score-and-time situation. "
   "Draft the heatmap chart for the dashboard."],
  "The model and calibration chart are finished, every possession has a win chance and leverage number, and the heatmap data is ready."),
 ("Stefan: player scores and making the project reproducible",
  "Calculate each bench player's two main scores, lead protection and comeback, in a way that is fair to them. Also set up the files that let anyone re-run our whole project.",
  "These two scores are the x and y positions on our main chart. Being &ldquo;fair&rdquo; is what answers the judges' toughest question: &ldquo;isn't this just plus/minus?&rdquo;",
  ["<b>By Wednesday noon:</b> help Krrish build the stints. Set up <font face='Courier'>requirements.txt</font> (the list of Python packages) and "
   "<font face='Courier'>run_all.sh</font> (one command that rebuilds everything from the raw file). Both already exist in the repo as starters.",
   "Using the stints, run a <b>ridge regression</b>. In plain terms, it figures out how much each player contributes while accounting for the "
   "other nine players on the court. This is the grown-up version of the Elo idea: it rates everyone against the strength of who they played with and against.",
   "Weight each stint by how much it mattered (Baani's leverage number), so close late-game minutes count most.",
   "Run it twice: once using only possessions where the team was <b>leading</b>, and once where it was <b>trailing</b>. Those are the two scores.",
   "Measure how sure we are by re-running on random resamples of games (about 200 times) to get a range for each player. Use it to grey out players we can't judge confidently.",
   "Write one paragraph for the README explaining the method in plain English."],
  "A file listing every bench player with their two scores and confidence ranges, plus the rebuild script working."),
 ("Vishnu: the extra context (matchups, pace, teammates)",
  "Add the detail that appears when someone clicks on a player: who they do well against, in what kind of game, and with which teammates.",
  "The judges specifically ask for opponent lineups, pace, and lineup synergy. This turns your matchup idea into something the data can support. "
  "Individual player-vs-player data is too thin (pairs share only about 14 minutes a season), but player-vs-type-of-lineup is plenty.",
  ["<b>Matchups:</b> label every opposing lineup as <i>starter-heavy</i> (4&ndash;5 of their starters on court), <i>mixed</i>, or <i>bench-heavy</i> "
   "(0&ndash;1 starters). For each bench player, compare how they do against each type.",
   "<b>Pace:</b> sort games into fast and slow (more or fewer possessions than the league's typical game). For each player, compare their impact in each.",
   "<b>Teammates:</b> for each bench player, find the 3 teammates they do best with and the 3 they do worst with. Only count pairs that shared at least 100 minutes.",
   "Use Baani's leverage number to weight everything, so it lines up with the main scores. Until it's ready, use simple points per 100 possessions and swap it in later.",
   "Be ready to take over the dashboard if Krrish runs out of time."],
  "Three small files (matchups, pace, teammates), one row per player per category."),
 ("Patrick: the labels, the story, and the deck",
  "Turn the numbers into plain language and a presentation that a coach would act on.",
  "The judges score clarity and actionability (half the total). A great model with a confusing story loses. You own how we explain it.",
  ["Decide the rules for the four quadrants. Use a fixed dividing line, such as zero (better than an average player), and a minimum of about 500 "
   "bench minutes to be included. Keep it simple enough to explain in one sentence.",
   "Write the recommendation sentences shown for each player. For example: &ldquo;Use when protecting a lead against bench units in slow games.&rdquo; "
   "Make it a fill-in-the-blank template so it can be generated automatically from the numbers.",
   "Choose 3&ndash;4 example players for the deck: one from each interesting quadrant and one underused player. Check that the results pass a basketball eye test.",
   "Draft the deck (10&ndash;12 slides): the problem, why box scores and plus/minus fall short, our idea, the chart, the player stories, "
   "the decision it helps a coach make, how we built it, and its limits. Use placeholders for charts that aren't ready.",
   "Draft answers to likely judge questions (see the appendix)."],
  "Quadrant rules and the recommendation template are written, the example players are picked, and a full draft deck is ready to review."),
]
for name, job, why, steps, done in people:
    s.append(KeepTogether([P(name, H3), P("<b>Your job:</b> " + job), P("<b>Why it matters:</b> " + why), P("<b>How to do it:</b>", LB), ol(steps),
                           P("<b>Done by Wednesday 9 PM means:</b> " + done, LB), Spacer(1, 4)]))

s.append(PageBreak())
s.append(P("Appendix: technical reference", H2))
s.append(P("Shared file names and columns", H3))
s.append(P("Everyone reads and writes these exact names so the pieces plug together. Player names are spelled exactly as in the raw file. "
           "A &ldquo;bench player&rdquo; is anyone who didn't start that game. All impact numbers are win probability added per 100 possessions, weighted by leverage.", SM))
s.append(table([
    ["File", "Owner", "Columns"],
    ["data/possessions.parquet", "Krrish (+Baani adds 3 cols)", "game_id, period, poss_num, sec_left_game, offense, defense, off1&ndash;off5, def1&ndash;def5, margin_start, points, home_off, game_pace, wp_start, wp_end, leverage"],
    ["data/stints.parquet", "Krrish + Stefan", "stint_id, game_id, 10 player columns, possessions, points for/against, mean leverage, mean margin, state (lead/trail/close)"],
    ["outputs/player_ratings.csv", "Stefan (+Patrick adds 2 cols)", "player, team, bench_min, bench_poss, lead_impact, lead_lo, lead_hi, trail_impact, trail_lo, trail_hi, hi_lev_share, quadrant, recommendation"],
    ["outputs/heatmap_cells.csv", "Baani", "player, margin_bucket, time_bucket, poss, impact"],
    ["outputs/matchup_split.csv, pace_split.csv, synergy.csv", "Vishnu", "player, split_level, poss, impact (synergy: player, teammate, shared_min, impact)"],
], [140, 95, 285]))
s.append(P("Scripts go in <font face='Courier'>scripts/</font> (build_possessions.py, wp_model.py, ratings.py, splits.py), and the app goes in "
           "<font face='Courier'>app/app.py</font>. Train the models on regular season and In-Season Tournament games, and keep playoffs as an optional filter. "
           "The raw CSV goes in <font face='Courier'>data/</font> and is never committed.", SM))

s.append(P("Rubric checklist", H3))
s.append(ul(["<b>Context (35%):</b> score margin, time left, win-probability leverage, opponent lineup type, pace, teammate pairings, coach usage (dot size)",
             "<b>Clarity (30%):</b> the main chart alone on the landing page, with everything else behind a click",
             "<b>Actionability (20%):</b> situation picker, plain-English recommendations, underused-player callout",
             "<b>Technical (15%):</b> ridge regression, calibration chart, fair testing, confidence ranges, requirements.txt, run_all.sh, README method, AI-use disclosure"], SM))

s.append(P("If we fall behind, cut in this order", H3))
s.append(ol(["Teammate pairings", "Confidence ranges (use a minimum-minutes filter instead)", "Matchup split",
             "Win-probability change (use points weighted by leverage instead)"]))
s.append(P("<b>Never cut:</b> the main chart, the situation picker, the calibration chart, and a working live website.", SM))

s.append(P("Likely judge questions", H3))
s.append(ul(["<i>&ldquo;Isn't this just plus/minus?&rdquo;</i> No. It accounts for the other nine players on the court and weights each moment by how much it affected winning, so garbage time barely counts.",
             "<i>&ldquo;One season is a small sample.&rdquo;</i> We shrink extreme estimates toward average, show confidence ranges, and require a minimum number of minutes.",
             "<i>&ldquo;How do you know the win-probability model is right?&rdquo;</i> The calibration chart and testing on games the model never saw.",
             "<i>&ldquo;Did you use outside data?&rdquo;</i> No. Only the provided 2025-26 file."], SM))

SimpleDocTemplate("docs/planning/TEAM_PLAN.pdf", pagesize=letter, leftMargin=48, rightMargin=48, topMargin=42, bottomMargin=42,
                  title="Bench Deployment Map: Team Plan").build(s)
print("ok")
