"""Run in the Django shell of Studio, then of the LMS: delete what an e2e run made, then count what is left.

Both, in that order: some tables that point at libraries and users are known only to Studio, others only to the LMS.

Deletes only what one run made: the org in E2E_ORG, its courses, their files, its libraries and the rows that point at
them, and the users in E2E_USERS. run.py gives the servers both; another run's data is never touched. Prints "DELETED ...", "FAILED ..." for any step that did
not work, and "LEFT ..." with the counts afterwards: all of them must be 0.
"""

import os
from functools import partial

from common.djangoapps.course_action_state.models import CourseRerunState
from common.djangoapps.course_modes.models import CourseMode
from common.djangoapps.student.models import CourseAccessRole, CourseEnrollment
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Q
from lms.djangoapps.grades.models import PersistentCourseGrade, PersistentSubsectionGrade, VisibleBlocks
from milestones.models import CourseContentMilestone, CourseMilestone, Milestone, UserMilestone
from openedx.core.djangoapps.content.course_overviews.models import CourseOverview
from openedx.core.djangoapps.content_libraries.api import delete_library
from openedx.core.djangoapps.content_libraries.models import ContentLibrary
from organizations.models import Organization, OrganizationCourse
from xmodule.contentstore.django import contentstore
from xmodule.modulestore.django import modulestore

org = os.environ["E2E_ORG"]
names = [name for name in os.environ["E2E_USERS"].split(",") if name]
assert org.startswith("E2E") and org.isalnum() and all(name.startswith("e2e-") for name in names), "not a test run"
store = modulestore()
studio = settings.ROOT_URLCONF.startswith("cms.")
GRADES = (PersistentCourseGrade, PersistentSubsectionGrade, VisibleBlocks)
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
users = get_user_model().objects.filter(username__in=names, email__endswith="@example.com")


# MySQL compares names without regard to case, so a filter on "E2E" also finds a real "e2e". These compare exactly.
def libraries():
    return [x.library_key for x in ContentLibrary.objects.filter(org__short_name=org) if x.library_key.org == org]


def old_libraries():
    return [key for key in store.get_library_keys() if key.org == org]


def organizations():
    return [x.pk for x in Organization.objects.filter(short_name=org) if x.short_name == org]


def overviews():
    return [x.id for x in CourseOverview.objects.filter(org=org) if x.id.org == org]


def course_ids(model):
    """The test courses that rows of this table point at, also when the course and its overview are gone."""
    return [key for key in model.objects.values_list("course_id", flat=True).distinct() if key and key.org == org]


def files():
    """The course images and other uploads: deleting a course leaves them."""
    query = {"$or": [{"_id": {"$regex": f"^asset-v1:{org}[+]"}}, {"_id.org": org}, {"content_son.org": org}]}
    return [file["_id"] for file in contentstore().fs_files.find(query, {"_id": 1})]


def step(name, action):
    try:
        print("DELETED", name, action())
    except Exception as error:  # pylint: disable=broad-except
        print("FAILED", name, type(error).__name__, str(error)[:200])


for course in [c for c in store.get_course_summaries() if c.id.org == org]:
    step(f"course {course.id}", lambda key=course.id: store.delete_course(key, None) or 1)
if studio:
    from cms.djangoapps.course_creators.models import CourseCreator

    creator_orgs = CourseCreator.organizations.through.objects
    for key in old_libraries():
        step(f"old library {key}", lambda key=key: store.delete_course(key, None) or 1)
    for key in libraries():
        step(f"library {key}", lambda key=key: delete_library(key) or 1)
    step("course creators", lambda: CourseCreator.objects.filter(user__in=users).delete()[0])
    step("course creators' organization", lambda: creator_orgs.filter(organization_id__in=organizations()).delete()[0])
    print("LEFT in Studio: libraries", len(libraries()) + len(old_libraries()))
else:
    step("files", lambda: len([contentstore().fs.delete(key) for key in files()]))
    step("learners' milestones", lambda: UserMilestone.objects.filter(milestone__in=milestones).delete()[0])
    step("course milestones", lambda: course_milestones.delete()[0])
    step("content milestones", lambda: content_milestones.delete()[0])
    step("milestones", lambda: milestones.delete()[0])
    enrolled = partial(course_ids, CourseEnrollment)
    step("course modes", lambda: CourseMode.objects.filter(course_id__in=course_ids(CourseMode)).delete()[0])
    step("enrollments", lambda: CourseEnrollment.objects.filter(course_id__in=enrolled()).delete()[0])
    # Grades name the course and the user without a foreign key, so deleting those leaves them. The block lists come last: grades use them.
    for grades in GRADES:
        step(grades.__name__, lambda grades=grades: grades.objects.filter(course_id__in=course_ids(grades)).delete()[0])
    step("course overviews", lambda: CourseOverview.objects.filter(id__in=overviews()).delete()[0])
    step("rerun records", lambda: sum(r.delete()[0] for r in CourseRerunState.objects.all() if r.course_key.org == org))
    step("course roles", lambda: CourseAccessRole.objects.filter(user__in=users).delete()[0])
    if "courseaccessrolehistory" in apps.get_app_config("student").models:  # new in Ulmo
        role_history = apps.get_model("student", "CourseAccessRoleHistory").objects
        step("course role history", lambda: role_history.filter(user__in=users).delete()[0])
    step("organization courses", lambda: OrganizationCourse.objects.filter(organization_id__in=organizations()).delete()[0])
    step("organization", lambda: Organization.objects.filter(pk__in=organizations()).delete()[0])
    step("users", lambda: f"{users.count()} (with {users.delete()[0]} rows that point at them)")

    print(
        "LEFT",
        "courses",
        len([c for c in store.get_course_summaries() if c.id.org == org]),
        "libraries",
        len(libraries()) + len(old_libraries()),
        "overviews",
        len(overviews()),
        "modes",
        len(course_ids(CourseMode)),
        "enrollments",
        len(enrolled()),
        "grades",
        sum(len(course_ids(grades)) for grades in GRADES),
        "rerun_records",
        len([r for r in CourseRerunState.objects.all() if r.course_key.org == org]),
        "milestones",
        milestones.count() + course_milestones.count() + content_milestones.count(),
        "organizations",
        len(organizations()),
        "files",
        len(files()),
        "users",
        get_user_model().objects.filter(username__in=names).count(),
    )
