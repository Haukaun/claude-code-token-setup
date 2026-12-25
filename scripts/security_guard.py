#!/usr/bin/env python3
"""PreToolUse security guard for Claude Code's Bash tool.

Reads the tool call as JSON on stdin and either blocks it ("deny") or forces a
confirmation ("ask") when the command matches a dangerous pattern. Anything that
doesn't match is passed through untouched (exit 0, no output) so normal
permission handling still applies.

Design notes / limits:
  * This matches command TEXT. It stops catastrophic accidents; it is NOT a
    defense against a determined adversary (obfuscation, base64, aliases, env
    indirection can slip past). Treat it as a seatbelt, not a firewall.
  * It fails OPEN: any parsing error or unexpected input exits 0 (allow), so a
    bug here never bricks your shell.
  * It only inspects the Bash tool. To keep the Read tool out of .env files too,
    add deny rules such as `Read(//**/.env)` to ~/.claude/settings.json.

Tiers (all enabled):
  1. DENY  — catastrophic, ~zero false positives.
  2. ASK   — risky but sometimes legit; forces a confirm.
  3. DENY  — commits that would add a secret, and reads of .env files.

Text that is only searched for or printed (grep patterns, echo, commit messages)
is ignored, so mentioning a dangerous command is not the same as running it.
"""
import base64
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
import time


# ---------------------------------------------------------------------------
# Tier 1 — hard DENY (regex, reason). Case-insensitive.
# ---------------------------------------------------------------------------
DENY_PATTERNS = [
    # Fork bomb (classic and near variants).
    (r":\s*\(\s*\)\s*\{.*\|\s*:\s*&", "fork bomb"),
    (r"\|\s*:\s*&\s*\}\s*;\s*:", "fork bomb"),
    # Disk / device destroyers.
    (r"\bdd\b[^\n]*\bof=/dev/(sd|nvme|disk|hd|mmcblk|vd|rdisk)", "dd writing to a raw disk device"),
    (r"\bmkfs(\.\w+)?\b", "mkfs (formatting a filesystem)"),
    (r">\s*/dev/(sd|nvme|disk|hd|mmcblk|vd|rdisk)", "redirect onto a raw disk device"),
    (r"\bdiskutil\b[^\n]*\b(erase\w*|partitionDisk|zeroDisk|randomDisk|secureErase|deleteContainer)\b",
     "diskutil erasing a disk"),
    (r"\bfind\s+(/|~|\$\{?HOME\}?|/(Users|home)/[^/\s]+)/?\s+(-type\s+\w\s+)?(-delete\b|-exec(dir)?\s+rm\b)",
     "find deleting everything under / or your home folder"),
    # Reverse / bind shells.
    (r">&?\s*/dev/(tcp|udp)/", "reverse shell via /dev/tcp"),
    (r"\bnc\b[^\n]*\s-e\b", "netcat with -e (reverse shell)"),
    (r"\bncat\b[^\n]*--exec\b", "ncat --exec (reverse shell)"),
    # Recursive permission / ownership nukes on system roots.
    (r"\bchmod\b\s+-R?\s*[0-7]*7{2,3}\s+/(?:\s|$)", "chmod -R 777 on /"),
    (r"\bchmod\b\s+-R\b[^\n]*\s(/|/etc|/usr|/bin|/System|~|\$\{?HOME\}?)(\s|$|/)", "recursive chmod on a system path"),
    (r"\bchown\b\s+-R\b[^\n]*\s(/|/etc|/usr|/bin|/System)(\s|$|/)", "recursive chown on a system path"),
    # History / detection-evasion wiping.
    (r"\bhistory\b\s+-c\b", "clearing shell history"),
    (r"\bunset\s+HISTFILE\b", "disabling shell history"),
    (r"\brm\b[^\n]*\.(bash|zsh|sh)_history", "deleting shell history"),
    (r">\s*~?/?\.(bash|zsh|sh)_history\b", "truncating shell history"),
    (r"\bshred\b", "shred (unrecoverable wipe)"),
]

