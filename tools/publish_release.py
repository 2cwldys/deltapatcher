"""A release of DeltaPatcher, made from its tag (the Builds workflow runs it when a tag such as v1.2.3 is pushed).

    python tools/publish_release.py --repo OWNER/NAME --tag v1.2.3 FOLDER

FOLDER holds every system's release files (dist/release/ of each build), under the names they were built with: they
carry the version, and self-update finds them by it. The text is packaging/releases/<version>.md. gh makes a draft,
uploads every file, and only then publishes it, so nobody is offered half a release.

A release that is there already, made by hand with its tag say, keeps its text and its files, and is given the files
it lacks. Needs GitHub's gh, signed in (GH_TOKEN).
"""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import version  # noqa: E402  (tools/version.py)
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


def main(argv=None):
    p = argparse.ArgumentParser(description="publish the release of a tag")
    p.add_argument("--repo", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("folder")
    a = p.parse_args(argv)
    number = version.check(a.tag)
    files = gather(a.folder, number)
    there = published(a.repo, a.tag)
    if there:
        has = {x["name"] for x in there.get("assets") or []}
        files = [f for f in files if os.path.basename(f) not in has]
        if files:
            must("release", "upload", a.tag, *(files + ["--repo", a.repo]))
    else:
        must("release", "create", a.tag, *(files + ["--repo", a.repo, "--title", a.tag, "--notes-file", version.notes(number),
                                                    "--verify-tag"]))
    print("%s: %d files%s" % (a.tag, len(files), " added to the release that was there" if there else ""))


if __name__ == "__main__":
    main()
