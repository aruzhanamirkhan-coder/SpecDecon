"""The figure of one spectrum's peaks, for a thesis: the data, each peak, their sum and
the residual.

It is built from the session's public state each time and keeps nothing. For peaks that
were not fitted it says so above the panels. All texts are English (see labels.py),
whatever the interface language.

Matplotlib is used through its Figure objects only, never pyplot: no window, no global
current figure, and the Agg renderer, which needs no display. It is imported only when
a figure is made, because it is slow to import and most starts export nothing.
"""

import math
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

import numpy as np

from specdecon.core import labels
from specdecon.core.units import (
    BUILT_IN_SCALES,
    companion_labels,
    companion_ticks,
)

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

    from specdecon.core.results import Results
    from specdecon.core.session import AnalysisSession

DPI = 300
# A PNG states its resolution in whole pixels per metre. 300 dpi is 11811.02 of them,
# and the nearest whole number reads back as 299.9994 dpi, so the next one up is stored.
_METRES_PER_INCH = 0.0254
_STORED_DPI = math.ceil(DPI / _METRES_PER_INCH) * _METRES_PER_INCH
_SIZE_INCHES = (7.5, 5.2)
_PANEL_HEIGHTS = (3.4, 1)  # main panel, residual panel
# A categorical order checked for color vision deficiencies and for contrast between
# neighbours. Past its end the colors repeat with another line style, and every peak
# also has its number at its top, so color is never the only thing that tells them apart.
_PEAK_COLORS = (
    "#257de0",
    "#f47230",
    "#00b894",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
_PEAK_LINE_STYLES = ("-", "--", ":", "-.")
DATA_COLOR = "#7a7a7a"
SUM_COLOR = "#000000"
_ZERO_LINE_COLOR = "#9a9a9a"
_FILL_OPACITY = 0.12
_HEADROOM = 0.09  # of the y span, above the highest point, for the peak numbers
_RESIDUAL_MARGIN = 0.1
_MIN_TICK_GAP = 1 / 14  # of the width: the closest two ticks of the top axis may be
_LEGEND_ROWS = 14  # a longer legend gets a second column,
_SECOND_COLUMN_INCHES = 1.1  # and the figure this much wider, so the panels keep their size
_STYLE = {
    "font.size": 9,
    "axes.linewidth": 0.8,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "legend.frameon": False,
}


def save_figure(session: "AnalysisSession", path: "Path | BinaryIO") -> None:
    """Save the figure as a PNG, to a file or a binary stream. The session must have peaks.

    Raises OverflowError or ValueError when its numbers are too large to draw.
    """
    # Otherwise matplotlib writes its own name and version into the file.
    metadata = {"Software": labels.PROGRAM_NAME}
    results = session.results()
    # Also in the file's text, where a program or a search can read it.
    description = []
    if results.manual:
        description += [labels.MANUAL_LABEL, _r_squared_text(results)]
    if results.axis.is_custom:
        definition = labels.CUSTOM_AXIS_DEFINITION.format(formula=results.axis.formula)
        description.append(f"Fit axis: {definition}")
    if description:
        metadata["Description"] = ". ".join(description)
    with _own_style():
        build_figure(session).savefig(
            path,
            format="png",
            dpi=DPI,
            # Only what the file states; the picture itself is drawn at DPI.
            pil_kwargs={"dpi": (_STORED_DPI, _STORED_DPI)},
            metadata=metadata,
        )


def _r_squared_text(results: "Results") -> str:
    label = labels.MANUAL_R_SQUARED_LABEL if results.manual else labels.R_SQUARED_LABEL
    return label.format(value=labels.format_r_squared(results.statistics.r_squared))


def _own_style():
    """Matplotlib's defaults plus _STYLE, whatever the user's matplotlibrc says."""
    from matplotlib import style

    return style.context(["default", _STYLE])


def build_figure(session: "AnalysisSession") -> "Figure":
    """The figure save_figure() saves. The session must have peaks."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    results = session.results()
    with _own_style():
        figure = Figure(figsize=_SIZE_INCHES, dpi=DPI, layout="constrained")
        FigureCanvasAgg(figure)
        main, residual = figure.subplots(2, sharex=True, height_ratios=_PANEL_HEIGHTS)
        low, high = session.range_bounds()
        main.set_xlim(low, high)
        _draw_main(main, session, results)
        _draw_residual(residual, session, _r_squared_text(results))
        if results.manual:
            figure.suptitle(labels.MANUAL_LABEL, fontsize=10, fontweight="bold")
        _add_companion_axis(main, session, low, high)
        axis = session.fit_axis
        title = labels.axis_label(axis)
        if axis.is_custom:
            title += "\n" + labels.FIGURE_X_FORMULA_LABEL.format(formula=axis.formula)
        # The user's own words and formula are shown as typed: no "$...$" mathematics.
        residual.set_xlabel(title, parse_math=False)
        figure.align_ylabels()
        handles, names = main.get_legend_handles_labels()
        columns = 1 + (len(names) - 1) // _LEGEND_ROWS
        figure.set_figwidth(_SIZE_INCHES[0] + (columns - 1) * _SECOND_COLUMN_INCHES)
        figure.legend(handles, names, loc="outside right upper", ncols=columns)
    return figure


def peak_style(number: int) -> tuple[str, str]:
    """(color, line style) of the peak with this number, counted from 1."""
    repeat, color = divmod(number - 1, len(_PEAK_COLORS))
    return _PEAK_COLORS[color], _PEAK_LINE_STYLES[repeat % len(_PEAK_LINE_STYLES)]


def main_y_limits(session: "AnalysisSession") -> tuple[float, float]:
    """(bottom, top) of the panel that shows the data and the peaks, here and in Excel.

    They come from the points a fit uses and what is drawn for them. Saturated points
    can be many times higher, and would flatten everything else.
    """
    low, high = session.range_bounds()
    curves = session.peak_curves()
    visible = (curves.x >= low) & (curves.x <= high)
    shown = np.concatenate([session.fit_y_values()[session.fit_mask()], curves.total[visible]])
    bottom, top = min(0.0, float(shown.min())), float(shown.max())
    return bottom, top + (top - bottom) * _HEADROOM


def _draw_main(axes: "Axes", session: "AnalysisSession", results: "Results") -> None:
    x, y = session.x_values(), session.fit_y_values()
    used = session.fit_mask()
    axes.plot(
        x[used],
        y[used],
        linestyle="none",
        marker="o",
        markersize=2.4,
        markeredgewidth=0,
        color=DATA_COLOR,
        label=labels.FIGURE_DATA_LABEL[session.subtraction is not None],
        zorder=2,
    )
    curves = session.peak_curves()
    low, high = axes.get_xlim()
    bottom, top = main_y_limits(session)

    saturated = session.saturated_mask() & session.range_mask() & np.isfinite(y)
    if np.any(y[saturated] <= top):
        axes.plot(
            x[saturated],
            y[saturated],
            linestyle="none",
            marker="o",
            markersize=2.4,
            markerfacecolor="none",
            markeredgewidth=0.5,
            color=DATA_COLOR,
            label=labels.FIGURE_SATURATED_LABEL,
            zorder=2,
        )

    peaks = session.peaks()
    for number, (peak, (_, peak_y)) in enumerate(zip(peaks, curves.peaks), start=1):
        color, line_style = peak_style(number)
        name = labels.PEAK_LABEL.format(number=number)
        if peak.edge is not None:
            name = labels.FIGURE_EDGE_BAND_LABEL[results.edge_bands_in_percent].format(
                number=number
            )
        axes.fill_between(curves.x, peak_y, color=color, alpha=_FILL_OPACITY, linewidth=0, zorder=1)
        axes.plot(
            curves.x,
            peak_y,
            color=color,
            linestyle=line_style,
            linewidth=1.2,
            label=name,
            zorder=3,
        )
        place = peak.apex
        if peak.edge is not None and not low <= peak.center <= high:
            # Its top is outside the panel: it is numbered where its curve leaves it.
            end = min(max(peak.center, low), high)
            place = end, float(peak.values(end))
        if low <= place[0] <= high:
            axes.annotate(
                str(number),
                place,
                xytext=(0, 2),
                textcoords="offset points",
                horizontalalignment="center",
                verticalalignment="bottom",
                fontsize=8,
                fontweight="bold",
                annotation_clip=True,
                zorder=5,
                bbox={"boxstyle": "circle,pad=0.1", "facecolor": "white", "linewidth": 0,
                      "alpha": 0.75},
            )
    axes.plot(
        curves.x, curves.total, color=SUM_COLOR, linewidth=1.1, label=labels.SUM_LABEL, zorder=4
    )
    axes.set_ylim(bottom, top)
    axes.set_ylabel(labels.y_axis_label(session.y_formula))


def _draw_residual(axes: "Axes", session: "AnalysisSession", r_squared: str) -> None:
    """Gaps are the points that take no part in a fit."""
    axes.axhline(0.0, color=_ZERO_LINE_COLOR, linewidth=0.7, linestyle="--", zorder=1)
    residual = session.residual_values()
    axes.plot(
        session.x_values(), residual, color=SUM_COLOR, linewidth=0.7,
        label=labels.RESIDUAL_LABEL, zorder=2,
    )
    # Matplotlib would scale to all the points, also those outside the x limits; there
    # are none with a value, but room above is needed for R².
    finite = residual[np.isfinite(residual)]  # none if no point is left for a fit
    low, high = (float(finite.min()), float(finite.max())) if len(finite) else (0.0, 0.0)
    margin = (high - low) * _RESIDUAL_MARGIN or abs(high) or 1.0
    axes.set_ylim(low - margin, high + 3 * margin)
    axes.set_ylabel(labels.RESIDUAL_LABEL)
    axes.text(
        0.99,
        0.95,
        r_squared,
        transform=axes.transAxes,
        horizontalalignment="right",
        verticalalignment="top",
    )


def _add_companion_axis(axes: "Axes", session: "AnalysisSession", low: float, high: float) -> None:
    """Another unit along the top: nm, or eV over a wavelength axis.

    The top axis shares the places of the bottom one; its ticks are put where the
    other unit is a round number, and labelled with that number.
    """
    scale, companion = session.x_scale, BUILT_IN_SCALES[session.secondary_axis]
    top = axes.secondary_xaxis("top")
    positions = companion_ticks(low, high, (high - low) * _MIN_TICK_GAP, scale, companion)
    top.set_xticks(positions, companion_labels(positions, scale, companion))
    top.set_xlabel(labels.X_AXIS_LABELS[companion.unit])
