---
name: guidelines
description: The plugin's coding and pull-request guidelines for Open edX - where code goes, Studio and LMS, settings and event receivers, tests, commits and PR text. Read before writing code (step 5), before opening a PR (step 7), and when reviewing one.
user-invocable: false
---

# Guidelines

Defaults for every Open edX repository. The project's own `CLAUDE.md`, contributing guide and PR template win wherever they
say otherwise, and so do the conventions its recent merged PRs show (`git log`, `gh pr list --state merged`).

## Code

1. **Extension points before patches.** In this order: openedx-filters and openedx-events, then plugin settings and
   signals, then template or view overrides, then a Tutor patch. Patching or forking the platform is the last resort, and
   the PR says why each earlier option does not work.
2. **LMS and Studio.** Code connected in both (plugin settings for `cms.djangoapp`, receivers of authoring events) is tested
   under `lms.envs.test` and `cms.envs.test`. When CI tests only the LMS, the PR lists the Studio checks that were run.
3. **Settings have defaults,** read with `getattr(settings, NAME, default)`, so stock Studio and test settings work
   without them.
4. **Event receivers never break the caller.** Each catches and logs its own errors: with `DEBUG` on, openedx-events
   lets them through, and some callers undo work on an error (Studio deletes a rerun whose handler fails).
5. **No private platform imports without a test** that fails when the import breaks on an upgrade.
6. **Every way in.** A change in behaviour covers Studio, the LMS, APIs, management commands, imports and reruns, or the
   PR names the ones it leaves out.
7. **Background tasks** are idempotent: a retried task, or one that runs in the request where there is no Celery worker,
   gives the same result.
8. **Data.** A model change has its migration in the same PR and is checked with `makemigrations --check`. Learner data
   never goes into logs, fixtures or test output.
9. **Plugin tests** run in the Tutor `openedx-dev` image, against the worktree, not on the host.

## Tests

- Tests come before the code they cover, and each fails without the change.
- Each requirement has a test that proves it, named in the PR.
- Coverage meets the repository's CI gate.

## Commits

- One feature per PR, on a topic branch from the base branch recent merged PRs target.
- Commits split by function, each saying what it adds: the code (`feat(<area>):` or `fix(<area>):`, one per piece), then
  its tests (`test(<area>):`), then docs (`docs:`). No rename, move or tidy-up commits: code lands in its final form.
- A fix for what a check or a review found is a commit of its own that says what it fixes. Never amend, squash or rebase a commit that was
  checked, reviewed or pushed: the results are for that commit.
- **No attribution lines** in commits or PR text (`Co-Authored-By`, "Generated with", "Made with"), unless the developer
  asks for one. Disclosing AI help is something else: one plain sentence in the PR text, when the project's rules ask for it or
  the developer chooses it.

## Pull request text

Sections, in this order, leaving out those that do not apply:

- **Problem:** what is wrong or missing, and for whom.
- **What changes:** one row per piece: where, and the behaviour.
- **Decisions:** each one the developer made, with the issue or comment it comes from.
- **Tests:** each requirement with the test that proves it; the commands run and their results.
- **Deploy:** migrations, settings, rebuilds and restarts, and what happens to existing data.
- **Verify:** short steps a reviewer can follow by hand.
- **Not in this PR:** what was left out, and anything not checked.

## Reviewing against these

When reviewing a PR, report each place it breaks a guideline above as a finding: the guideline's number or heading, the
`path:line` or the commit or PR section, and the fix. Skip any guideline the project's own rules replace.