# ---------------------------------------------------------------------------
# Tier 2/3 — ASK (force a confirm).
# ---------------------------------------------------------------------------
ASK_PATTERNS = [
    # Pipe-to-shell from the internet.
    (r"\b(curl|wget)\b[^|\n]*\|\s*(sudo\s+)?(sh|bash|zsh)\b", "piping a downloaded script straight into a shell"),
    (r"\b(sh|bash|zsh|source|eval)\s+(-\w+\s+)*(<|\$)\s*\(\s*(curl|wget)\b", "running a downloaded script in a shell"),
    # Git data-loss / history rewrites.
    (r"\bgit\b[^\n;|&]*\bpush\b[^\n;|&]*(--force(?!-with-lease)|\s-f\b|\s\+\w)", "git force push"),
    (r"\bgit\b[^\n]*\breset\b[^\n]*--hard\b", "git reset --hard (discards changes)"),
    (r"\bgit\b[^\n]*\bclean\b[^\n]*-[a-eg-z]*f", "git clean -f (deletes untracked files)"),
    (r"\bgit\b\s+checkout\s+\.\s*$", "git checkout . (discards working changes)"),
    (r"\bgit\b\s+restore\s+\.", "git restore . (discards working changes)"),
    # Privilege escalation.
    (r"\bsudo\b", "sudo (privilege escalation)"),
    # Reading credential/secret files.
    (r"\b(cat|less|more|head|tail|cp|scp|rsync|base64|xxd|tar|zip|nc)\b[^\n;|&]*"
     r"(\.ssh/id_|id_rsa|id_ed25519|\.aws/credentials|\.pem\b|\.p12\b|"
     r"\.npmrc|\.pypirc|\.docker/config\.json|\.kube/config|\.claude/settings)",
     "reading a credential/secret file"),
    # Clobbering shell / tool config.
    (r">>?\s*~?/?\.(zshrc|bashrc|bash_profile|profile|zprofile)\b", "writing to a shell rc file"),
    (r">>?\s*[^\s;|&]*\.claude/settings", "writing to Claude Code settings"),
    # Broad process kills.
    (r"\bkill\b\s+-(9|KILL)\s+-1\b", "kill -9 -1 (kills all your processes)"),
]

# Secret shapes scanned in the lines a commit adds (Tier 3).
SECRET_PATTERNS = [
    (r"AKIA[0-9A-Z]{16}", "AWS access key"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key"),
    (r"AIza[0-9A-Za-z_\-]{35}", "Google API key"),
    (r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50}", "GitHub token"),
    (r"xox[baprs]-[A-Za-z0-9-]{10}", "Slack token"),
    (r"sk-ant-[A-Za-z0-9_\-]{30}", "Anthropic API key"),
    (r"sk-(proj|svcacct|admin)-[A-Za-z0-9_\-]{30}|\bsk-[A-Za-z0-9]{48}\b", "OpenAI API key"),
    (r"\b[sr]k_live_[A-Za-z0-9]{20}", "Stripe live key"),
    (r"\bsb_secret_[A-Za-z0-9_\-]{20}", "Supabase secret key"),
    (r"(?i)(secret|token|passw(or)?d|api[_-]?key)[\"']?\s*[:=]\s*[\"']"
     r"(?=[^\"']*[0-9])(?=[^\"']*[A-Za-z])[A-Za-z0-9_\-/+]{24,}={0,2}[\"']", "hardcoded secret assignment"),
]
# Supabase's legacy keys are JWTs; the anon one is public, only service_role is a secret.
_JWT = re.compile(r"\beyJ[\w-]+\.(eyJ[\w-]+)\.[\w-]+")

# rm targets: system-fatal → deny; cwd-wipe → ask.
_RM_DENY_EXACT = {"/", "/*", "~", "~/", "$HOME", "${HOME}", "$HOME/", "${HOME}/",
                  "~/*", "$HOME/*", "${HOME}/*"}
_RM_ASK_EXACT = {".", "./", "..", "../", "*"}


def _decision(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": f"security-guard: {reason}",
    }}))
    sys.exit(0)


def _rm_target_severity(op):
    o = re.sub(r"^/(Users|home)/[^/*]+", "~", op.strip().strip("\"'"))
    if o in _RM_DENY_EXACT:
        return "deny"
    if o in _RM_ASK_EXACT:
        return "ask"
    # Absolute single-level dir (e.g. /etc, /usr, /Users, optional trailing /*).
    if re.fullmatch(r"/[A-Za-z0-9._-]+/?\*?", o):
        return "deny"
    # The folders in your home directory that hold everything you own.
    if re.fullmatch(r"(~|\$\{?HOME\}?)/(Documents|Desktop|Downloads|Library|Pictures|Movies|Music|\.ssh)/?\*?", o):
        return "deny"
    # ~ or $HOME with a trailing wildcard.
    if re.fullmatch(r"(~|\$\{?HOME\}?)/\*?", o):
        return "deny"
    return None


