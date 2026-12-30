---
name: e2e
description: End-to-end check of a change on Tutor - starts a throwaway LMS and Studio from the worktree's code, runs the ticket's requirements against them over HTTP, records the results and stops. Keeps its test data. Leaves the running site's code and services alone, but shares its databases. Used by /openedx:ticket in step 6, or on its own.
model: sonnet
context: fork
background: false
argument-hint: <worktree path> [task folder with the requirements] [decisions made since the plan]
---

# End to end

Check this: $ARGUMENTS

If no worktree is named, reply only that one is needed. You cannot ask the developer and do not see the conversation before this. Where you need an
answer, stop and reply with the question and what you recommend. Otherwise reply with the results of step 4, the run's id, and the
`E2E data kept` line.

The running site runs the developer's own checkout, not the worktree, so it cannot show the change. This skill starts a
second LMS and Studio from the worktree, next to it, and checks each requirement the way a user would reach it.

They share the dev site's MySQL, MongoDB and Redis (its cache too), so a run writes test data there, in an organization of its own
(`E2E<run>`) and with users of its own (`e2e-<name>-<run>`). `run.py` starts the servers and always stops them. The data stays,
so that the developer can look at it: never delete it unless they ask.

**Keep a run cheap.** Never type the start, user or stop commands yourself: `run.py` does them. Read only what it prints.
Open a screenshot or a server's log only for a check that failed, and only the part about it (`grep`, `tail`). After two runs that failed
for a reason in the checks or the setup, not in the change, stop and report what you saw: do not experiment.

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

## 2. Run

Write the checks first (step 3), as `e2e-checks.cjs` in the task folder. Then, with the virtualenv, `TUTOR_ROOT` and
`TUTOR_PLUGINS_ROOT` from `CLAUDE.md`, one command does the whole run. From the worktree, recorded as evidence:

```bash
cd <worktree> && python3 "${CLAUDE_SKILL_DIR}/../ticket/evidence.py" run <task folder> e2e -- python3 ${CLAUDE_SKILL_DIR}/run.py \
  <worktree> <task folder>/e2e-checks.cjs --proof <a changed file.py> --staff staff --user learner
```

It takes one to three minutes: give the command a timeout of 10. Without a task folder, run `run.py` alone.
It proves that the servers import the worktree's `--proof` file, and exits 0 only when every check passed.

- **The platform** (`edx-platform` or `openedx-platform`): add `--mount platform`. This covers Python and the APIs only: the mount
  hides the files built into the image, so a change to JavaScript, Sass or the entry points is `BLOCKED`, with that reason.
- **A changed MFE:** `--mount none --mfe <first part of its path> --dist <built bundle>`; the first user is the one signed in.
- **A Tutor plugin with nothing that runs in the containers:** `--mount none`.
- **Something the checks need first** (a course role, a course that is not itself checked): `--setup <file.py>`, run in Studio's Django
  shell with `E2E_ORG` and `E2E_RUN` in `os.environ`.
- **"Another run is going on":** it started nothing. Reply with what it printed and the question what to do. `run.py --stop` would
  stop that run's servers, so only the developer decides it.
- **`could not run`:** read the end of the log that it names, and report it under "Not run".

## 3. Run the checks

`--staff` makes a superuser: use it for setup only. A superuser passes every permission check, so a check about what
course authors, staff or learners can do runs as a `--user`, with only the role the requirement names. For a course
role, in the `--setup` file: `CourseInstructorRole(course_key).add_users(user)` or `CourseStaffRole`, from
`common.djangoapps.student.roles`.

The checks run in Chrome, signed in. A call to an API is a check too: `page.request` sends the page's cookies, but goes out by itself, so give it
the throwaway ports (`:8100`, `:8101`) in the address, never `:8000` or `:8001`: those are the running site.

- **Studio's REST API** (`/api/contentstore/...`, what the Authoring MFE calls): send the header `USE-JWT-COOKIE: true`. A save also
  needs Studio's own CSRF token, or it gets a 401: `GET :8101/csrf/api/v1/token`, then send its `csrfToken` as `X-CSRFToken`. The LMS's
  token does not work.
- **An MFE change:** build the MFE from the change (never under the running site's image tag; a
  Tutor root of its own goes in a temporary folder, and a container made to copy files out is named `e2e-copy`), and run it in Chrome with
  `browser.cjs`, below. It signs in and sends the page's LMS and Studio calls to `:8100` and `:8101`.
- **What staff or learners do on a page** (create or rerun a course in Studio, a Django admin page, enroll): in Chrome, with
  `site.cjs`, below. For setup only, run the function the view calls, in the `--setup` file, for example
  `cms.djangoapps.contentstore.views.course.create_new_course(user, org, number, run, fields)`, which sends the same
  events. Say in the report which steps ran this way.
