# Save Research Reports Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** When a ticket's research ends, keep the agent's report word for word, with the rules, plugin version and model it came from.

**Architecture:** A new script, `research_report.py`, reads the research agents' transcripts that Claude Code already keeps, and writes `research-<n>.md`
files. `stage.py --done research` calls it and refuses to end the stage without a report. `pr_guard.py` protects the files from Claude's edit tools.

**Tech Stack:** Python 3.9 standard library, `unittest`.

**Spec:** `docs/superpowers/specs/2027-01-01-self-improvement-design.md`, part 1

## Global Constraints

- Python 3.9 and 3.14, standard library only. No call to Claude.
- `skills/ticket/SKILL.md` is not changed: it has 4,249 words and must stay under 4,250.
- Tickets that finished research before this version stay valid: `check_task.py` does not ask for a report.
- A skipped research stage needs no report.
- Nothing names a project, a person or private code.
- No version bump here: releases have their own commit.

## Review Focus

- A session that researched two tickets: only reports after this ticket's research started are saved. (Task 1)
- An agent that was stopped, or ended in an API error, leaves no report: it is not saved as one. (Task 1)
- A resumed session, whose transcript holds a copy of the same report: it is saved once. (Task 1)
- A transcript that is gone or has a broken line: no crash, and the fallback is offered. (Task 1)
- `research.md` left from an earlier round: it does not pass for new research. (Task 2)

---

### Task 1: Read and save the reports

**Files:**
- Create: `skills/ticket/research_report.py`
- Test: `skills/ticket/test_research_report.py`

**Interfaces:**
- Consumes: `task_cost.session_path(session_id, workspace) -> str`, `task_cost._time(value) -> datetime | None`.
- Produces:
  - `last_message(path: str) -> dict | None`: `{"text", "model", "claude_code", "at"}` of the last assistant message of a transcript.
  - `collect(folder: str, task: dict, session: str | None) -> list[dict]`: writes the new files and returns their records, oldest first; `[]` when there is none.
  - A record: `{"file", "sha256", "source": "agent" | "session", "model", "claude_code", "plugin_version", "instructions_sha256", "at"}`.

- [ ] **Step 1: Write the failing tests**

The fixture makes a task folder `<tmp>/.tutor-agent/local/tasks/app-1`, sets `CLAUDE_CONFIG_DIR` to a folder in `<tmp>`, and has
`agent(session, name, text, at, kind="openedx:tutor-research-agent", split=False, **message)`, which writes
`projects/x/<session>/subagents/agent-<name>.jsonl` and `.meta.json`, and an empty `projects/x/<session>.jsonl`. Each line is
`{"type": "assistant", "timestamp": at, "version": "2.1.358", "message": {"id", "model": "claude-sonnet-5-6", "content": [...]}}`. `split` writes the
thinking and the text as two lines with one message id, as Claude Code does. `TASK` has
`{"sessions": ["s1"], "stages": {"research": {"started_at": "2026-01-01T10:00:00Z", "session": "s1"}}}`.

