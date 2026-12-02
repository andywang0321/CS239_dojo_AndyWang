"""The default grade policy: evidence in, grade out.

No IO and no clock; the caller supplies the evidence. Grade 4 is a curriculum decision,
so this policy never awards it.
"""

from collections.abc import Collection, Sequence

from dojo.domain.ids import Assurance, EvaluatorId, Grade, Outcome
from dojo.domain.learning import Evidence

#: Assurance, strongest first; this is `Assurance`'s own declaration order.
_STRONGEST_FIRST = (
    Assurance.MACHINE,
    Assurance.MEASURED,
    Assurance.JUDGED,
    Assurance.SELF,
)

_UNRESOLVED = frozenset({Outcome.ERROR, Outcome.UNRESOLVED})


def grade_from_evidence(
    evidence: Sequence[Evidence], required: Collection[EvaluatorId]
) -> Grade | None:
    """Grade a submission from its evidence, or None when it is not gradable.

    A missing required evaluator, or a required error or unresolved result, leaves the
    grade unresolved. Otherwise the worst required outcome decides: fail is 1, partial
    is 2, all passing is 3. With no required evaluators the strongest outcome decides
    instead: pass 3, partial 2, fail 1.
    """
    if not required:
        outcomes = {item.outcome for item in evidence}
        if Outcome.PASS in outcomes:
            return 3
        if Outcome.PARTIAL in outcomes:
            return 2
        if Outcome.FAIL in outcomes:
            return 1
        return None

    required_ids = set(required)
    if required_ids - {item.evaluator for item in evidence}:
        return None
    outcomes = {item.outcome for item in evidence if item.evaluator in required_ids}
    if outcomes & _UNRESOLVED:
        return None
    if Outcome.FAIL in outcomes:
        return 1
    if Outcome.PARTIAL in outcomes:
        return 2
    return 3


def strongest_assurance(evidence: Sequence[Evidence]) -> Assurance | None:
    """The strongest assurance any piece of evidence carries, or None."""
    assurances = {item.assurance for item in evidence}
    for assurance in _STRONGEST_FIRST:
        if assurance in assurances:
            return assurance
    return None
