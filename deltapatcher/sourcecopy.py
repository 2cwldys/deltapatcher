"""DeltaPatcher run from a git clone, kept up to date with a branch by git itself.

Only when the setting update_from names a branch. Looking asks the clone's own origin for the branch's newest commit
and changes nothing. Updating only ever moves the branch that is checked out forward: with another branch or none
checked out, changed files, or commits of its own in the way, it says so and changes nothing. It never stashes,
resets or switches anything, and git never asks for a password here.
"""

import os
import re
import shutil
import subprocess
import sys

from . import REPO
from .selfupdate import UpdateCheckError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SourceCopyError(UpdateCheckError):
    pass


def root():
    """The clone's folder; '' when this DeltaPatcher is a built program, was installed by pip, or git is missing."""
    if getattr(sys, "frozen", False) or not os.path.exists(os.path.join(ROOT, ".git")) or not shutil.which("git"):
        return ""
    return ROOT


def _git(args, timeout=60):
    """(exit code, output, the last line of what went wrong)"""
    # a git hook that runs DeltaPatcher hands over its own repository in these
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_PREFIX")}
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", LC_ALL="C")
    env.setdefault("GIT_SSH_COMMAND", "ssh -oBatchMode=yes")
    try:
        r = subprocess.run([shutil.which("git"), "-C", ROOT] + list(args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, env=env,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        raise SourceCopyError("git did not answer in %d seconds" % timeout)
    except OSError as e:
        raise SourceCopyError("git could not be run: %s" % e)
    wrong = [x.strip() for x in r.stderr.decode("utf-8", "replace").splitlines() if x.strip()]
    # an address with a name or password in it never reaches a message or the log
    return r.returncode, r.stdout.decode("utf-8", "replace").strip(), re.sub(r"://[^/@\s]+@", "://", wrong[-1] if wrong else "")


def _must(args, what, timeout=60):
    code, out, wrong = _git(args, timeout)
    if code:
        raise SourceCopyError("%s: %s" % (what, wrong or "git ended with %d" % code))
    return out


def checked_out():
    """The branch checked out; '' for none (a submodule, or a commit checked out by itself)."""
    code, out, _wrong = _git(["symbolic-ref", "--short", "-q", "HEAD"])
    return out if code == 0 else ""


def _here():
    commit = _must(["rev-parse", "HEAD"], "this clone has no commit")
    return "%s %s" % (checked_out() or "commit", commit[:7]), commit


def offer(branch, timeout=15):
    """The branch's newest commit on origin against this clone, in selfupdate.offer()'s terms."""
    current, commit = _here()
    out = {"from": branch, "found": None, "current": current, "latest": "", "newer": False, "why": "", "source": True,
           "unknown": False, "url": "https://github.com/%s/commits/%s" % (REPO, branch), "notes": ""}
    code, answer, wrong = _git(["ls-remote", "--exit-code", "origin", "refs/heads/" + branch], timeout)
    if code == 2:
        out["why"] = "origin has no branch %s" % branch
        return out
    if code:
        raise SourceCopyError("could not ask origin: %s" % (wrong or "git ended with %d" % code))
    newest = answer.split()[0]
    out["latest"] = "%s %s" % (branch, newest[:7])
    # in here already: the same commit, or one this clone has built on
    out["newer"] = newest != commit and _git(["merge-base", "--is-ancestor", newest, "HEAD"])[0] != 0
    return out


def update(branch):
    """The clone moved forward to the branch's newest commit: {current, then: what else to run}. SourceCopyError,
    with nothing changed, when it cannot be."""
    on = checked_out()
    if not on:
        raise SourceCopyError("this clone has no branch checked out (another repository may hold it at one commit): "
                              "nothing was changed. To follow %s here: git switch %s" % (branch, branch))
    if on != branch:
        raise SourceCopyError("this clone has the branch %s checked out, not %s: nothing was changed. "
                              "To follow it here: git switch %s" % (on, branch, branch))
    if _must(["status", "--porcelain", "--untracked-files=no"], "git status failed"):
        raise SourceCopyError("this clone has changed files: nothing was changed. Commit them or put them back first "
                              "(git status lists them)")
    before = _must(["rev-parse", "HEAD"], "this clone has no commit")
    remote = "refs/remotes/origin/" + branch
    _must(["fetch", "--quiet", "origin", "+refs/heads/%s:%s" % (branch, remote)], "could not fetch %s" % branch, 600)
    code, _out, wrong = _git(["merge", "--ff-only", "--quiet", remote], 600)
    if code:
        raise SourceCopyError("this clone could not move forward to %s: %s" % (branch, wrong or "git ended with %d" % code))
    changed = _must(["diff", "--name-only", before, "HEAD"], "git diff failed").splitlines()
    then = []
    if any(re.match(r"^requirements[^/]*\.txt$", f) for f in changed):
        then.append("Its Python packages changed: pip install -r requirements.txt")
    if "app/package-lock.json" in changed:
        then.append("The app's packages changed: npm ci, in the app folder")
    return {"current": _here()[0], "then": then}