def check_rm(cmd):
    """Return ('deny'|'ask', reason) for a dangerous rm, else None."""
    worst = None
    for seg in re.split(r"[;&|]+|\s&&\s|\s\|\|\s", cmd):
        tokens = re.sub(r"[\"'`()]", " ", seg).split()
        idx = next((i for i, t in enumerate(tokens)
                    if t.split("/")[-1] == "rm"), None)
        if idx is None:
            continue
        flags, operands, end_opts = "", [], False
        for t in tokens[idx + 1:]:
            if t == "--":
                end_opts = True
            elif not end_opts and t.startswith("--"):
                flags += {"--recursive": "r", "--force": "f"}.get(t, "")
            elif not end_opts and t.startswith("-") and len(t) > 1:
                flags += t[1:]
            else:
                operands.append(t)
        if "r" not in flags.lower():
            continue  # non-recursive rm is not catastrophic
        for op in operands:
            sev = _rm_target_severity(op)
            if sev == "deny":
                return "deny", f"rm -r targeting {op!r}"
            if sev == "ask":
                worst = worst or ("ask", f"rm -r targeting {op!r}")
    return worst


# --- .env files: block commands that would print one into Claude's context ----
_ENV_SAFE = r"(?!\.(?:example|sample|template|dist)\b)"
# A .env mention inside code; `process.env` and `import.meta.env` don't match.
_ENV_IN_CODE = re.compile(r"(?<![\w)\]\\])\.env" + _ENV_SAFE + r"(?![\w-])")
# A whole argument naming one: .env, ../app/.env.local, @.env, .env*
_ENV_PATH = re.compile(r"@?(?:.*/)?\.env" + _ENV_SAFE + r"(?:[.*?][\w.*?-]*)?")
_WRAPPERS = {"sudo", "command", "env", "time", "nohup", "xargs", "rtk", "proxy", "bypass"}
_GREPS = {"grep", "egrep", "fgrep", "rg", "ag"}
_READERS = _GREPS | {"cat", "bat", "less", "more", "head", "tail", "sed", "awk", "cut", "sort",
                     "uniq", "nl", "tac", "strings", "xxd", "od", "hexdump", "base64", "diff",
                     "jq", "curl"}
_COPIERS = {"cp", "scp", "rsync", "tar", "zip", "nc"}
_INTERPRETER = re.compile(r"(python[\d.]*|node|deno|bun|ruby|perl|php|bash|sh|zsh)")
_HEREDOC = re.compile(r"(?P<head>[^\n]*)<<-?\s*(['\"]?)(?P<tag>\w+)\2(?P<rest>[^\n]*)\n"
                      r"(?P<body>.*?)(?:\n\s*(?P=tag)(?=\s|$)|\Z)", re.S)


def _split(cmd):
    """Split a command line into (words, following operator) pairs, respecting quotes."""
    lex = shlex.shlex(cmd.replace("\\\n", " "), posix=True, punctuation_chars=";|&()<>\n")
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    parts, words = [], []
    for tok in lex:
        if set(tok) <= set(";|&()\n"):
            parts.append((words, tok))
            words = []
        else:
            words.append(tok)
    return parts + [(words, "")]


def _strip_heredocs(cmd):
    """Return (cmd without heredoc bodies, the bodies that are fed to an interpreter)."""
    code = []

    def drop(m):
        words = re.findall(r"[\w./-]+", re.split(r"[;|&]", m["head"])[-1])
        if any(_INTERPRETER.fullmatch(os.path.basename(w)) for w in words):
            code.append(m["body"])
        return m["head"] + m["rest"]

    return _HEREDOC.sub(drop, cmd), code


