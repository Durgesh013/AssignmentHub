from django.conf import settings
from django.db import transaction
from django.utils.module_loading import import_string

from .models import CriterionResult, ValidationResult


def get_validator():
    """Create the validator named in settings.py."""
    return import_string(settings.VALIDATOR)()


def get_opinion(validator, submission):
    assignment = submission.assignment
    with submission.pdf.open('rb') as pdf:
        return validator.validate(
            pdf=pdf,
            filename=submission.original_filename,
            instructions=assignment.instructions,
            criteria=[criterion.description for criterion in assignment.criteria.all()],
        )


@transaction.atomic
def save_result(validator, submission, opinion):
    result = ValidationResult.objects.create(
        submission=submission,
        verdict=opinion.verdict,
        confidence=opinion.confidence,
        explanation=opinion.explanation,
        validator_name=validator.name,
        is_simulated=validator.is_simulated,
    )
    CriterionResult.objects.bulk_create(
        CriterionResult(
            result=result,
            criterion=check.criterion,
            outcome=check.outcome,
            explanation=check.explanation,
        )
        for check in opinion.checks
    )
    return result
