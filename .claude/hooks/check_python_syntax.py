"""PostToolUse hook: after Claude edits a Python file, check that it still parses.

Reads the hook event (JSON) on stdin. For an edited .py file inside the project,
compiles the source in memory (no .pyc is written). A syntax error is printed to
stderr with exit code 2, which Claude Code shows to Claude so it can fix the file
before tests or CI run. Anything else exits 0 silently.
"""
import json
import os
import sys


def main():
    try:
        event = json.load(sys.stdin)
    except (ValueError, OSError):
        return 0
    path = (event.get("tool_input") or {}).get("file_path")
    if not isinstance(path, str) or not path.endswith(".py"):
        return 0
    root = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    real = os.path.realpath(path)
    if not real.startswith(root + os.sep) or not os.path.isfile(real):
        return 0
    try:
        with open(real, "rb") as handle:
            compile(handle.read(), real, "exec")
    except SyntaxError as error:
        where = os.path.relpath(real, root)
        print(f"Python syntax error in {where}, line {error.lineno}: {error.msg}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
