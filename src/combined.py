"""
DOS + COHP side-by-side figure.

Built by merging the two figures the app already renders -- the DOS Plotter's
figure (src/doscar.py) and the COHP/COOP Plotter's COHP figure
(src/cohp_coop.py) -- into one two-panel Plotly figure with a shared energy
axis. Every trace, axis, font, line width and legend setting is carried over
from those figures as-is; the only changes are the ones needed to place them
next to each other:

  - the two panels split the plot area left/right and share the DOS page's
    energy (y) range; the COHP panel's own energy tick labels are hidden,
    since the DOS panel's axis already labels that edge
  - each panel's title becomes an annotation centred over that panel
  - each panel keeps its own legend, positioned inside its own panel; the
    COHP legend sits on the left of its panel, bottom entry level with the
    DOS legend's bottom entry
  - no x tick label is drawn on (or right next to) the shared boundary
  - the E_F label is drawn once, at the right edge of the COHP panel
"""

import copy
import math

import plotly.graph_objects as go

# Width of one panel's plot area in the stand-alone figures (400 px wide,
# 50 px left/right margins) -- kept the same here so each panel reads at
# exactly the size it does on its own page.
PANEL_WIDTH = 300


def _as_dict(fig):
    if fig is None:
        return {}
    if isinstance(fig, go.Figure):
        return fig.to_plotly_json()
    return fig


def _remap_ref(ref, axis_letter, suffix, default):
    """Point a shape/annotation reference at panel `suffix` ('' or '2')."""
    ref = ref or default
    if ref == "paper":
        return f"{axis_letter}{suffix} domain"
    if ref == axis_letter:
        return f"{axis_letter}{suffix}"
    if ref == f"{axis_letter} domain":
        return f"{axis_letter}{suffix} domain"
    return ref


def _remap_item(item, suffix):
    item = copy.deepcopy(item)
    item["xref"] = _remap_ref(item.get("xref"), "x", suffix, "x")
    item["yref"] = _remap_ref(item.get("yref"), "y", suffix, "y")
    return item


def _is_fermi_label(annotation):
    return "<i>E</i>" in str(annotation.get("text", ""))


def _title_text(layout):
    title = layout.get("title")
    if isinstance(title, dict):
        return title.get("text") or ""
    return title or ""


def _panel_title(text, title_layout, axis_suffix):
    font = (title_layout or {}).get("font") if isinstance(title_layout, dict) else None
    return dict(
        text=text,
        xref=f"x{axis_suffix} domain",
        yref="paper",
        x=0.5,
        y=1,
        xanchor="center",
        yanchor="bottom",
        yshift=10,
        showarrow=False,
        font=font or dict(size=20, family="DejaVu Sans, Arial, sans-serif"),
    )


def _panel_legend(legend, domain, mirror=False, y=None):
    """Place a stand-alone figure's legend inside one panel.

    mirror=True flips it to the other side of the panel (x -> 1 - x, with
    the anchor flipped too), so the COHP page's "Legend X" still nudges it;
    y, if given, replaces the legend's own y position.
    """
    legend = copy.deepcopy(legend or {})
    x = legend.get("x", 1.02)
    if mirror:
        x = 1 - x
        anchor = legend.get("xanchor", "left")
        legend["xanchor"] = {"left": "right", "right": "left"}.get(anchor, anchor)
    legend["x"] = domain[0] + (domain[1] - domain[0]) * x
    if y is not None:
        legend["y"] = min(1.0, y)
    return legend


def _legend_entries(fig_dict):
    return sum(
        1 for t in fig_dict.get("data", []) or []
        if t.get("showlegend", True) is not False and t.get("visible", True) is not False
    )


def _legend_row_height_px(layout):
    """Height of one legend row: plotly.js sizes each entry as
    font size x 1.3 line spacing + 3 px (29 px at the app's size-20 font)."""
    size = ((layout.get("legend") or {}).get("font") or {}).get("size") \
        or (layout.get("font") or {}).get("size") or 12
    return size * 1.3 + 3


def _plot_height_px(layout):
    """Height of the plot area. The x-axis tick labels + title push the
    bottom margin out past layout.margin.b (automargin) -- by ~28 px with
    the app's fonts when they're shown."""
    margin = layout.get("margin") or {}
    xaxis = layout.get("xaxis") or {}
    title = xaxis.get("title")
    has_title = bool(title.get("text") if isinstance(title, dict) else title)
    extra = (14 if xaxis.get("showticklabels", True) else 0) + (14 if has_title else 0)
    return layout.get("height", 725) - margin.get("t", 50) - margin.get("b", 50) - extra


def _bottom_aligned_y(dos, cohp):
    """y (top-anchored, like the DOS legend) that puts the COHP legend's last
    entry on the same line as the DOS legend's last entry."""
    dos_layout = dos.get("layout", {}) or {}
    dos_y = (dos_layout.get("legend") or {}).get("y", 1.0)
    extra_rows = _legend_entries(cohp) - _legend_entries(dos)
    row = _legend_row_height_px(dos_layout) / _plot_height_px(dos_layout)
    return dos_y + extra_rows * row


# Gap kept clear of tick labels on either side of the shared boundary, as a
# fraction of that panel's x-range -- enough that a label next to the line
# can't run into the other panel's labels.
BOUNDARY_CLEARANCE = 0.06


