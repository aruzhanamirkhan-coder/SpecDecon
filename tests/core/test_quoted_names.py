"""Texts that tell the user what to click must name buttons and menus as they are on screen."""

import re

import pytest

from specdecon.gui.tour import STEPS
from specdecon.i18n import STRINGS

# The quotes of each language: “English” and «русские».
QUOTES = (re.compile("«([^»]+)»"), re.compile("“([^”]+)”"))


def on_screen_names(column):
    """Every string of the interface in one language, also without a closing "…"."""
    names = set()
    for texts in STRINGS.values():
        name = texts[column].strip()
        names |= {name, name.removesuffix("…")}
    return names


def quoted_names(text, column):
    return QUOTES[column].findall(text)


@pytest.mark.parametrize("column", [0, 1], ids=["ru", "en"])
@pytest.mark.parametrize("step", [step.key for step in STEPS])
def test_a_tour_text_quotes_only_names_that_are_on_screen(step, column):
    text = STRINGS[f"tour.{step}.text"][column]
    names = on_screen_names(column)

    quoted = quoted_names(text, column)

    assert all(name in names for name in quoted), [n for n in quoted if n not in names]


def test_the_tour_has_a_text_for_every_step_and_for_no_other():
    keys = {key.split(".")[1] for key in STRINGS if key.startswith("tour.") and key.count(".") == 2}
    assert keys - {"progress", "back", "next", "skip", "done"} == {step.key for step in STEPS}