def _executed_text(cmd):
    """The command without text that is only searched for, printed or stored."""
    if re.search(r"\|\s*(sudo\s+)?(ba|z)?sh\b", cmd):
        return cmd  # printed text may be run
    try:
        stripped, code = _strip_heredocs(cmd)
        out = []
        for words, op in _split(stripped):
            bare = [w for w in words if not re.match(r"\w+=", w) and w not in _WRAPPERS]
            name = os.path.basename(bare[0]) if bare else ""
            if name in _GREPS | {"echo", "printf"} or (
                    name in ("git", "gh") and set(bare[1:4]) & {"commit", "log", "grep", "tag", "pr", "issue", "release"}):
                words = [name] + [w for i, w in enumerate(words[1:], 1)
                                  if "$(" in w or "`" in w or ">" in w or ">" in words[i - 1]]
            out += words + [op]
        return " ".join(out + code)
    except ValueError:
        return cmd  # unbalanced quotes: check the raw text


def _has_env_file(root):
    """True if a .env file is under root, or if looking takes too long to tell."""
    if not os.path.isdir(root):
        return bool(_ENV_PATH.fullmatch(root))
    deadline = time.monotonic() + 1
    for _, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("node_modules", ".git")]
        if any(_ENV_PATH.fullmatch(f) for f in files) or time.monotonic() > deadline:
            return True
    return False


def _recursive_grep_hits_env(args, targets, cwd):
    short = "".join(a[1:] for a in args if re.fullmatch(r"-[A-Za-z]+", a))
    if not (set(short) & set("rR") or "--recursive" in args) or set(short) & set("lLcq"):
        return False
    globs = {"--exclude": [], "--include": []}
    for i, a in enumerate(args):
        name, eq, value = a.partition("=")
        if name in globs:
            globs[name].append(value if eq else "".join(args[i + 1:i + 2]))
    names = (".env", ".env.local")
    if all(any(fnmatch.fnmatch(n, g) for g in globs["--exclude"]) for n in names):
        return False
    if globs["--include"] and not any(fnmatch.fnmatch(n, g) for n in names for g in globs["--include"]):
        return False
    return any("$" in t or "`" in t or _has_env_file(os.path.join(cwd, os.path.expanduser(t)))
               for t in targets or ["."])


def check_env_files(cmd, cwd):
    """Return ('deny'|'ask', reason) if the command would expose a .env file, else None.

    shortcut: a script file that opens .env itself is not seen, only inline code;
    use Claude Code's sandbox if that must be blocked too.
    """
    stripped, inline = _strip_heredocs(cmd)
    segments = [words for words, _ in _split(stripped) if words]
    uses_xargs = any("xargs" in seg for seg in segments)
    denied = "deny", ("this would print a .env file; if a command needs the values, "
                      "load them with `set -a; . ./.env; set +a`")
    worst = None
    for seg in segments:
        if any(a == "<" and _ENV_PATH.fullmatch(b) for a, b in zip(seg, seg[1:])):
            return denied
        # Drop output redirects, leading VAR=x assignments and wrapper commands.
        words = [w for i, w in enumerate(seg) if set(w) - set("<>") and not (i and ">" in seg[i - 1])]
        while words and (re.match(r"\w+=", words[0]) or os.path.basename(words[0]) in _WRAPPERS):
            words.pop(0)
        if not words:
            continue
        name, args = os.path.basename(words[0]), words[1:]
        if name == "cd" and args:
            cwd = os.path.join(cwd, os.path.expanduser(args[-1]))
        files = [a for a in args if not a.startswith("-")]
        if name in _GREPS | {"sed", "awk"} and not any(re.match(r"-[ef]$|--(regexp|expression|file)", a) for a in args):
            files = files[1:]  # the first one is the pattern or script
        names_or_counts = name in _GREPS and any(re.fullmatch(r"-[A-Za-z]*[lLcq][A-Za-z]*", a) for a in args)
        if name in _READERS and not names_or_counts and any(_ENV_PATH.fullmatch(f) for f in files):
            return denied
        if name in ("grep", "egrep", "fgrep") and _recursive_grep_hits_env(args, files, cwd):
            return "deny", "this recursive grep would print .env files; add --exclude='.env*'"
        if name == "find" and (uses_xargs or "-exec" in args) and any(
                _ENV_PATH.fullmatch(b) for a, b in zip(args, args[1:]) if a in ("-name", "-path", "-iname")):
            return denied
        if name in _COPIERS and any(_ENV_PATH.fullmatch(f) for f in files[:-1]):
            worst = "ask", "copying a .env file"
        if _INTERPRETER.fullmatch(name):
            inline += [b for a, b in zip(args, args[1:]) if re.fullmatch(r"-\w*[cep]|--eval|--print", a)]
    if any(_ENV_IN_CODE.search(code) for code in inline):
        return denied
    return worst


