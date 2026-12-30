"""Quality checks supplied by a topic. The pipeline runs them; rendering does not."""

from dataclasses import dataclass
from typing import Literal

from pydantic import TypeAdapter

from tsukaima.analysis import Analysis
from tsukaima.base import Contract, ContractError, Slug, Text
from tsukaima.plugins import call_function
from tsukaima.timeline import Timeline
from tsukaima.topic import Topic


@dataclass(frozen=True)
class CheckContext:
    timeline: Timeline
    analysis: Analysis | None = None


class CheckIssue(Contract):
    """One finding. `run_checks()` fills in `check` with the name of the check."""

    message: Text
    severity: Literal["error", "warning"] = "error"
    scene: Slug | None = None
    check: Slug | None = None


_ISSUES = TypeAdapter(list[CheckIssue])


def run_checks(
    topic: Topic, timeline: Timeline, analysis: Analysis | None = None
) -> list[CheckIssue]:
    """Run every check the topic declares and collect their issues."""
    if timeline.topic_id != topic.id:
        raise ContractError(f"timeline is for {timeline.topic_id!r}, expected {topic.id!r}")
    if analysis is not None and analysis.topic_id != topic.id:
        raise ContractError(f"analysis is for {analysis.topic_id!r}, expected {topic.id!r}")

    scenes = {s.id for s in timeline.scenes}
    issues = []
    for name, entry in topic.checks.items():
        context = CheckContext(
            timeline=timeline.model_copy(deep=True),
            analysis=analysis.model_copy(deep=True) if analysis is not None else None,
        )
        for issue in call_function(topic.directory, entry, context, _ISSUES):
            if issue.scene is not None and issue.scene not in scenes:
                raise ContractError(f"check {name} names unknown scene {issue.scene}")
            issues.append(issue.model_copy(update={"check": name}))
    return issues
