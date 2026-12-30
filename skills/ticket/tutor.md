# Open edX on Tutor

What is particular to Open edX on Tutor. The `ticket` skill reads this page in step 1 and names its sections in the later steps.

## Detect

The workspace has a Tutor root or Tutor plugins, or its `CLAUDE.md` has an Open edX installation map.

## Safety

- Never change the running site: no `tutor ... launch`, `stop`, `down`, `restart`, `config save`, `images build` or `do init`,
  and no migrations against its database. If the change needs one, put it in the PR as a step for people.
- `config.yml` in the Tutor root holds secrets: read single values with `tutor config printvalue`.
- Keep learners' names and emails out of code, tests, commits and the PR.

## Risk

Also high: a change to Tutor settings.

## Discover

`CLAUDE.md` and the README give the environment variables Tutor needs. If `CLAUDE.md` has no Open edX installation map, run the
`openedx:project-intelligence` skill, but do not ask about writing the map now: keep it as `map.md` in the task folder, use it,
and offer it at the end. Then find out:

- **Release, plugins and mounts:** `tutor config printvalue OPENEDX_COMMON_VERSION`, `tutor plugins list`,
  `tutor config printvalue MOUNTS`. If Tutor is not set up, say so and go on from the code.
- **Where every repository is,** from the map. If the platform checkout is missing or its path no longer exists, ask for it as
  `openedx:project-intelligence` says: without it, research can only guess how Open edX behaves.

The environment for every command: the virtualenv, `TUTOR_ROOT` and `TUTOR_PLUGINS_ROOT` from `CLAUDE.md`.

## Research

Pass the research skill the release, the Tutor plugins and the mounts. Use what Open edX offers for extension before patching or
forking it.

## Commands

The running containers mount the developer's checkout, so `tutor dev exec` and Makefile
targets built on it test the wrong code. Use a new container with the worktree mounted over the repository, and the project's
own test command:

| Code | Command |
|---|---|
| A repository mounted at `/mnt/<name>` | `tutor dev run --rm --no-deps -T -v "<worktree>:/mnt/<name>" lms bash -c "<test command>"` |
| A plugin with no test command of its own | The same, with `cd /openedx/edx-platform && python -m pytest -c pyproject.toml --rootdir=/openedx/edx-platform --ds=lms.envs.test -p no:cacheprovider --create-db /mnt/<name>/tests` |
| The platform itself (at `/mnt/` the tests would run the image's code and pass without your change) | `tutor dev run --rm --no-deps -T -v "<worktree>:/openedx/edx-platform" lms bash -c "cd /openedx/edx-platform && python -m pytest --ds=lms.envs.test <test paths>"` |
| Studio code | The same as its row above, with `--ds=cms.envs.test` and the `cms` service |
| A Tutor plugin | `pytest` on the host |
| An MFE | `npm ci`, then the test and lint scripts in `package.json` |

- `--no-deps` leaves running services alone. If tests need MongoDB or MySQL and they are down, ask the developer to start them.

## Checks

- if models changed, `makemigrations --check --dry-run` in the same kind of container;
- if the changed code also runs in Studio (plugin settings or receivers connected for the CMS) and CI only uses LMS
  settings, the tests that cover the change with Studio's settings, reported separately.

Their ids in `verification.json`: `migrations` and `studio_tests`. The checker asks for `migrations` when a model or a migration changed, and refuses a
migration in a ticket that is not high risk.

## End to end

Run the `openedx:e2e` skill with the worktree and the task folder. It checks the requirements on a throwaway LMS and Studio and
keeps its test data, in an organization of its own. It is `BLOCKED` when the servers cannot start or the change needs a migration: they share the dev
database, which is never migrated.
