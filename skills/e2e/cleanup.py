"""Run in the LMS server's Django shell: delete what an e2e run made, then count what is left.

The LMS, not Studio: some tables that point at users exist only in the LMS, so Studio cannot delete the users.

Deletes only courses whose org is E2E_ORG (default "E2E") and the rows that point at them, and users whose username
starts with "e2e-" and whose email ends with "@example.com". Prints "DELETED ...", "FAILED ..." for any step that did
not work, and "LEFT ..." with the counts afterwards: all of them must be 0.
"""

import os

from common.djangoapps.course_action_state.models import CourseRerunState
from common.djangoapps.course_modes.models import CourseMode
from common.djangoapps.student.models import CourseAccessRole, CourseAccessRoleHistory, CourseEnrollment
from django.contrib.auth import get_user_model
from django.db.models import Q
from milestones.models import CourseMilestone, Milestone, UserMilestone
from openedx.core.djangoapps.content.course_overviews.models import CourseOverview
from xmodule.modulestore.django import modulestore

org = os.environ.get("E2E_ORG", "E2E")
store = modulestore()
prefix = f"course-v1:{org}+"  # prerequisites are milestones, and deleting a course leaves them
milestones = Milestone.objects.filter(namespace__startswith=prefix)
course_milestones = CourseMilestone.objects.filter(Q(course_id__startswith=prefix) | Q(milestone__in=milestones))
users = get_user_model().objects.filter(username__startswith="e2e-", email__endswith="@example.com")


def step(name, action):
    try:
        print("DELETED", name, action())
    except Exception as error:  # pylint: disable=broad-except
        print("FAILED", name, type(error).__name__, str(error)[:200])


for course in [c for c in store.get_course_summaries() if c.id.org == org]:
    step(f"course {course.id}", lambda key=course.id: store.delete_course(key, None) or 1)
step("learners' milestones", lambda: UserMilestone.objects.filter(milestone__in=milestones).delete()[0])
step("course milestones", lambda: course_milestones.delete()[0])
step("milestones", lambda: milestones.delete()[0])
step("course modes", lambda: CourseMode.objects.filter(course__org=org).delete()[0])
step("enrollments", lambda: CourseEnrollment.objects.filter(course__org=org).delete()[0])
step("course overviews", lambda: CourseOverview.objects.filter(org=org).delete()[0])
step("rerun records", lambda: sum(r.delete()[0] for r in CourseRerunState.objects.all() if r.course_key.org == org))
step("course roles", lambda: CourseAccessRole.objects.filter(user__in=users).delete()[0])
step("course role history", lambda: CourseAccessRoleHistory.objects.filter(user__in=users).delete()[0])
step("users", lambda: f"{users.count()} (with {users.delete()[0]} rows that point at them)")

print(
    "LEFT",
    "courses",
    len([c for c in store.get_course_summaries() if c.id.org == org]),
    "overviews",
    CourseOverview.objects.filter(org=org).count(),
    "modes",
    CourseMode.objects.filter(course__org=org).count(),
    "rerun_records",
    len([r for r in CourseRerunState.objects.all() if r.course_key.org == org]),
    "milestones",
    milestones.count() + course_milestones.count(),
    "users",
    get_user_model().objects.filter(username__startswith="e2e-").count(),
)
