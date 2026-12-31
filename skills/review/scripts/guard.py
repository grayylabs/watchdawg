"""Commands that can't be taken back, or that go around a check. The user is asked before they run.

Only what is plain to see: a command that hides in a script or a variable isn't found. This saves from accidents, it's no lock.
Python's standard library and git, nothing else, and no model."""

import contextlib
import os
import re
import shlex
import subprocess
from pathlib import Path

import popular

RISKY = re.compile(r"\b(rm|git|npm|pnpm|yarn|bun|npx|pip3?|uv|poetry|pipx)\b")
MARK = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"\\]?)([\w.-]+)['\"]?")
SPEECH = {"do", "then", "else", "elif", "if", "while", "until", "for", "case", "{", "}", "done", "fi", "esac", "!"}  # words of the shell itself, before a command
INSTALLS = {"npm": {"install", "i", "add"}, "pnpm": {"add", "install", "i"}, "yarn": {"add"}, "bun": {"add", "install", "i"}, "pip": {"install"}, "pip3": {"install"}, "uv": {"add"}, "poetry": {"add"}, "pipx": {"install"}}


def no_texts(command):
    """A command without what is only text in it: a file that is written with `cat <<EOF` runs nothing. What stands behind the mark in its first line does."""
    rows, out, n = command.split("\n"), [], 0
    ends = {x.strip(" \t") for x in rows}
    while n < len(rows):
        row, n = rows[n], n + 1
        for m in MARK.finditer(row):
            if m[2] in ends:  # without its end it is no such text, or one that nobody has finished
                stop = next((k for k in range(n, len(rows)) if rows[k].strip(" \t") == m[2]), None)
                n = n if stop is None else stop + 1
        out.append(MARK.sub(lambda m: " " if m[2] in ends else m.group(), row))
    return "\n".join(out)


def no_remarks(text):
    """Without what stands behind a `#`, and with long lines in one piece. Only at the beginning of a word a `#` begins a remark, and in quotes it doesn't. In a remark a `\\` at the end joins nothing."""
    out, quote, n, begins = [], "", 0, True
    while n < len(text):
        x = text[n]
        if x == "\\" and quote != "'":
            joined = text[n + 1:n + 2] == "\n"
            out.append(" " if joined else text[n:n + 2])
            n, begins = n + 2, joined
            continue
        if x == "#" and not quote and begins:
            n = text.find("\n", n)
            if n < 0:
                break
            continue
        quote = "" if x == quote else quote or x if x in "'\"" else quote
        out.append(x)
        n, begins = n + 1, not quote and x in " \t\r\n;&|()"
    return "".join(out)


def split(text):
    lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    return list(lexer)


def words(command):
    """All words of a command line in their order, and the signs between them, the ends of lines too. What can't be read is left out."""
    text = no_remarks(no_texts(command)[:20000])
    try:
        return split(text)  # a quote may go over several lines
    except ValueError:
        out = []
        for row in text.split("\n"):
            with contextlib.suppress(ValueError):
                out += [*split(row), "\n"]
        return out


def sign(word):
    return bool(word) and set(word) <= set(";&|()\n")


def calls(command):
    """The single commands in a line, each as a list of words."""
    out, now = [], []
    for w in [*words(command), ";"]:
        if not sign(w):
            now.append(w)
        else:
            while now and now[0] in SPEECH:
                now = now[1:]
            if now:
                out.append(now)
            now = []
    return out


def bare(words):
    """The command without what stands before it: (settings, program, the rest)."""
    given = {}
    while words and (re.match(r"\w+=", words[0]) or words[0] in ("sudo", "env", "command", "time", "nohup")):
        key, _, value = words[0].partition("=")
        given[key] = value
        words = words[1:]
    return given, os.path.basename(words[0]) if words else "", words[1:]


def git(words):
    """(where, settings, command, the rest) of a call of git."""
    where, set_ = "", []
    while words and words[0].startswith("-"):
        if words[0] in ("-C", "-c", "--git-dir", "--work-tree") and len(words) > 1:
            where, set_ = (words[1], set_) if words[0] == "-C" else (where, [*set_, words[1]])
            words = words[1:]
        words = words[1:]
    return where, set_, words[0] if words else "", words[1:]


def ask(cwd, *args):
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, timeout=5, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
        return done.stdout.decode("utf-8", "replace") if not done.returncode else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def uncommitted(root):
    """Files that git knows and that aren't as in the last commit, and files that it doesn't know."""
    rows = [x for x in ask(root, "status", "--porcelain", "-z", "--no-renames").split("\0") if len(x) > 3]
    return [x[3:] for x in rows if x[:2] != "??"], [x[3:] for x in rows if x[:2] == "??"]


