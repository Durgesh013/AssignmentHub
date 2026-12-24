"""The common shape every validator follows, simulated or real.

A validator only gives an opinion on whether work is acceptable. It never
changes a submission's status, and it knows nothing about marks.
"""

from dataclasses import dataclass, field

from django.db import models


class Verdict(models.TextChoices):
    VALID = 'valid', 'Valid'
    INVALID = 'invalid', 'Not valid'
    UNCERTAIN = 'uncertain', 'Uncertain'


class Outcome(models.TextChoices):
    PASSED = 'passed', 'Passed'
    FAILED = 'failed', 'Failed'
    UNSURE = 'unsure', 'Unsure'


@dataclass
class CriterionCheck:
    criterion: str
    outcome: Outcome
    explanation: str


@dataclass
class Opinion:
    verdict: Verdict
    confidence: float  # from 0 (a guess) to 1 (certain)
    explanation: str
    checks: list[CriterionCheck] = field(default_factory=list)

    def __post_init__(self):
        # A real AI may send back nonsense, so refuse values we don't expect.
        self.verdict = Verdict(self.verdict)
        if not 0 <= self.confidence <= 1:
            raise ValueError(f'Confidence must be from 0 to 1, not {self.confidence}')


class Validator:
    name = ''
    is_simulated = False

    def validate(self, *, pdf, filename, instructions, criteria):
        """Check an open PDF file and return an Opinion."""
        raise NotImplementedError
