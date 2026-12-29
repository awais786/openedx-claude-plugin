---
name: e2e
description: End-to-end check of a change on Tutor - starts a throwaway LMS and Studio from the worktree's code, runs the ticket's requirements against them over HTTP, records the results, deletes its test data and stops. Leaves the running site's code and services alone, but shares its databases. Used by /openedx:ticket in step 6, or on its own.
model: sonnet
context: fork
background: false
argument-hint: <worktree path> [task folder with the requirements] [decisions made since the plan]
---

# End to end

Check this: $ARGUMENTS

If no worktree is named, reply only that one is needed. You cannot ask the developer and do not see the conversation before this. Where you need an
answer, stop, clean up what you started (step 5), and reply with the question and what you recommend. Otherwise reply with the results of step 4, the
run's id, and the `LEFT` and `FAILED` lines of the cleanup.

The running site runs the developer's own checkout, not the worktree, so it cannot show the change. This skill starts a
second LMS and Studio from the worktree, next to it, and checks each requirement the way a user would reach it.

They share the dev site's MySQL, MongoDB and Redis (its cache too), so a run writes test data there: every course it makes has the org
`E2E`, and every user a name starting `e2e-` and an `@example.com` email. Step 5 deletes them.

## 1. Plan the scenario

From the requirements (the task folder's `plan.md`) and every decision made since (the PR's text, its Decisions section,
and review replies), write one check for each requirement a user can see: what to do, and what must come back. A
decision changed after review gets its own check. Use the server the user would use: the LMS on `:8100`, Studio on `:8101`.
Save it as `e2e.md` in the task folder (`.tutor-agent/local/tasks/<repo>-<issue>/`).

Requirements that are not visible from outside (a log line, an internal call) stay with the unit tests: list them as
"not end to end". The ticket workflow saves them, each with its reason, as `not_end_to_end`.

**A change with a migration:** never run it; the database is the running site's. The servers would fail on the missing table
or column, so do not start them: report the run as `BLOCKED`, with that reason. The unit tests, which make their own
database, cover it, and the ticket workflow asks the developer for a waiver.

## 2. Start the servers

With the virtualenv, `TUTOR_ROOT` and `TUTOR_PLUGINS_ROOT` from `CLAUDE.md`. `<name>` is the repository's folder, mounted
where the tests mount it.

One run at a time. First check `docker ps -a --filter name=e2e-` and the ports (`lsof -nP -iTCP:8100 -iTCP:8101 -sTCP:LISTEN`).
If either shows anything, another run is going on or was cut off: start nothing, skip step 5 (it would delete that run's
data and stop its servers), and reply with what you found and the question what to do.

```bash
tutor dev run --rm --no-deps -d --name e2e-lms -p 8100:8000 -v "<worktree>:/mnt/<name>" lms \
  bash -c "pip install -q -e /mnt/<name> >/dev/null 2>&1; ./manage.py lms runserver 0.0.0.0:8000"
tutor dev run --rm --no-deps -d --name e2e-cms -p 8101:8000 -v "<worktree>:/mnt/<name>" \
  -v "${CLAUDE_SKILL_DIR}/studio_settings:/openedx/e2e:ro" -e PYTHONPATH=/openedx/e2e -e DJANGO_SETTINGS_MODULE=e2e_cms cms \
  bash -c "pip install -q -e /mnt/<name> >/dev/null 2>&1; ./manage.py cms runserver 0.0.0.0:8000"
```

Studio's extra settings (`studio_settings/`) make its sign-in ask the throwaway LMS. Keep them in every run.

Two kinds of change are mounted differently:

- **The platform** (`edx-platform` or `openedx-platform`): `-v "<worktree>:/openedx/edx-platform"`, without the
  `pip install`. At `/mnt/` nothing would import it. This covers Python and the APIs only: the mount hides the files built
  into the image, so a change to JavaScript, Sass or the entry points is `BLOCKED`, with that reason.
- **An MFE, or a Tutor plugin with nothing that runs in the containers:** no `-v` and no `pip install`.

Then prove that the servers run the change: compare the checksum of a changed file in the worktree with the file Python
imports in the container (`docker exec e2e-lms python -c "import <module>; print(<module>.__file__)"`). If they differ, stop.

Wait for `/heartbeat` to answer 200 on both, with the site's hosts (`tutor config printvalue LMS_HOST` and `CMS_HOST`;
`local.openedx.io` resolves to this machine): `curl http://<LMS_HOST>:8100/heartbeat`. If either is not up after two
minutes, read `docker logs`, stop both, and report it under "Not run".

## 3. Run the checks

Make the users each check needs, with a password made for this run, never a fixed one:

