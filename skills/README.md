# Skills

A skill is a Markdown file of instructions that Claude follows. Each folder holds one `SKILL.md`; its frontmatter says how it
starts, and the text says what Claude does.

| Skill | What it does | Started by | Allowed to | Stops for you |
|---|---|---|---|---|
| [`ticket`](ticket/SKILL.md) | The whole ticket workflow, from a request to a tested draft PR, in 8 steps | You only (`disable-model-invocation`) | Every tool of your session, under your permission prompts | Only when blocked, when the ticket is really unclear, or when the work needs approval (high risk, a ticket from outside the project, or a repository you cannot push to) |
| [`opensource`](opensource/SKILL.md) | The workflow for open source projects that are not Open edX, up to a draft PR from your fork | You only | As `ticket`; the project's code runs only in the sandbox | For the issue, downloads, the plan, and before anything is public |
| [`issues`](issues/SKILL.md) | Chooses an issue in an open source project | You, or step 1 of `opensource` | `gh` reads | Never: it ends with its recommendation |
| [`research`](research/SKILL.md) | Runs `tutor-research-agent` in its own context and returns its report | You (`/openedx:research <question>`), or step 3 of both workflows | Only what the agent has: Read, Grep and Glob, on Sonnet | Never: it reports open questions instead |
| [`review`](review/SKILL.md) | Runs the built-in `code-review` (high) on a PR or branch, checks its findings, posts only after your yes | You (`/openedx:review <PR link>`), or step 6 of both workflows | `gh` reads; posts the findings you pick, only after your yes | Before posting anything |
| [`test-run`](test-run/SKILL.md) | Runs `tutor-test-agent` on Sonnet with the given test, lint and migration commands; returns a short summary | Claude only (hidden from the `/` menu), from steps 5 and 6 of both workflows | Bash, Read, Grep, Glob; its instructions forbid file changes, Git writes and changes to the running site | Never: it reports what could not run |
| [`dashboard`](dashboard/SKILL.md) | Starts `serve.py`, a local page of the workspace's sessions and agents | You only | Reads Claude Code's session files | Never |
| [`e2e`](e2e/SKILL.md) | Throwaway LMS and Studio from the worktree, requirements checked over HTTP, test data deleted | You, or step 6 of `ticket` | Starts and stops its own containers; writes and deletes test data in the dev database | When another run is going on, or Chrome or Playwright is missing |
| [`guidelines`](guidelines/SKILL.md) | Coding, test, commit and PR-text guidelines; its Code section is for Open edX only; the project's own rules win | Claude only (hidden from the `/` menu): both workflows, and `review` | Reads only | Never |
| [`project-intelligence`](project-intelligence/SKILL.md) | Maps an installation: versions, repositories, customizations, what the site runs, test commands | Claude only (hidden from the `/` menu): step 2 of `ticket` when `CLAUDE.md` has no map | Read-only `tutor`, `git` and `docker` commands; no secrets | Before writing the map into `CLAUDE.md` |
| [`knowledge`](knowledge/SKILL.md) | How to read and add to the team's `.tutor-agent/` memory: the map, decisions, lessons, fixes | Claude only (hidden from the `/` menu), from the other skills | Read the memory; add an entry | Before adding any entry |

## Frontmatter used here

| Key | Meaning |
|---|---|
| `name`, `description` | The skill's name, and when Claude should use it |
| `argument-hint` | What to type after the command |
| `disable-model-invocation: true` | Only a person can start it |
| `model` | The model the skill runs on, whatever the session uses: `e2e` on Sonnet, `dashboard` on Haiku |
| `context: fork` and `agent:` | Runs in a separate context, as that agent, with that agent's tools |
| `background: false` | The caller waits for the result |
| `user-invocable: false` | Hidden from the `/` menu; only Claude starts it, from another skill |

## Adding a skill

Add one only when a real run shows a miss that a step in `ticket` or `opensource` did not fix, or when people need that part on its own. Add
its row to this table and to the root README.
