"""Shared by the core tests: made-up spectra opened the way real ones are."""

import numpy as np
import pytest

from specdecon.core import AnalysisSession, AxisUnit

SYNTHETIC_WAVELENGTH = np.arange(800.0, 199.0, -1.0)  # nm, in the order of a PerkinElmer file


@pytest.fixture
def synthetic(tmp_path, perkinelmer_file):
    """Open a made-up spectrum: an export's header with other absorbance values."""
    header, marker, _ = perkinelmer_file("Synthetic A 0.01 gl").read_bytes().partition(b"#DATA\r\n")

    def open_session(absorbance, name="synthetic", axis=AxisUnit.EV):
        rows = "".join(
            f"{wl:.6f}\t{a:.6f}\r\n".replace(".", ",")
            for wl, a in zip(SYNTHETIC_WAVELENGTH, absorbance, strict=True)
        )
        path = tmp_path / name
        path.write_bytes(header + marker + rows.encode("ascii"))
        session = AnalysisSession()
        session.set_axis(axis)
        session.load(path)
        return session

    return open_session
