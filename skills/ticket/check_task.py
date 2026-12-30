"""Check a ticket's task folder before a step of /openedx:ticket. Standard library only.

    python3 check_task.py <task-folder> build   # before step 4: may code be written?
    python3 check_task.py <task-folder> pr      # before step 7: may the draft PR be opened?

Exit 0 when nothing is wrong; otherwise exit 1 and print one problem per line.

task.json
    ticket         the issue URL
    risk           low | medium | high | critical
    highest_risk   the highest it has been, kept by save_task.py. From high or critical, a lower one needs the developer's approval
    author_association  who wrote the ticket: GitHub's value (OWNER, MEMBER, COLLABORATOR, CONTRIBUTOR, NONE, ...), or
                   DEVELOPER when the developer typed the ticket in. Anyone not in TRUSTED needs the developer's approval
    fork           true or false, always there: true when the repository is somebody else's, so the pull request comes from a fork: the plan then needs
                   approval at every risk, and a push needs publish_approval
    publish_approval  {"head": "<commit>", "target": "<owner>/<repo>", "fork": "<login>/<repo>", "at": "<time>"}: the
                   developer's yes to push that commit to that fork, and to open the pull request in target
    state          one of STATES; nothing may go on in one of STOPPED
    plan_version   integer, the "Plan version: N" line of plan.md
    requirements   ["REQ-01", ...], the REQ ids in plan.md, at least one
    stages         {name: {"status": "done" | "skipped" | "pending", "reason": "...", "started_at": "...",
                   "finished_at": "...", "session": "<the one it started in>"}}, written by stage.py;
                   before a PR, FINISHED_FOR_PR must be done; only e2e may be
                   skipped, when its result is not PASS. The build needs research done, or skipped with a reason; stage.py then
                   saves its "head", the commit the build started from: after it only documents and tests may change
    approvals      [{"plan_version": N, "risk": "<risk when approved>", "plan_sha256": "<sha256 of plan.md>",
                     "reporter_answer": "<comment URL, or 'skipped by developer: why'>" (high risk only),
                     "session_approval": "approved" | "pending" | "rejected", "at": "<time>"}]
    waivers        [{"check": "<requirement or check id>", "plan_version": N, "reason": "..."}], what the developer waived;
                   a waiver counts only for its plan version
    worktree       optional {"path", "branch", "base", "head", "commits"}: base is the commit the run started from, head
                   the commit saved at the last step, commits the ones this run made
    commands       {"unit_tests" | "lint": {"run": "<the repository's own command, for the whole suite>", "source": "<file>:<line> of its CI, or
                   why there is none"}}. `run` is one command, or a list. A PASS of that check must rest on a run of each. At its end, `<changed files>`,
                   or `<changed .py files>` for some kinds, stands for them
    comment_approvals  for somebody else's project, [{"sha256": "<of the file with the comment's text>", "at": "<time>"}], what the developer approved
    sessions       optional [session id], the Claude Code sessions that worked on the ticket (ladder.py)
    cost           optional {"<stage>": <task_cost.py output for that stage>}
    pr             optional, the draft PR's URL

plan.md
    Starts with "Plan version: N", and before a build it has a section "Memory consulted": either "None", with the reason, or a
    table with a row for each note opened: note, verification (one of OUTCOMES), evidence, effect on the plan. Only its form is
    checked, not whether the verification is right. A build that started after its plan did is not stopped for it.
    The same goes for the section "Not checked": "None" and why, or a row for each fact nobody could look up: id (U-01), fact, why,
    and whether the plan rests on it: "yes", which needs a waiver for that id, or "no: <why not>".

verification.json
    plan_version   the plan version the results are for
    head           the worktree's commit the checks ran on: results of an older commit do not count
    requirements   [{"id": "REQ-01", "result": RESULT, "evidence": "...", "reason": "..."}]
    checks         [{"id": "unit_tests", "result": RESULT, "evidence": "...", "reason": "..."}], REQUIRED_CHECKS at least.
                   A passed review also has "head", the commit it reviewed. When tests failed before the change too, and
                   nothing else fails, unit_tests is PASS with "failed_before": ["<test>", ...] and "baseline": the
                   commit they were seen to fail on, which must be worktree.base
    What a PASS rests on, in the same entry; evidence.py makes the runs, and holds them against the commit:
        run            the id of a run on `head`, or for a check a list of them. For e2e, and a requirement without a test, it may be an attached log
        test           a requirement's test, "<path in the repository>::<name>", which passed in `run`; or no_test, why there is none
        baseline_run   the run in which that test failed on worktree.base, with only test files added; also for failed_before
        baseline_note  why the test passes, or cannot run, without the change. At least one requirement needs a real failure there,
                       or a waiver for "baseline"
        not_end_to_end only for e2e: {"<requirement>": "why a user cannot see it"}. The log names every other requirement
    A requirement of a change to documents only needs just its evidence. The review's findings are in review.json (evidence.py).
    A requirement or required check that is not PASS needs a waiver, with a reason of three words or more. Another check needs one when it is BLOCKED or NOT_RUN.
    When the commits change a Django model or a migration, the check "migrations" is required too, and a migration needs risk high.
    A FAIL cannot be waived. When the commits change only .md and .rst files, unit_tests and e2e may be NOT_APPLICABLE
    without a waiver: this script looks at the files itself.
"""

