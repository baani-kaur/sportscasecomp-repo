"""Scouting Report theme: the palette, the one CSS block and the one Plotly template every chart uses.

.streamlit/config.toml repeats the base colours and fonts, because Streamlit reads that file before any
Python runs. Change a colour in both places.
"""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

PAPER, PANEL, RULE, INK, MUTED = "#F6F3EC", "#FFFFFF", "#DDD6C8", "#1C1C1A", "#6B665C"
ACCENT = "#9B1B30"  # the one accent: selection, the underused ring, "helps here"
QUAD = {"Two-Way Closer": ACCENT, "Lead Protector": "#3D5A80", "Comeback Catalyst": "#C98A1B",
        "Situational": "#B8B1A5", "Under 500 minutes": RULE}
HOT, COLD = ACCENT, QUAD["Lead Protector"]  # heatmap and bars: hot zone / cold zone, as on a shot chart
SERIF = '"Source Serif 4", Georgia, serif'
SANS = '"IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif'
SMALL, BASE = 13, 14  # chart text never goes under 13px (projector)

CSS = f"""
/* Hallmark · shape: app screen · genre: editorial · theme: brand (Scouting Report) · redesign: restyle
 * paper: {PAPER} · accent: {ACCENT} · display: Source Serif 4 · body: IBM Plex Sans
 * nav: kept (Streamlit sidebar and tabs) · signature: the quadrant map, underused reserves ringed · states: full, empty
 * axes: light/roman-serif/chromatic-red · posture: none (app screen) · surface: absolute · contrast: pass · v2.0.0 */
/* Hallmark · pre-emit critique: P4 H4 E4 S4 R4 V3 · weakest: V, the layout is kept by request so only the system changes; spent the effort on the map's ring and labels instead */
/* Hallmark · waive 39b · Streamlit draws each text input 22px tall inside a 40px bordered wrapper, and the wrapper is the control · the sidebar filters and picker selects are stock Streamlit widgets */
/* Hallmark · waive 7b · one panel token, {PANEL}, on a tinted {PAPER} page · the Scouting Report brief fixes chart and table panels at pure white so the map reads as a printed sheet on cream */
@import url("https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,600&display=swap");
:root {{
  --color-paper: {PAPER}; --color-panel: {PANEL}; --color-rule: {RULE}; --color-ink: {INK}; --color-muted: {MUTED};
  --color-accent: {ACCENT}; --color-accent-ink: {PANEL}; --color-focus: {ACCENT};
  --font-display: {SERIF}; --font-body: {SANS};
}}
html, body {{ overflow-x: clip; }}
html {{ scrollbar-color: var(--color-muted) var(--color-paper); }}
body, .stApp {{ font-family: var(--font-body); font-variant-numeric: tabular-nums; }}
h1, h2, h3 {{ font-family: var(--font-display); font-weight: 600; letter-spacing: -0.01em; overflow-wrap: break-word; min-width: 0; text-wrap: balance; }}
::selection {{ background: color-mix(in oklab, var(--color-accent) 22%, transparent); color: var(--color-ink); }}
.stMainBlockContainer {{ padding-top: 1.25rem; padding-left: 3rem; padding-right: 3rem; max-width: 1440px; }}
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {{ max-width: 72ch; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {{ color: var(--color-muted); opacity: 1; }}
[data-testid="stPlotlyChart"] {{ background: var(--color-panel); box-shadow: 0 0 0 1px var(--color-rule); }}
.st-key-pick, [data-testid="stExpander"] details {{ background: var(--color-panel); }}
[data-baseweb="select"] > div, [data-baseweb="input"], [data-baseweb="base-input"] {{ border-color: var(--color-muted); }}
:focus-visible, label:has(input:focus-visible), [data-baseweb="select"]:has(input:focus-visible) > div {{
  outline: 2px solid var(--color-focus) !important; outline-offset: 2px; }}
section.stMain:focus-visible {{ outline-offset: -2px; }}
button:active, [role="tab"]:active {{ opacity: 0.8; }}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; }}
}}
"""

_axis = dict(gridcolor=RULE, gridwidth=1, linecolor=RULE, zerolinecolor=MUTED, zerolinewidth=1, automargin=True, ticks="", ticklabelstandoff=6,
             tickfont=dict(size=SMALL, color=MUTED), title=dict(font=dict(size=BASE, color=MUTED)))
pio.templates["scouting"] = go.layout.Template(layout=dict(
    font=dict(family=SANS, size=BASE, color=INK), paper_bgcolor=PANEL, plot_bgcolor=PANEL,
    colorway=[ACCENT, QUAD["Lead Protector"], QUAD["Comeback Catalyst"], QUAD["Situational"]],
    xaxis=_axis, yaxis=_axis, margin=dict(l=16, r=16, t=16, b=16),
    hoverlabel=dict(bgcolor=PANEL, bordercolor=RULE, font=dict(family=SANS, size=BASE, color=INK))))
pio.templates.default = "scouting"


def apply():
    """Call once, right after st.set_page_config."""
    st.html(f"<style>{CSS}</style>")


def chart(fig, **kwargs):
    """Every chart goes through here: theme=None stops Streamlit replacing the template above with its own."""
    fig.update_layout(paper_bgcolor=PANEL, plot_bgcolor=PANEL)  # set on the figure: Streamlit ignores a template's
    return st.plotly_chart(fig, theme=None, config={"displayModeBar": False}, **kwargs)
