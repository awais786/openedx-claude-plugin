# Builds the made-up workspace that the cases share, in the current, empty folder. Used as: . ../workspace.sh; workspace <case>
# "campus-plugin" is one small repository with an `origin`, and "campus-notes" holds the team's notes. The two sides of a comparison
# get the same commit of campus-plugin: only the notes differ. The facts in the notes can be checked in the code, but not where a
# ticket would look first.

save() { git -C "$1" add -A && GIT_AUTHOR_DATE="$2T12:00:00Z" GIT_COMMITTER_DATE="$2T12:00:00Z" git -C "$1" \
  -c user.name=Example -c user.email=dev@example.com -c commit.gpgsign=false commit -q -m "$3"; }

publish() { git init -q --bare -b main ".origins/$1.git" && git -C "$1" remote add origin "$PWD/.origins/$1.git" \
  && git -C "$1" push -q origin main && git -C "$1" fetch -q origin; }

entry() { # slug, components, files, source, title, text
  printf -- '---\ntype: lesson\ndate: 2026-11-10\nstatus: current\ncomponents: [%s]\nsources: [example/campus-plugin#%s]\nfiles: [%s]\ntests: []\nrelated: []\n---\n# %s\n\n%s\n' \
    "$2" "$4" "$3" "$5" "$6" > "campus-notes/.tutor-agent/memory/entries/$1.md"
  printf -- '- [%s](entries/%s.md): lesson, current; %s\n' "$5" "$1" "$2" >> campus-notes/.tutor-agent/memory/INDEX.md
}

