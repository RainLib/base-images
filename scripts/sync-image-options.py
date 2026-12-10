"""Generate workflow choices from the Dockerfiles in the Git index."""

import difflib
import os
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

from plan import IMAGE_NAME

WORKFLOW = ".github/workflows/base-images.yml"
DOCKERFILES = ":(glob)images/*/Dockerfile"
BEGIN = b"          # BEGIN generated image choices"
END = b"          # END generated image choices"


def git(*arguments, input=None):
    return subprocess.run(
        ["git", *arguments], input=input, stdout=subprocess.PIPE, check=True
    ).stdout


def render_choices(workflow, names):
    before, begin, remainder = workflow.partition(BEGIN)
    old_choices, end, after = remainder.partition(END)
    if not begin or not end:
        raise ValueError(f"generated image choice markers are missing from {WORKFLOW}")

    newline = b"\r\n" if old_choices.startswith(b"\r\n") else b"\n"
    choices = [f"          - '{name}'".encode("ascii") for name in names]
    return before + begin + newline.join([b"", *choices, b""]) + end + after


def main():
    if not git("ls-files", "--cached", "--", WORKFLOW):
        return

    paths = git("ls-files", "--cached", "-z", "--", DOCKERFILES).split(b"\0")
    names = sorted({PurePosixPath(os.fsdecode(path)).parent.name for path in paths if path})
    for name in names:
        if not re.fullmatch(IMAGE_NAME, name):
            raise ValueError(f"invalid image directory name: {name!r}")

    staged = git("show", f":{WORKFLOW}")
    updated = render_choices(staged, names)
    if staged == updated:
        return

    patch = b"".join(
        difflib.diff_bytes(
            difflib.unified_diff,
            staged.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            f"a/{WORKFLOW}".encode("ascii"),
            f"b/{WORKFLOW}".encode("ascii"),
        )
    )
    git("apply", "--cached", input=patch)

    path = Path(WORKFLOW)
    if path.is_file() and not path.is_symlink():
        working = path.read_bytes()
        if BEGIN in working and END in working:
            updated_working = render_choices(working, names)
            if working != updated_working:
                path.write_bytes(updated_working)
    print(f"Synced image choices in {WORKFLOW}.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Could not synchronize image choices: {error}")