import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evidence  # noqa: E402

STATES = {"NEW", "UNDERSTANDING", "PROJECT_ANALYSIS", "RESEARCHING", "PLANNING", "AWAITING_APPROVAL",
          "READY_TO_BUILD", "IMPLEMENTING", "VERIFYING", "REVIEWING", "PR_READY", "COMPLETED", "BLOCKED",
          "FAILED", "CANCELLED"}
RISK_ORDER = ("low", "medium", "high", "critical")
RISKS = set(RISK_ORDER)
RESULTS = {"PASS", "FAIL", "NOT_APPLICABLE", "BLOCKED", "NOT_RUN"}
STAGES = {"build", "pr"}
REQUIRED_CHECKS = ("unit_tests", "lint", "review", "e2e")
NOT_FOR_DOCS = ("unit_tests", "e2e")
STOPPED = {"AWAITING_APPROVAL", "BLOCKED", "FAILED", "CANCELLED"}
FINISHED_FOR_PR = ("build", "check", "e2e")
OUTCOMES = {"confirmed", "outdated", "contradicted", "unverified", "not applicable"}
MIGRATION = re.compile(r"(^|/)migrations/\d\w*\.py$")
MODEL = re.compile(r"(^|/)models(\.py|/.*\.py)$")
TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR", "DEVELOPER"}


def _of_tests(name):
    """Is it in a folder of tests? A migration's own name may end in `_test.py`."""
    return bool(evidence.TEST_FILE.search(os.path.dirname(name) + "/"))


def foreign(task):
    """Somebody else's project: nothing is published without the developer's yes."""
    return bool(task.get("fork"))


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _list_of_dicts(value):
    return isinstance(value, list) and all(isinstance(v, dict) for v in value)


def _types(task):
    """Wrong types, reported once; the checks below rely on these."""
    out = []
    for name in ("risk", "state", "author_association"):
        if not isinstance(task.get(name, ""), str):
            out.append(f"task.json: {name} must be text")
    if not isinstance(task.get("fork", False), bool):
        out.append("task.json: fork must be true or false")
    if not isinstance(task.get("publish_approval", {}), dict):
        out.append("task.json: publish_approval must be an object")
    for name in ("approvals", "waivers", "comment_approvals"):
        if not _list_of_dicts(task.get(name, [])):
            out.append(f"task.json: {name} must be a list of objects")
        elif name == "waivers" and not all(isinstance(w.get("check", ""), str) for w in task.get(name, [])):
            out.append("task.json: a waiver's check must be one id")
    commands = task.get("commands", {})
    if not isinstance(commands, dict) or not all(isinstance(v, dict) and isinstance(v.get("run", ""), (str, list)) and
                                                all(isinstance(one, str) for one in v.get("run", "")) for v in commands.values()):
        out.append('task.json: commands must be {"unit_tests" or "lint": {"run": "...", "source": "..."}}')
    reqs = task.get("requirements", [])
    if not (isinstance(reqs, list) and all(isinstance(r, str) for r in reqs)):
        out.append("task.json: requirements must be a list of ids such as \"REQ-01\"")
    stages = task.get("stages", {})
    if not (isinstance(stages, dict) and all(isinstance(v, dict) for v in stages.values())):
        out.append("task.json: stages must be an object of objects")
    wt = task.get("worktree", {})
    if not isinstance(wt, dict):
        out.append("task.json: worktree must be an object")
    elif not all(isinstance(wt.get(k, ""), str) for k in ("path", "branch", "base", "head")) or \
            not (isinstance(wt.get("commits", []), list) and all(isinstance(c, str) for c in wt.get("commits", []))):
        out.append("task.json: worktree path, branch, base and head must be text, and commits a list of commits")
    return out


