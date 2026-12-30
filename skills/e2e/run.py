"""One end-to-end run in one command. Standard library only.

    python3 run.py <worktree> <checks.cjs> --proof <changed file.py> [--staff NAME ...] [--user NAME ...] [--setup FILE]
                   [--mount plugin|platform|none] [--mfe NAME --dist FOLDER] [--hidden]
    python3 run.py --stop           # after a run that was cut off: stop its servers
    python3 run.py --delete <run>   # only when the developer asks: delete the data of that one run

It starts a throwaway LMS (:8100) and Studio (:8101) from the worktree, proves that they run its code, makes the users, runs
the checks in Chrome (site.cjs; browser.cjs with --mfe), and always stops the servers. The data it made stays, to look at.
Needs `tutor` on the PATH, with TUTOR_ROOT and TUTOR_PLUGINS_ROOT set.

    --proof  a changed Python file, relative to the worktree: the servers must import exactly this file. Not with --mount none
    --staff  a superuser named e2e-NAME-<run>; --user: an ordinary one. All share a password made for this run
    --setup  Python for Studio's Django shell, run before the checks, with E2E_ORG and E2E_RUN in its environment
    --mount  plugin: installed from /mnt (default); platform: over /openedx/edx-platform; none: an MFE, or nothing in the containers

Every run has a <run> of its own, and its own organization E2E<run>, so it never meets another run's data. The checks
get both as `run` and `org`. It prints only results; the rest is in e2e-run.log and the servers' logs, next to the checks.
Exit code: 0 all passed, 1 a check failed, 2 it could not run. With --delete: 0 when nothing is left of that run.
"""

import argparse
import datetime
import hashlib
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SERVERS = {"lms": 8100, "cms": 8101}
PLATFORM = "/openedx/edx-platform"
SHOWN = ("E2E ",)


class Stop(Exception):
    """The run cannot go on; the message says why."""


