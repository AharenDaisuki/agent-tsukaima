from tsukaima.bindings import DraftVisual, VisualCandidate
from tsukaima.checks import CheckIssue


def bars(ctx):
    assert list(ctx.fields) == ["ranking"]
    ctx.fields["ranking"].pop()
    visual = DraftVisual(kind="chart", data={"values": ctx.fields["ranking"]})
    return [VisualCandidate(id="top", visuals=[visual])]


def pair(ctx):
    return [
        {
            "id": ctx.entity("SUBJECT", name).id,
            "visuals": [
                {"kind": "portrait", "role": role, "entity": ctx.entity("SUBJECT", name)}
                for role in ("left", "right")
            ],
        }
        for name in ctx.fields["highlights"]
    ]


def never(ctx):
    raise AssertionError("inactive segment was bound")


def narration(ctx):
    if ctx.analysis is None:
        return []
    return [CheckIssue(severity="warning", message="Short.", scene=ctx.timeline.scenes[0].id)]
