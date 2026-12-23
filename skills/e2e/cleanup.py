"""Run in the LMS server's Django shell: delete what an e2e run made, then count what is left.

The LMS, not Studio: some tables that point at users exist only in the LMS, so Studio cannot delete the users.

Deletes only the org E2E_ORG (default "E2E"), its courses and libraries and the rows that point at them, and users whose username
starts with "e2e-" and whose email ends with "@example.com". Prints "DELETED ...", "FAILED ..." for any step that did
not work, and "LEFT ..." with the counts afterwards: all of them must be 0.
"""

import os

from common.djangoapps.course_action_state.models import CourseRerunState
from common.djangoapps.course_modes.models import CourseMode
from common.djangoapps.student.models import CourseAccessRole, CourseAccessRoleHistory, CourseEnrollment
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Q
from milestones.models import CourseContentMilestone, CourseMilestone, Milestone, UserMilestone
from openedx.core.djangoapps.content.course_overviews.models import CourseOverview
from openedx.core.djangoapps.content_libraries.api import delete_library
from openedx.core.djangoapps.content_libraries.models import ContentLibrary
from organizations.models import Organization, OrganizationCourse
from xmodule.modulestore.django import modulestore

org = os.environ.get("E2E_ORG", "E2E")
store = modulestore()
# Prerequisites are milestones, and deleting a course leaves them. A milestone's namespace is the prerequisite: a test
# course or its subsection, or a real course that a test course requires. Never one that a real course requires too.
prefix = f"course-v1:{org}+"
required = CourseMilestone.objects.filter(milestone_relationship_type__name="requires")
required_by_tests = set(required.filter(course_id__startswith=prefix).values_list("milestone_id", flat=True))
required_by_others = set(required.exclude(course_id__startswith=prefix).values_list("milestone_id", flat=True))
milestones = Milestone.objects.filter(
    Q(namespace__startswith=prefix)
    | Q(namespace__startswith=f"block-v1:{org}+")
    | Q(id__in=required_by_tests - required_by_others)
)
course_milestones = CourseMilestone.objects.filter(Q(course_id__startswith=prefix) | Q(milestone__in=milestones))
content_milestones = CourseContentMilestone.objects.filter(Q(course_id__startswith=prefix) | Q(milestone__in=milestones))
libraries = ContentLibrary.objects.filter(org__short_name=org)
users = get_user_model().objects.filter(username__startswith="e2e-", email__endswith="@example.com")


def step(name, action):
    try:
        print("DELETED", name, action())
    except Exception as error:  # pylint: disable=broad-except
        print("FAILED", name, type(error).__name__, str(error)[:200])


def delete_course_creators():
    """Studio's record of who may create courses points at users, and the LMS has the table but not its model."""
    ids = list(users.values_list("pk", flat=True))
    if not ids:
        return 0
    with connection.cursor() as cursor:
        marks = ", ".join(["%s"] * len(ids))
        return cursor.execute(f"DELETE FROM course_creators_coursecreator WHERE user_id IN ({marks})", ids)


for course in [c for c in store.get_course_summaries() if c.id.org == org]:
    step(f"course {course.id}", lambda key=course.id: store.delete_course(key, None) or 1)
for key in [k for k in store.get_library_keys() if k.org == org]:
    step(f"old library {key}", lambda key=key: store.delete_course(key, None) or 1)
for key in [library.library_key for library in libraries]:
    step(f"library {key}", lambda key=key: delete_library(key) or 1)
step("learners' milestones", lambda: UserMilestone.objects.filter(milestone__in=milestones).delete()[0])
step("course milestones", lambda: course_milestones.delete()[0])
step("content milestones", lambda: content_milestones.delete()[0])
step("milestones", lambda: milestones.delete()[0])
step("course modes", lambda: CourseMode.objects.filter(course__org=org).delete()[0])
step("enrollments", lambda: CourseEnrollment.objects.filter(course__org=org).delete()[0])
step("course overviews", lambda: CourseOverview.objects.filter(org=org).delete()[0])
step("rerun records", lambda: sum(r.delete()[0] for r in CourseRerunState.objects.all() if r.course_key.org == org))
step("course roles", lambda: CourseAccessRole.objects.filter(user__in=users).delete()[0])
step("course role history", lambda: CourseAccessRoleHistory.objects.filter(user__in=users).delete()[0])
step("organization courses", lambda: OrganizationCourse.objects.filter(organization__short_name=org).delete()[0])
step("organization", lambda: Organization.objects.filter(short_name=org).delete()[0])
step("course creators", delete_course_creators)
step("users", lambda: f"{users.count()} (with {users.delete()[0]} rows that point at them)")

print(
    "LEFT",
    "courses",
    len([c for c in store.get_course_summaries() if c.id.org == org]),
    "libraries",
    libraries.all().count() + len([k for k in store.get_library_keys() if k.org == org]),
    "overviews",
    CourseOverview.objects.filter(org=org).count(),
    "modes",
    CourseMode.objects.filter(course__org=org).count(),
    "rerun_records",
    len([r for r in CourseRerunState.objects.all() if r.course_key.org == org]),
    "milestones",
    milestones.count() + course_milestones.count() + content_milestones.count(),
    "organizations",
    Organization.objects.filter(short_name=org).count(),
    "users",
    get_user_model().objects.filter(username__startswith="e2e-").count(),
)