- **What the user sees:** for each check, keep the evidence: status code, the part of the page or JSON that proves it, a
  file's checksum. Return it from the check, without cookies, tokens or other people's names and emails. `run.py` writes `e2e-run.log`.

### The window

The developer watches: a Chrome window opens, slowed down, that names each check. Add `--hidden` only when the
developer asked for a hidden run or the machine has no screen, and to try out changed checks. macOS keeps the window behind while the
developer uses another app: the script then shows a notification, and waits up to 30 seconds for a click on the new Chrome in
the Dock. Put its last `E2E window` line in the report.

### Studio and LMS pages in the browser

Chrome opens the site's own addresses (`:8000`, `:8001`), as Studio's sign-in requires, and connects to the throwaway servers
behind them. The MFEs' files come from the dev site's MFE server, so it must be running; a changed MFE needs `browser.cjs`.
`as(user)` gives a signed-in page, one for each user the checks need. `org` and `run` are this run's:

```js
const assert = require('node:assert');
module.exports = async ({ as, lms, studio, org, run, check, allow }) => {
  const staff = await as(`e2e-staff-${run}`, { inStudio: true });  // shows Studio's home
  await check('REQ-01 a course made in Studio', staff, async () => {
    await staff.getByRole('button', { name: 'New course' }).click();
    for (const [name, value] of Object.entries({ displayName: 'New', org, number: 'T', run: `r${run}` })) {
      await staff.locator(`input[name=${name}]`).fill(value);
      await staff.locator(`input[name=${name}]`).press('Tab');
    }
    const saved = staff.waitForResponse((r) => r.url() === `${studio}/course/` && r.request().method() === 'POST');
    const create = staff.getByRole('button', { name: 'Create', exact: true });
    await create.click({ trial: true });  // waits until it is enabled: before that, Enter would go to Cancel
    await create.press('Enter');  // not click(): the list of a known organisation closes on the press, and the button moves away
    assert.equal((await saved).status(), 200);
    return (await (await saved).json()).course_key;  // the evidence
  });
};
```

A form that loads its values (rerun, settings) empties a field that was filled before they came. Wait for them first:
`await page.waitForFunction(() => document.querySelector('input[name=displayName]')?.value)`.

`allow` and the result line work as described below. To run the checks again without starting over is not possible: each run is new.

### A changed MFE in the browser

One `check` for each requirement. Make its course in the `--setup` file. After a save, open the page again and compare what comes back:

```js
const assert = require('node:assert');
module.exports = async ({ page, open, save, alter, org, run, check }) => {
  await check('REQ-01 a saved title is kept', async () => {
    await open(`/course/course-v1:${org}+T+r${run}/settings/details`);
    await page.getByLabel('Course title').fill('New');
    const status = await save(() => page.getByRole('button', { name: 'Save changes' }).click());
    assert.equal(status, 200);
    await open(`/course/course-v1:${org}+T+r${run}/settings/details`);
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

`--dist` is the folder with the MFE's `index.html`. `--mfe` is the first part of its path; give `/` for an MFE that
Tutor serves from the shared site bundle. `save` returns the worst status of the saves it saw. To upload a file, use
`setInputFiles({ name, mimeType, buffer })`: a file from disk would arrive empty, so the check fails. Set `MFE_HOST` when it is not
`apps.<LMS host>`. It needs Chrome and the `playwright` package;
if one is missing, say so in the reply, do not install it. It passes only when it exits 0 and prints `E2E RESULT` with no failures and no
unexpected errors. Where you can, run the same checks on
the page without the change: they must fail there.

Run only the scenario's steps. Change no files in the worktree, and nothing on the running site: no `tutor dev exec`, no
`restart`, `stop`, `launch` or `config save` of its services.

## 4. Report

Append the results to `e2e.md`: each check passed or failed, with its evidence; then "Not end to end" and "Not run".
A failed check is a finding for the ticket workflow, like a failing test.

Start the name of each `check` with the id of its requirement: the checker refuses a log that leaves one out without a reason. A log that
something else wrote can be attached, but is shown "as reported": `evidence.py attach <task folder> e2e <file>`.

## 5. Afterwards

The servers are stopped, also after a failure; the data stays in the dev site's databases. Give the developer the `E2E data kept` line: they can
open those courses on their own site. Only when they ask to delete it: `run.py --delete <run>`, for one run at a time, then report its `FAILED` and
`LEFT` lines as they are. After a run of your own that was cut off, `run.py --stop`.