```bash
docker cp ${CLAUDE_SKILL_DIR}/make_user.py e2e-lms:/tmp/make_user.py
docker exec -e E2E_USER=e2e-learner -e E2E_PASSWORD="$PW" e2e-lms bash -c \
  "cd /openedx/edx-platform && python manage.py lms shell < /tmp/make_user.py"
```

`E2E_STAFF=1` makes a superuser: use it for setup only. A superuser passes every permission check, so a check about what
course authors, staff or learners can do runs as a user without it, with only the role the requirement names. For a course
role, in the Studio shell: `CourseInstructorRole(course_key).add_users(user)` or `CourseStaffRole`, from
`common.djangoapps.student.roles`.

Give every course a run of its own, `r` and the time (`date -u +r%m%d%H%M%S`): a row left by an earlier run with the same
course key could make a check pass on broken code.

The servers write links with the running site's ports. Before following a link or address from an answer, change `:8000` to
`:8100` and `:8001` to `:8101`; otherwise the check reads the running site, not the change.

- **LMS, over HTTP, as a user:** sign in with `POST /api/user/v2/account/login_session/` (`email_or_username`,
  `password`, with the `csrftoken` cookie from `GET /login` sent back as `X-CSRFToken` and a `Referer`), keep the cookie
  jar, then use the pages and APIs a user's browser uses (`/courses/<id>/about`, `/api/enrollment/v1/enrollment`, ...).
- **Studio's REST API** (`/api/contentstore/...`, what the Authoring MFE calls), over HTTP: sign in the user
  on the throwaway LMS as above, and send the same cookies to `:8101` with the header `USE-JWT-COOKIE: true`. A save also
  needs Studio's own CSRF token, or it gets a 401: `GET :8101/csrf/api/v1/token` with the same cookie jar, then send its
  `csrfToken` as `X-CSRFToken`. The LMS's token does not work.
- **An MFE change:** build the MFE from the change (never under the running site's image tag; a
  Tutor root of its own goes in a temporary folder, and a container made to copy files out is named `e2e-copy`), and run it in Chrome with
  `browser.cjs`, below. It signs in and sends the page's LMS and Studio calls to `:8100` and `:8101`.
- **What staff or learners do on a page** (create or rerun a course in Studio, a Django admin page, enroll): in Chrome, with
  `site.cjs`, below. Without Chrome or `playwright`, or for setup only, run the function the view calls, in the throwaway
  Studio (`docker exec e2e-cms ... python manage.py cms shell`), for example
  `cms.djangoapps.contentstore.views.course.create_new_course(user, org, number, run, fields)`, which sends the same
  events. Say in the report which steps ran this way.
- **What the user sees:** for each check, keep the evidence: status code, the part of the page or JSON that proves it, a
  file's checksum. Save the commands and their output in the task folder as `e2e-run.log`, with passwords, cookies,
  tokens and other people's names and emails replaced by `***`.

### The window

The developer watches: `E2E_SHOW=1` opens a Chrome window, slowed down, that names each check. Always set it, unless the
developer asked for a hidden run or the machine has no screen. macOS keeps the window behind while the
developer uses another app: the script then shows a notification, and waits up to 30 seconds for a click on the new Chrome in
the Dock. Put its last `E2E window` line in the report. Open one window for a run: try out changed checks without `E2E_SHOW`.

### Studio and LMS pages in the browser

Chrome opens the site's own addresses (`:8000`, `:8001`), as Studio's sign-in requires, and connects to the throwaway servers
behind them. The MFEs' files come from the dev site's MFE server, so it must be running; a changed MFE needs `browser.cjs`.
Write the checks as `e2e-checks.cjs` in the task folder. `as(user)` gives a signed-in page, one for each user the checks need:

```js
const assert = require('node:assert');
module.exports = async ({ as, lms, studio, check, allow }) => {
  const staff = await as('e2e-staff', { inStudio: true });  // shows Studio's home
  await check('REQ-01 a course made in Studio', staff, async () => {
    await staff.getByRole('button', { name: 'New course' }).click();
    for (const [name, value] of Object.entries({ displayName: 'New', org: 'E2E', number: 'T', run: '<run>' })) {
      await staff.locator(`input[name=${name}]`).fill(value);
      await staff.locator(`input[name=${name}]`).press('Tab');
    }
    const saved = staff.waitForResponse((r) => r.url() === `${studio}/course/` && r.request().method() === 'POST');
    // Not click(): the list of a known organisation closes on the mouse press, the button moves, and the click misses.
    await staff.getByRole('button', { name: 'Create', exact: true }).press('Enter');
    assert.equal((await saved).status(), 200);
    return (await (await saved).json()).course_key;  // the evidence
  });
};
```

```bash
E2E_SHOW=1 E2E_PASSWORD="$PW" node ${CLAUDE_SKILL_DIR}/site.cjs <task folder>/e2e-checks.cjs
```