def has_hooks(root):
    place = ask(root, "rev-parse", "--git-path", "hooks").strip()
    folder = Path(root, place) if place else None
    return any(Path(root, x).exists() for x in (".husky", ".pre-commit-config.yaml", "lefthook.yml")) or bool(folder and folder.is_dir() and any(not x.name.endswith(".sample") for x in folder.iterdir()))


def reason(command, cwd, before):
    """Why the user should be asked first, or nothing. `before`: {project: files that weren't committed when the work began}."""
    if not RISKY.search(command):
        return ""
    for words in calls(command):
        given, program, rest = bare(words)
        flags = "".join(x[1:] for x in rest if re.fullmatch(r"-[A-Za-z]+", x))
        if program == "rm" and ({"r", "R"} & set(flags) or "--recursive" in rest):
            for target in (x for x in rest if not x.startswith("-")):
                if re.fullmatch(r"/|/\*|~/?|~/\*|\$\{?HOME\}?/?\*?|/(Users|home|etc|usr|var|System|Library|Applications)(/\w+)?/?\*?", target):
                    return f"`rm` would delete `{target}` with all that is in it, and nothing brings it back."
                if os.path.basename(target.rstrip("/")) == ".git":
                    return "This deletes `.git`, and with it the whole history that isn't pushed."
        elif program in INSTALLS and rest and rest[0] in INSTALLS[program]:
            place = "npm" if program in ("npm", "pnpm", "yarn", "bun") else "pip"
            for word in rest[1:]:
                name = re.match(r"[A-Za-z@][\w./@-]*", word)
                name = re.sub(r"(?<=.)@.*$|\[.*$|[=<>~!].*$", "", name.group()) if name and not re.search(r"^\.|/.*/|:", word) else ""
                if name and popular.close(name, place):
                    return f"`{name}` is almost `{popular.close(name, place)}`, but it isn't. Installing runs code of whoever published it."
        elif program == "git":
            found = of_git(given, *git(rest), cwd, before)
            if found:
                return found
    return ""


def of_git(given, where, set_, what, rest, cwd, before):
    here = os.path.join(cwd, os.path.expanduser(where)) if where else cwd
    root = ask(here, "rev-parse", "--show-toplevel").strip()
    if not root:
        return ""
    short = "".join(x[1:] for x in rest if re.fullmatch(r"-[A-Za-z]+", x))
    around = "--no-verify" in rest or what == "commit" and re.match(r"[aqsv]*n", short) or given.get("HUSKY") == "0" or "SKIP" in given or any(x.lower().startswith("core.hookspath=") for x in set_)
    if what in ("commit", "push", "merge", "rebase", "am") and around and has_hooks(root):
        return f"This `git {what}` goes around the checks that the project runs at that moment."
    if what == "push" and (re.search("f", short) or "--force" in rest or any(x.startswith("+") for x in rest)):
        names = [x.lstrip("+").split(":")[-1] for x in rest if not x.startswith("-")][1:] or [ask(root, "symbolic-ref", "--short", "HEAD").strip()]
        if set(names) & {"main", "master", "trunk", "develop", "production"}:
            return f"This overwrites `{names[0]}` for everybody, with whatever others have pushed there."
    mine = next((x for r, x in before.items() if os.path.realpath(r) == os.path.realpath(root)), None)
    known, unknown = uncommitted(root) if what in ("reset", "checkout", "restore", "clean", "stash", "switch") else ([], [])
    lost = []
    if what == "reset" and "--hard" in rest or what == "switch" and {"-f", "--force", "--discard-changes"} & set(rest) or what == "checkout" and {"-f", "--force"} & set(rest):
        lost = known
    elif what == "checkout" and ("--" in rest or {".", *known} & set(rest)) or what == "restore" and ("--staged" not in rest or "--worktree" in rest or "-W" in rest):
        paths = rest[rest.index("--") + 1:] if "--" in rest else [x for x in rest if not x.startswith("-")]
        inside = [os.path.relpath(os.path.realpath(os.path.join(here, x)), os.path.realpath(root)).replace(os.sep, "/") for x in paths]
        lost = [f for f in known if any(x == "." or f == x or f.startswith(x + "/") for x in inside)]
    elif what == "clean" and ("f" in short or "--force" in rest) and "n" not in short and "--dry-run" not in rest:
        lost = unknown
    elif what == "stash" and rest and rest[0] in ("drop", "clear"):
        return "What lies in the stash is gone after this." if ask(root, "stash", "list") else ""
    # what the agent wrote itself since the request may go. What lay there before belongs to the user
    if mine is not None:
        lost = [x for x in lost if x in mine or any(y.startswith(x) or x.startswith(y) for y in mine if y.endswith("/") or x.endswith("/"))]
    if lost:
        return f"This throws away changes that were never committed and were there before this work began: `{lost[0]}`" + (f" and {len(lost) - 1} more." if len(lost) > 1 else ".")
    return ""
