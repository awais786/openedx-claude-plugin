"""Check a ticket's task folder before a step of /openedx:ticket. Standard library only.

    python3 check_task.py <task-folder> build   # before step 4: may code be written?
    python3 check_task.py <task-folder> pr      # before step 7: may the draft PR be opened?

Exit 0 when nothing is wrong; otherwise exit 1 and print one problem per line.

task.json
    ticket         the issue URL
    risk           low | medium | high | critical
    state          one of STATES
    plan_version   integer, the "Plan version: N" of plan.md
    requirements   ["REQ-01", ...], the ids in plan.md
    stages         optional {name: {"status": "done" | "skipped" | "pending", "reason": "..."}}
    approvals      [{"plan_version": N, "reporter_answer": "<comment URL, or 'skipped by developer: why'>",
                     "session_approval": "approved" | "pending" | "rejected", "at": "<time>"}]
    waivers        [{"check": "<requirement or check id>", "reason": "..."}], NOT_RUN results the developer waived
    worktree       optional {"path", "branch", "base", "head"}: head is the commit saved at the last step
    index          optional, the /openedx:index report: {"status": "ready" | "missing" | "none", "files": N,
                   "synced_at": "<time>", "missing": [...]}
    cost           optional {"<stage>": <task_cost.py output for that stage>}

verification.json
    requirements   [{"id": "REQ-01", "result": RESULT, "evidence": "...", "reason": "..."}]
    checks         [{"id": "unit_tests", "result": RESULT, "evidence": "...", "reason": "..."}]
"""

import json
import os
import subprocess
import sys

STATES = {"NEW", "UNDERSTANDING", "PROJECT_ANALYSIS", "RESEARCHING", "PLANNING", "AWAITING_APPROVAL",
          "READY_TO_BUILD", "IMPLEMENTING", "VERIFYING", "REVIEWING", "PR_READY", "COMPLETED", "BLOCKED",
          "FAILED", "CANCELLED"}
RISKS = {"low", "medium", "high", "critical"}
RESULTS = {"PASS", "FAIL", "NOT_APPLICABLE", "BLOCKED", "NOT_RUN"}
STAGES = {"build", "pr"}
INDEX = {"ready", "missing", "none"}


def _task_problems(task, head):
    out = []
    risk = task.get("risk")
    if risk not in RISKS:
        out.append(f"task.json: risk {risk!r} is not one of {sorted(RISKS)}")
    if task.get("state") not in STATES:
        out.append(f"task.json: state {task.get('state')!r} is not a known state")
    version = task.get("plan_version")
    if not isinstance(version, int) or isinstance(version, bool):
        out.append("task.json: plan_version must be a whole number")
    for name, stage in (task.get("stages") or {}).items():
        if isinstance(stage, dict) and stage.get("status") == "skipped" and not stage.get("reason"):
            out.append(f"task.json: stage {name} was skipped without a reason")
    index = task.get("index")
    if index is not None and (not isinstance(index, dict) or index.get("status") not in INDEX):
        out.append(f"task.json: index status must be one of {sorted(INDEX)}")
    saved = (task.get("worktree") or {}).get("head")
    if saved and head and saved != head:
        out.append(f"worktree HEAD is {head[:12]}, but the task saved {saved[:12]}: reconcile the changes first")

    if risk == "critical":
        out.append("risk is critical: the critical operation is not run automatically; prepare a proposal for people")
    elif risk == "high":
        current = [a for a in task.get("approvals") or [] if a.get("plan_version") == version]
        if not current:
            out.append(f"high risk: no approval for plan version {version}")
        else:
            a = current[-1]
            if not a.get("reporter_answer"):
                out.append(f"high risk: plan version {version} has no reporter answer on the ticket")
            if a.get("session_approval") != "approved":
                out.append(f"high risk: plan version {version} is not approved in the session")
    return out


def _result_problems(kind, entry, waived):
    rid, result = entry.get("id", "?"), entry.get("result")
    if result not in RESULTS:
        return [f"verification.json: {kind} {rid} has result {result!r}, not one of {sorted(RESULTS)}"]
    if result == "FAIL":
        return [f"{kind} {rid} FAILED"]
    if result == "NOT_RUN" and rid not in waived:
        return [f"{kind} {rid} was not run, and no waiver is recorded"]
    if result in ("BLOCKED", "NOT_APPLICABLE") and not entry.get("reason"):
        return [f"{kind} {rid} is {result} without a reason"]
    if result == "PASS" and not entry.get("evidence"):
        return [f"{kind} {rid} is PASS without evidence"]
    return []


def problems(task, verification, stage, head=None):
    """Everything that stops `stage` ("build" or "pr"); an empty list means go on.
    `head` is the worktree's current commit, compared with task["worktree"]["head"]."""
    if stage not in STAGES:
        return [f"unknown stage {stage!r}: use build or pr"]
    out = _task_problems(task, head)
    if stage == "pr":
        if verification is None:
            return out + ["verification.json: missing, so nothing is proven"]
        waived = {w.get("check") for w in task.get("waivers") or [] if w.get("reason")}
        results = {r.get("id") for r in verification.get("requirements") or []}
        for rid in task.get("requirements") or []:
            if rid not in results:
                out.append(f"requirement {rid} has no result in verification.json")
        for r in verification.get("requirements") or []:
            out += _result_problems("requirement", r, waived)
        for c in verification.get("checks") or []:
            out += _result_problems("check", c, waived)
    return out


def _load(folder, name):
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        return None, f"{name}: missing"
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None, f"{name}: not valid JSON"
    if not isinstance(data, dict):
        return None, f"{name}: not a JSON object"
    return data, None


def _head(task):
    path = (task.get("worktree") or {}).get("path")
    if not path or not os.path.isdir(path):
        return None
    r = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or None


def main(argv):
    if len(argv) != 3:
        print("usage: check_task.py <task-folder> build|pr")
        return 1
    folder, stage = argv[1], argv[2]
    task, err = _load(folder, "task.json")
    if err:
        print(err)
        return 1
    verification, verr = _load(folder, "verification.json")
    found = problems(task, verification, stage, head=_head(task))
    if verr and not verr.endswith("missing"):
        found.insert(0, verr)
    for p in found:
        print(p)
    if not found:
        print(f"ok: {stage} may go on")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
