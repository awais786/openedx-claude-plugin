# What the research must settle

Read this before you start the research of a ticket or of a review's fixes. The research agent reads local files only: what it cannot see, you get first.

## Minimum evidence before a plan

Do not present or approve an implementation plan until research cites at least one relevant production code file and one relevant test file, and the main session checks those references. The plan names a test that distinguishes current behavior from required behavior. If no relevant test exists, say so and name the closest test convention. If relevant production code cannot be found, stop with a blocking question instead of guessing a design from ticket text or memory.

## The old behaviour

When the ticket restores, ports or replaces something ("as before", "the old site did", "no longer works since the upgrade"), its old code is the first thing
to read, before any design:

1. **Find it:** a checkout, or a branch or tag of the fork: `git log -S'<name>'`, `git show <branch>:<path>`, or
   `gh api "repos/<owner>/<repo>/contents/<path>?ref=<branch>"`. A search on GitHub covers only the default branch, so finding nothing there proves nothing.
2. **Give it to the agent:** the path, or the text itself when it is not in a local folder.
3. **Compare in the plan:** what the old code did, with its place, and each point where the change does more, less or something else. The developer
   approves those differences knowingly.

If you have no access to it, say so and ask the developer for it. The ticket's own words about it are a claim, not evidence.

## Outcomes

Take the report's "Outcomes" table into the plan. For each row marked "worse", change the design so that it does not happen, or ask the developer before
the plan is approved: say who loses what. A step that staff must remember to do by hand does not settle it. Prefer the simplest design that leaves such
cases alone. Each row that stays gets a test.

## Not checked

Take the report's "Not checked" list, and look up each item yourself: the history, another branch, a setting, the upstream code. What is left goes in the plan,
under `## Not checked`, or `None.` and why:

    | Id | Fact | Why it is not looked up | The plan rests on it |
    |---|---|---|---|
    | U-01 | What the old site did for paid courses | No access to its code | yes |
    | U-02 | The live site's exact version | No access | no: both versions have this field |

It is `yes` when another answer would change the design, a requirement or the risk. The checker then starts no build. Ask the developer: they give
the answer, or accept the risk with a waiver for that id, which the pull request names.

## Skipping it

Research is skipped only when the change is to documents or tests. The checker looks at the commits made after the skip, and refuses the push when
other files changed.