def _plan_problems(task, plan):
    out = []
    m = re.search(r"^Plan version:\s*(\d+)", plan, re.M)
    if not m:
        out.append("plan.md: no 'Plan version: N' line")
    elif int(m.group(1)) != task.get("plan_version"):
        out.append(f"plan.md says plan version {m.group(1)}, task.json says {task.get('plan_version')}")
    in_plan, in_task = set(re.findall(r"\bREQ-\d+\b", plan)), set(task.get("requirements") or [])
    for rid in sorted(in_plan - in_task):
        out.append(f"plan.md has {rid}, which task.json requirements does not list")
    for rid in sorted(in_task - in_plan):
        out.append(f"task.json lists {rid}, which plan.md does not have")
    return out


def _table(plan, title, each):
    """The rows of a section that holds a table, or None and why; and what is wrong with its form."""
    found = re.search(r"^(?:#{1,6}[ \t]+|\*\*)" + title + r"\b[:* \t]*(.*?)(?=^#{1,6}[ \t]|^\*\*(?!None)|\Z)",
                      plan.replace("\r\n", "\n"), re.M | re.S | re.I)
    if not found:
        return [], [f"plan.md: no '{title}' section: name each {each}, or write None and why"]
    body = found.group(1).strip()
    rows = [[cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
            for line in body.splitlines() if line.strip().startswith("|")]
    if not rows:
        if re.match(r"None\b\W*\w", body, re.I):
            return [], []
        return [], [f"plan.md: {title} needs a table with each {each}, or None and the reason"]
    if len(rows) < 3 or not all(re.fullmatch(r":?-+:?", cell) for cell in rows[1]):
        return [], [f"plan.md: the {title} table needs a header, a line of dashes and a row for each {each}"]
    return rows[2:], []


def _unknown_problems(task, plan):
    """What nobody could look up. The plan may rest on such a fact only when the developer accepts that."""
    rows, out = _table(plan, "Not checked", "fact you could not look up")
    waived, seen = evidence._waived(task), set()
    for row in rows:
        name = row[0] if row and row[0] else "a fact without an id"
        rests = re.match(r"(yes|no)\b\W*(.*)", row[3].strip("*_` "), re.I) if len(row) == 4 and all(row) else None
        if not rests or not re.fullmatch(r"U-\d+", name):
            out.append(f"plan.md: Not checked, {name}: fill in id (U-01), fact, why it is not looked up, and yes or no: whether the plan rests on it")
        elif name in seen:
            out.append(f"plan.md: Not checked has {name} twice")
        elif rests.group(1).lower() == "no" and not rests.group(2):
            out.append(f"plan.md: Not checked, {name}: say why the plan does not rest on it")
        elif rests.group(1).lower() == "yes" and name not in waived:
            out.append(f"the plan rests on {name}, which nobody checked ({row[1]}): look it up, or ask the developer, who may waive {name}")
        seen.add(name)
    return out


def _research_problems(task):
    status = ((task.get("stages") or {}).get("research") or {}).get("status")
    if status in ("done", "skipped"):
        return []
    return [f"stage research is {status or 'not recorded'}: finish it before any code"]


def _memory_problems(plan):
    """The section that says which of the team's notes were used. Its form only."""
    rows, out = _table(plan, "Memory consulted", "note you opened")
    for row in rows:
        name = row[0] if row and row[0] else "a note without a name"
        if len(row) != 4 or not all(row):
            out.append(f"plan.md: Memory consulted, {name}: fill in note, verification, evidence and effect on the plan")
        elif row[1].strip("*_` ").lower() not in OUTCOMES:
            out.append(f"plan.md: Memory consulted, {name}: verification {row[1]!r} is not one of {', '.join(sorted(OUTCOMES))}")
    return out


def _build_started(task):
    """Did the build start after the plan did? Then its plan was accepted, perhaps before this section was asked for."""
    stages = task.get("stages") or {}
    build, plan = stages.get("build") or {}, stages.get("plan") or {}
    began = str(build.get("started_at") or "")
    return bool(began or build.get("status") == "done") and (not began or began >= str(plan.get("started_at") or ""))


def _approval_problems(task, plan, why, needs_reporter):
    version, risk = task.get("plan_version"), task.get("risk")
    current = [a for a in task.get("approvals") or [] if a.get("plan_version") == version]
    if not current:
        return [f"{why}: no approval for plan version {version}"]
    a, out = current[-1], []
    if a.get("risk") != risk:
        out.append(f"{why}: plan version {version} was approved at risk {a.get('risk')!r}; approve it again at {risk}")
    if plan is not None and a.get("plan_sha256") != sha256(plan):
        out.append(f"{why}: plan.md changed since plan version {version} was approved; raise the version and ask again")
    if needs_reporter and not a.get("reporter_answer"):
        out.append(f"{why}: plan version {version} has no reporter answer on the ticket")
    if a.get("session_approval") != "approved":
        out.append(f"{why}: plan version {version} is not approved in the session")
    return out


def _repo_problems(task, repo, stage):
    wt = task.get("worktree") or {}
    saved = wt.get("head")
    if not saved or repo is None:
        return []
    if repo.get("error"):
        return [f"worktree at {wt.get('path')} is missing or not a git repository ({repo['error']})"]
    out, new = [], repo.get("new_commits")
    if repo.get("head") != saved:
        if new is None:
            out.append(f"worktree HEAD {str(repo.get('head'))[:12]} is not after the saved {saved[:12]}: "
                       "history was rewritten or reset; reconcile first")
    # Every commit since the start, not only since the saved head: the run may have committed on top of someone else's.
    commits = repo.get("all_commits")
    outside = [c for c in (commits if commits is not None else new or []) if c not in (wt.get("commits") or [])]
    if outside:
        out.append("commits made outside the run: " + ", ".join(c[:12] for c in outside)
                   + "; show them to the developer before going on")
    if repo.get("base_error"):
        out.append(f"worktree.base {wt.get('base')!r} is not a commit before HEAD: record the commit the run started from")
    if stage == "pr" and repo.get("dirty"):
        out.append("the worktree has uncommitted changes; commit or explain them before the PR")
    return out


def _publish_problems(task, repo):
    """In someone else's project a push is public, so the developer approves the exact commit."""
    given = task.get("publish_approval") or {}
    head = (repo or {}).get("head") or (task.get("worktree") or {}).get("head")
    if not all(isinstance(given.get(key), str) and given[key] for key in ("head", "target", "fork")):
        return ["publishing is not approved (head, target and fork): show the pull request's text and diff, and ask the developer"]
    if given["head"] != head:
        return [f"publishing was approved for commit {str(given['head'])[:12]}, the worktree is at {str(head)[:12]}: ask again"]
    return []


def _task_problems(task, plan, repo, stage):
    out = _types(task)
    if out:
        return out
    risk = task.get("risk")
    if "fork" not in task:
        out.append("task.json: fork is missing, so nothing shows whether you may push there: look, and save true or false")
    if stage == "pr" and foreign(task):
        out += _publish_problems(task, repo)
    if risk not in RISKS:
        out.append(f"task.json: risk {risk!r} is not one of {sorted(RISKS)}")
    if task.get("state") not in STATES:
        out.append(f"task.json: state {task.get('state')!r} is not a known state")
    elif task["state"] in STOPPED:
        out.append(f"state is {task['state']}: the ticket is waiting or stopped, so nothing goes on until that is settled")
    if not task.get("requirements"):
        out.append("task.json: no requirements, so nothing can be proven")
    version = task.get("plan_version")
    if not isinstance(version, int) or isinstance(version, bool):
        out.append("task.json: plan_version must be a whole number")
    for name, st in (task.get("stages") or {}).items():
        if st.get("status") == "skipped" and not st.get("reason"):
            out.append(f"task.json: stage {name} was skipped without a reason")
    if stage == "pr":
        for name in FINISHED_FOR_PR:
            status = (task.get("stages") or {}).get(name, {}).get("status")
            if status == "skipped" and name != "e2e":
                out.append(f"stage {name} was skipped: a pull request needs it. What could not run is a result, with a waiver")
            elif status not in ("done", "skipped"):
                out.append(f"stage {name} is {status or 'not recorded'}: finish it before the PR")
        if not (task.get("worktree") or {}).get("base"):
            out.append("task.json: worktree.base is missing, so commits made outside the run cannot be found")
    if plan is not None:
        out += _plan_problems(task, plan)
        if stage == "build" and not _build_started(task):
            out += _research_problems(task) + _unknown_problems(task, plan) + _memory_problems(plan)
    code = (repo or {}).get("unresearched") or []
    if stage == "pr" and code:
        out.append(f"research was skipped, and {code[0]} changed after that: only documents and tests may. Research the change, then "
                   "check the code against the report")
    out += _repo_problems(task, repo, stage)
    moves = [name for name in (repo or {}).get("files") or [] if MIGRATION.search(name) and not _of_tests(name)]
    if stage == "pr" and moves and risk in ("low", "medium"):
        out.append(f"{moves[0]} is a migration, which is high risk, and the ticket says {risk}: raise the risk and the plan version, and get it approved")
    if risk == "critical":
        out.append("risk is critical: the critical operation is not run automatically; prepare a proposal for people")
    elif risk == "high":
        out += _approval_problems(task, plan, "high risk", True)
    elif task.get("highest_risk") in ("high", "critical"):
        out += _approval_problems(task, plan, f"risk lowered from {task['highest_risk']}", False)
    elif foreign(task):
        out += _approval_problems(task, plan, "someone else's project", False)
    elif not task.get("author_association"):
        out.append("task.json: author_association is missing, so nothing shows who wrote the ticket")
    elif task["author_association"].upper() not in TRUSTED:
        out += _approval_problems(task, plan, "ticket from someone outside the project", False)
    return out


def _result_problems(kind, entry, waived, docs_only=False):
    rid, result = entry.get("id"), entry.get("result")
    if not isinstance(rid, str):
        return [f"verification.json: a {kind} has no text id"]
    if result not in tuple(RESULTS):
        return [f"verification.json: {kind} {rid} has result {result!r}, not one of {sorted(RESULTS)}"]
    if result == "FAIL":
        return [f"{kind} {rid} FAILED"]
    required = kind == "requirement" or rid in REQUIRED_CHECKS
    if docs_only and kind == "check" and rid in NOT_FOR_DOCS and result == "NOT_APPLICABLE":
        required = False
    if rid not in waived and (result in ("BLOCKED", "NOT_RUN") or (required and result != "PASS")):
        return [f"{kind} {rid} is {result}: it must pass before a PR, or the developer waives it"]
    if result in ("BLOCKED", "NOT_APPLICABLE") and not entry.get("reason"):
        return [f"{kind} {rid} is {result} without a reason"]
    if result == "PASS" and not evidence.says(entry.get("evidence")):
        return [f"{kind} {rid} is PASS without evidence that says what was seen"]
    return []


def _baseline_problems(entry, base):
    """Tests that failed before the change are named, and were seen to fail on the commit the run started from."""
    if "failed_before" not in entry:
        return []
    names = entry["failed_before"]
    if not (isinstance(names, list) and names and all(isinstance(name, str) and name for name in names)):
        return [f"check {entry.get('id')}: failed_before must name the tests that failed before the change"]
    if not base or entry.get("baseline") != base:
        return [f"check {entry.get('id')}: failed_before needs baseline, the commit worktree.base they failed on"]
    return []


def _verification_problems(task, v, repo):
    out = []
    for name in ("requirements", "checks"):
        if not _list_of_dicts(v.get(name, [])):
            out.append(f"verification.json: {name} must be a list of objects")
    if out:
        return out
    if v.get("plan_version") != task.get("plan_version"):
        out.append(f"verification.json is for plan version {v.get('plan_version')}, "
                   f"the plan is version {task.get('plan_version')}: check again")
    head = (repo or {}).get("head") or (task.get("worktree") or {}).get("head")
    if not head:
        out.append("task.json: worktree.head is missing, so nothing shows which commit the results are for")
    elif v.get("head") != head:
        out.append(f"verification.json is for commit {str(v.get('head'))[:12]}, the worktree is at {head[:12]}: "
                   "run the checks and e2e again")
    waived = evidence._waived(task)
    for w in task.get("waivers") or []:
        if w.get("plan_version") == task.get("plan_version") and not evidence.says(w.get("reason"), 3):
            out.append(f"the waiver for {w.get('check')} has no reason that says why (reason: {w.get('reason')!r})")
    wanted = set(task.get("requirements") or [])
    found = {r.get("id") for r in v.get("requirements") or [] if isinstance(r.get("id"), str)}
    for rid in sorted(wanted - found):
        out.append(f"requirement {rid} has no result in verification.json")
    for rid in sorted(found - wanted):
        out.append(f"verification.json has {rid}, which is not a requirement in task.json")
    checks = {c.get("id") for c in v.get("checks") or [] if isinstance(c.get("id"), str)}
    for cid in REQUIRED_CHECKS:
        if cid not in checks:
            out.append(f"check {cid} has no result in verification.json")
    data = [name for name in (repo or {}).get("files") or []
            if (MODEL.search(name) or MIGRATION.search(name)) and not _of_tests(name)]
    if data and "migrations" not in checks:
        out.append(f"check migrations has no result in verification.json, and {data[0]} changed")
    e2e = next((c.get("result") for c in v.get("checks") or [] if c.get("id") == "e2e"), None)
    if e2e == "PASS" and ((task.get("stages") or {}).get("e2e") or {}).get("status") == "skipped":
        out.append("check e2e is PASS, and its stage was skipped")
    for r in v.get("requirements") or []:
        out += _result_problems("requirement", r, waived)
    for c in v.get("checks") or []:
        out += _result_problems("check", c, waived, bool((repo or {}).get("docs_only")))
        out += _baseline_problems(c, (task.get("worktree") or {}).get("base"))
        if c.get("id") == "review" and c.get("result") == "PASS" and head and c.get("head") != head:
            out.append(f"check review is for commit {str(c.get('head'))[:12]}, the worktree is at {head[:12]}: "
                       "review the changes made since")
    return out


def problems(task, verification, stage, plan=None, repo=None):
    """Everything that stops `stage` ("build" or "pr"); an empty list means go on.
    `plan` is the text of plan.md; `repo` is {"head", "new_commits" (None if HEAD is not after the saved head),
    "all_commits" (since worktree.base, optional), "base_error", "dirty", "docs_only", "files" (what the change touches, optional)} or {"error"} for the worktree. Either left out is not checked."""
    if stage not in STAGES:
        return [f"unknown stage {stage!r}: use build or pr"]
    out = _task_problems(task, plan, repo, stage)
    if stage == "pr":
        if verification is None:
            out.append("verification.json: missing, so nothing is proven")
        elif not _types(task):
            out += _verification_problems(task, verification, repo)
    return out


def _load(folder, name):
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return None, f"{name}: missing"
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None, f"{name}: not valid JSON"
    if not isinstance(data, dict):
        return None, f"{name}: not a JSON object"
    return data, None


def _git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def _own_files(path, start, head):
    """The files that commits of this branch changed since `start`, and that still differ: not what a merge brought in."""
    names = _git(path, "diff", "--no-renames", "--name-only", "-z", start, head)[1].split("\0")
    log = _git(path, "log", "--first-parent", "--no-merges", "--no-renames", "--name-only", "--format=", "-z", f"{start}..{head}")[1]
    return sorted({name.strip("\n") for name in log.split("\0")} & set(names) - {""})


def _repo(task):
    wt = task.get("worktree")
    if not isinstance(wt, dict) or not isinstance(wt.get("head"), str) or not wt.get("head"):
        return None
    path = wt.get("path")
    if not isinstance(path, str) or not os.path.isdir(path):
        return {"error": "folder not found"}
    try:
        code, head = _git(path, "rev-parse", "HEAD")
        if code != 0 or not head:
            return {"error": "git cannot read HEAD"}
        saved = wt["head"]
        new = None
        if _git(path, "merge-base", "--is-ancestor", saved, head)[0] == 0:
            new = _git(path, "rev-list", "--reverse", f"{saved}..{head}")[1].split()
        research = (task.get("stages") or {}).get("research") or {}
        began = research.get("head") if research.get("status") == "skipped" else None
        unresearched = []
        if isinstance(began, str) and began:
            unresearched = [name for name in _own_files(path, began, head)
                            if not name.lower().endswith((".md", ".rst")) and not evidence.TEST_FILE.search(name)]
        every, base, docs_only, own = None, wt.get("base"), False, []
        if isinstance(base, str) and base and _git(path, "merge-base", "--is-ancestor", base, head)[0] == 0:
            # First parents only: merging the base branch brings in its commits, which are nobody's work here.
            every = _git(path, "rev-list", "--first-parent", "--reverse", f"{base}..{head}")[1].split()
            # Without renames, code that became a document still shows as removed code.
            code, names = _git(path, "diff", "--no-renames", "--name-only", "-z", base, head)
            files = [name for name in names.split("\0") if name]
            own = _own_files(path, base, head)
            docs_only = code == 0 and bool(files) and all(name.lower().endswith((".md", ".rst")) for name in files)
        # Without looking inside submodules: Git would run commands that their own settings name.
        dirty = bool(_git(path, "status", "--porcelain", "--ignore-submodules=dirty")[1])
    except OSError as e:
        return {"error": f"git did not run: {e}"}
    return {"head": head, "new_commits": new, "all_commits": every, "base_error": bool(base) and every is None,
            "dirty": dirty, "docs_only": docs_only, "files": own, "unresearched": unresearched}


def check(folder, stage):
    """Everything that stops `stage` for the ticket in this folder; an empty list means go on."""
    task, err = _load(folder, "task.json")
    if err:
        return [err]
    found = []
    verification, verr = _load(folder, "verification.json")
    broken = verr and not verr.endswith("missing")
    if broken:
        found.append(verr)
    plan = None
    try:
        with open(os.path.join(folder, "plan.md"), encoding="utf-8", newline="") as f:
            plan = f.read()
    except OSError:
        found.append("plan.md: missing")
    except UnicodeDecodeError:
        found.append("plan.md: not UTF-8 text")
    repo = _repo(task)
    result = problems(task, verification, stage, plan=plan, repo=repo)
    if stage == "pr" and verification is not None and repo and not repo.get("error") and repo.get("all_commits") is not None \
            and not _types(task) and all(_list_of_dicts(verification.get(name, [])) for name in ("requirements", "checks")):
        try:
            result += evidence.problems(folder, task, verification, repo["docs_only"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            result.append(f"the evidence cannot be read ({type(error).__name__}: {error}): show it to the developer")
    return found + [p for p in result if not (broken and p.startswith("verification.json: missing"))]


def main(argv):
    if len(argv) != 3:
        print("usage: check_task.py <task-folder> build|pr")
        return 1
    found = check(argv[1], argv[2])
    for p in found:
        print(p)
    if not found:
        print(f"ok: {argv[2]} may go on")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