def _added_lines(cwd, stage):
    """Lines a commit in cwd would add. `stage` lists what the same command stages first:
    None for nothing, [] for everything, else paths."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                              errors="replace", timeout=5).stdout
    diff = git("diff", "--cached", "-U0")
    text = ""
    if stage is not None:
        diff += git("diff", "-U0", "--", *stage)
        for path in git("ls-files", "-oz", "--exclude-standard", "--", *stage).split("\0")[:500]:
            full = os.path.join(cwd, path)
            if path and os.path.isfile(full) and os.path.getsize(full) < 1_000_000:
                with open(full, encoding="utf-8", errors="replace") as f:
                    text += f.read() + "\n"
    return "\n".join(ln[1:] for ln in diff.splitlines() if re.match(r"\+(?!\+\+ )", ln))[:5_000_000] + "\n" + text


def _is_service_role(match):
    body = match.group(1)
    try:
        return b"service_role" in base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except ValueError:
        return False


def check_commit_secrets(cmd, cwd):
    """If this commits, scan what it adds for secrets. The hook runs before the command,
    so files that an earlier `git add` in the same command stages are scanned too."""
    if not re.search(r"\bgit\b[^\n]*\bcommit\b", cmd):
        return None
    try:
        stage = None
        for words, _ in _split(_strip_heredocs(cmd)[0]):
            words = [w for w in words if w not in _WRAPPERS]
            if words[:1] == ["cd"] and len(words) > 1:
                cwd = os.path.join(cwd, os.path.expanduser(words[-1]))
            if words[:1] != ["git"]:
                continue
            repo, args = cwd, words[1:]
            while args and args[0] in ("-C", "-c"):
                if args[0] == "-C":
                    repo = os.path.join(cwd, os.path.expanduser(args[1]))
                args = args[2:]
            if args[:1] == ["add"]:
                paths = [a for a in args[1:] if not a.startswith("-")]
                everything = not paths or any("$" in p for p in paths) or stage == []
                stage = [] if everything else (stage or []) + paths
            elif args[:1] == ["commit"]:
                if any(re.fullmatch(r"-[a-zA-Z]*a[a-zA-Z]*|--all", a) for a in args):
                    stage = []
                text = _added_lines(repo, stage)
                for pat, label in SECRET_PATTERNS:
                    if re.search(pat, text):
                        return f"the commit would add what looks like a {label}"
                if any(_is_service_role(m) for m in _JWT.finditer(text)):
                    return "the commit would add a Supabase service_role key"
    except Exception:
        pass  # not a repo, git missing, unbalanced quotes → fail open
    return None


def main():
    try:
        payload = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # unparseable → fail open

    if payload.get("tool_name") != "Bash":
        sys.exit(0)
    cmd = (payload.get("tool_input") or {}).get("command", "")
    if not cmd:
        sys.exit(0)

    cwd = payload.get("cwd") or os.getcwd()
    text = _executed_text(cmd)

    # rm first (structured check).
    rm = check_rm(text)
    if rm and rm[0] == "deny":
        _decision("deny", f"blocked catastrophic delete — {rm[1]}")

    # Tier 1 hard blocks.
    for pat, reason in DENY_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            _decision("deny", f"blocked — {reason}")

    # Tier 3 commit secret scan (block).
    secret = check_commit_secrets(cmd, cwd)
    if secret:
        _decision("deny", f"blocked commit — {secret}")

    # .env files (block reads, confirm copies).
    try:
        env = check_env_files(cmd, cwd)
    except Exception:
        env = None  # e.g. unbalanced quotes → fail open
    if env:
        _decision(env[0], f"{'blocked' if env[0] == 'deny' else 'confirm'} — {env[1]}")

    # Ask tier (rm cwd-wipe + Tier 2/3 patterns).
    if rm and rm[0] == "ask":
        _decision("ask", f"confirm — {rm[1]}")
    for pat, reason in ASK_PATTERNS:
        if re.search(pat, text, re.IGNORECASE):
            _decision("ask", f"confirm — {reason}")

    sys.exit(0)  # no match → normal handling


if __name__ == "__main__":
    main()
