"""Where peaks may be, hidden ones too: the minima of the smoothed second derivative.

A band bends the spectrum downwards around its center, so the second derivative has a
minimum there, also where the band is only a shoulder of a stronger one and makes no
maximum of its own. These places are suggestions: nothing here adds a peak.

The second derivative
---------------------
Savitzky–Golay: around each point, a cubic is fitted by least squares to the `window`
points centred on it, and its second derivative there is taken. The textbook filter
assumes evenly spaced x; data taken every nm are not even on the energy or wavenumber
axis, so the cubic is fitted to the points at their own x (on even spacing the two are
the same). Only points with a whole window of neighbours get a value, so nothing is
found within half a window of an end of the data used, or of a gap in them.

Which minima count
------------------
A minimum of the second derivative is suggested if all of this holds:

1. It is negative, and it stands out from what is around it (its prominence), both by
   more than _NOISE_FACTOR times the noise of the second derivative there. That noise
   follows from the scatter of the data nearby and from the filter's weights, which on
   uneven spacing differ from point to point.
2. The data are above zero there, and the smoothed data clearly so: a peak has a
   positive height.
3. The band that would make such a dip is at least _SMALLEST_BAND times as high as the
   highest smoothed value in the data used. For a Gaussian standing alone, the dip's
   depth and its width give back the band's height, whatever lies under it as a
   constant or a straight line (_implied_height). Real spectra need this: their noise is
   so low that instrument ripples and the corners of a "Line" baseline pass test 1,
   but they are narrow and small.
"""

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.ndimage import median_filter
from scipy.signal import find_peaks, peak_prominences

SMALLEST_WINDOW = 5  # points: two more than a cubic needs, so that it smooths at all
_DEFAULT_WINDOW_NM = 15.0  # the default window spans about this many nm of the data
_ORDER = 3  # of the fitted polynomial
_NOISE_FACTOR = 4.0
_SMALLEST_BAND = 0.02
# A lone Gaussian of height H and standard deviation s has a second derivative of
# -H/s² at its center, which is back at half that value at 0.625 s from it.
_HALF_DEPTH_AT = 0.625
_NOISE_POINTS = 51  # the noise at a point is measured from about this many around it
_MAD_TO_SIGMA = 1.4826  # a normal scatter's standard deviation per median |value|


@dataclass(frozen=True)
class PeakSuggestion:
    # 1, 2, … in ascending x when found; stays while others are accepted or dismissed
    number: int
    center: float  # on the fit axis, at a data point
    height: float  # the data there (not the smoothed values)


@dataclass(frozen=True)
class PeakSuggestions:
    """The suggestions still open, and the smoothing they were found with."""

    window: int  # points
    found: int  # how many there were, the accepted and dismissed ones too
    peaks: tuple[PeakSuggestion, ...]  # in ascending x


def default_window(wavelength_nm: np.ndarray) -> int:
    """The odd number of points that spans about 15 nm at the data's usual spacing: 15
    for a point every nm. wavelength_nm is ascending.
    """
    spacing = float(np.median(np.diff(wavelength_nm)))
    return max(2 * int(_DEFAULT_WINDOW_NM / spacing / 2) + 1, SMALLEST_WINDOW)


