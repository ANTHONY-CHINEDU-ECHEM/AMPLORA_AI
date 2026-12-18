"""Fail if README.md contains hyphens, dashes or emoji (house style for this project).

Usage: python scripts/check_readme.py [PATH]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DASHES = re.compile(r"[\-\u2010\u2011\u2012\u2013\u2014\u2015\u2212]")
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


def main(path: Path) -> int:
    problems = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if DASHES.search(line):
            problems.append(f"{path}:{number}: hyphen or dash: {line.strip()[:90]}")
        if EMOJI.search(line):
            problems.append(f"{path}:{number}: emoji: {line.strip()[:90]}")
    for problem in problems:
        print(problem)
    print(f"{path}: {'OK' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "README.md")))