def sh(*command, timeout=120, **kwargs):
    """Runs a command without a shell and returns its result, with both outputs as one text."""
    return subprocess.run([str(c) for c in command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=timeout,
                          check=False, **kwargs)


def port_used(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def answers(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status == 200
    except OSError:
        return False


def containers():
    return sh("docker", "ps", "-a", "--filter", "name=e2e-", "--format", "{{.Names}}").stdout.split()


def shell(service, script, env=None, timeout=300):
    """Runs a file in the Django shell of a throwaway server. The secrets in env stay out of the command."""
    names = [x for name in (env or {}) for x in ("-e", name)]
    return sh("docker", "exec", "-i", *names, f"e2e-{service}", "bash", "-c", f"cd {PLATFORM} && python manage.py {service} shell",
              input=Path(script).read_text(encoding="utf-8"), env={**os.environ, **(env or {})}, timeout=timeout)


class Run:
    def __init__(self, args):
        self.args = args
        self.run = datetime.datetime.now(datetime.timezone.utc).strftime("%m%d%H%M%S")
        self.org = f"E2E{self.run}"
        self.password = secrets.token_hex(16)
        self.users = {f"e2e-{name}-{self.run}": staff for names, staff in ((args.staff, "1"), (args.user, "0")) for name in names}
        self.worktree = Path(args.worktree).resolve()
        self.checks = Path(args.checks).resolve()
        self.log = self.checks.parent / "e2e-run.log"

    def say(self, text, show=True):
        text = text.replace(self.password, "***").rstrip()
        with self.log.open("a", encoding="utf-8") as log:
            log.write(text + "\n")
        for line in text.splitlines() if show else ():
            print(line[:300], flush=True)

    def before(self):
        """Everything that can be refused before anything is started."""
        if not self.checks.is_file():
            raise Stop(f"no such file: {self.checks}")
        if self.args.mount != "none":
            if not self.args.proof or not (self.worktree / self.args.proof).is_file():
                raise Stop("--proof must name a changed Python file, relative to the worktree")
        busy = containers() + [f"port {p}" for p in SERVERS.values() if port_used(p)]
        if busy:
            raise Stop(f"another run is going on, or was cut off: {', '.join(busy)}. Nothing was started")

    def start(self, service):
        mount, name = self.args.mount, self.worktree.name
        options = ["-e", f"E2E_ORG={self.org}", "-e", f"E2E_RUN={self.run}"]
        install = ""
        if mount == "platform":
            options += ["-v", f"{self.worktree}:{PLATFORM}"]
        elif mount == "plugin":
            options += ["-v", f"{self.worktree}:/mnt/{name}"]
            install = f"pip install -q -e '/mnt/{name}' && "
        if service == "cms":
            options += ["-v", f"{HERE / 'studio_settings'}:/openedx/e2e:ro", "-e", "PYTHONPATH=/openedx/e2e", "-e", "DJANGO_SETTINGS_MODULE=e2e_cms"]
        result = sh("tutor", "dev", "run", "--rm", "--no-deps", "-d", "--name", f"e2e-{service}", "-p", f"{SERVERS[service]}:8000", *options,
                    service, "bash", "-c", f"{install}./manage.py {service} runserver 0.0.0.0:8000")
        if result.returncode:
            raise Stop(f"e2e-{service} did not start: {result.stdout[-600:]}")
        with (self.checks.parent / f"e2e-{service}.log").open("w", encoding="utf-8") as log:
            subprocess.Popen(["docker", "logs", "-f", f"e2e-{service}"], stdout=log, stderr=log)  # ends with the container

    def wait(self, hosts):
        deadline = time.time() + 120
        for service, port in SERVERS.items():
            while not answers(f"http://{hosts[service]}:{port}/heartbeat"):
                if time.time() > deadline or f"e2e-{service}" not in containers():
                    raise Stop(f"e2e-{service} is not up: read the end of {self.checks.parent / f'e2e-{service}.log'}")
                time.sleep(2)

    def prove(self):
        """The file that Python imports in both servers is the one in the worktree."""
        file = Path(self.args.proof)
        package = next((p for p in reversed(file.parents) if (self.worktree / p / "__init__.py").is_file()), file.parent)
        inside = file.relative_to(package)
        code = ("import hashlib, importlib.util, sys; s = importlib.util.find_spec(sys.argv[1]);"
                "print(hashlib.sha256(open(list(s.submodule_search_locations)[0] + '/' + sys.argv[2], 'rb').read()).hexdigest())")
        want = hashlib.sha256((self.worktree / file).read_bytes()).hexdigest()
        for service in SERVERS:
            got = sh("docker", "exec", "-w", PLATFORM, f"e2e-{service}", "python", "-c", code, package.name, inside).stdout
            if want not in got:
                raise Stop(f"e2e-{service} does not run the worktree's {file}: {got[-300:]}")
        self.say(f"E2E servers run the worktree's {file} ({want[:12]})")

    def make_user(self, name):
        result = shell("lms", HERE / "make_user.py", {"E2E_USER": name, "E2E_PASSWORD": self.password, "E2E_STAFF": self.users[name]})
        if "USER " not in result.stdout:
            raise Stop(f"could not make {name}: {result.stdout[-600:]}")

    def check(self, hosts):
        env = {**os.environ, "E2E_PASSWORD": self.password, "E2E_ORG": self.org, "E2E_RUN": self.run, "E2E_SHOW": "0" if self.args.hidden else "1",
               "LMS_HOST": hosts["lms"], "CMS_HOST": hosts["cms"], "E2E_OUT": str(self.checks.parent / "e2e-screenshots")}
        runner = "site.cjs"
        if self.args.mfe:
            runner = "browser.cjs"
            env.update(E2E_MFE=self.args.mfe, E2E_DIST=str(Path(self.args.dist).resolve()), E2E_USER=next(iter(self.users)))
        result = sh("node", HERE / runner, self.checks, env=env, timeout=900)
        shown = [x for x in result.stdout.splitlines() if x.startswith(SHOWN)]
        self.say(result.stdout, show=False)
        for line in shown:
            print(line[:300].replace(self.password, "***"), flush=True)
        return result.returncode == 0

    def go(self):
        self.before()
        self.log.write_text(f"End-to-end run {self.run}, organization {self.org}, {self.worktree}\n", encoding="utf-8")
        hosts = {s: sh("tutor", "config", "printvalue", f"{s.upper()}_HOST").stdout.split()[-1] for s in SERVERS}
        passed = False
        try:
            with ThreadPoolExecutor() as pool:
                list(pool.map(self.start, SERVERS))
                self.wait(hosts)
                if self.args.mount != "none":
                    self.prove()
                list(pool.map(self.make_user, self.users))
            if self.args.setup:
                done = shell("cms", self.args.setup)
                self.say(done.stdout, show=False)
                if done.returncode or "Traceback" in done.stdout:
                    raise Stop(f"the setup failed: {done.stdout[-600:]}")
            passed = self.check(hosts)
        except (Stop, subprocess.TimeoutExpired) as error:
            self.say(f"E2E could not run: {error}")
            return 2
        finally:
            stopped = stop()
            self.say(f"E2E data kept: organization {self.org}, users {' '.join(self.users)}. To delete it: run.py --delete {self.run}")
            if not stopped:
                self.say(f"E2E servers still there: {' '.join(containers())}")
        return 0 if passed and stopped else 1


def stop():
    """Stops the throwaway servers, and only them. True when they are gone."""
    ours = {f"e2e-{s}" for s in SERVERS}
    running = sorted(ours & set(containers()))
    if running:
        sh("docker", "stop", "-t", "2", *running)
    for _ in range(10):
        if not ours & set(containers()):
            return True
        time.sleep(1)
    return False


def delete(run):
    """Deletes what that one run made, and shows what is left. Studio first: each server knows tables that the other does not."""
    if not re.fullmatch(r"\d{10}", run):
        raise Stop("--delete needs the number of one run, as the run printed it")
    nothing_left = True
    for service in ("cms", "lms"):
        out = sh("tutor", "dev", "run", "--rm", "--no-deps", "-T", "-e", f"E2E_RUN={run}", "-v", f"{HERE / 'cleanup.py'}:/openedx/e2e_cleanup.py:ro",
                 service, "bash", "-c", f"python manage.py {service} shell < /openedx/e2e_cleanup.py", timeout=300).stdout
        lines = [x for x in out.splitlines() if x.startswith(("FAILED", "LEFT"))]
        counts = [w for x in lines if x.startswith("LEFT") for w in x.split() if w.isdigit()]
        nothing_left &= bool(counts) and set(counts) == {"0"} and not any(x.startswith("FAILED") for x in lines)
        print("\n".join(lines) if counts else f"FAILED in {service}: {out[-400:]}")
    return nothing_left


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("worktree", nargs="?")
    parser.add_argument("checks", nargs="?")
    parser.add_argument("--proof")
    parser.add_argument("--staff", action="append", default=[])
    parser.add_argument("--user", action="append", default=[])
    parser.add_argument("--setup")
    parser.add_argument("--mount", choices=("plugin", "platform", "none"), default="plugin")
    parser.add_argument("--mfe")
    parser.add_argument("--dist")
    parser.add_argument("--hidden", action="store_true")
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--delete", metavar="RUN")
    args = parser.parse_args(argv)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so that a run that is ended still stops its servers
    if args.stop:
        return 0 if stop() else 1
    if args.delete:
        try:
            return 0 if delete(args.delete) else 1
        except Stop as error:
            parser.error(str(error))
    if not args.checks or not (args.staff or args.user) or bool(args.mfe) != bool(args.dist):
        parser.error("needs a worktree, the checks and a user; --mfe and --dist go together")
    try:
        return Run(args).go()
    except Stop as error:  # refused before anything was started
        print(f"E2E could not run: {error}")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
