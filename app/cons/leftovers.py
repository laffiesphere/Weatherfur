"""What hangs on an event's link outside its entry (2027-01-02).

Advisories, forecasts, contacts, the Discord role and the Verified tick are
kept by the event's link. They go with a deleted event, and once more when a
link is taken: otherwise the next con there would inherit them, and the old
con's furcasters could write for it. The feedback stays, for the admin.
"""

from __future__ import annotations

from app import content, discord


def clear(slug: str) -> None:
    from app.hub import verify  # noqa: PLC0415  (it imports app.cons)
    from app.signup import applications  # noqa: PLC0415  (it imports app.cons)

    content.drop_event_rows(slug)
    discord.forget_event(slug)
    verify.forget(verify.OWN, slug)
    applications.let_go(slug)
