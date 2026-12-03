"""Scouting Report theme: the palette, the one CSS block and the one Plotly template every chart uses.

.streamlit/config.toml repeats the base colours and fonts, because Streamlit reads that file before any
Python runs. Change a colour in both places.
"""
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

PAPER, PANEL, RULE, INK, MUTED = "#F6F3EC", "#FFFFFF", "#DDD6C8", "#1C1C1A", "#6B665C"
ACCENT = "#9B1B30"  # the one accent: selection, the underused ring, "helps here"
QUAD = {"Go-To Closer": ACCENT, "Lead Protector": "#3D5A80", "Comeback Catalyst": "#C98A1B",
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
.st-key-hoverjs {{ position: absolute; height: 0; overflow: hidden; }}
.bdm-js .hoverlayer {{ display: none; }}
.st-key-quad .scatterlayer .points path {{ transition: filter 180ms ease; }}
.bdm-dim .scatterlayer .points path:not(.bdm-hot) {{ filter: opacity(0.45); }}
.bdm-tip {{ position: fixed; z-index: 1000; pointer-events: none; opacity: 0; transition: opacity 180ms ease;
  background: color-mix(in srgb, var(--color-panel) 94%, transparent); backdrop-filter: blur(4px); border: 1px solid var(--color-rule);
  border-radius: 6px; padding: 7px 10px; color: var(--color-ink); font: 13px/1.45 var(--font-body);
  font-variant-numeric: tabular-nums; white-space: nowrap; }}
.bdm-tip.on {{ opacity: 1; }}
.bdm-tip b {{ font-weight: 600; font-size: 14px; }}
.bdm-tip i {{ font-style: normal; color: var(--color-muted); }}
.bdm-tip div {{ display: flex; justify-content: space-between; gap: 16px; }}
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


# Runs in the page (not the iframe that delivers it): draws the map's hover card beside the dot, flips it at
# the chart edges, enlarges the hovered dot and fades the rest. If scripts are blocked, Plotly's own label shows.
MAP_HOVER_JS = """<script>
const d = window.parent.document;
if (!d.getElementById('bdm-hover')) {
  const s = d.createElement('script'); s.id = 'bdm-hover';
  s.textContent = '(' + function () {
    const tip = document.createElement('div'); tip.className = 'bdm-tip'; document.body.appendChild(tip);
    let hot = null;
    const row = (k, v) => { const r = document.createElement('div'), a = document.createElement('i'), b = document.createElement('span');
      a.textContent = k; b.textContent = v; r.append(a, b); return r; };
    const sign = v => (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(1);
    function clear(gd) {
      tip.classList.remove('on'); if (gd) gd.classList.remove('bdm-dim');
      const el = hot; hot = null; if (!el) return;
      el.classList.remove('bdm-hot'); el.style.transform = el.dataset.bdmT + ' scale(1)';
      el.style.stroke = el.dataset.bdmS; el.style.strokeWidth = el.dataset.bdmW;
      setTimeout(() => { if (el !== hot) { el.style.transform = ''; el.style.transition = ''; } }, 220);
    }
    function hook(gd) {
      gd.__bdm = true; gd.classList.add('bdm-js');
      gd.addEventListener('mouseleave', () => clear(gd));
      gd.on('plotly_unhover', () => clear(gd));
      gd.on('plotly_hover', ev => {
        const p = ev.points && ev.points[0]; if (!p || !p.customdata) return;
        const g = gd.getBoundingClientRect();
        const cx = g.left + p.xaxis._offset + p.xaxis.l2p(p.x), cy = g.top + p.yaxis._offset + p.yaxis.l2p(p.y);
        let el = null, best = 9, rad = 6;
        gd.querySelectorAll('.scatterlayer .points path').forEach(n => {
          if (getComputedStyle(n).fillOpacity === '0' || n.style.fill === 'none') return;  // the underused ring
          const b = n.getBoundingClientRect(), dist = Math.hypot(b.left + b.width / 2 - cx, b.top + b.height / 2 - cy);
          if (dist < best) { best = dist; el = n; rad = b.width / 2; }
        });
        clear(); gd.classList.add('bdm-dim');
        if (el) {
          hot = el; el.classList.add('bdm-hot');
          el.dataset.bdmT = (el.getAttribute('transform') || '').replace(/translate\(([-\d.]+),\s*([-\d.]+)\)/, 'translate($1px,$2px)');
          el.dataset.bdmS = el.style.stroke; el.dataset.bdmW = el.style.strokeWidth;
          el.style.transform = el.dataset.bdmT + ' scale(1)'; el.getBoundingClientRect();
          el.style.transition = 'transform 180ms ease, stroke-width 180ms ease';
          el.style.transform = el.dataset.bdmT + ' scale(1.5)';
          el.style.stroke = getComputedStyle(document.documentElement).getPropertyValue('--color-ink'); el.style.strokeWidth = '1.5px';
        }
        const head = document.createElement('div'), b = document.createElement('b'), t = document.createElement('i');
        b.textContent = p.customdata[0]; t.textContent = p.customdata[1]; head.append(b, t);
        tip.replaceChildren(head, row('Protecting a lead', sign(p.x)), row('Chasing a comeback', sign(p.y)),
                            row('Bench minutes', Math.round(p.customdata[2]).toLocaleString('en-US')));
        const w = tip.offsetWidth, h = tip.offsetHeight, r = rad * 1.5 + 10;
        let left = cx + r, top = cy - r - h;                    // up and to the right of the dot
        if (left + w > g.right - 4) left = cx - r - w;          // flip left at the right edge
        if (top < g.top + 4) top = cy + r;                      // flip below at the top edge
        tip.style.left = Math.max(4, left) + 'px'; tip.style.top = top + 'px'; tip.classList.add('on');
      });
    }
    setInterval(() => { const gd = document.querySelector('.st-key-quad .js-plotly-plot'); if (gd && gd.on && !gd.__bdm) hook(gd); }, 400);
  } + ')();';
  d.head.appendChild(s);
}
</script>"""
