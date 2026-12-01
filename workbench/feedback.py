from dataclasses import dataclass

from workbench.forms import PresentedChoice


@dataclass(frozen=True)
class SubmissionFeedback:
    status: str
    message: str
    receipt_id: int | None = None
    choice: PresentedChoice | None = None
    target: str | None = None


def accepted_feedback(
    message: str, receipt_id: int | None = None,
    choice: PresentedChoice | None = None, target: str | None = None,
) -> SubmissionFeedback:
    return SubmissionFeedback('accepted', message, receipt_id, choice, target)


def rejected_feedback(
    message: str, choice: PresentedChoice | None = None, target: str | None = None,
) -> SubmissionFeedback:
    return SubmissionFeedback('rejected', message, choice=choice, target=target)
