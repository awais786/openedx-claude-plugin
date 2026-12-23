"""Check a ticket's task folder before a step of /openedx:ticket. Standard library only.

    python3 check_task.py <task-folder> build   # before step 4: may code be written?
    python3 check_task.py <task-folder> pr      # before step 7: may the draft PR be opened?

Exit 0 when nothing is wrong; otherwise exit 1 and print one problem per line.

task.json
    ticket         the issue URL
    risk           low | medium | high | critical
    state          one of STATES
    plan_version   integer, the "Plan version: N" line of plan.md
    requirements   ["REQ-01", ...], the REQ ids in plan.md
    stages         optional {name: {"status": "done" | "skipped" | "pending", "reason": "...", "started_at": "..."}}
    approvals      [{"plan_version": N, "risk": "<risk when approved>", "plan_sha256": "<sha256 of plan.md>",
                     "reporter_answer": "<comment URL, or 'skipped by developer: why'>",
                     "session_approval": "approved" | "pending" | "rejected", "at": "<time>"}]
    waivers        [{"check": "<requirement or check id>", "plan_version": N, "reason": "..."}], what the developer waived;
                   a waiver counts only for its plan version
    worktree       optional {"path", "branch", "base", "head", "commits"}: head is the commit saved at the last step,
                   commits the ones this run made
    index          optional, the /openedx:index report: {"status": "ready" | "missing" | "none", "files": N,
                   "synced_at": "<time>", "missing": [...]}
    sessions       optional [session id], the Claude Code sessions that worked on the ticket (ladder.py)
    cost           optional {"<stage>": <task_cost.py output for that stage>}

verification.json
    plan_version   the plan version the results are for
    head           the worktree's commit the checks ran on: results of an older commit do not count
    requirements   [{"id": "REQ-01", "result": RESULT, "evidence": "...", "reason": "..."}]
    checks         [{"id": "unit_tests", "result": RESULT, "evidence": "...", "reason": "..."}], REQUIRED_CHECKS at least.
                   e2e must be PASS, or waived by the developer
"""

import hashlib
import json
import os
import re
import subprocess
import sys

STATES = {"NEW", "UNDERSTANDING", "PROJECT_ANALYSIS", "RESEARCHING", "PLANNING", "AWAITING_APPROVAL",
          "READY_TO_BUILD", "IMPLEMENTING", "VERIFYING", "REVIEWING", "PR_READY", "COMPLETED", "BLOCKED",
          "FAILED", "CANCELLED"}
RISKS = {"low", "medium", "high", "critical"}
RESULTS = {"PASS", "FAIL", "NOT_APPLICABLE", "BLOCKED", "NOT_RUN"}
STAGES = {"build", "pr"}
INDEX = {"ready", "missing", "none"}
REQUIRED_CHECKS = ("unit_tests", "lint", "review", "e2e")


def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _list_of_dicts(value):
    return isinstance(value, list) and all(isinstance(v, dict) for v in value)


def _types(task):
    """Wrong types, reported once; the checks below rely on these."""
    out = []
    for name in ("approvals", "waivers"):
        if not _list_of_dicts(task.get(name, [])):
            out.append(f"task.json: {name} must be a list of objects")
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


def _approval_problems(task, plan):
    version, risk = task.get("plan_version"), task.get("risk")
    current = [a for a in task.get("approvals") or [] if a.get("plan_version") == version]
    if not current:
        return [f"high risk: no approval for plan version {version}"]
    a, out = current[-1], []
    if a.get("risk") != risk:
        out.append(f"high risk: plan version {version} was approved at risk {a.get('risk')!r}; approve it again at {risk}")
    if plan is not None and a.get("plan_sha256") != sha256(plan):
        out.append(f"high risk: plan.md changed since plan version {version} was approved; raise the version and ask again")
    if not a.get("reporter_answer"):
        out.append(f"high risk: plan version {version} has no reporter answer on the ticket")
    if a.get("session_approval") != "approved":
        out.append(f"high risk: plan version {version} is not approved in the session")
    return out


def _repo_problems(task, repo, stage):
    wt = task.get("worktree") or {}
    saved = wt.get("head")
    if not saved or repo is None:
        return []
    if repo.get("error"):
        return [f"worktree at {wt.get('path')} is missing or not a git repository ({repo['error']})"]
    out = []
    if repo.get("head") != saved:
        new = repo.get("new_commits")
        if new is None:
            out.append(f"worktree HEAD {str(repo.get('head'))[:12]} is not after the saved {saved[:12]}: "
                       "history was rewritten or reset; reconcile first")
        else:
            outside = [c for c in new if c not in (wt.get("commits") or [])]
            if outside:
                out.append("commits made outside the run: " + ", ".join(c[:12] for c in outside)
                           + "; show them to the developer before going on")
    if stage == "pr" and repo.get("dirty"):
        out.append("the worktree has uncommitted changes; commit or explain them before the PR")
    return out


