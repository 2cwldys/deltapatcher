"""The branch and commit a build is made from, written into it: deltapatcher/_build.py, before PyInstaller runs.

    python tools/stamp_build.py                              what git says is checked out here
    python tools/stamp_build.py --branch main --commit ID    as given (the Builds workflow); an empty --branch: none

A built DeltaPatcher reads it to know whether a branch has a newer build (deltapatcher/selfupdate.py). git does not
track the file, and a DeltaPatcher run from source never reads it. Without git, or outside a clone, both are empty.
"""

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "deltapatcher", "_build.py")


def git(*args):
    try:
        r = subprocess.run(["git", "-C", ROOT] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return ""
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""


def main(argv=None):
    p = argparse.ArgumentParser(description="write the branch and commit a build is made from")
    p.add_argument("--branch")
    p.add_argument("--commit")
    a = p.parse_args(argv)
    if (a.branch is None) != (a.commit is None):
        sys.exit("give --branch and --commit together, or neither")
    # a folder without its own .git may lie inside another repository, whose commit says nothing here
    own = os.path.exists(os.path.join(ROOT, ".git"))
    branch = a.branch if a.branch is not None else (git("symbolic-ref", "--short", "-q", "HEAD") if own else "")
    commit = a.commit if a.commit is not None else (git("rev-parse", "HEAD") if own else "")
    if commit and not re.match(r"^[0-9a-f]{40}$", commit):
        sys.exit("not a whole commit id: %s" % commit)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write('"""Written by tools/stamp_build.py: what this build was made from."""\n\nBRANCH = %s\nCOMMIT = %s\n'
                % (ascii(branch), ascii(commit)))
    print("built from %s" % (("%s %s" % (branch or "no branch,", commit[:7])) if commit else "an unknown commit"))


if __name__ == "__main__":
    main()