```python
def test_a_report_is_saved_word_for_word_with_where_it_came_from(self):
    self.agent("s1", "a", "## Summary\nIt is `é`.\n", "2026-01-01T10:05:00Z", split=True)
    [one] = self.collect()
    self.assertEqual(self.read("research-1.md"), "## Summary\nIt is `é`.\n")
    self.assertEqual(one["sha256"], hashlib.sha256("## Summary\nIt is `é`.\n".encode()).hexdigest())
    self.assertEqual((one["file"], one["source"], one["model"], one["claude_code"], one["at"]),
                     ("research-1.md", "agent", "claude-sonnet-5-6", "2.1.358", "2026-01-01T10:05:00Z"))
    self.assertEqual(one["plugin_version"], json.load(open(os.path.join(ROOT, ".claude-plugin", "plugin.json")))["version"])
    self.assertRegex(one["instructions_sha256"], r"^[0-9a-f]{64}$")

def test_two_reports_of_one_stage_are_both_saved_in_order(self):
    self.agent("s1", "a", "second", "2026-01-01T10:09:00Z")
    self.agent("s1", "b", "first", "2026-01-01T10:05:00Z")
    self.assertEqual([self.read(one["file"]) for one in self.collect()], ["first", "second"])

def test_a_later_round_goes_on_counting_and_overwrites_nothing(self):
    self.write("research-1.md", "old")
    self.agent("s1", "a", "new", "2026-01-01T10:05:00Z")
    self.assertEqual([one["file"] for one in self.collect()], ["research-2.md"])
    self.assertEqual(self.read("research-1.md"), "old")

def test_reports_of_an_earlier_ticket_or_another_agent_are_left_out(self):
    self.agent("s1", "a", "another ticket", "2026-01-01T09:59:59Z")
    self.agent("s1", "b", "tests", "2026-01-01T10:05:00Z", kind="openedx:tutor-test-agent")
    self.assertEqual(self.collect(), [])

def test_every_session_of_the_ticket_is_read_and_a_copied_report_is_saved_once(self):
    self.agent("s1", "a", "same", "2026-01-01T10:05:00Z")
    self.agent("s2", "a", "same", "2026-01-01T10:05:00Z")
    self.agent("s2", "b", "other", "2026-01-01T10:06:00Z")
    self.assertEqual([self.read(one["file"]) for one in self.collect(session="s2")], ["same", "other"])

def test_an_agent_without_a_final_answer_gives_no_report(self):
    self.agent("s1", "a", None, "2026-01-01T10:05:00Z")  # its last message only calls a tool
    self.agent("s1", "b", "API Error", "2026-01-01T10:05:00Z", model="<synthetic>")
    self.assertEqual(self.collect(), [])

def test_a_missing_or_damaged_transcript_does_not_stop_it(self):
    self.assertEqual(self.collect(session="gone"), [])
    self.agent("s1", "a", "kept", "2026-01-01T10:05:00Z")
    self.append_raw("s1", "a", "{broken\n")
    self.assertEqual(len(self.collect(session="gone")), 1)

def test_without_an_agent_the_sessions_own_findings_are_copied_once(self):
    self.write("research.md", "found here")
    [one] = self.collect()
    self.assertEqual((one["source"], one["file"], self.read("research-1.md")), ("session", "research-1.md", "found here"))
    self.assertEqual(self.collect(task={**TASK, "research_reports": [one]}), [])

def test_empty_findings_are_not_a_report(self):
    self.write("research.md", " \n")
    self.assertEqual(self.collect(), [])
```

- [ ] **Step 2: Run them to see them fail**

Run: `cd skills/ticket && python3 -m unittest test_research_report`
Expected: `ModuleNotFoundError: No module named 'research_report'`

- [ ] **Step 3: Implement `last_message` and `collect` in `research_report.py`**

- Sessions: `task["sessions"]`, the stage's `session` and the given one, each once. Workspace: four folders above the task folder, as `stage._cost` does.
- An agent counts when the part of `agentType` after the last `:` is `tutor-research-agent`, and its last message is later than the stage's `started_at`.
- `last_message` joins the text blocks of all lines that have the last message's id. Without text, or with model `<synthetic>`, it returns `None`.
- The same text within one call is saved once. The next number is one above the highest `research-<n>.md` in the folder; files are opened with mode `"x"`,
  UTF-8 and `newline=""`.
- `research.md` is used only when no agent report was found, it has text, and its hash is not in `task["research_reports"]`. Its `at` is now, in the
  format of `stage._now`; `model` and `claude_code` come from `last_message` of the given session, otherwise `None`.
- `plugin_version` and `instructions_sha256` are read from the plugin two folders above the script, and are `None` when unreadable.

- [ ] **Step 4: Run them to see them pass**

Run: `cd skills/ticket && python3 -m unittest test_research_report`
Expected: `Ran 9 tests`, `OK`

- [ ] **Step 5: Commit**

```bash
git add skills/ticket/research_report.py skills/ticket/test_research_report.py
git commit -m "feat(research): read the research agent's report from its transcript"
```

### Task 2: End the stage only with a report, and protect it

