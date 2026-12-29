"""For the tests: results that rest on real runs, for the smallest change there is, to a document."""

import json
import os
import subprocess

import evidence


COMMANDS = {"lint": {"run": "git diff --check HEAD~1 HEAD", "source": "no CI in this repository"}}


def commit_a_document(path):
    with open(os.path.join(path, "README.md"), "a", encoding="utf-8") as f:
        f.write("more\n")
    git = ["git", "-C", path, "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "add", "README.md"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "docs"], check=True)
    return subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def for_documents(folder):
    """verification.json for the ticket in this folder, after making its runs."""
    with open(os.path.join(folder, "task.json"), encoding="utf-8") as f:
        task = json.load(f)
    path = task["worktree"]["path"]
    lint = evidence.record(folder, "lint", ["git", "-C", path, "diff", "--check", "HEAD~1", "HEAD"])
    head = lint["commit"]
    evidence.save_review(folder, {"head": head, "findings": []})
    why = {"result": "NOT_APPLICABLE", "reason": "only a README changed"}
    return {"plan_version": task["plan_version"], "head": head,
            "requirements": [{"id": rid, "result": "PASS", "evidence": "README.md:1 says it"} for rid in task["requirements"]],
            "checks": [{"id": "unit_tests", **why}, {"id": "e2e", **why},
                       {"id": "lint", "result": "PASS", "evidence": "git diff --check: clean", "run": lint["id"]},
                       {"id": "review", "result": "PASS", "evidence": "code-review: no findings", "head": head}]}
