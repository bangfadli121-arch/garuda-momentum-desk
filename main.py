"""Sandbox entrypoint: copy PREDICTED.json to the output directory.

The live bot (bot.py) runs on the entrant's own machine against
predicted.gg paper markets. This sandbox program runs offline with no
secrets; it only hands the bind-by-receipt file to the grader.
"""

import os
import shutil
import sys
from pathlib import Path


def main() -> int:
    bot_dir = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot"))
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    source = bot_dir / "PREDICTED.json"
    if not source.is_file():
        # Local runs: PREDICTED.json sits beside this file.
        source = Path(__file__).resolve().parent / "PREDICTED.json"
    try:
        shutil.copyfile(source, output_dir / "PREDICTED.json")
    except OSError as exc:
        print(f"cannot copy PREDICTED.json: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