def find_candidates(
    x: np.ndarray, y: np.ndarray, used: np.ndarray, window: int
) -> list[tuple[float, float]]:
    """(x, data y) of the suggested peak centres, in ascending x.

    x and y are in order of wavelength, so x only rises or only falls. used: True for
    the points to look at; a stretch of them shorter than the window gives nothing.
    window: an odd number of points, at least SMALLEST_WINDOW.
    """
    if not used.any():
        return []
    half = window // 2
    padded = np.concatenate([[False], used, [False]])
    edges = np.flatnonzero(np.diff(padded.astype(int)))
    stretches = [slice(start, stop) for start, stop in zip(edges[::2], edges[1::2])]
    stretches = [s for s in stretches if s.stop - s.start >= window]
    if not stretches:
        return []
    # x counted in usual point spacings: nothing found depends on the unit of x, and a
    # custom axis may have numbers whose powers would overflow.
    steps = (x - x[0]) / np.median(np.abs(np.diff(x)))
    smoothed = [_second_derivative(steps[s], y[s], window) for s in stretches]
    highest = max(float(level.max()) for level, _, _ in smoothed)

    found = []
    for stretch, (level, curvature, gain) in zip(stretches, smoothed):
        inner = slice(stretch.start + half, stretch.stop - half)
        noise = _noise(steps[stretch], y[stretch])[half : stretch.stop - stretch.start - half]
        depth = -curvature
        minima, _ = find_peaks(depth)
        prominences = peak_prominences(depth, minima)[0]
        for i, prominence in zip(minima, prominences):
            clearly = _NOISE_FACTOR * gain[i] * noise[i]
            if not (depth[i] > clearly and prominence > clearly):
                continue
            if not (level[i] > _NOISE_FACTOR * noise[i] and y[inner][i] > 0):
                continue
            height = _implied_height(steps[inner], depth, i, min(depth[i], prominence))
            if height >= _SMALLEST_BAND * highest:
                found.append((float(x[inner][i]), float(y[inner][i])))
    return sorted(found)


def _second_derivative(x, y, window: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(smoothed y, second derivative, the latter's standard deviation per unit of noise
    in y), at the points with a whole window around them.
    """
    around = sliding_window_view(x, window) - x[window // 2 : len(x) - window // 2, None]
    scale = np.abs(around).max(axis=1, keepdims=True)  # keeps the powers near 1
    powers = (around / scale)[:, :, None] ** np.arange(_ORDER + 1)
    weights = np.linalg.pinv(powers)  # (point, coefficient, point of the window)
    values = sliding_window_view(y, window)
    level = np.einsum("ij,ij->i", weights[:, 0], values)
    second = 2 * weights[:, 2] / scale**2
    return level, np.einsum("ij,ij->i", second, values), np.linalg.norm(second, axis=1)


def _noise(x, y) -> np.ndarray:
    """The standard deviation of the scatter in y, at each point.

    From each four neighbouring points comes one number that is zero for any parabola
    and, for white noise, scatters like the noise: their third divided difference,
    scaled. The median size of those nearby gives the noise, so that a few sharp
    features do not raise it. Never below the median of the whole stretch: a short
    quiet piece by chance must not let noise through.
    """
    four_x, four_y = sliding_window_view(x, 4), sliding_window_view(y, 4)
    apart = four_x[:, :, None] - four_x[:, None, :] + np.eye(4)  # 1 on the diagonal
    weights = 1 / apart.prod(axis=2)
    weights /= np.linalg.norm(weights, axis=1, keepdims=True)
    sizes = np.abs(np.einsum("ij,ij->i", weights, four_y))
    nearby = median_filter(sizes, size=_NOISE_POINTS, mode="reflect")
    each = _MAD_TO_SIGMA * np.maximum(nearby, np.median(sizes))
    return each[np.clip(np.arange(len(x)) - 1, 0, len(each) - 1)]


def _implied_height(x, depth, top: int, size: float) -> float:
    """The height of the lone Gaussian whose second derivative has a dip like this one.

    depth is minus the second derivative, top the index of its maximum and size how far
    that maximum counts: its depth below zero, but no more than it stands out. The
    width is measured where depth has fallen by half of that.
    """
    level = depth[top] - size / 2
    ends = []
    for step in (-1, 1):
        i = top
        while 0 <= i + step < len(depth) and depth[i + step] > level:
            i += step
        if 0 <= i + step < len(depth):  # between the last point above and the first below
            share = (depth[i] - level) / (depth[i] - depth[i + step])
            ends.append(x[i] + share * (x[i + step] - x[i]))
        else:
            ends.append(x[i])
    half_width = abs(ends[1] - ends[0]) / 2
    return size * (half_width / _HALF_DEPTH_AT) ** 2