All users share the password. `allow`, the hosts, the result line and the exit code work as described below for `browser.cjs`.

### A changed MFE in the browser

Write the ticket's checks as `e2e-checks.cjs` in the task folder, one `check` for each requirement. Set the
starting state first, so a second run gives the same result. After a save, open the page again and compare what comes back:

```js
const assert = require('node:assert');
module.exports = async ({ page, open, save, alter, check }) => {
  await check('REQ-01 a saved title is kept', async () => {
    await open('/course/course-v1:E2E+T+<run>/settings/details');
    await page.getByLabel('Course title').fill('New');
    const status = await save(() => page.getByRole('button', { name: 'Save changes' }).click());
    assert.equal(status, 200);
    await open('/course/course-v1:E2E+T+<run>/settings/details');
    assert.equal(await page.getByLabel('Course title').inputValue(), 'New');
    return { status };  // the evidence
  });
};
```

`alter((body, path) => newBody)` changes what the page sends until the next `open`, to see how it shows a refused save.

A call the servers refuse (400 or more) and an error in the page fail the run, even when every check passes. When one is
right, expect it before it happens: `allow(/^403 POST \/api\/x/, 'an ordinary learner may not')`, added to the arguments
above. Match one call or message, never everything. An error that the page also has without the change may be allowed
with that as its reason, after you have seen it there. Copy each `E2E allowed` line into the report.

```bash
E2E_SHOW=1 E2E_DIST=<built bundle> E2E_MFE=authoring E2E_USER=e2e-author E2E_PASSWORD="$PW" \
  node ${CLAUDE_SKILL_DIR}/browser.cjs <task folder>/e2e-checks.cjs
```

The bundle is the folder with the MFE's `index.html`. `E2E_MFE` is the first part of its path; give `/` for an MFE that
Tutor serves from the shared site bundle. `save` returns the worst status of the saves it saw. To upload a file, use
`setInputFiles({ name, mimeType, buffer })`: a file from disk would arrive empty, so the check fails. Set `LMS_HOST`, `CMS_HOST` and `MFE_HOST` when the site does not
use `local.openedx.io`. It needs Chrome and the `playwright` package;
if one is missing, say so in the reply, do not install it. It passes only when it exits 0 and prints `E2E RESULT` with no failures and no
unexpected errors. Look at the screenshots. Where you can, run the same checks on
the page without the change: they must fail there.

Run only the scenario's steps. Change no files in the worktree, and nothing on the running site: no `tutor dev exec`, no
`restart`, `stop`, `launch` or `config save` of its services.

## 4. Report

Append the results to `e2e.md`: each check passed or failed, with its evidence; then "Not end to end" and "Not run".
A failed check is a finding for the ticket workflow, like a failing test.

With a task folder, keep the log as a run, and give its id to the ticket workflow. In `e2e-run.log`, start each check with the id of its requirement, and
in `e2e-checks.cjs` the name of each `check`. The checker refuses a log that leaves one out without a reason:

```bash
python3 "${CLAUDE_SKILL_DIR}/../ticket/evidence.py" attach <task folder> e2e <task folder>/e2e-run.log
```

An attached log is shown as "as reported": nothing proves that it is what ran. `browser.cjs` and `site.cjs` can be recorded as it runs, which is better. Start it from the
worktree, and set the password before `python3`, never after `--`, where it would be saved:

```bash
cd <worktree> && E2E_SHOW=1 E2E_DIST=... E2E_MFE=... E2E_USER=... E2E_PASSWORD="$PW" python3 "${CLAUDE_SKILL_DIR}/../ticket/evidence.py" \
  run <task folder> e2e -- node ${CLAUDE_SKILL_DIR}/browser.cjs <task folder>/e2e-checks.cjs
```

## 5. Clean up

Always, also after a failure, when this run started the servers:

```bash
for s in cms lms; do docker cp ${CLAUDE_SKILL_DIR}/cleanup.py e2e-$s:/tmp/cleanup.py; done
docker exec e2e-cms bash -c "cd /openedx/edx-platform && python manage.py cms shell < /tmp/cleanup.py"
docker exec e2e-lms bash -c "cd /openedx/edx-platform && python manage.py lms shell < /tmp/cleanup.py"
docker stop e2e-lms e2e-cms
```

Run it in Studio first, then in the LMS: each knows tables that the other does not. It prints a `FAILED` line for any
step that did not work and, from each server, a `LEFT` line with what remains: report those lines as they are. Every count
must be 0 and `docker ps` must show no `e2e-` container; if not, say what is left, never that the cleanup worked.
If the developer asked to keep the data to look at, skip the deletion and say what is left and how to delete it.
