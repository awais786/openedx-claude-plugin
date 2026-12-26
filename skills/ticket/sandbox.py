"""Run a command of an untrusted project in a container that has none of your credentials. Standard library only.

    python3 sandbox.py <worktree> --image <image> [--network] -- <shell command>
    python3 sandbox.py <worktree> --remove      # delete this worktree's volumes

The container sees the worktree and a home folder of its own (/sandbox, a volume that keeps what was installed), and nothing else of
this machine: not your home folder, no environment variables, no Docker socket. It does see the checkout's whole .git folder, so
use a clone made for this, not one with your own branches; one with a password or token in its settings is refused. A Python image gets a virtualenv there, first on
PATH. Git's files are read-only, so the project cannot plant a hook or a setting that Git would run here later. A repository
inside the worktree could still hold such settings, and a link in it could lead to a file of yours: when there is one, before or after
the command, the exit code is 3. The network is
off unless --network is given, for installing; it then reaches the internet, and what listens on this machine and its network. It never downloads an image: when one is missing it says so, and downloading is the
developer's decision. The command runs in `sh`; the exit code is the command's.
"""

import argparse
import hashlib
import os
import re
import subprocess
import sys


def volume(worktree, image=""):
    name = "ticket-sandbox-" + hashlib.sha256(worktree.encode()).hexdigest()[:12] + "-"
    return name + re.sub(r"[^A-Za-z0-9_.]+", "-", image)


def docker_command(worktree, git_dir, image, network, command):
    args = ["docker", "run", "--rm", "--init", "--pull", "never", "--user", "0", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--pids-limit", "2048", "--memory", "4g"]
    if not network:
        args += ["--network", "none"]
    args += ["-v", f"{worktree}:{worktree}", "-v", f"{worktree}/.git:{worktree}/.git:ro", "-v", f"{git_dir}:{git_dir}:ro",
             "-v", f"{volume(worktree, image)}:/sandbox", "-w", worktree]
    for key, value in {"HOME": "/sandbox", "PYTHONDONTWRITEBYTECODE": "1", "UV_PROJECT_ENVIRONMENT": "/sandbox/venv",
                       "UV_LINK_MODE": "copy", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory",
                       "GIT_CONFIG_VALUE_0": "*"}.items():
        args += ["-e", f"{key}={value}"]
    # An image may have a Python that cannot make a virtualenv, such as Node's: then the command runs without one.
    setup = ("if command -v python3 >/dev/null && ! [ -x /sandbox/venv/bin/pip ]; then "
             "python3 -m venv /sandbox/venv >/dev/null 2>&1 || rm -rf /sandbox/venv; fi; "
             "[ -d /sandbox/venv ] && export PATH=/sandbox/venv/bin:$PATH; ")
    return args + ["--entrypoint", "sh", image, "-c", setup + command]


def run(args):
    return subprocess.run(args, capture_output=True, text=True, check=False)


def nested(worktree, git_dir):
    """Repositories inside the worktree, whose settings Git would follow here. A submodule's are in the read-only folder."""
    out = []
    for folder, _, _ in os.walk(worktree):
        path = os.path.join(folder, ".git")  # asked of the file system, which may not see a difference in .GIT
        if folder == worktree or not os.path.lexists(path):
            continue
        if os.path.isfile(path) and not os.path.islink(path):
            with open(path, encoding="utf-8", errors="replace") as f:
                target = f.read(4096).strip()
            real = os.path.realpath(os.path.join(folder, target[len("gitdir:"):].strip()))
            if target.startswith("gitdir:") and real.startswith(os.path.realpath(git_dir) + os.sep):
                continue
        out.append(path)
    return out


def links_out(worktree, git_dir):
    """Links to a file or folder of the developer: whoever edits the project's file here would change that one."""
    inside = tuple(os.path.realpath(path) + os.sep for path in (worktree, git_dir))
    home, out, folders = os.path.realpath(os.path.expanduser("~")) + os.sep, [], [worktree]
    while folders:
        try:
            with os.scandir(folders.pop()) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        folders.append(entry.path)
                    if not entry.is_symlink():
                        continue
                    target = os.path.realpath(entry.path)
                    if (target + os.sep).startswith(inside + ("/dev/",)):
                        continue
                    # Links to a system file, or to one that exists only in the container, do no harm.
                    if (target + os.sep).startswith(home) or os.access(target, os.W_OK):
                        out.append(f"{entry.path} -> {target}")
        except PermissionError:
            continue
    return out


def refuse_planted(worktree, git_dir):
    repositories, links = nested(worktree, git_dir), links_out(worktree, git_dir)
    if repositories:
        print("STOP: a Git repository is inside the worktree. `git status` could run its commands on this machine, so run no git "
              "command here and show the developer:", *repositories, sep="\n")
    if links:
        print("STOP: a link in the worktree leads to a file or folder of this machine. Read and edit nothing through it, and show the "
              "developer:", *links, sep="\n")
    return bool(repositories or links)


def has_credentials(worktree):
    settings = run(["git", "-C", worktree, "config", "--local", "--list"]).stdout
    return bool(re.search(r"://[^/\s]*:[^/\s]*@|://(?!git@)[^/\s]+@|^http\..*extraheader=|^credential\..*helper=.*store", settings, re.M | re.I))


def remove(worktree):
    names = run(["docker", "volume", "ls", "-q", "-f", f"name={volume(worktree)}"]).stdout.split()
    names = [name for name in names if name.startswith(volume(worktree))]
    done = run(["docker", "volume", "rm", *names]) if names else None
    print("removed: " + (", ".join(names) or "nothing") if not done or not done.returncode else done.stderr.strip())
    return done.returncode if done else 0


def main(argv):
    split = argv.index("--") if "--" in argv else len(argv)
    parser = argparse.ArgumentParser(description="Run an untrusted project's command in a container")
    parser.add_argument("worktree")
    parser.add_argument("--image", help="an image that is already on this machine")
    parser.add_argument("--network", action="store_true")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args(argv[:split])
    worktree, command = os.path.realpath(args.worktree), " ".join(argv[split + 1:])
    if args.remove:
        return remove(worktree)
    if not command or not args.image:
        print(__doc__)
        return 2
    found = run(["git", "-C", worktree, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel"])
    lines = found.stdout.split("\n")
    if found.returncode or os.path.realpath(lines[1]) != worktree:
        print(f"{worktree} is not the top folder of a Git checkout")
        return 2
    if has_credentials(worktree):
        print("This checkout's Git settings hold a password or a token, which the project's code could read. Use a clean clone.")
        return 2
    if refuse_planted(worktree, lines[0]):
        return 3
    image = args.image
    if run(["docker", "image", "inspect", image]).returncode:
        print(f"The image {image} is not on this machine, or Docker is not running. Ask the developer before `docker pull`.")
        return 2
    try:
        code = subprocess.run(docker_command(worktree, lines[0], image, args.network, command), check=False).returncode
    finally:
        planted = refuse_planted(worktree, lines[0])
    return 3 if planted else code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