def _task_problems(task, plan, repo, stage):
    out = _types(task)
    if out:
        return out
    risk = task.get("risk")
    if risk not in RISKS:
        out.append(f"task.json: risk {risk!r} is not one of {sorted(RISKS)}")
    if task.get("state") not in STATES:
        out.append(f"task.json: state {task.get('state')!r} is not a known state")
    version = task.get("plan_version")
    if not isinstance(version, int) or isinstance(version, bool):
        out.append("task.json: plan_version must be a whole number")
    index = task.get("index")
    if index is not None and (not isinstance(index, dict) or index.get("status") not in INDEX):
        out.append(f"task.json: index status must be one of {sorted(INDEX)}")
    for name, st in (task.get("stages") or {}).items():
        if st.get("status") == "skipped" and not st.get("reason"):
            out.append(f"task.json: stage {name} was skipped without a reason")
    if plan is not None:
        out += _plan_problems(task, plan)
    out += _repo_problems(task, repo, stage)
    if risk == "critical":
        out.append("risk is critical: the critical operation is not run automatically; prepare a proposal for people")
    elif risk == "high":
        out += _approval_problems(task, plan)
    return out


def _result_problems(kind, entry, waived):
    rid, result = entry.get("id"), entry.get("result")
    if not isinstance(rid, str):
        return [f"verification.json: a {kind} has no text id"]
    if result not in RESULTS:
        return [f"verification.json: {kind} {rid} has result {result!r}, not one of {sorted(RESULTS)}"]
    if result == "FAIL":
        return [f"{kind} {rid} FAILED"]
    if rid == "e2e" and result != "PASS" and rid not in waived:
        return [f"check e2e is {result}: it must pass before a PR, or the developer waives it"]
    if result == "NOT_RUN" and rid not in waived:
        return [f"{kind} {rid} was not run, and no waiver is recorded"]
    if result in ("BLOCKED", "NOT_APPLICABLE") and not entry.get("reason"):
        return [f"{kind} {rid} is {result} without a reason"]
    if result == "PASS" and not entry.get("evidence"):
        return [f"{kind} {rid} is PASS without evidence"]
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
    waived = {w.get("check") for w in task.get("waivers") or []
              if w.get("reason") and w.get("plan_version") == task.get("plan_version")}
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
    for r in v.get("requirements") or []:
        out += _result_problems("requirement", r, waived)
    for c in v.get("checks") or []:
        out += _result_problems("check", c, waived)
    return out


def problems(task, verification, stage, plan=None, repo=None):
    """Everything that stops `stage` ("build" or "pr"); an empty list means go on.
    `plan` is the text of plan.md; `repo` is {"head", "new_commits" (None if HEAD is not after the saved head),
    "dirty"} or {"error"} for the worktree. Either left out is not checked."""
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
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None, f"{name}: not valid JSON"
    if not isinstance(data, dict):
        return None, f"{name}: not a JSON object"
    return data, None


def _git(path, *args):
    r = subprocess.run(["git", "-C", path, *args], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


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
        dirty = bool(_git(path, "status", "--porcelain")[1])
    except OSError as e:
        return {"error": f"git did not run: {e}"}
    return {"head": head, "new_commits": new, "dirty": dirty}


def main(argv):
    if len(argv) != 3:
        print("usage: check_task.py <task-folder> build|pr")
        return 1
    folder, stage = argv[1], argv[2]
    task, err = _load(folder, "task.json")
    if err:
        print(err)
        return 1
    found = []
    verification, verr = _load(folder, "verification.json")
    if verr and not verr.endswith("missing"):
        found.append(verr)
    plan = None
    try:
        with open(os.path.join(folder, "plan.md")) as f:
            plan = f.read()
    except OSError:
        found.append("plan.md: missing")
    result = problems(task, verification, stage, plan=plan, repo=_repo(task))
    if verr and not verr.endswith("missing"):
        result = [p for p in result if not p.startswith("verification.json: missing")]
    found += result
    for p in found:
        print(p)
    if not found:
        print(f"ok: {stage} may go on")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