def _auto_dtick(span, length_px=PANEL_WIDTH):
    """Tick spacing Plotly picks on its own for an x-axis of this span/length
    (plotly.js autoTicks: ~length/80 px ticks, step rounded up to 1/2/5 x 10^n),
    so the ticks shown are the same ones the stand-alone plots show."""
    nt = min(max(length_px / 80, 4), 9) + 1
    rough = span / nt
    base = 10 ** math.floor(math.log10(rough))
    for step in (1, 2, 5, 10):
        if rough / base <= step:
            return step * base
    return 10 * base


def _ticks_clear_of_boundary(axis, boundary_side):
    """Explicit tick values for `axis` matching Plotly's automatic ones,
    minus any that land on (or right next to) the edge shared with the other
    panel. boundary_side is 'right' for the DOS panel, 'left' for COHP."""
    rng = axis.get("range")
    if not rng or axis.get("tickvals") is not None or axis.get("dtick") is not None:
        return axis
    lo, hi = sorted(float(v) for v in rng)
    span = hi - lo
    if span <= 0:
        return axis
    dtick = _auto_dtick(span)
    clearance = BOUNDARY_CLEARANCE * span
    first = math.ceil(lo / dtick - 1e-9) * dtick
    vals = []
    v = first
    while v <= hi + 1e-9 * span:
        too_close = (hi - v < clearance) if boundary_side == "right" else (v - lo < clearance)
        if not too_close:
            vals.append(round(v, 10))
        v += dtick
    axis = copy.deepcopy(axis)
    axis.update(tickmode="array", tickvals=vals)
    return axis


def build_dos_cohp_figure(dos_fig, cohp_fig):
    """Merge a DOS figure and a COHP figure into one side-by-side figure."""
    dos = _as_dict(dos_fig)
    cohp = _as_dict(cohp_fig)
    dos_layout = dos.get("layout", {}) or {}
    cohp_layout = cohp.get("layout", {}) or {}

    left_domain, right_domain = [0.0, 0.5], [0.5, 1.0]

    fig = go.Figure()

    # ---- traces --------------------------------------------------------
    for trace in dos.get("data", []) or []:
        trace = copy.deepcopy(trace)
        trace.update(xaxis="x", yaxis="y", legend="legend")
        fig.add_trace(trace)
    for trace in cohp.get("data", []) or []:
        trace = copy.deepcopy(trace)
        trace.update(xaxis="x2", yaxis="y2", legend="legend2")
        fig.add_trace(trace)

    # ---- axes ----------------------------------------------------------
    # No tick label on the line where the two panels meet (e.g. the DOS
    # panel's x max) -- it would read as belonging to either plot.
    xaxis = _ticks_clear_of_boundary(dos_layout.get("xaxis", {}), "right")
    xaxis.update(domain=left_domain, anchor="y")

    xaxis2 = _ticks_clear_of_boundary(cohp_layout.get("xaxis", {}), "left")
    xaxis2.update(domain=right_domain, anchor="y2")

    yaxis = copy.deepcopy(dos_layout.get("yaxis", {}))
    yaxis.update(anchor="x")

    yaxis2 = copy.deepcopy(yaxis)
    yaxis2.update(
        anchor="x2",
        matches="y",
        showticklabels=False,
        ticks="",
        title=dict(text=""),
    )

    # ---- shapes / annotations -----------------------------------------
    shapes = [_remap_item(s, "") for s in dos_layout.get("shapes", []) or []]
    shapes += [_remap_item(s, "2") for s in cohp_layout.get("shapes", []) or []]

    # One E_F label for the whole figure, at the right edge (from the COHP
    # panel); the DOS panel's own label would land on the panel boundary.
    annotations = [
        _remap_item(a, "") for a in dos_layout.get("annotations", []) or []
        if not _is_fermi_label(a)
    ]
    annotations += [_remap_item(a, "2") for a in cohp_layout.get("annotations", []) or []]

    dos_title = _title_text(dos_layout)
    cohp_title = _title_text(cohp_layout)
    if dos_title:
        annotations.append(_panel_title(dos_title, dos_layout.get("title"), ""))
    if cohp_title:
        annotations.append(_panel_title(cohp_title, cohp_layout.get("title"), "2"))

    # ---- layout --------------------------------------------------------
    margin = dos_layout.get("margin") or dict(l=50, r=50, t=50, b=50)
    width = margin.get("l", 50) + 2 * PANEL_WIDTH + margin.get("r", 50)

    layout = dict(
        template=dos_layout.get("template"),
        font=dos_layout.get("font"),
        xaxis=xaxis,
        xaxis2=xaxis2,
        yaxis=yaxis,
        yaxis2=yaxis2,
        shapes=shapes,
        annotations=annotations,
        legend=_panel_legend(dos_layout.get("legend"), left_domain),
        # COHP legend on the left of its panel (where bonding, positive
        # curves leave the space empty), with its last entry level with the
        # DOS legend's last entry -- so it follows the DOS page's Legend Y.
        legend2=_panel_legend(
            cohp_layout.get("legend"), right_domain, mirror=True,
            y=_bottom_aligned_y(dos, cohp),
        ),
        plot_bgcolor=dos_layout.get("plot_bgcolor", "white"),
        paper_bgcolor=dos_layout.get("paper_bgcolor", "white"),
        margin=margin,
        height=dos_layout.get("height", 725),
        width=width,
    )
    fig.update_layout({k: v for k, v in layout.items() if v is not None})
    return fig
