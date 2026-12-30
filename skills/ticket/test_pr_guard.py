"""Tests for pr_guard.py. Run: python3 -m unittest skills/ticket/test_pr_guard.py"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_task  # noqa: E402
import pr_guard  # noqa: E402
import real_results  # noqa: E402

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pr_guard.py")
PLAN = "Plan version: 1\n\nREQ-01 it works\n"


class Publishes(unittest.TestCase):
    def test_pushes_and_new_pull_requests_are_seen(self):
        for command in ("git push", "git -C /w push -u origin HEAD", "cd /w && git push", "git -c a=b push",
                        "gh pr create --draft", "gh -R o/r pr create", "gh pr -R o/r create", "gh pr --repo=o/r new", "git add .\ngit push", "A=1 git push",
                        "(cd /w; git push)", "echo it's; git push", "gh pr new --draft", "/usr/bin/git push",
                        "bash -c 'git push fork HEAD'", "eval 'cd /w && git push'", "git -c alias.p=push p", "git send-pack x HEAD",
                        "git --config-env a=B push", "gh api repos/o/r/pulls -f title=x", "gh api -X POST repos/o/r/git/refs",
                        "gh api repos/o/r/contents/a -XPUT --input f", "gh api graphql -f query='mutation {createPullRequest}'",
                        'echo "$(git push 2>&1)"', "x=`git push`", 'echo "a `git push` b"', 'bash -c "x=$(git push)"', "cat <<E\n$(git push)\nE",
                        "cat <<E\nit's $(git push)\nE", "cat > f <<E\n`git push`\nE", "bash <<E\ngit push\nE", "bash <<< 'git push'",
                        "cat > f <<E\ntext\nE\ngit push",
                        "bash <<'E'\ngit push\nE", "cat <<'E' | sh\ngit push\nE", "echo git push | sh",
                        "gh pr new --body-file - <<'E'\nit's\nE", "cat > f <<'E'\nit's\nE\ngit push", "echo it's\ngit push"):
            self.assertTrue(pr_guard.publishes(command), command)

    def test_other_commands_are_not(self):
        for command in ("git status", "git commit -m 'fix git push'", 'git commit -m "x; git push"', "gh pr view 1",
                        "gh pr checks 1 --watch", "git stash push", "git log --grep push", "ls",
                        "gh api repos/o/r/pulls", "gh api -X GET repos/o/r/pulls -f state=open", "gh api graphql -f query='{viewer{login}}'",
                        "gh api repos/o/r/issues/1/timeline", "bash -c 'git status'",
                        "echo git push", "rg git push docs", "git commit -m 'fix `git push` and $(git push)'", r'echo "\$(git push)"',
                        "git commit -F - <<'E'\ndon't `git push`\ngit push\nE", "git commit -m \"$(cat <<'E'\ndon't\ngit push\nE\n)\"",
                        "cat > plan.md <<E\nit's done, then\ngit push\nE", "gh pr -R o/r view 1"):
            self.assertFalse(pr_guard.publishes(command), command)


class Guard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # One folder down: the guard also looks beside the workspace, where other tests' temporary folders would be.
        self.workspace = os.path.join(os.path.realpath(temp.name), "ws")
        self.worktree = os.path.join(self.workspace, ".worktrees", "app-1")
        self.other = os.path.join(self.workspace, "other")
        self.folder = os.path.join(self.workspace, ".tutor-agent", "local", "tasks", "app-1")
        for path in (self.worktree, self.other, self.folder):
            os.makedirs(path)
        git = ["git", "-C", self.worktree, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q", "-b", "feat/1-x"], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        head = real_results.commit_a_document(self.worktree)
        self.task = {"ticket": "t", "risk": "low", "author_association": "OWNER", "fork": False, "state": "VERIFYING", "plan_version": 1,
                     "requirements": ["REQ-01"], "sessions": ["s1"], "commands": real_results.COMMANDS,
                     "stages": {name: {"status": "done"} for name in ("build", "check", "e2e")},
                     "worktree": {"path": self.worktree, "branch": "feat/1-x", "base": base, "head": head, "commits": [head]}}
        self.save("task.json", json.dumps(self.task))
        self.save("plan.md", PLAN)

    def save(self, name, text):
        with open(os.path.join(self.folder, name), "w") as f:
            f.write(text)

    def run_hook(self, command, cwd=None, session="s2"):
        data = {"cwd": cwd or self.workspace, "session_id": session, "tool_input": {"command": command}}
        return subprocess.run([sys.executable, "-B", SCRIPT], input=json.dumps(data), capture_output=True, text=True)

    def test_a_ticket_without_results_is_not_published(self):
        for command, cwd in ((f"git -C {self.worktree} push -u origin HEAD", None), ("git push", self.worktree),
                             ("cd .worktrees/app-1 && git push", None), ("cd .worktrees && cd app-1 && git push", None),
                             (f"W={self.worktree}; git -C \"$W\" push", None),
                             ("gh pr create --draft --head feat/1-x", self.other), ("gh pr create --head=feat/1-x", None),
                             ("git -C other push origin feat/1-x:feat/1-x", None)):
            r = self.run_hook(command, cwd)
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("verification.json", r.stderr)

    def test_a_folder_in_an_unknown_variable_counts_for_the_sessions_own_ticket(self):
        self.assertEqual(self.run_hook('git -C "$W" push', session="s1").returncode, 2)
        self.assertEqual(self.run_hook('git -C "$W" push', session="s2").returncode, 0)

    def test_the_same_branch_name_in_another_repository_is_another_ticket(self):
        """One issue with a pull request in two repositories: app-1 is not checked yet, site-1 is."""
        site, folder = (os.path.join(self.workspace, *p) for p in ((".worktrees", "site-1"), (".tutor-agent", "local", "tasks", "site-1")))
        os.makedirs(folder)
        git = ["git", "-C", site, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", "-b", "feat/1-x", site], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "site"], check=True)
        base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        head = real_results.commit_a_document(site)
        task = {**self.task, "worktree": {"path": site, "branch": "feat/1-x", "base": base, "head": head, "commits": [head]}}
        for name, text in (("task.json", lambda: task), ("plan.md", None), ("verification.json", lambda: real_results.for_documents(folder))):
            with open(os.path.join(folder, name), "w") as f:
                f.write(json.dumps(text()) if text else PLAN)
        r = self.run_hook(f"git -C {site} push origin feat/1-x")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        # Both, when both are checked: each has its own commit.
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        r = self.run_hook(f"git -C {site} push origin feat/1-x && git -C {self.worktree} push origin feat/1-x")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        os.remove(os.path.join(self.folder, "verification.json"))
        # Still refused: the other ticket's own push, and commands that may reach it.
        for command in (f"git -C {self.worktree} push origin feat/1-x", "git -C other push origin feat/1-x",
                        f"git -C {site} push origin feat/1-x && git -C {self.worktree} push origin feat/1-x",
                        f'git -C {site} push origin feat/1-x; git -C "$W" push origin feat/1-x',
                        f"git -C {site} push origin feat/1-x; git -C `cat w` push origin feat/1-x",
                        f"cd {site} && gh pr create --repo o/app --head feat/1-x"):
            r = self.run_hook(command)
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("app-1", r.stderr, command)

    def test_a_complete_ticket_is_published(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        r = self.run_hook("git push", self.worktree)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_a_pull_request_taken_over_is_pushed_only_to_its_own_branch(self):
        """adopt.md: the worktree has a local branch of its own, and the task names the pull request's."""
        subprocess.run(["git", "-C", self.worktree, "branch", "-m", "review/7"], check=True)
        push = f"git -C {self.worktree} push origin HEAD"
        self.assertEqual(self.run_hook(f"{push}:refs/heads/feat/1-x").returncode, 2)  # no results yet
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        r = self.run_hook(f"{push}:refs/heads/feat/1-x")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        for wrong in (push, f"{push}:refs/heads/main", f"{push}:refs/heads/review/7", f"{push}:refs/heads/feat/1-x --force"):
            self.assertEqual(self.run_hook(wrong).returncode, 2, wrong)

    def test_a_command_that_also_makes_a_commit_is_not_published(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        for command in ("git commit --amend -m x && git push", "git pull --rebase origin main && git push", "git merge main && git push",
                        "git checkout -B feat/1-x other && git push", "git switch other && git push", "bash -c 'git commit -am x && git push'",
                        "git commit -F - <<'E'\ndon't\nE\ngit push", "git commit -m \"$(cat <<'E'\ndon't\nE\n)\" && git push",
                        'echo "$(git commit -am x)" && git push', "git commit -m it's\ngit push"):
            r = self.run_hook(command, self.worktree)
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("run the two apart", r.stderr)

    def test_the_tickets_commits_are_not_published_from_another_checkout(self):
        def git(*args):
            return subprocess.run(["git", "-C", self.worktree, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                                  check=True, capture_output=True, text=True).stdout.strip()
        second = os.path.join(self.workspace, "second")
        git("worktree", "add", "-q", "-b", "own", second, self.task["worktree"]["base"])
        git("checkout", "-q", "feat/1-x")
        git("commit", "-q", "--allow-empty", "-m", "the ticket's")
        head = git("rev-parse", "HEAD")
        for what in ("feat/1-x", "refs/heads/feat/1-x", "+feat/1-x", f"{head}:refs/heads/x", f"{head[:10]}:x", "--all", "--mirror"):
            self.assertEqual(self.run_hook(f"git push origin {what}", second).returncode, 2, what)
        for what in ("own", "HEAD", ""):
            self.assertEqual(self.run_hook(f"git push origin {what}", second).returncode, 0, what)

    def test_in_somebody_elses_project_only_the_approved_push_and_pull_request(self):
        head = self.task["worktree"]["head"]
        approval = {"plan_version": 1, "risk": "low", "plan_sha256": pr_guard.check_task.sha256(PLAN), "session_approval": "approved"}
        self.save("task.json", json.dumps({**self.task, "fork": True, "approvals": [approval], "publish_approval": {
            "head": head, "target": "org/app", "fork": "me/app"}}))
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        push, to = f"git -C {self.worktree} push", f"{head}:refs/heads/feat/1-x"
        create = "gh pr create --draft --repo org/app --head me:feat/1-x"
        for command in (f"{push} https://github.com/me/app.git {to}", f"{push} -q git@github.com:me/app {to}",
                        f"git push https://github.com/me/app {to}", f"{create} --title 'Fix `x` for $5; now' --body-file pr.md"):
            r = self.run_hook(command, self.worktree)
            self.assertEqual((r.returncode, r.stderr), (0, ""), command)
        good = f"{push} https://github.com/me/app.git {to}"
        for command in (f"{push} fork HEAD", f"{push} https://github.com/me/app.git --all", f"{push} --force https://github.com/me/app.git {to}",
                        f"{push} https://github.com/org/app.git {to}", f"{push} https://github.com/me/app.git {head}:refs/heads/main",
                        f"{push} https://github.com/me/app.git {'0' * 40}:refs/heads/feat/1-x", f"{good} main:main",
                        f"{push} https://evil.example/me/app.git {to}", f"{push} git@evil.example:me/app {to}",
                        f"{push} https://github.com.evil.example/me/app.git {to}",
                        f"git -c alias.x=push {good[4:]}", f"git commit --amend -m x && {good}", f"{good}; git push --all", f"{good} $X",
                        create.replace("org/app", "other/app"), create.replace("me:", "you:"), create.replace(" --draft", ""), f"{create} --draft=false",
                        f"{create} --repo other/app", f'{create} --title "$(git push --all)"', "gh pr new --draft",
                        "gh api repos/org/app/pulls -f title=x"):
            r = self.run_hook(command, self.worktree)
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("somebody else's project", r.stderr)

    def test_the_fork_is_on_the_host_of_the_ticket(self):
        given = {"publish_approval": {"head": "h", "target": "org/app", "fork": "me/app"}, "worktree": {"path": "/w", "branch": "b"}}
        for ticket, host in (("https://git.example.org/org/app/issues/1", "git.example.org"), ("typed text", "github.com"), (None, "github.com")):
            for name, ok in ((host, True), ("other.example", False)):
                found = pr_guard.form_problems(f"git push https://{name}/me/app.git h:refs/heads/b", {**given, "ticket": ticket})
                self.assertEqual(not found, ok, (ticket, name))

    def test_other_repositories_and_commands_are_left_alone(self):
        for command, cwd in (("git push", self.other), ("git status", self.worktree), ("git push", "/")):
            self.assertEqual(self.run_hook(command, cwd).returncode, 0, command)

    def test_a_ticket_whose_file_is_damaged_is_not_published(self):
        damage = {"cut off": '{"worktree": {"path": "', "no worktree": '{"ticket": "t"}', "a list": "[]"}
        for name, text in damage.items():
            self.save("task.json", text)
            r = self.run_hook("git push", self.worktree)
            self.assertEqual(r.returncode, 2, name)
            self.assertIn("task.json", r.stderr)
            self.assertEqual(self.run_hook("git push", self.other).returncode, 0, name)
        os.unlink(os.path.join(self.folder, "task.json"))
        self.assertEqual(self.run_hook("git push", self.worktree).returncode, 2)

    def test_a_check_that_crashes_is_not_a_pass(self):
        self.save("task.json", json.dumps({**self.task, "worktree": {**self.task["worktree"], "head": "\0"}}))
        r = self.run_hook("git push", self.worktree)
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_other_worktrees_are_left_alone(self):
        mine = os.path.join(self.workspace, ".worktrees", "mine")
        os.makedirs(mine)
        self.assertEqual(self.run_hook("git push", mine).returncode, 0)
        # Another ticket that has no worktree yet does not count, but one that cannot be read may be this one's.
        self.save("task.json", '{"ticket": "t"}')
        self.assertEqual(self.run_hook("git push", mine).returncode, 0)
        self.save("task.json", "{")
        self.assertEqual(self.run_hook("git push", mine).returncode, 2)

    def test_an_old_task_folder_without_its_file_blocks_only_its_own_worktree(self):
        old, notes = (os.path.join(self.workspace, ".worktrees", name) for name in ("old-9", "notes-lesson"))
        for path in (old, notes, os.path.join(os.path.dirname(self.folder), "old-9")):
            os.makedirs(path)
        for path, code in ((notes, 0), (old, 2), (self.worktree, 2)):
            self.assertEqual(self.run_hook(f"git -C {path} push -u origin a-branch").returncode, code, path)

    def test_a_ticket_session_never_merges_or_changes_the_running_site(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        for command in ("gh pr merge 5 --squash", "gh -R o/r pr merge 5", "gh pr -R o/r merge 5", "gh pr --repo o/r merge 5 --admin",
                        "gh pr -Ro/r merge 5", "tutor k8s delete --yes", "tutor k8s scale lms 0", "tutor k8s apply -f x", "tutor k8s init",
                        "git push origin 'refs/heads/*:refs/heads/*'", "git push origin :", "cat > f <<E\n$(tutor dev stop)\nE",
                        "gh api -X PUT repos/o/r/pulls/5/merge",
                        "gh api repos/o/r/merges -f base=main", "gh api -X PATCH repos/o/r/git/refs/heads/main -f sha=x",
                        "tutor dev launch", "tutor local do init", "tutor dev stop lms",
                        "tutor dev restart", "tutor dev dc down", "tutor -r /site config save --set X=1", "venv/bin/tutor images build openedx",
                        "tutor plugins enable x", "tutor mounts add /x", "docker compose down -v", "docker-compose stop",
                        "docker stop site-lms > e2e-lms", "docker stop $X", "docker rm -f e2e-lms site-mysql", "docker volume rm x", "docker system prune -f",
                        "tutor dev exec lms ./manage.py lms migrate", "docker exec lms bash -c 'python manage.py cms migrate app'",
                        "TUTOR_ROOT=/t tutor dev stop", "bash -c 'tutor dev launch'", "cd /x && tutor config save"):
            r = self.run_hook(command, session="s1")
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("the developer runs it", r.stderr)
            self.assertEqual(self.run_hook(command, session="s2").returncode, 0, command)

    def test_a_ticket_session_started_beside_the_workspace_is_limited_too(self):
        beside = os.path.join(os.path.dirname(self.workspace), "beside")
        os.makedirs(beside)
        self.assertEqual(self.run_hook("gh pr merge 5", beside, "s1").returncode, 2)
        self.assertEqual(self.run_hook("gh pr merge 5", beside, "s2").returncode, 0)

    def test_a_ticket_session_still_runs_its_own_commands(self):
        for command in ("tutor config printvalue LMS_HOST", "tutor plugins list", "tutor dev logs lms", "tutor dev start -d mysql",
                        "tutor dev run --rm --no-deps -T -v /w:/mnt/app lms bash -c 'pytest /mnt/app/tests'",
                        "tutor dev run --rm lms bash -c 'cd /mnt/app && make stop'",
                        "tutor dev run --rm --no-deps -d --name e2e-lms -p 8100:8000 lms bash -c './manage.py lms runserver 0.0.0.0:8000'",
                        "docker stop e2e-lms e2e-cms", "docker stop -t 2 e2e-lms >/dev/null & docker stop e2e-cms > /dev/null 2>&1; wait",
                        "docker restart -t 5 e2e-lms 2>/dev/null", "docker stop -t 5 e2e-lms", "docker ps -a --filter name=e2e-", "docker logs e2e-lms", 'PW=$(<pw); docker exec -e P="$(<pw)" e2e-lms true',
                        "cd /w && python3 /p/ticket/evidence.py run /t e2e -- python3 /p/e2e/run.py /w /t/e2e-checks.cjs --proof a/b.py --staff staff",
                        "docker cp a.py e2e-lms:/tmp/a.py", "docker exec e2e-lms python manage.py lms shell",
                        "tutor dev run --rm lms ./manage.py lms makemigrations --check --dry-run", "python manage.py lms showmigrations",
                        "gh pr view 5", "gh pr -R o/r view 5", "gh pr checks 5", "tutor k8s status", "tutor k8s wait lms",
                        "cat > pr.md <<E\n1. tutor local launch\nIt's $HOME\nE", "gh pr list --state merged", "gh api repos/o/r/pulls/5",
                        "git commit -m 'explain tutor dev launch and gh pr merge'", "echo tutor dev launch", "rg 'tutor config save' docs"):
            r = self.run_hook(command, session="s1")
            self.assertEqual((r.returncode, r.stderr), (0, ""), command)

    def test_only_a_throwaway_tutor_root_may_be_configured_and_built(self):
        root = os.path.join(self.workspace, "tutor-root")
        for command in (f"export TUTOR_ROOT={root}; tutor config save", f"N={self.workspace}; export PYTHONPATH=x TUTOR_ROOT=$N/tutor-root\n"
                        "tutor plugins enable mfe && tutor config save && tutor images build mfe", f"TUTOR_ROOT={root} tutor images build mfe",
                        f"tutor --root {root} config save"):
            self.assertEqual(self.run_hook(command, session="s1").returncode, 0, command)
        for command in ("export TUTOR_ROOT=/site; tutor config save", "export TUTOR_ROOT=$PWD/root; tutor config save",
                        f"TUTOR_ROOT={root} true; tutor config save", f"tutor config save; export TUTOR_ROOT={root}",
                        f"export TUTOR_ROOT={root}; tutor -r /site config save", f"export TUTOR_ROOT={root}; tutor dev stop",
                        f"export TUTOR_ROOT={root}/../../../../../../../../site; tutor config save"):
            self.assertEqual(self.run_hook(command, session="s1").returncode, 2, command)

    def test_a_finished_ticket_no_longer_limits_the_session(self):
        self.save("task.json", json.dumps({**self.task, "state": "COMPLETED"}))
        self.assertEqual(self.run_hook("tutor dev launch", session="s1").returncode, 0)

    def test_a_cancelled_ticket_still_limits_its_session_and_no_other(self):
        self.save("task.json", json.dumps({**self.task, "state": "CANCELLED"}))
        for command in ("gh pr merge 5", "tutor dev launch"):
            self.assertEqual(self.run_hook(command, session="s1").returncode, 2, command)
            self.assertEqual(self.run_hook(command, session="s2").returncode, 0, command)

    def test_a_checked_ticket_is_pushed_only_to_its_own_branch(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        for session in ("s1", "s2"):
            for push in ("push", "push -u origin HEAD", "push origin feat/1-x", "push origin HEAD:feat/1-x",
                         "push origin HEAD:refs/heads/feat/1-x", "push -q -o ci.skip origin feat/1-x"):
                r = self.run_hook(f"git -C {self.worktree} {push} 2>&1", session=session)
                self.assertEqual((r.returncode, r.stderr), (0, ""), push)
            for push in ("push --force origin feat/1-x", "push -f", "push -uf origin HEAD", "push --force-with-lease", "push origin +feat/1-x",
                         "push origin HEAD:main", "push origin feat/1-x:main", "push origin HEAD:refs/heads/main", "push origin main",
                         "push origin --delete main", "push -d origin feat/1-x", "push origin :feat/1-x", "push --all", "push --mirror", "push origin 'refs/heads/*:refs/heads/*'", "push origin :",
                         'push origin "HEAD:$B"', "push origin feat/1-x HEAD:other"):
                self.assertEqual(self.run_hook(f"git -C {self.worktree} {push}", session=session).returncode, 2, push)

    def test_the_branch_may_be_in_a_variable_that_the_command_sets(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        for command, code in ((f'W={self.workspace}; B=feat/1-x; git -C "$W/.worktrees/app-1" push origin "HEAD:${{B}}"', 0),
                              (f'W={self.worktree}; cd $W && git push origin HEAD', 0),
                              (f"B=main; git -C {self.worktree} push origin HEAD:$B", 2),
                              (f"B=feat/1-x; B=main; git -C {self.worktree} push origin HEAD:$B", 2),
                              (f"B=$(cat b); git -C {self.worktree} push origin HEAD:$B", 2)):
            self.assertEqual(self.run_hook(command, session="s1").returncode, code, command)

    def test_only_the_commit_that_was_checked_is_pushed(self):
        """The checks are for the worktree's HEAD, and a push can name another commit."""
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        base, head = self.task["worktree"]["base"], self.task["worktree"]["head"]
        for source, code in (("HEAD:", 0), (f"{head}:", 0), ("", 0), (f"{base}:", 2), ("HEAD~1:", 2), ("nothing:", 2)):
            for session in ("s1", "s2"):
                r = self.run_hook(f"git -C {self.worktree} push origin {source}feat/1-x", session=session)
                self.assertEqual(r.returncode, code, source + r.stderr)
        self.assertIn("not the commit that was checked", r.stderr)
        for command, code in ((f"cd {self.worktree} && gh api -X PATCH repos/o/r/git/refs/heads/feat/1-x -f sha={base}", 2),
                              (f"cd {self.worktree} && gh pr create --draft --head feat/1-x", 0), (f"cd {self.worktree} && git push", 0)):
            self.assertEqual(self.run_hook(command).returncode, code, command)

    def test_a_push_that_answers_review_comments_needs_a_yes_for_the_commit(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        push = f"git -C {self.worktree} push origin feat/1-x"
        self.assertEqual(self.run_hook(push).returncode, 0)
        item = {"decision": "later"}
        self.save("feedback.json", json.dumps({"items": {"thread-1": item}}))
        self.assertEqual(self.run_hook(push).returncode, 0)
        item["decision"] = "fix"
        self.save("feedback.json", json.dumps({"items": {"thread-1": item}}))
        r = self.run_hook(push)
        self.assertEqual(r.returncode, 2)
        self.assertIn("push_approval", r.stderr)
        for head, code in (("0" * 40, 2), (self.task["worktree"]["head"], 0)):
            self.save("feedback.json", json.dumps({"items": {"thread-1": item}, "push_approval": {"head": head}}))
            self.assertEqual(self.run_hook(push).returncode, code)
        # HEAD is approved, and the command sends something else.
        base = self.task["worktree"]["base"]
        for source, code in (("HEAD", 0), (self.task["worktree"]["head"], 0), (base, 2), ("HEAD~1", 2), ("nothing", 2)):
            r = self.run_hook(f"git -C {self.worktree} push origin {source}:refs/heads/feat/1-x")
            self.assertEqual(r.returncode, code, source + r.stderr)
        for command in (f"git -C {self.worktree} switch --detach HEAD~1 && git -C {self.worktree} push origin HEAD:feat/1-x",
                        f"cd {self.worktree} && gh api -X PATCH repos/o/r/git/refs/heads/feat/1-x -f sha={base}"):
            self.assertEqual(self.run_hook(command).returncode, 2, command)

    def test_the_commands_that_answer_a_reviewer(self):
        """As the pr-feedback skill writes them, for a thread that is settled: the developer's yes is an instruction, and no check."""
        with open(os.path.join(os.path.dirname(SCRIPT), os.pardir, "pr-feedback", "SKILL.md"), encoding="utf-8") as f:
            block = f.read().split("each from a file:\n")[1].split("\n`thread` is")[0]
        reply, resolve = ["gh api graphql" + part.split("    gh pr comment")[0] for part in block.split("    gh api graphql")[1:]]
        self.save("task.json", json.dumps({**self.task, "state": "PR_READY"}))
        self.save("feedback.json", json.dumps({"items": {"thread-1": {"thread": "PRRT_one", "decision": "reply", "answered": True}}}))
        for command in (reply.replace("<thread>", "PRRT_one"), resolve.replace("<thread>", "PRRT_one")):
            r = self.run_hook(command, session="s1")
            self.assertEqual(r.returncode, 0, r.stderr)
        self.save("task.json", json.dumps({**self.task, "state": "PR_READY", "fork": True}))
        self.assertEqual(self.run_hook(reply, session="s1").returncode, 2)

    def test_a_ticket_session_pushes_another_repository_but_not_its_main_branch(self):
        subprocess.run(["git", "init", "-q", "-b", "notes", self.other], check=True)
        for push, code in (("push -u origin HEAD", 0), ("push origin notes", 0), ("push origin HEAD:main", 2),
                           ("push origin develop", 2), ("switch main && git push", 2), ("push --force origin notes", 2)):
            self.assertEqual(self.run_hook(f"git -C {self.other} {push}", session="s1").returncode, code, push)
            self.assertEqual(self.run_hook(f"git -C {self.other} {push}", session="s2").returncode, 0, push)

    def test_a_person_makes_it_ready_and_approves_it(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        for command in ("gh pr ready 5", "gh pr -R o/r ready", "gh pr review 5 --approve", "gh pr review -a 5 -b fine", "gh pr review 5 -ab fine",
                        "gh api repos/o/r/pulls/5/reviews -f event=APPROVE", "gh api repos/o/r/pulls/5/reviews --input r.json",
                        "gh api repos/o/r/pulls/5/reviews/7/events -f event=APPROVE", "gh api repos/o/r/pulls/5/reviews -f event=APPROVE -f body='checked with -X GET'",
                        "gh api -X GET repos/o/r/pulls/5/reviews -XPOST -fevent=APPROVE",
                        "gh api graphql -f query='mutation {markPullRequestReadyForReview(input: {})}'",
                        "gh api graphql -f query='mutation {addPullRequestReview(input: {event: APPROVE})}'",
                        "gh pr create --head other", "gh pr new --draft=false --head other", "gh pr create --draft --draft=false --head other",
                        "gh pr create --title --draft --head other", "gh pr create -t -d --head other", "gh api repos/o/r/pulls -f title=draft=true -F draft=false", "gh api repos/o/r/pulls -f title=x -f head=other"):
            r = self.run_hook(command, session="s1")
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("a person does that", r.stderr, command)
            self.assertEqual(self.run_hook(command, session="s2").returncode, 0, command)
        for command in ("gh pr ready 5 --undo", "gh pr review 5 --comment --body-file f", "gh pr review 5 --request-changes -b x",
                        "gh pr create --draft --head other", "gh pr create -d --head other", "gh pr create -fd --head other", "gh pr -R o/r create -dt x --head other",
                        "gh api repos/o/r/pulls/5/reviews --jq '.[]|select(.state==\"APPROVED\")'", "gh api -X GET repos/o/r/pulls/5/reviews -f per_page=100",
                        "gh api repos/o/r/pulls/5/reviews -f event=COMMENT -f body='I APPROVE of this'", "gh api repos/o/r/pulls/5/reviews",
                        "gh api repos/o/r/pulls -f title=x -f head=other -F draft=true"):
            r = self.run_hook(command, session="s1")
            self.assertEqual((r.returncode, r.stderr), (0, ""), command)

    def test_a_query_that_cannot_be_read_is_written_out(self):
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        for command in ("gh api graphql -F query=@q.graphql", "gh api graphql --input q.json"):
            r = self.run_hook(command, session="s1")
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("write it in the command", r.stderr)
            self.assertEqual(self.run_hook(command, session="s2").returncode, 0, command)
        for command in ("gh api graphql -f query='{viewer{login}}'", "gh api graphql -f query='mutation($b:String!){addPullRequestReviewThreadReply(input:{body:$b}){id}}' -F b=@reply.md"):
            self.assertEqual(self.run_hook(command, session="s1").returncode, 0, command)

    def test_a_thread_is_resolved_only_after_its_fix_is_verified_and_pushed(self):
        head = self.task["worktree"]["head"]
        self.save("verification.json", json.dumps(real_results.for_documents(self.folder)))
        reviews = [{"head": head}]
        found = {"source": "reviewer r", "file": "README.md:1", "severity": "major", "finding": "wrong name", "head": self.task["worktree"]["base"]}
        proved = {"disposition": "fixed", "commit": head, "test": None, "no_test": "only a README changed"}

        def resolve(name="PRRT_one", session="s1", how="-f t={}"):
            return self.run_hook("gh api graphql " + how.format(name) + " -f query='mutation($t:ID!){resolveReviewThread(input:{threadId:$t}){thread{isResolved}}}'", session=session)

        def state(finding, **comment):
            self.save("review.json", json.dumps({"reviews": reviews, "findings": [{"id": "F-01", **found, **finding}]}))
            self.save("feedback.json", json.dumps({"items": {"thread-1": {"thread": "PRRT_one", "decision": "fix", "finding": "F-01", "body": "x", **comment}}}))
        r = resolve()
        self.assertEqual(r.returncode, 2)
        self.assertIn("feedback.py sync", r.stderr)
        for finding, comment, why in (({"disposition": "open"}, {}, "F-01 is OPEN"), ({"disposition": "accepted"}, {}, "F-01 is ACCEPTED"),
                                      ({**proved, "no_test": None}, {"pushed": head}, "F-01 is FIXED"), (proved, {}, "not on the pull request"),
                                      (proved, {"pushed": head, "edited": True}, "changed since"), (proved, {"decision": None}, "nothing was decided"),
                                      (proved, {"decision": "later"}, "for later"), (proved, {"decision": "reply"}, "not answered")):
            state(finding, **comment)
            r = resolve()
            self.assertEqual(r.returncode, 2, why)
            self.assertIn(why, r.stderr)
        for comment in ({"pushed": head}, {"decision": "reply", "answered": True}, {"decision": "none"}):
            state(proved, **comment)
            self.assertEqual((resolve().returncode, resolve().stderr), (0, ""), comment)
        for name in ("PRRT_other", "$THREAD", "PRRT_one-2", "PRRT_one -f u=PRRT_other"):
            self.assertEqual(resolve(name).returncode, 2, name)
        self.assertEqual(resolve("PRRT_other", session="s2").returncode, 0)
        self.assertEqual(self.run_hook("gh api graphql -f query='mutation{unresolveReviewThread(input:{threadId:\"PRRT_other\"}){thread{id}}}'", session="s1").returncode, 0)

    def test_a_ticket_session_does_not_empty_a_database(self):
        for command in ("tutor dev exec lms ./manage.py lms flush --no-input", "docker exec e2e-lms python manage.py lms flush",
                        "python manage.py cms reset_db", "docker exec lms bash -c 'django-admin sqlflush | mysql'"):
            r = self.run_hook(command, session="s1")
            self.assertEqual(r.returncode, 2, command)
            self.assertIn("deletes a database's data", r.stderr)
            self.assertEqual(self.run_hook(command, session="s2").returncode, 0, command)

    def test_a_comment_on_someone_elses_project_needs_its_text_approved(self):
        text = os.path.join(self.workspace, "ask.md")
        with open(text, "w") as f:
            f.write("Which one?\n")
        ask = f"gh issue comment https://github.com/o/r/issues/1 --body-file {text}"
        self.assertEqual(self.run_hook(ask, session="s1").returncode, 0)  # the team's own project
        approved = {"sha256": check_task.sha256("Which one?\n"), "at": "2026-12-29T10:00:00Z"}
        for given in ({}, {"comment_approvals": [{**approved, "sha256": "0" * 64}]}):
            self.save("task.json", json.dumps({**self.task, "fork": True, **given}))
            r = self.run_hook(ask, session="s1")
            self.assertEqual(r.returncode, 2)
            self.assertIn("comment_approvals", r.stderr)
        self.save("task.json", json.dumps({**self.task, "fork": True, "comment_approvals": [approved]}))
        for command in (ask, "gh issue comment 1 -R o/r -F ask.md", f"gh pr review 5 --comment --body-file={text}", "gh issue view 1 --comments",
                        "gh api repos/o/r/issues/1/comments", "gh api --method GET repos/o/r/issues/1/comments -F per_page=100",
                        "gh issue close 1 -R o/r", "gh issue list -R o/r --label review", "gh issue edit 1 --add-label comment"):
            r = self.run_hook(command, session="s1")
            self.assertEqual((r.returncode, r.stderr), (0, ""), command)
        for command in ("gh issue comment 1 -b 'Which one?'", f"echo more >> {text}; {ask}", "gh pr comment 5 --body-file $F", "gh pr comment 5",
                        "gh api repos/o/r/issues/1/comments -f body=x", "gh api graphql -f query='mutation {addComment(input: {})}'",
                        "gh pr review 5 --request-changes -b no", f"{ask} -b more",
                        "gh issue close 1 -R o/r --comment 'Duplicate of #7'", "gh pr close 5 -c bye", "gh pr close 5 -dc bye", "gh issue -R o/r comment 1 -b x",
                        "gh api repos/o/r/issues/1/comments -f body='I ran curl -X GET /api'", "gh issue reopen 1 --comment=again", "gh pr reopen 5 -c x"):
            self.assertEqual(self.run_hook(command, session="s1").returncode, 2, command)
            self.assertEqual(self.run_hook(command, session="s2").returncode, 0, command)
        with open(text, "a") as f:
            f.write("And this?\n")
        self.assertEqual(self.run_hook(ask, session="s1").returncode, 2)

    def edit(self, path, session="s1", key="file_path"):
        data = {"cwd": self.workspace, "session_id": session, "tool_input": {key: path}}
        return subprocess.run([sys.executable, "-B", SCRIPT], input=json.dumps(data), capture_output=True, text=True)

    def test_a_ticket_session_edits_repository_files_only_in_a_worktree(self):
        subprocess.run(["git", "init", "-q", self.other], check=True)
        # The site's own checkout, outside the workspace: the ticket's worktree is one of it.
        site, mine = os.path.join(os.path.dirname(self.workspace), "site"), os.path.join(self.workspace, ".worktrees", "site-2")
        git = ["git", "-C", site, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "init", "-q", site], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run([*git, "worktree", "add", "-q", "--detach", mine], check=True)
        self.save("task.json", json.dumps({**self.task, "worktree": {**self.task["worktree"], "path": mine}}))
        link = os.path.join(self.workspace, "link.py")
        os.symlink(os.path.join(self.other, "app.py"), link)
        for path in (os.path.join(self.other, "app.py"), os.path.join(self.other, "new", "folder", "app.py"), os.path.join(site, "app.py"),
                     os.path.join(mine, "..", "..", "other", "app.py"), "other/app.py", link):
            r = self.edit(path)
            self.assertEqual(r.returncode, 2, path)
            self.assertIn("outside the ticket's worktree", r.stderr)
            self.assertEqual(self.edit(path, "s2").returncode, 0, path)
        self.assertEqual(self.edit(os.path.join(self.other, "a.ipynb"), key="notebook_path").returncode, 2)
        elsewhere = os.path.join(os.path.dirname(self.workspace), "unrelated")
        subprocess.run(["git", "init", "-q", elsewhere], check=True)
        for path in (os.path.join(mine, "app.py"), os.path.join(self.worktree, "new", "app.py"), os.path.join(self.folder, "plan.md"),
                     os.path.join(self.workspace, "notes.md"), os.path.join(self.other, "CLAUDE.md"),
                     os.path.join(self.other, ".tutor-agent", "memory", "INDEX.md"), os.path.join(elsewhere, "a.py")):
            r = self.edit(path)
            self.assertEqual((r.returncode, r.stderr), (0, ""), path)

    def test_what_the_scripts_record_is_not_edited_by_hand(self):
        link = os.path.join(self.workspace, "link.json")
        os.symlink(os.path.join(self.folder, "task.json"), link)
        ours = os.path.relpath(self.folder, self.workspace)
        for path in (*(os.path.join(self.folder, name) for name in ("task.json", "review.json", "feedback.json", "runs/unit_tests-1.json", "runs/unit_tests-1.log",
                                                                    "TASK.json", "runs/../task.json", "../new-2/task.json")), f"{ours}/task.json", link):
            for session in ("s1", "s2"):
                r = self.edit(path, session)
                self.assertEqual(r.returncode, 2, path)
                self.assertIn("save_task.py", r.stderr)
        for path in (*(os.path.join(self.folder, name) for name in ("verification.json", "plan.md", "corrections.md", "e2e-checks.cjs", "e2e/task.json")),
                     os.path.join(self.worktree, "task.json"), os.path.join(self.worktree, "runs", "a.json"), os.path.join(self.workspace, "task.json")):
            r = self.edit(path)
            self.assertEqual((r.returncode, r.stderr), (0, ""), path)

    def test_before_there_is_a_worktree_and_after_the_ticket(self):
        subprocess.run(["git", "init", "-q", self.other], check=True)
        path = os.path.join(self.other, "app.py")
        self.save("task.json", json.dumps({**self.task, "worktree": {}}))
        self.assertEqual(self.edit(path).returncode, 2)
        self.save("task.json", json.dumps({**self.task, "state": "COMPLETED"}))
        self.assertEqual(self.edit(path).returncode, 0)

    def test_without_a_ticket_an_edit_does_not_need_git(self):
        path = os.path.join(self.other, "app.py")
        for session, code in (("s2", 0), ("s1", 2)):
            data = {"cwd": self.workspace, "session_id": session, "tool_input": {"file_path": path}}
            r = subprocess.run([sys.executable, "-B", SCRIPT], input=json.dumps(data), capture_output=True, text=True,
                               env={**os.environ, "PATH": self.folder})  # no git there
            self.assertEqual(r.returncode, code, r.stderr)

    def test_a_workspace_that_is_the_repository_itself(self):
        subprocess.run(["git", "init", "-q", self.workspace], check=True)
        self.assertEqual(self.edit(os.path.join(self.workspace, "app.py")).returncode, 2)
        for path in (os.path.join(self.worktree, "app.py"), os.path.join(self.folder, "plan.md"), os.path.join(self.workspace, "CLAUDE.md")):
            self.assertEqual(self.edit(path).returncode, 0, path)

    def test_the_hook_sees_every_tool_that_edits(self):
        with open(os.path.join(os.path.dirname(SCRIPT), os.pardir, os.pardir, "hooks", "hooks.json"), encoding="utf-8") as f:
            seen = {name for entry in json.load(f)["hooks"]["PreToolUse"] for name in entry["matcher"].split("|")}
        self.assertEqual(seen, {"Bash", "Edit", "Write", "NotebookEdit"})

    def test_input_it_cannot_read_blocks_and_says_so(self):
        for text in ("", "[]", "{}", '{"cwd": 1, "tool_input": {"command": "git push"}}'):
            r = subprocess.run([sys.executable, "-B", SCRIPT], input=text, capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, text)
            self.assertIn("the plugin's own check failed", r.stderr)
            self.assertNotIn("Traceback", r.stderr)

    def test_a_check_that_cannot_run_blocks(self):
        with open(os.path.join(os.path.dirname(SCRIPT), os.pardir, os.pardir, "hooks", "hooks.json"), encoding="utf-8") as f:
            for entry in json.load(f)["hooks"]["PreToolUse"]:
                self.assertEqual([hook["onFailure"] for hook in entry["hooks"]], ["block"])


if __name__ == "__main__":
    unittest.main()
