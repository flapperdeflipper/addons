#!/usr/bin/env python3
"""Claude Code PreToolUse hook: agents never touch secrets files.

Blocks every tool call (built-in tools, Bash, MCP tools) whose input names:

- Home Assistant's secrets file and its copies: secrets.yaml, secrets.yml,
  secrets_removed.yaml, secrets.yaml.bak.*, ... (Helm chart templates/ excepted);
- .env files (examples excepted: *.example, env.example/);
- borgmatic configuration (/etc/borgmatic, /etc/borgmatic.d, ~/.config/borgmatic);
- the guard itself (Claude Code and OpenCode managed settings directories);
- `chattr -i` (ha's backup mountpoint is immutable so a missing disk fails
  the backup instead of filling ha's disk).

A glob that would match one of those names (secr*.yaml) counts as naming it.
Not counted: a quoted regex (grep -E '^x.*(a|b)'), where `.*` is no glob, and
what a command leaves out (--exclude, -not -name, git ':!*.env', rg -g '!x').
String matching stops accidents and lazy moments, not an agent that hides a
path on purpose; an AppArmor profile and file modes are the hard limits.

Installed into Claude Code's managed settings directory (macOS
/Library/Application Support/ClaudeCode, Linux /etc/claude-code), which only
root can change; managed hooks can't be turned off from user or project
settings. Fails closed: any error blocks the call (exit 2), because a crashing
hook would let it through. The same file ships in more than one place; keep
the copies identical.
"""

# Runs under macOS's /usr/bin/python3 (3.9): keep annotations lazy. An import-time
# error exits 1, which Claude Code treats as "allow" instead of blocking.
from __future__ import annotations

import fnmatch
import json
import re
import sys

SECRETS = re.compile(r"^secrets(?:[._-][^/]*)?\.ya?ml(?:[.~][^/]*)?$", re.IGNORECASE)
SECRET_NAMES = (
    "secrets.yaml",
    "secrets.yml",
    "secrets_removed.yaml",
    "secrets.yaml.bak",
)
ENV_EXCEPTIONS = (".example", ".sample", ".template")
BORGMATIC = re.compile(r"(^|/)(etc/borgmatic(\.d)?|\.config/borgmatic)(/|$)")
# The installed guard: the real system directories only, as absolute paths
# (not a repository path such as terminal/rootfs/etc/claude-code, which is
# edited by pull request like any other file).
GUARD_DIRS = re.compile(
    r"(?<![\w.~/-])(/Library/Application Support/(ClaudeCode|opencode)"
    r"|/etc/(claude-code|opencode))(?=[/\s'\"]|$)"
)
UNLOCK = re.compile(r"\bchattr\b[^;|&\n]*\s-[a-zA-Z]*i")
# What a command leaves out instead of reading: grep/rsync/tar --exclude(-dir),
# find -not/! -name|-path, git's :(exclude) pathspec. Removed before checking.
EXCLUDES = re.compile(
    r"""--exclude(?:-dir)?(?:=|\s+)(?:'[^']*'|"[^"]*"|\S+)"""
    r"""|(?:-not|!)\s+-i?(?:name|path|wholename)\s+(?:'[^']*'|"[^"]*"|\S+)"""
    r"""|:\([^)]*\bexclude\b[^)]*\)[^\s'"]*"""
)
# Tokens that negate a pattern: git :!x and :^x, rg -g '!x', extglob !(x).
NEGATED = ("!", ":!", ":^")
QUOTED = re.compile(r"""'[^']*'|"(?:[^"\\]|\\.)*\"""")
# A quoted string with regex-only syntax is a pattern, not a glob: a ^ or $
# anchor, a regex escape (\. \d \s \( ...), a negated class [^, (?, or a group
# with alternation (a|b). Not a bare | or ( : quoted shell commands have those
# (ssh host 'ls x* | wc', "$(cmd)").
REGEX_HINT = re.compile(
    r"^\^|[^\\$]\$$|\\[.dDsSwWbB(){}\[\]|+?*^]|\[\^|\(\?|(?<!\$)\([^()]*\|[^()]*\)"
)
# Pieces of a string that could be a path or a glob.
TOKEN = re.compile(r"[^\s'\"`;|&<>(){}=,]+")
GLOB = re.compile(r"[*?\[]")


