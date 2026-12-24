"""Run a command of an untrusted project in a container that has none of your credentials. Standard library only.

    python3 sandbox.py <worktree> --image <image> [--network] -- <shell command>
    python3 sandbox.py <worktree> --remove      # delete this worktree's volumes

The container sees the worktree and a home folder of its own (/sandbox, a volume that keeps what was installed), and nothing else of
this machine: not your home folder, no environment variables, no Docker socket. A Python image gets a virtualenv there, first on
PATH. Git's files are read-only, so the project cannot plant a hook or a setting that Git would run here later. The network is off
unless --network is given, for installing. It never downloads an image: when one is missing it says so, and downloading is the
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
    image = args.image
    if run(["docker", "image", "inspect", image]).returncode:
        print(f"The image {image} is not on this machine, or Docker is not running. Ask the developer before `docker pull`.")
        return 2
    return subprocess.run(docker_command(worktree, lines[0], image, args.network, command), check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