**Files:**
- Modify: `skills/ticket/stage.py` (docstring, `NEEDS_START`, `finish`)
- Modify: `skills/ticket/check_task.py` (field list in the docstring, `_types`)
- Modify: `skills/ticket/pr_guard.py:45` (`RECORD`) and the "Not edited" message in `judge`
- Modify: `skills/ticket/research.md`, `docs/workflows/ticket.md` (table of files, and the line on what is not edited)
- Test: `skills/ticket/test_stage.py`, `skills/ticket/test_pr_guard.py`, `skills/ticket/test_check_task.py`

**Interfaces:**
- Consumes: `research_report.collect(folder, task, session) -> list[dict]` from Task 1.
- Produces: `task.json` field `research_reports`, a list of Task 1's records, oldest first. Part 2 reads it.

- [ ] **Step 1: Write the failing tests**

```python
# test_stage.py; REPORT is one record as in Task 1, with "file": "research-1.md"
def test_research_ends_only_with_a_report(self):
    self.run_it("--start", "research", "--session", "s1")
    code, out, task = self.run_it("--done", "research", "--session", "s1")
    self.assertEqual((code, task["stages"]["research"]["status"]), (1, "pending"))
    self.assertIn("research.md", out)
    with open(os.path.join(self.folder, "research.md"), "w") as f:
        f.write("found here")
    code, out, task = self.run_it("--done", "research", "--session", "s1")
    self.assertEqual((code, task["stages"]["research"]["status"]), (0, "done"), out)
    self.assertEqual([one["source"] for one in task["research_reports"]], ["session"])
    self.run_it("--start", "research", "--session", "s1")  # a second round needs new findings
    self.assertEqual(self.run_it("--done", "research", "--session", "s1")[0], 1)

def test_reports_of_every_round_stay_on_record(self):
    for name in ("research-1.md", "research-2.md"):
        self.run_it("--start", "research")
        with mock.patch.object(stage.research_report, "collect", return_value=[{**REPORT, "file": name}]):
            _, _, task = self.run_it("--done", "research")
    self.assertEqual([one["file"] for one in task["research_reports"]], ["research-1.md", "research-2.md"])
```

- Add `"research"` to the names in `test_a_checked_stage_cannot_be_done_without_having_started`.
- `test_pr_guard.py`, `test_what_the_scripts_record_is_not_edited_by_hand`: `research-1.md` joins the refused files, `research.md` the allowed ones.
- `test_check_task.py`: `_types({"research_reports": "x"})` gives `task.json: research_reports must be a list of objects`; a task with research done and no
  `research_reports` gives no new problem for `build`.

- [ ] **Step 2: Run them to see them fail**

Run: `cd skills/ticket && python3 -m unittest test_stage test_check_task test_pr_guard.<class of the edited test>`
Expected: failures in the new and changed tests only

- [ ] **Step 3: Implement**

- `NEEDS_START` also has `research`: without a start time, another ticket's report could be taken.
- In `finish`, for `research`, call `collect` before anything is saved. With `[]`, return
  `["no research report was found: run openedx:research, or, when it cannot run, write what you found to research.md in the task folder"]`.
  Otherwise add `research_reports`, old and new together, to `change`.
- `RECORD`: `research-\d+\.md$` joins the names. The message adds ``stage.py for research-<n>.md``.
- `research.md` of the plugin, as a new last section:

      ## The saved report

      Ending the stage saves the agent's report by itself. Only when the agent could not run, write your findings, with their `path:line`, to `research.md`
      in the task folder first.

- [ ] **Step 4: Run every test, in parallel**

```bash
cd skills/ticket && for m in test_*.py; do (python3 -m unittest "${m%.py}" >"$TMPDIR/$m.log" 2>&1; echo "$m exit $?") & done; wait
python3 ../dashboard/test_serve.py & python3 ../e2e/test_run.py & node --test ../e2e/test_browser.cjs & wait
```
Expected: every module `exit 0`, and the last three pass

- [ ] **Step 5: Try it on a real transcript, read only**

Call `collect` with a new, empty task folder and a real session id that ran the research agent. Expected: the file equals the agent's last message. Delete only that new folder.

- [ ] **Step 6: Commit, push and open a draft pull request**

```bash
git add skills/ticket docs/workflows/ticket.md
git commit -m "feat(ticket): keep the research report, and the rules it followed"
```