def is_env(path: str, base: str) -> bool:
    if "/env.example/" in f"/{path}" or base.endswith(ENV_EXCEPTIONS):
        return False
    return base == ".env" or base.endswith(".env") or base.startswith(".env.")


def targeted(base: str) -> bool:
    """A glob aims at a secrets or env file when its literal start is the
    start of such a name (secr..., s..., dot-e...) or its letters spell
    ecret or env."""
    prefix = re.split(r"[*?\[]", base, maxsplit=1)[0].lower()
    letters = re.sub(r"\[[^\]]*\]|[*?]", "", base).lower()
    if "ecret" in letters or "env" in letters:
        return True
    if not prefix:
        return False
    return "secrets".startswith(prefix) or (
        prefix[0] == "." and "env".startswith(prefix[1:])
    )


def reason_for_path(token: str, regex: bool = False) -> str | None:
    path = token.strip().rstrip("/")
    if regex:
        # A regex names files only through its literal text: drop escapes
        # (\.env is .env) and anchors, and read * ? [ as regex syntax, not as
        # a glob.
        path = GLOB.sub("", re.sub(r"\\(.)", r"\1", path)).lstrip("^").rstrip("$")
    if not path:
        return None
    base = path.rsplit("/", 1)[-1]
    if GLOB.search(base) and not targeted(base):
        # A glob that doesn't aim at a secrets or env name (bare star,
        # build/ star, star-dot-yaml, ${p%/ star}) is everyday shell: ignore it.
        base = GLOB.sub("", base)
    if SECRETS.match(base) and "/templates/" not in f"/{path}":
        return f"{base} is a secrets file"
    if GLOB.search(base) and any(fnmatch.fnmatch(name, base) for name in SECRET_NAMES):
        return f"the pattern {base} matches a secrets file"
    if is_env(path, base):
        return f"{base} is an env file"
    if GLOB.search(base) and fnmatch.fnmatch(".env", base):
        return f"the pattern {base} matches .env files"
    if BORGMATIC.search(path):
        return "borgmatic configuration holds the backup passphrase"
    return None


def segments(text: str):
    """(piece, is_regex) for the unquoted and quoted pieces of text."""
    pos = 0
    for match in QUOTED.finditer(text):
        yield text[pos : match.start()], False
        inner = match.group(0)[1:-1]
        yield inner, bool(REGEX_HINT.search(inner))
        pos = match.end()
    yield text[pos:], False


def reason_for_text(text: str) -> str | None:
    if GUARD_DIRS.search(text):
        return "the agent guard's own configuration"
    if UNLOCK.search(text):
        return "chattr -i lifts a protection that is there on purpose"
    for piece, regex in segments(EXCLUDES.sub(" ", text)):
        for token in TOKEN.findall(piece):
            if token.startswith(NEGATED):
                continue
            found = reason_for_path(token, regex)
            if found:
                return found
    return None


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


# Built-in tools: only the fields that name what the tool touches. Content
# (Write's content, Edit's strings) may mention a secrets file freely; a
# document about secrets is not a secret. Bash: the whole command. Anything
# else (MCP tools, unknown tools): every string, since its fields are unknown.
PATH_FIELDS = {
    "Read": ("file_path",),
    "Write": ("file_path",),
    "Edit": ("file_path",),
    "MultiEdit": ("file_path",),
    "NotebookEdit": ("notebook_path",),
    "Grep": ("path", "glob"),
    "Glob": ("pattern", "path"),
    "LS": ("path",),
    "Bash": ("command",),
}


def check(event: dict) -> str | None:
    tool_input = event.get("tool_input", {})
    fields = PATH_FIELDS.get(event.get("tool_name", ""))
    if fields is None:
        texts = strings(tool_input)
    else:
        texts = (tool_input[f] for f in fields if isinstance(tool_input.get(f), str))
    for text in texts:
        found = reason_for_text(text)
        if found:
            return found
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        found = check(event)
    except Exception as error:  # noqa: BLE001 - fail closed on anything
        print(
            f"secrets guard: could not check this call ({error}); blocked",
            file=sys.stderr,
        )
        return 2
    if found:
        tool = event.get("tool_name", "this tool")
        print(
            f"secrets guard: {tool} blocked: {found}. Agents never read, copy, edit or unlock "
            "secrets files, also not when asked to; the user does this by hand.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
