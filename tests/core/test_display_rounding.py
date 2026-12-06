"""How numbers are rounded for reading: one set of rules, in core/labels.py."""

import pytest

from specdecon.core import PeakParameter
from specdecon.core.labels import (
    format_error,
    format_peak_value,
    format_reduced_chi_squared,
    format_setting,
    format_value,
)


@pytest.mark.parametrize(
    ("error", "written"),
    # Two significant digits, as in "value ± error" of the results table.
    [(0.003456, "0.0035"), (0.0996, "0.10"), (1.26, "1.3"), (234.0, "230"), (0.0, "0")],
)
def test_an_error_on_its_own_is_written_as_in_the_results_table(error, written):
    assert format_error(error) == written


def test_reduced_chi_squared_has_four_significant_digits():
    assert format_reduced_chi_squared(0.000123456) == "0.0001235"
    assert format_reduced_chi_squared(0.00000412345) == "4.123e-06"


def test_values_have_five_significant_digits_and_a_lorentzian_fraction_three_decimals():
    assert format_value(412.34567) == "412.35"
    assert format_peak_value(PeakParameter.CENTER, 3.0123456) == "3.0123"
    assert format_peak_value(PeakParameter.LORENTZIAN_FRACTION, 0.5) == "0.500"


def test_settings_and_limits_have_six_significant_digits():
    assert format_setting(1.5498024125) == "1.5498"
    assert format_setting(6.19920965) == "6.19921"
