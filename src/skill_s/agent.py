"""Budgeted inner loop. One call designs a heuristic under one fixed skill."""

from dataclasses import dataclass
from math import isfinite
from typing import Callable


class InvalidCandidate(ValueError):
    """The evaluator rejected the proposed heuristic; its message is feedback."""


@dataclass(frozen=True)
class Trial:
    source: str
    loss: float | None
    feedback: str


@dataclass(frozen=True)
class DesignRun:
    best: Trial | None
    trials: tuple[Trial, ...]


def design_heuristic(task: str, skill: str, *, budget: int,
                     propose: Callable[[str], str],
                     evaluate: Callable[[str], float]) -> DesignRun:
    """Ask for Python source, score it on design instances, and retain the lowest loss.

    The caller supplies the model and an isolated evaluator. InvalidCandidate
    consumes one attempt. Infrastructure errors propagate to the caller.
    """
    if budget < 1:
        raise ValueError("budget must be at least one candidate evaluation")
    instructions = (f"Task\n{task}\n\nFixed design skill\n{skill}\n\n"
                    "Use the skill to design a heuristic for this task. "
                    "Return only the Python source. Lower loss is better.")
    trials: list[Trial] = []
    best = None
    for _ in range(budget):
        prompt = instructions
        if best is not None:
            prompt += f"\n\nBest heuristic so far (loss {best.loss}):\n{best.source}"
        if trials and trials[-1] is not best:
            last = trials[-1]
            prompt += f"\n\nLast attempt:\n{last.source}\nEvaluation: {last.feedback}"
        source = propose(prompt)
        try:
            loss = float(evaluate(source))
            if not isfinite(loss):
                raise InvalidCandidate("Evaluator returned a non-finite loss.")
            trial = Trial(source, loss, f"loss {loss}")
        except InvalidCandidate as exc:
            trial = Trial(source, None, str(exc))
        trials.append(trial)
        if trial.loss is not None and (best is None or trial.loss < best.loss):
            best = trial
    return DesignRun(best, tuple(trials))
