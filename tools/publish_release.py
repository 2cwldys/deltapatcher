"""A release of DeltaPatcher, made when the version goes up (the Builds workflow runs it after every push to main).

    python tools/publish_release.py --repo OWNER/NAME --commit ID FOLDER

A version above the newest release's makes the release v<version> of that commit, and its tag. Any other version changes
nothing, so every push may run it. FOLDER holds every system's release files (dist/release/ of each build), under the
names they were built with: they carry the version, and self-update finds them by it. The text is
packaging/releases/<version>.md. gh makes a draft, uploads every file, and only then publishes it, so nobody is offered
half a release.

A release of this version made by hand for this very commit keeps its text and its files, and is given the files it
lacks. Needs GitHub's gh, signed in (GH_TOKEN).
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import publish_branch  # noqa: E402  (tools/publish_branch.py)
import version  # noqa: E402  (tools/version.py)
from deltapatcher.selfupdate import COMMIT_ID, is_newer  # noqa: E402
from publish_branch import SYSTEMS, labelled, must, published  # noqa: E402


def gather(folder, number):
    """The release files in `folder`, their paths. All three systems have to be there, and nothing else."""
    names = sorted(n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n)))
    missing = [s for s in SYSTEMS if not any("-cli-%s-" % s in n for n in names)]
    if missing:
        sys.exit("no files for %s in %s: nothing was published" % (", ".join(missing), folder))
    odd = [n for n in names if not labelled(n, number, "x")]
    if odd:
        sys.exit("not release files of %s: %s" % (number, ", ".join(odd)))
    return [os.path.join(folder, n) for n in names]


def newest(repo):
    """The version of the newest release, or '' when there is none yet."""
    code, out, wrong = publish_branch.gh("api", "repos/%s/releases/latest" % repo)
    if code and "HTTP 404" not in wrong:
        sys.exit("could not ask GitHub for the newest release: %s" % (wrong or code))
    return "" if code else json.loads(out)["tag_name"].lstrip("v")


def main(argv=None):
    p = argparse.ArgumentParser(description="publish the release of a new version")
    p.add_argument("--repo", required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("folder")
    a = p.parse_args(argv)
    if not COMMIT_ID.match(a.commit):
        sys.exit("not a whole commit id: %s" % a.commit)
    number = version.check(text=True)
    tag = "v" + number
    there = published(a.repo, tag)
    if there:
        if json.loads(must("api", "repos/%s/git/ref/tags/%s" % (a.repo, tag)))["object"]["sha"] != a.commit:
            print("%s is released already: nothing to do" % tag)
            return
        has = {x["name"] for x in there.get("assets") or []}
        files = [f for f in gather(a.folder, number) if os.path.basename(f) not in has]
        if files:
            must("release", "upload", tag, *(files + ["--repo", a.repo]))
        print("%s: %d files added to the release that was there" % (tag, len(files)))
        return
    before = newest(a.repo)
    if before and not is_newer(number, before):
        print("%s is not above the newest release (%s): nothing to do" % (number, before))
        return
    files = gather(a.folder, number)
    must("release", "create", tag, *(files + ["--repo", a.repo, "--title", tag, "--notes-file", version.notes(number),
                                              "--target", a.commit, "--latest"]))
    print("%s: %d files" % (tag, len(files)))


if __name__ == "__main__":
    main()
