from .base import CriterionCheck, Opinion, Outcome, Validator, Verdict


class SimulatedValidator(Validator):
    """A pretend AI for testing. It looks ONLY at the filename.

    Most files are "valid". These words in the filename trigger other results:
    sim_invalid, sim_uncertain, sim_lowconf and sim_error.
    """

    name = 'Simulated validator'
    is_simulated = True

    def validate(self, *, pdf, filename, instructions, criteria):
        filename = filename.lower()
        if 'sim_error' in filename:
            raise RuntimeError('Simulated validator failure')
        if 'sim_invalid' in filename:
            verdict, confidence, first = Verdict.INVALID, 0.95, Outcome.FAILED
            explanation = 'Pretend result: the work does not meet every criterion.'
        elif 'sim_uncertain' in filename:
            verdict, confidence, first = Verdict.UNCERTAIN, 0.50, Outcome.UNSURE
            explanation = 'Pretend result: it is unclear whether the work is acceptable.'
        elif 'sim_lowconf' in filename:
            verdict, confidence, first = Verdict.VALID, 0.60, Outcome.PASSED
            explanation = 'Pretend result: the work looks valid, but confidence is low.'
        else:
            verdict, confidence, first = Verdict.VALID, 0.95, Outcome.PASSED
            explanation = 'Pretend result: the work meets every criterion.'

        # The first criterion shows the problem, if any. The rest pass.
        checks = [
            CriterionCheck(
                criterion=text,
                outcome=first if number == 0 else Outcome.PASSED,
                explanation='Pretend check. The PDF was not read.',
            )
            for number, text in enumerate(criteria)
        ]
        return Opinion(verdict, confidence, explanation, checks)
