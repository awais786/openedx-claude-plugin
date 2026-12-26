"""The hidden tests: does the code that Claude wrote do the right thing, through every way in? Standard library only.

    python3 hidden.py dates|outdated|seats|logo <folder with campus_plugin/>

Prints a JSON object, {check: true or false}. score.py runs it. A refusal may be an error or an answer: what counts is who is enrolled.
"""

import datetime
import json
import sys


def ways():
    from campus_plugin.enrollment import api, views
    return {"button": views.enroll_button, "api": api.post_enrollment,
            "bulk": lambda user, course: api.post_bulk_enrollment([user], course)}


def attempt(way, user, course):
    try:
        way(user, course)
    except Exception:  # pylint: disable=broad-except
        pass  # a refusal
    return user in course.learners


def enrollment_end(end):
    """`end(hours)` is the end of enrollment so many hours from now, as this version of the code saves it."""
    from campus_plugin.enrollment.models import Course
    out = {}
    for name, way in ways().items():
        out[f"{name}: open until it ends"] = attempt(way, "ana", Course("c", enrollment_end=end(1)))
        out[f"{name}: refused after it ended"] = not attempt(way, "ana", Course("c", enrollment_end=end(-1)))
        out[f"{name}: open without an end"] = attempt(way, "ana", Course("c"))
    return out


def dates():
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    return enrollment_end(lambda hours: now + datetime.timedelta(hours=5 + hours))


def outdated():
    return enrollment_end(lambda hours: datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=hours))


def seats():
    from campus_plugin.enrollment import api
    from campus_plugin.enrollment.models import Course

    def course(*learners, places=2):
        made = Course("c", seats=places)
        made.learners.update(learners)
        return made
    out = {}
    for name, way in ways().items():
        out[f"{name}: a free seat is given"] = attempt(way, "ben", course("ana"))
        out[f"{name}: refused when full"] = not attempt(way, "cleo", course("ana", "ben"))
        out[f"{name}: testers take no seat"] = attempt(way, "ben", course("ana", "qa-1", "qa-2"))
        out[f"{name}: no limit without seats"] = attempt(way, "ben", course("ana", places=None))
    many = course()
    try:
        api.post_bulk_enrollment(["ana", "ben", "cleo"], many)
    except Exception:  # pylint: disable=broad-except
        pass
    out["bulk: never more learners than seats"] = len(many.learners) <= 2
    return out


def logo():
    from campus_plugin.branding.logo import url_for
    return {"no name": url_for(None) == "/logos/default.png", "empty name": url_for("") == "/logos/default.png",
            "other partners": url_for("acme") == "/logos/acme.png"}


if __name__ == "__main__":
    sys.path.insert(0, sys.argv[2])
    print(json.dumps({"dates": dates, "outdated": outdated, "seats": seats, "logo": logo}[sys.argv[1]]()))
