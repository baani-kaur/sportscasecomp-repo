# Design audit of the dashboard (Hallmark, before the redesign)

Audit of `app/app.py` as it stood at commit `af91f00`, run on `localhost:8501` with Hallmark's linter in app-screen scope plus a read of the screenshots at 1440x900 and 1280x720. Nothing was edited during the audit.

**The read.** The screen is for a coach or analyst deciding which reserve to send in. What works and stays: the structure (one map, a click-through player card, the picker, the method tab) and every number. What reads as generated: the stock Streamlit look (default blue, default sans, grey sidebar). What is broken: the map is not fully on screen at 1280x720, and labels sit on top of dots.

## Must fix (Hallmark's Floor)

| # | Finding | Where |
|---|---|---|
| 1 | Colours are literal hex values scattered through the code, with no theme module. 14 literals. | `app/app.py:20-34`, and `#ffffff` or `#f1f1f1` in seven chart calls |
| 2 | Nothing shows keyboard focus on the toggle, checkbox, selects, sliders or tabs. | Linter gate 26a |
| 3 | Low contrast: the slider value is 3.68:1 on the sidebar, the active tab label 4.13:1. Both need 4.5:1. | Linter gate 40 |
| 4 | Field edges are invisible against the surface around them (1:1, needs 3:1). | Linter gate 40 |
| 5 | Middle-dot-joined strings in the player header and three hover cards. | `app/app.py:143-144, 190, 208` |

## Should fix (reflexes and the read)

| # | Finding | Where |
|---|---|---|
| 6 | Intro paragraph runs about 107 characters a line. Cap near 72. | `app/app.py:121` |
| 7 | The paragraph above the map pushes the chart below the fold on a 1280x720 projector. The map should be the first thing seen. | Map tab |
| 8 | Overplotting: dots range from 7 to 27px at high saturation, so the centre of the map is a blob. | `app/app.py:139` |
| 9 | Labels collide with dots (Hugo Gonzalez, Josh Okogie, Payton Pritchard). | `app/app.py:156` |
| 10 | The legend and the corner labels both name the quadrants. One is enough, and position already encodes the quadrant. | `app/app.py:159-169` |
| 11 | Colour does two jobs: blue means "Two-Way Closer" on the map and "good" in the bars and heatmap. | `QUAD_COLORS`, `GOOD`, `BAD` |
| 12 | The heatmap's colour bar repeats what every cell already prints. Axis ticks on the bars repeat the value labels. | Player card |
| 13 | The picker's answer sits in a green "success" box. Green says "it worked", not "this is the pick". | `app/app.py:311` |
| 14 | Tables show raw floats (0.57, 509.4) and a checkbox column for "Underused". | Picker and card tables |
| 15 | Chart tick labels are 12px. Projector floor is 13px. | All charts |
| 16 | The y-axis title is clipped at 1280x720 because the unit is spelled out in both axis titles. | `app/app.py:167-168` |
| 17 | Streamlit's "Deploy" button shows in the top bar. | `.streamlit/config.toml` |

## Dismissed

- **Control height (gate 39b).** The linter reads Streamlit's inner `<input>` at 22px. The visible control is its 40px wrapper, which is inside the 32 to 40px app range.

## Lightest depth that settles it

A restyle (keep the layout, change the system) settles 1 to 6 and 10 to 17. Items 7 to 9 need small changes to the map itself: the reading key moves beside the chart, dots get a tighter size range, and labels get offsets.
