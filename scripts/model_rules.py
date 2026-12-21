#!/usr/bin/env python3
"""Install or remove this repo's model-choice rules for delegated work.

  install    copy rules/MODELS.md to ~/.claude/MODELS.md and add an
             `@MODELS.md` import line to ~/.claude/CLAUDE.md (created if missing)
  uninstall  remove that file and that line; CLAUDE.md itself is deleted only
             when nothing else is left in it

Every other line of CLAUDE.md is left untouched. Idempotent both ways.
"""
import shutil
import sys
from pathlib import Path

CLAUDE = Path.home() / ".claude"
RULES = CLAUDE / "MODELS.md"
MEMORY = CLAUDE / "CLAUDE.md"
IMPORT = "@MODELS.md"
SOURCE = Path(__file__).resolve().parent.parent / "rules" / "MODELS.md"


def memory_lines():
    return MEMORY.read_text(encoding="utf-8").splitlines() if MEMORY.exists() else []


def install():
    CLAUDE.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE, RULES)
    lines = memory_lines()
    if IMPORT not in (line.strip() for line in lines):
        MEMORY.write_text("\n".join([*lines, IMPORT]) + "\n", encoding="utf-8")
    print(f"Installed model rules: {RULES}, imported from {MEMORY}.")


def uninstall():
    RULES.unlink(missing_ok=True)
    lines = memory_lines()
    kept = [line for line in lines if line.strip() != IMPORT]
    if kept != lines:
        if any(line.strip() for line in kept):
            MEMORY.write_text("\n".join(kept) + "\n", encoding="utf-8")
        else:
            MEMORY.unlink()
    print("Removed model rules.")


if __name__ == "__main__":
    actions = {"install": install, "uninstall": uninstall}
    if len(sys.argv) != 2 or sys.argv[1] not in actions:
        sys.exit("usage: model_rules.py install|uninstall")
    actions[sys.argv[1]]()
