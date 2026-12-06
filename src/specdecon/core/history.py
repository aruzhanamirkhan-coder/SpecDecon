"""Undo and redo: the steps taken on the work, each kept as the state before it.

A History knows nothing of what a state is. AnalysisSession hands it snapshots of
its work (see session._Snapshot), says what each step did, and puts back the state
that undo() or redo() returns.

A step is opened with begin(), given its name by name() and closed by end(). All
that happens in between is one step, however many operations that takes: a drag of
the mouse is opened at the press and closed at the release. A step that leaves the
work as it found it is not kept, and clears nothing.
"""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeVar

UNDO_LIMIT = 200  # steps; older ones are forgotten

State = TypeVar("State")


class Action(StrEnum):
    """What one undo step did. Each needs a "history.<value>" string in i18n.py."""

    ADD_ANCHOR = "add_anchor"
    MOVE_ANCHOR = "move_anchor"
    DELETE_ANCHOR = "delete_anchor"
    DISMISS_BASELINE_HINT = "dismiss_baseline_hint"
    INTERPOLATION = "interpolation"
    SNAP = "snap"
    SUBTRACT = "subtract"
    USE_BACKGROUND = "use_background"
    USE_MANUAL_BASELINE = "use_manual_baseline"
    RANGE = "range"
    RESET_RANGE = "reset_range"
    SATURATION = "saturation"
    AXIS = "axis"
    CUSTOM_AXIS = "custom_axis"
    Y_FORMULA = "y_formula"
    ADD_PEAK = "add_peak"
    ACCEPT_SUGGESTION = "accept_suggestion"
    MOVE_PEAK = "move_peak"
    RESIZE_PEAK = "resize_peak"
    PEAK_SHAPE = "peak_shape"
    PEAK_VALUE = "peak_value"
    PEAK_LOCK = "peak_lock"
    DELETE_PEAK = "delete_peak"
    EDGE_BAND = "edge_band"
    EDGE_BANDS_IN_PERCENT = "edge_bands_in_percent"
    FIT = "fit"
    APPLY_TEMPLATE = "apply_template"
    CORRECT_LAMP_STEP = "correct_lamp_step"
    REMOVE_LAMP_CORRECTION = "remove_lamp_correction"


@dataclass(frozen=True)
class _Step(Generic[State]):
    action: Action
    state: State  # on the other side of the step: before it for undo, after it for redo


@dataclass
class _OpenStep(Generic[State]):
    before: State
    action: Action | None = None


class History(Generic[State]):
    def __init__(self) -> None:
        self._undo: deque[_Step[State]] = deque(maxlen=UNDO_LIMIT)
        self._redo: list[_Step[State]] = []
        self._open: _OpenStep[State] | None = None

    # Recording

    @property
    def is_open(self) -> bool:
        return self._open is not None

    def begin(self, before: State) -> None:
        """Open a step. The one open before it, if any, must have been ended."""
        assert self._open is None
        self._open = _OpenStep(before)

    def name(self, action: Action) -> None:
        """Say what the open step does. Of several actions, the first names it."""
        if self._open is not None and self._open.action is None:
            self._open.action = action

    def end(self, changed: Callable[[State], bool]) -> None:
        """Close the open step, if any, and keep it if the work is not as before it.

        ``changed(before)`` says whether it is not. A step that is kept is the new
        end of the history: what was undone can no longer be redone.
        """
        step, self._open = self._open, None
        if step is not None and step.action is not None and changed(step.before):
            self._undo.append(_Step(step.action, step.before))
            self._redo.clear()

    # Going back and forth. Neither may be used while a step is open.

    @property
    def undo_action(self) -> Action | None:
        """What undo() would take back. None if there is nothing to."""
        return self._undo[-1].action if self._undo else None

    @property
    def redo_action(self) -> Action | None:
        """What redo() would do again. None if there is nothing to."""
        return self._redo[-1].action if self._redo else None

    def undo(self, now: State) -> State:
        """The state before the last step. ``now`` is kept for redo()."""
        step = self._undo.pop()
        self._redo.append(_Step(step.action, now))
        return step.state

    def redo(self, now: State) -> State:
        """The state after the step last undone. ``now`` is kept for undo()."""
        step = self._redo.pop()
        self._undo.append(_Step(step.action, now))
        return step.state