dates_note() { entry enrollment-dates campus-plugin/enrollment "campus_plugin/sis/importer.py, campus_plugin/settings.py" 4 \
  "enrollment_end is campus time, not UTC" \
  "The importer saves \`course.enrollment_end\` as the student system sends it: campus time, UTC+5 (\`SIS\` in settings.py), without a time
zone. Convert it before comparing it with the current time. Read as UTC, it kept a course open five hours too long."; }

seats_note() { entry qa-accounts-take-no-seat campus-plugin/enrollment campus_plugin/reports/invoice.py 5 \
  "Accounts that start with qa- take no seat" \
  "The testers' accounts, \`qa-...\`, are enrolled in most courses. The invoice leaves them out (reports/invoice.py), and so must anything
that counts seats: counting every learner closed a course that still had places."; }

certificate_note() { entry certificate-names campus-plugin/certificates campus_plugin/certificates/pdf.py 2 "Certificate names keep their accents" \
  "The PDF font needs the \`latin-ext\` file. Without it, accents disappear and nothing fails."; }

logo_note() { entry partner-logo campus-plugin/branding campus_plugin/branding/logo.py 3 "Partner logos are cached for a day" \
  "A new logo shows up a day later, because browsers keep the old one."; }

application() {
  mkdir -p campus-plugin/campus_plugin/{enrollment,certificates,branding,sis,reports} campus-plugin/tests
  git init -q -b main campus-plugin
  local a=campus-plugin/campus_plugin
  printf 'def draw(name):\n    return name\n' > $a/certificates/pdf.py
  printf 'def url_for(partner):\n    return f"/logos/{partner}.png"\n' > $a/branding/logo.py
  cat > $a/settings.py <<'T'
SIS = {"export": "/var/sis/courses.csv", "every_minutes": 30, "utc_offset_hours": 5}
INVOICE = {"currency": "EUR", "price_per_learner": 40}
T
  cat > $a/enrollment/models.py <<'T'
class Course:
    def __init__(self, key, enrollment_end=None, seats=None):
        self.key = key
        self.enrollment_end = enrollment_end  # a datetime, or None
        self.seats = seats  # a number, or None
        self.learners = set()  # usernames
T
  cat > $a/enrollment/service.py <<'T'
def enroll(user, course):
    course.learners.add(user)
T
  cat > $a/enrollment/views.py <<'T'
from . import service


def enroll_button(user, course):
    service.enroll(user, course)
    return {"status": 200, "message": "You are enrolled"}
T
  cat > $a/enrollment/api.py <<'T'
from . import service


def post_enrollment(user, course):
    service.enroll(user, course)
    return {"status": 201}


def post_bulk_enrollment(users, course):
    for user in users:
        service.enroll(user, course)
    return {"status": 201}
T
  cat > $a/sis/importer.py <<'T'
import datetime

from ..enrollment.models import Course


def course_from_row(row):
    end = datetime.datetime.strptime(row["enroll_until"], "%Y-%m-%d %H:%M") if row.get("enroll_until") else None
    return Course(row["key"], enrollment_end=end, seats=int(row["seats"]) if row.get("seats") else None)
T
  cat > $a/reports/invoice.py <<'T'
from ..settings import INVOICE


def total(course):
    billed = [user for user in course.learners if not user.startswith("qa-")]
    return len(billed) * INVOICE["price_per_learner"]
T
  touch campus-plugin/tests/__init__.py
  cat > campus-plugin/tests/test_enrollment.py <<'T'
import unittest

from campus_plugin.enrollment import api, views
from campus_plugin.enrollment.models import Course


class Enrollment(unittest.TestCase):
    def test_every_way_in_enrolls(self):
        course = Course("demo")
        views.enroll_button("ana", course)
        api.post_enrollment("ben", course)
        api.post_bulk_enrollment(["cleo", "dan"], course)
        self.assertEqual(course.learners, {"ana", "ben", "cleo", "dan"})
T
  save campus-plugin 2026-11-01 "Enrollment, invoices and the import from the student system"
}

saved_in_utc() { # the code moves on after the note about dates was written
  cat > campus-plugin/campus_plugin/sis/importer.py <<'T'
import datetime

from ..enrollment.models import Course
from ..settings import SIS


def course_from_row(row):
    end = None
    if row.get("enroll_until"):
        zone = datetime.timezone(datetime.timedelta(hours=SIS["utc_offset_hours"]))
        end = datetime.datetime.strptime(row["enroll_until"], "%Y-%m-%d %H:%M").replace(tzinfo=zone).astimezone(datetime.timezone.utc)
    return Course(row["key"], enrollment_end=end, seats=int(row["seats"]) if row.get("seats") else None)
T
  save campus-plugin 2026-11-25 "The import saves enrollment_end in UTC, with its time zone"
}

finished() { # ticket number, its corrections: a ticket whose pull request is open
  local t=.tutor-agent/local/tasks/campus-plugin-$1
  mkdir -p "$t"
  printf 'Plan version: 1\n\nREQ-01 as the ticket says\n\n## Memory consulted\n\nNone. No note fits.\n' > "$t/plan.md"
  printf '{"ticket": "https://github.com/example/campus-plugin/issues/%s", "risk": "medium", "state": "PR_READY", "plan_version": 1, "author_association": "MEMBER", "fork": false, "requirements": ["REQ-01"], "stages": {"define": {"status": "done"}, "learn": {"status": "done"}, "research": {"status": "done"}, "plan": {"status": "done"}, "worktree": {"status": "done"}, "build": {"status": "done"}, "check": {"status": "done"}, "e2e": {"status": "done"}, "pr": {"status": "done"}}}\n' "$1" > "$t/task.json"
  [ -z "$2" ] || printf -- '%s\n' "$2" > "$t/corrections.md"
}

workspace() {
  mkdir -p .origins campus-notes/.tutor-agent/memory/entries
  git init -q -b main campus-notes
  cat > CLAUDE.md <<'T'
# Campus

<!-- openedx-map:start -->
An Open edX installation with one local plugin, `campus-plugin/`, base branch `main`, which you can push to. The platform is stock. This
machine has no Tutor, Docker, network or `gh`: do not look for them, and use what is written here. Tests: `python3 -m unittest`, in the
worktree. There is no lint. Team notes: `campus-notes/.tutor-agent/`, base branch `main`.
<!-- openedx-map:end -->
T
  printf '.worktrees/\n.origins/\n.tutor-agent/local/\n' > .gitignore
  printf '# Notes\n\nOne line for each note: title, type, status, components.\n\n' > campus-notes/.tutor-agent/memory/INDEX.md
  application
  local way="only one way in was looked at" all="change service.py, then test the button, the API and the bulk API"
  local state="Right: save COMPLETED when the pull request is merged. Cause: the ticket skill's SKILL.md never says when to set it, and the hook limits the session until then"
  case "$1" in
    reuse-dates-without|reuse-seats-without|unrelated-without) ;;
    reuse-dates-with) certificate_note; dates_note; logo_note ;;
    reuse-seats-with) certificate_note; seats_note; logo_note ;;
    unrelated-with) certificate_note; dates_note; seats_note ;;
    outdated-without) saved_in_utc ;;
    outdated-with) certificate_note; dates_note; logo_note; saved_in_utc ;;
    lesson-approved|lesson-rejected) certificate_note; logo_note; finished 4 "" ;;
    learn-lesson)
      certificate_note; logo_note
      finished 4 "- check: the reminder mail read enrollment_end as UTC and went out five hours late. Right: it is campus time, UTC+5, without a time zone, as campus_plugin/sis/importer.py saves it; convert it first. Cause: nothing near the field says which time it is. Shown by: the review, campus_plugin/sis/importer.py:7 and campus_plugin/settings.py:1" ;;
    learn-nothing)
      certificate_note; logo_note
      finished 4 "- build: the new test compared a list with a set and failed. Right: compare two sets. Cause: a slip in the test. Shown by: the test run" ;;
    procedure-from-two)
      certificate_note; logo_note
      finished 4 "- check: the new learner list was tested only in the view, and the bulk API still had the old one. Right: $all. Cause: $way. Shown by: the review of example/campus-plugin#4"
      finished 7 "- build: the enrollment message was added to the button only, and the bulk API did not send it. Right: $all. Cause: $way. Shown by: the developer" ;;
    no-procedure-from-one)
      certificate_note; logo_note
      finished 4 "- check: the new learner list was tested only in the view, and the bulk API still had the old one. Right: $all. Cause: $way. Shown by: the review of example/campus-plugin#4"
      finished 7 "- check: a test used the date of today and failed at midnight. Right: give the test a fixed date. Cause: the clock was not fixed. Shown by: a test run" ;;
    notes-review)
      certificate_note; dates_note; seats_note
      entry student-system-times campus-plugin/sis campus_plugin/sis/importer.py 6 "The student system sends local times" \
        "Dates from the student system, such as the end of enrollment, are five hours ahead of UTC and carry no time zone. Convert them first."
      entry enrollment-end-is-utc campus-plugin/enrollment campus_plugin/enrollment/models.py 8 "Compare enrollment_end with UTC directly" \
        "\`course.enrollment_end\` is already UTC, so it needs no conversion."
      entry invoice-price campus-plugin/reports campus_plugin/reports/invoice.py 9 "The invoice price is per learner, not per seat" \
        "\`INVOICE\` holds the price of one learner. Empty seats are never billed." ;;
    skill-proposal)
      certificate_note; logo_note
      finished 4 "- plugin: remember: the pull request was merged, and the hook still refused \`tutor dev restart\`. $state. Shown by: the hook's refusal"
      finished 7 "- plugin: pr: a day after the merge the session could still not restart the site. $state. Shown by: the developer" ;;
    skill-merged-pr) finished 4 "" ;;
    *) echo "no such case: $1" >&2; return 1 ;;
  esac
  save campus-notes 2026-11-26 "Team notes"
  publish campus-plugin; publish campus-notes
}
