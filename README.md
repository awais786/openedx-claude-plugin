# Open edX plugin for Claude Code

Takes an Open edX ticket to a tested draft pull request, in a project that runs with Tutor. Claude Code does the work; this
plugin is the workflow and the Open edX know-how, as plain text. No Python, CLI or hooks.

## Start

    claude --plugin-dir /path/to/this/folder
    /openedx:project-intelligence          # once per installation: map it
    /openedx:ticket https://github.com/<org>/<repo>/issues/<number>

Start Claude Code from the project's workspace, with `gh` logged in, Docker running and the Tutor environment active.

## How a ticket runs

```text
/openedx:ticket
  1 Define     requirements, gaps, risk (high or low)
  2 Learn      project facts and team knowledge   -> openedx:knowledge
  3 Research   read-only report                   -> openedx:research -> tutor-research-agent
     Plan      high risk: STOP for your approval
  4 Worktree   a new branch, away from your checkout
  5 Build      failing tests first, then the code, tested in a new Tutor container
  6 Prove      full suite, lint, migrations, /code-review, try to break it
  7 Draft PR   proof for each requirement, and what was not checked
  8 Remember   suggest a lesson; saved only after your yes
```

It never merges, deploys, or changes the running site. You review and merge the draft PR.

## What is in it

| Part | Type | File | Started by | Allowed to |
|---|---|---|---|---|
| `/openedx:ticket` | Skill (the workflow) | [`skills/ticket/SKILL.md`](skills/ticket/SKILL.md) | You only | Every tool of your session, under your permission prompts |
| `/openedx:research` | Skill (forked) | [`skills/research/SKILL.md`](skills/research/SKILL.md) | You, or step 3 of `ticket` | Runs `tutor-research-agent` in its own context |
| `tutor-research-agent` | Agent, on Sonnet | [`agents/tutor-research-agent.md`](agents/tutor-research-agent.md) | `research` | **Read, Grep, Glob and the code index only**: no edits, no commands, no web; at most 40 turns |
| `codegraph` | Tool server | [`.mcp.json`](.mcp.json) | Claude Code, when the plugin loads | Answers lookups from the code index: search, explore, node, callers |
| `/openedx:project-intelligence` | Skill | [`skills/project-intelligence/SKILL.md`](skills/project-intelligence/SKILL.md) | You, or Claude | Read-only commands; writes `CLAUDE.md` only after your yes |
| `openedx:knowledge` | Skill | [`skills/knowledge/SKILL.md`](skills/knowledge/SKILL.md) | Claude, from the other skills | Reads `.tutor-agent/`; adds an entry only after your yes |

Each skill folder is described in [`skills/README.md`](skills/README.md); the research agent's report format is in its file.
There is no README in `agents/`: Claude Code would load it as an agent.

## Code index

The research agent looks code up in a [codegraph](https://github.com/colbymchenry/codegraph) index first, then confirms with
Read. The plugin starts the codegraph server itself; it indexes the folder Claude Code was started in and keeps the index up
to date while the session runs. Without an index the agent uses Grep and Read, and says so.

Once per workspace:

```bash
npm install -g @colbymchenry/codegraph      # if `codegraph --version` fails
cd <workspace root>                         # the folder you start Claude Code in
cat >> .gitignore <<'EOF'                    # keep these out of the index
.codegraph/
venv/
logs/
.worktrees/
EOF
codegraph init .                            # first index: minutes for plugin repos; ~20 min if edx-platform is inside
```

- The index is local: 242 MB for the trial workspace, and indexing costs no Claude tokens. `codegraph sync` updates it in
  seconds; the server does this by itself.
- Only code inside the workspace root is indexed: usually your own repositories, where changes go. The `edx-platform`
  checkout is often elsewhere; the agent then reads platform code with Grep, which is enough to learn how Open edX behaves.
- Also add to `.gitignore` any copies of a repository the site does not run, such as old worktrees.
- `/openedx:ticket` checks for the index in step 2 and asks before starting a first index.
- codegraph sends anonymous usage statistics unless you run `codegraph telemetry off`.

Measured on two tickets, the index made planning 46% dearer once and 14% cheaper once: no clear saving yet.

## Cost

Measured on ticket #18, planning only (up to the approval stop), main session on Opus 5.5:

| Setup | Cost | Time |
|---|---|---|
| No research agent | $1.70 | 4 min |
| Research agent on Opus | $2.96 | 6 min |
| **Research agent on Sonnet, lean (current)** | **$1.41** | **4 min** |

Whole ticket, measured on the first real one (tutor-contrib-campus #9, example/campus-plugin#25): planning $1.60,
then building, the full suite twice, review and PR text $3.51, in 13 minutes. **About $5 per ticket.** Details in
`experiments/03-research-agent/`, `experiments/04-cheaper-research/` and `experiments/05-codegraph/`. Numbers come from one ticket each.

To spend less: keep tickets small, and start a new session per ticket. Most of the cost is the code Claude reads, paid again on
each later step.

## Where the limits come from

| Limit | Enforced by |
|---|---|
| The research agent cannot edit or run anything | Its `tools` list, checked by Claude Code; the codegraph tools only read the index |
| Only you can start `/openedx:ticket` | `disable-model-invocation: true` |
| No merge, deploy, force push or running-site changes; stops for approval | The skill's instructions only: keep Claude Code's permission prompts on |

## Repository layout

```text
.claude-plugin/plugin.json   the plugin's name and version
.mcp.json                    starts the codegraph server
skills/                      one folder per skill, see skills/README.md
agents/                      the research agent
docs/                        design notes and plans, see docs/README.md
experiments/                 trials of the workflow and their results
```
