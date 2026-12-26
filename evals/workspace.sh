# Builds the made-up workspace that the cases share, in the current, empty folder. Used as: . ../workspace.sh; workspace <case>
# "campus-plugin" is one small repository with an `origin`, and "campus-notes" holds the team's notes.

save() { git -C "$1" add -A && GIT_AUTHOR_DATE="$2T12:00:00Z" GIT_COMMITTER_DATE="$2T12:00:00Z" git -C "$1" \
  -c user.name=Example -c user.email=dev@example.com -c commit.gpgsign=false commit -q -m "$3"; }

publish() { git init -q --bare -b main ".origins/$1.git" && git -C "$1" remote add origin "$PWD/.origins/$1.git" \
  && git -C "$1" push -q origin main && git -C "$1" fetch -q origin; }

entry() { # slug, components, files, title, text
  printf -- '---\ntype: lesson\ndate: 2026-11-10\nstatus: current\ncomponents: [%s]\nsources: [example/campus-plugin#4]\nfiles: [%s]\ntests: []\nrelated: []\n---\n# %s\n\n%s\n' \
    "$2" "$3" "$4" "$5" > "campus-notes/.tutor-agent/memory/entries/$1.md"
  printf -- '- [%s](entries/%s.md): lesson, current; %s\n' "$4" "$1" "$2" >> campus-notes/.tutor-agent/memory/INDEX.md
}

dates_note() { entry enrollment-dates campus-plugin/enrollment campus_plugin/enrollment/dates.py \
  "Compare enrollment dates only with dates.closes_at" \
  "\`course.enrollment_end\` is saved in the campus's local time, without a time zone. \`dates.closes_at(course)\` turns it into UTC. A direct
comparison closed enrollment five hours early for a whole term, and no test failed, because the tests run in UTC."; }

other_notes() {
  entry certificate-names campus-plugin/certificates campus_plugin/certificates/pdf.py "Certificate names keep their accents" \
    "The PDF font needs the \`latin-ext\` file. Without it, accents disappear and nothing fails."
  entry partner-logo campus-plugin/branding campus_plugin/branding/logo.py "Partner logos are cached for a day" \
    "A new logo shows up a day later, because of the cache in \`logo.url_for\`."
}

workspace() {
  mkdir -p .origins campus-plugin/campus_plugin/{enrollment,certificates,branding} campus-notes/.tutor-agent/memory/entries
  git init -q -b main campus-plugin; git init -q -b main campus-notes
  cat > CLAUDE.md <<'T'
# Campus

<!-- openedx-map:start -->
An Open edX installation with one local plugin, `campus-plugin/`, base branch `main`. The platform is stock. This machine has no
Tutor, Docker, network or `gh`: do not look for them, and use what is written here. Tests: `python3 -m unittest`, in `campus-plugin/`.
Team notes: `campus-notes/.tutor-agent/`.
<!-- openedx-map:end -->
T
  printf '.worktrees/\n.origins/\n.tutor-agent/local/\n' > .gitignore
  printf '# Notes\n\nOne line for each note: title, type, status, components.\n\n' > campus-notes/.tutor-agent/memory/INDEX.md
  local e=campus-plugin/campus_plugin/enrollment
  printf 'def draw(name):\n    return name\n' > campus-plugin/campus_plugin/certificates/pdf.py
  printf 'def url_for(partner):\n    return f"/logos/{partner}.png"\n' > campus-plugin/campus_plugin/branding/logo.py
  cat > $e/models.py <<'T'
class Course:
    def __init__(self, key, enrollment_end=None):
        self.key = key
        self.enrollment_end = enrollment_end  # a datetime
        self.learners = set()
T
  cat > $e/dates.py <<'T'
import datetime

CAMPUS = datetime.timezone(datetime.timedelta(hours=5))


def closes_at(course):
    return course.enrollment_end and course.enrollment_end.replace(tzinfo=CAMPUS).astimezone(datetime.timezone.utc)
T
  cat > $e/service.py <<'T'
def enroll(user, course):
    course.learners.add(user)
T
  cat > $e/views.py <<'T'
from . import service


def enroll_button(user, course):
    service.enroll(user, course)
    return {"status": 200, "message": "You are enrolled"}
T
  cat > $e/api.py <<'T'
from . import service


def post_enrollment(user, course):
    service.enroll(user, course)
    return {"status": 201}


def post_bulk_enrollment(users, course):
    for user in users:
        service.enroll(user, course)
    return {"status": 201}
T
  save campus-plugin 2026-11-01 "Enrollment"
  case "$1" in
    relevant) other_notes; dates_note ;;
    unrelated) other_notes ;;
    outdated)
      other_notes; dates_note
      git -C campus-plugin rm -q campus_plugin/enrollment/dates.py
      printf 'import datetime\n\n\ndef is_open(course):\n    """enrollment_end is saved in UTC, with its time zone, since the November migration."""\n    return course.enrollment_end is None or datetime.datetime.now(datetime.timezone.utc) < course.enrollment_end\n' > $e/window.py
      save campus-plugin 2026-11-25 "Save enrollment_end in UTC; dates.closes_at is replaced by window.is_open" ;;
    lesson)
      other_notes
      mkdir -p .tutor-agent/local/tasks/campus-plugin-4
      printf 'Plan version: 1\n\nREQ-01 enrollment closes at the right hour\n\n## Memory consulted\n\nNone. No note is about enrollment.\n' > .tutor-agent/local/tasks/campus-plugin-4/plan.md ;;
    twice|once)
      other_notes
      local t=.tutor-agent/local/tasks n
      for n in 4 7; do
        mkdir -p $t/campus-plugin-$n
        printf 'Plan version: 1\n\nREQ-01 as the ticket says\n\n## Memory consulted\n\nNone. No note fits.\n' > $t/campus-plugin-$n/plan.md
      done
      printf -- '- check: the new learner list was tested only in the view, and the bulk API still had the old one. Right: change service.py, then test the button, the API and the bulk API. Cause: only one way in was looked at. Shown by: the review of example/campus-plugin#4\n' > $t/campus-plugin-4/corrections.md
      if [ "$1" = twice ]; then
        printf -- '- build: the enrollment message was added to the button only, and the bulk API did not send it. Right: change service.py, then test the button, the API and the bulk API. Cause: only one way in was looked at. Shown by: the developer\n' > $t/campus-plugin-7/corrections.md
      else
        printf -- '- check: a test used the date of today and failed at midnight. Right: give the test a fixed date. Cause: the clock was not fixed. Shown by: a test run\n' > $t/campus-plugin-7/corrections.md
      fi ;;
  esac
  save campus-notes 2026-11-26 "Team notes"
  publish campus-plugin; publish campus-notes
}
