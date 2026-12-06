"""The step-by-step guide through a deconvolution.

STEP_RULES says what the guide knows about each step, in terms of the session's
state. A ticket that builds a step fills in its entry:

  built=True  the step stops showing "coming soon". Also add its instruction,
              "guide.instruction.<step>" in i18n.py: one or two lines that say
              what to click.
  reached     true once the session shows that the user has got this far. The guide
              highlights the furthest step whose `reached` holds. Leave it out for a
              step that the user only gets to with Next.
  done        true once the step's work is complete: Next waits for it. Leave it out
              if nothing has to be done there; Next is then always allowed.
  skippable   true while Next is allowed although the step is not done, because the
              user can go on without its work.
  recalls     true while a skippable step should nevertheless bring the user back:
              when work moves, the guide does not stay beyond it.

All are functions of the session that only read it. Whatever they read must be
reset by AnalysisSession.load(), like everything that belongs to one spectrum.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from specdecon.core.session import AnalysisSession


class GuideStep(StrEnum):
    """The steps, in order."""

    OPEN = "open"
    RANGE = "range"
    BASELINE = "baseline"
    SUBTRACT = "subtract"
    ADD_PEAKS = "add_peaks"
    FIT = "fit"
    CHECK = "check"
    EXPORT = "export"


_STEPS = tuple(GuideStep)

Condition = Callable[["AnalysisSession"], bool]


@dataclass(frozen=True)
class StepRules:
    built: bool = False
    reached: Condition | None = None
    done: Condition | None = None
    skippable: Condition | None = None
    recalls: Condition | None = None


def _has_spectrum(session: "AnalysisSession") -> bool:
    return session.spectrum is not None


def _has_anchors(session: "AnalysisSession") -> bool:
    return bool(session.anchors())


def _has_baseline(session: "AnalysisSession") -> bool:
    return session.baseline_values() is not None


def _is_subtracted(session: "AnalysisSession") -> bool:
    return session.subtraction is not None


def _has_peaks(session: "AnalysisSession") -> bool:
    return bool(session.peaks())


def _data_is_ready_for_peaks(session: "AnalysisSession") -> bool:
    """False while a baseline is begun but not subtracted: that comes first."""
    return _is_subtracted(session) or not _has_anchors(session)


def _is_at_peaks(session: "AnalysisSession") -> bool:
    # A baseline is not compulsory: peaks placed without one count too.
    return _is_subtracted(session) or (_has_peaks(session) and _data_is_ready_for_peaks(session))


def _needs_a_new_fit(session: "AnalysisSession") -> bool:
    return session.fit_out_of_date and _data_is_ready_for_peaks(session)


def _has_manual_path(session: "AnalysisSession") -> bool:
    """Peaks can be checked and exported without a fit, as manual ones."""
    return _has_peaks(session) and _data_is_ready_for_peaks(session)


def _is_fit_out_of_date(session: "AnalysisSession") -> bool:
    return session.fit_out_of_date


def _is_fitted(session: "AnalysisSession") -> bool:
    return session.fit_result is not None


def _is_exported(session: "AnalysisSession") -> bool:
    return session.is_exported


STEP_RULES: dict[GuideStep, StepRules] = {
    GuideStep.OPEN: StepRules(built=True, done=_has_spectrum),
    # The whole spectrum in eV is a valid choice, so there is nothing more to wait for.
    GuideStep.RANGE: StepRules(built=True, reached=_has_spectrum, done=_has_spectrum),
    # Two anchors are enough, but the user may want more: no jump to Subtract.
    GuideStep.BASELINE: StepRules(built=True, reached=_has_anchors, done=_has_baseline),
    GuideStep.SUBTRACT: StepRules(built=True, done=_is_subtracted),
    # As on the baseline, the user may want more peaks: no jump to Fit.
    GuideStep.ADD_PEAKS: StepRules(built=True, reached=_is_at_peaks, done=_has_peaks),
    # Fit adds the uncertainties, but results and export work without it. A fit that
    # went out of date still sends the user back here: it is probably wanted again.
    GuideStep.FIT: StepRules(
        built=True,
        reached=_needs_a_new_fit,
        done=_is_fitted,
        skippable=_has_manual_path,
        recalls=_is_fit_out_of_date,
    ),
    # Looking at R² and the residual leaves nothing to wait for.
    GuideStep.CHECK: StepRules(built=True, reached=_is_fitted),
    # Either file will do: which of the two is wanted is the user's choice.
    GuideStep.EXPORT: StepRules(built=True, reached=_is_exported, done=_is_exported),
}


class StepGuide:
    """The step to highlight.

    It follows the work: whenever the session gets further, the guide goes there.
    Back and Next move away from that step, and the choice stays until the work
    moves again. When work is undone, the guide goes back only if the shown step
    now lies beyond something that is not done.
    """

    def __init__(self, session: "AnalysisSession") -> None:
        self._session = session
        self.restart()

    def restart(self) -> None:
        """Forget where the user was, as for a newly opened spectrum."""
        self._shown = GuideStep.OPEN
        self._followed = GuideStep.OPEN  # the reached step that was last acted on

    @property
    def step(self) -> GuideStep:
        reached = self._reached_step()
        if reached is not self._followed:
            further = _STEPS.index(reached) > _STEPS.index(self._followed)
            if further or not self._is_open(self._shown):
                self._shown = reached
            self._followed = reached
        return self._shown

    def is_available(self, step: GuideStep) -> bool:
        """False while the step's feature is not built yet."""
        return STEP_RULES[step].built

    def is_done(self, step: GuideStep) -> bool:
        """Whether the step's work is complete. False if it has none to complete."""
        done = STEP_RULES[step].done
        return done is not None and done(self._session)

    @property
    def can_go_back(self) -> bool:
        return self.step is not _STEPS[0]

    @property
    def can_go_next(self) -> bool:
        step = self.step
        return step is not _STEPS[-1] and self._allows_leaving(step)

    def back(self) -> None:
        """Show the previous step, if there is one."""
        if self.can_go_back:
            self._shown = _STEPS[_STEPS.index(self.step) - 1]

    def next(self) -> None:
        """Show the next step, unless the current one is not done yet."""
        if self.can_go_next:
            self._shown = _STEPS[_STEPS.index(self.step) + 1]

    def _is_open(self, step: GuideStep) -> bool:
        """Whether the guide may stay at this step: nothing before it calls it back."""
        return all(
            self._allows_leaving(earlier) and not self._recalls(earlier)
            for earlier in _STEPS[: _STEPS.index(step)]
        )

    def _allows_leaving(self, step: GuideStep) -> bool:
        rules = STEP_RULES[step]
        if rules.done is None or rules.done(self._session):
            return True
        return rules.skippable is not None and rules.skippable(self._session)

    def _recalls(self, step: GuideStep) -> bool:
        rules = STEP_RULES[step]
        return rules.recalls is not None and rules.recalls(self._session)

    def _reached_step(self) -> GuideStep:
        """The furthest step the session's state has got to."""
        reached = GuideStep.OPEN
        for step in _STEPS:
            condition = STEP_RULES[step].reached
            if condition is not None and condition(self._session):
                reached = step
        return reached
