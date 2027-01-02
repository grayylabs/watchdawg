"""Commands that can't be taken back, or that go around a check. The user is asked before they run.

Only what is plain to see: a command that hides in a script or a variable isn't found. This saves from accidents, it's no lock.
Python's standard library and git, nothing else, and no model."""

import contextlib
import fnmatch
import glob
import os
import re
import shlex
import subprocess
from pathlib import Path

import look
import popular

RISKY = re.compile(r"\b(rm|git|npm|pnpm|yarn|bun|npx|pip3?|uv|poetry|pipx)\b")
MARK = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"\\]?)([\w.-]+)['\"]?")
SPEECH = {"do", "then", "else", "elif", "if", "while", "until", "for", "case", "{", "}", "done", "fi", "esac", "!"}  # words of the shell itself, before a command
INSTALLS = {"npm": {"install", "i", "add"}, "pnpm": {"add", "install", "i"}, "yarn": {"add"}, "bun": {"add", "install", "i"}, "pip": {"install"}, "uv": {"add"}, "poetry": {"add"}, "pipx": {"install"}}
TO_SHELL = re.compile(r"(^|[;&|(])\s*(sudo\s+)?(ba|z|da)?sh(\s+-\w+)*\s*$")  # right before the mark: `bash <<EOF` runs the text
HOOKS = {"commit": ("pre-commit", "commit-msg"), "push": ("pre-push",), "merge": ("pre-merge-commit", "commit-msg"), "rebase": ("pre-rebase",), "am": ("applypatch-msg", "pre-applypatch")}  # what --no-verify leaves out


def no_texts(command):
    """A command without what is only text in it: a file that is written with `cat <<EOF` runs nothing. What stands behind the mark in its first line does, and so does what a shell is given."""
    rows, out, n = command.split("\n"), [], 0
    ends = {x.strip(" \t") for x in rows}
    while n < len(rows):
        row, n = rows[n], n + 1
        for m in MARK.finditer(row):
            if m[2] in ends:  # without its end it is no such text, or one that nobody has finished
                stop = next((k for k in range(n, len(rows)) if rows[k].strip(" \t") == m[2]), None)
                if stop is not None and TO_SHELL.search(row[:m.start()]):
                    rows[stop] = ""
                elif stop is not None:
                    n = stop + 1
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


def bare(words):
    """The command without what stands before it: (settings, program, the rest)."""
    given, before = {}, False
    while words and (re.match(r"\w+=", words[0]) or words[0] in ("sudo", "env", "command", "time", "nohup") or before and words[0].startswith("-")):
        key, _, value = words[0].partition("=")
        given[key], before = value, before or key in ("sudo", "env")
        words = words[2 if key == "-u" else 1:]  # sudo's user, or what env takes away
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


def ask(cwd, *args, start=None):
    """What git says in this folder, or nothing. It starts no program that the project could have brought: none that is called git, and no file watcher. start: how a `Repo` calls git, which also leaves out filters."""
    import watchdawg
    try:
        git, path = watchdawg.program("git")
        done = subprocess.run([*(start or [git, "-c", "core.fsmonitor=false", "-c", "core.quotePath=false"]), *args], cwd=cwd, capture_output=True, timeout=5, env=dict(os.environ, PATH=path, LC_ALL="C", GIT_OPTIONAL_LOCKS="0"))
        return done.stdout.decode("utf-8", "replace") if not done.returncode else ""
    except (OSError, SystemExit, subprocess.TimeoutExpired):
        return ""


def uncommitted(folder, *paths, start=None):
    """Files that git knows and that aren't as in the last commit, and files that it doesn't know. paths: only those, as git reads them in this folder."""
    rows = [x for x in ask(folder, "status", "--porcelain", "-z", "--no-renames", "--", *paths, start=start).split("\0") if len(x) > 3]
    return [x[3:] for x in rows if x[:2] != "??"], [x[3:] for x in rows if x[:2] == "??"]


def cleaned(folder, root, args):
    """What `git clean` would take away with these words behind it. Git is asked, because nobody else knows what all of them mean."""
    args = [re.sub("^-[a-zA-Z]+$", lambda m: "-n" + re.sub("[qi]", "", m.group()[1:]), x) for x in args if not x.startswith("--") or x == "--" or x.startswith("--exclude")]  # no word may take the -n back, or keep git silent
    gone = [x[len("Would remove "):] for x in ask(folder, "clean", "-n", *args).split("\n") if x.startswith("Would remove ")]
    gone = [x[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape") if x.startswith('"') else x for x in gone]  # an odd name comes in quotes
    return [os.path.relpath(os.path.join(os.path.realpath(folder), x), os.path.realpath(root)).replace(os.sep, "/") + "/" * x.endswith("/") for x in gone]


def has_hooks(root, what):
    place = ask(root, "rev-parse", "--git-path", "hooks").strip()
    return any(Path(root, x).exists() for x in (".pre-commit-config.yaml", "lefthook.yml")) or any(Path(root, folder, x).is_file() for folder in (place, ".husky") if folder for x in HOOKS[what])


def shown(name):
    """A name out of the project or the command. It stays one in its quotes, and no sentence of ours."""
    return f"`{look.clean(name, 100).replace('`', chr(39))}`"


def homes():
    """The user's folder and all in which it lies, also by the way that a link leads there."""
    return {str(x) for home in {os.path.expanduser("~"), os.path.realpath(os.path.expanduser("~"))} for x in (Path(home), *Path(home).parents)}


def throwaway(command):
    """Names that hold a folder which this very command has just made with mktemp, and nothing else."""
    made = re.findall(r"(?<![\w$])(\w+)=[\"']?(?:\$\(mktemp(?: [^()`;&|]*)?\)|`mktemp(?: [^()`;&|]*)?`)[\"']?(?=[\s;&|]|$)", command)
    return {x for x in made if len(re.findall(rf"(?<![\w$]){x}=", command)) == made.count(x) and not re.search(rf"\b(for|read|select|export|unset|local|declare)\b[^;&|\n]*\b{x}\b(?!=)", command)}


def reason(command, cwd, before, for_a_while=lambda path: False):
    """Why the user should be asked first, or nothing. `before`: {project: files that weren't committed when the work began, None if nobody looked}. for_a_while: says of a path whether it is only a copy to try something out."""
    import checks  # it asks this file how a line is taken apart
    if not RISKY.search(command):
        return ""
    made = throwaway(command)
    for step in checks.steps(command, cwd):
        given, program, rest = bare(step["words"])
        flags = "".join(x[1:] for x in rest if re.fullmatch(r"-[A-Za-z]+", x))
        if rest[:2] == ["-m", "pip"] or program == "uv" and rest[:1] == ["pip"]:
            program, rest = "pip", rest[rest.index("pip") + 1:]
        program = re.sub(r"^pip[\d.]+$", "pip", program)
        if program == "rm" and ({"r", "R"} & set(flags) or "--recursive" in rest):
            for target in (x for x in rest if not x.startswith("-")):
                place = re.sub(r"(^|/)\*$", r"\1", target)  # all that is in it
                clear = os.path.expanduser(re.sub(r"^\$(HOME|\{HOME\})(?=/|$)", "~", place))
                there = os.path.normpath(os.path.join(step["folder"], clear))
                if there in homes() or re.fullmatch(r"/(Users|home|etc|usr|var|System|Library|Applications)(/\w+)?/?", place):
                    return f"`rm` would delete {shown(target)} with all that is in it, and nothing brings it back."
                inside_ = re.match(r"\$(\w+)/|\$\{(\w+)\}/", place)
                if ".." not in place and (inside_ and (inside_[1] or inside_[2]) in made or for_a_while(os.path.realpath(there))):
                    continue
                folder, name = os.path.split(there)
                inside = os.path.join(folder, ".git")
                if name[:1] == "." and fnmatch.fnmatchcase(".git", name) and (re.search(r"[$`{]", folder + os.path.dirname(clear)) or os.path.exists(inside) or glob.glob(inside)):  # also by `.*`. Where a variable leads nobody knows
                    return "This deletes `.git`, and with it the whole history that isn't pushed."
        elif program in INSTALLS and rest and rest[0] in INSTALLS[program]:
            place = "npm" if program in ("npm", "pnpm", "yarn", "bun") else "pip"
            for word in rest[1:]:
                name = re.match(r"[A-Za-z@][\w./@-]*", word)
                name = re.sub(r"(?<=.)@.*$|\[.*$|[=<>~!].*$", "", name.group()) if name and not re.search(r"^\.|/.*/|:", word) else ""
                if name and popular.close(name, place):
                    return f"`{name}` is almost `{popular.close(name, place)}`, but it isn't. Installing runs code of whoever published it."
        elif program == "git":
            found = of_git(given, *git(rest), step["folder"], before)
            if found:
                return found
    return ""


def of_git(given, where, set_, what, rest, cwd, before):
    import watchdawg
    here = os.path.join(cwd, os.path.expanduser(where)) if where else cwd
    root = ask(here, "rev-parse", "--show-toplevel").strip()
    if not root:
        return ""
    flags = [x[1:] for x in rest if re.fullmatch(r"-[A-Za-z]+", x)]
    short, paths = "".join(flags), rest[rest.index("--") + 1:] if "--" in rest else [x for x in rest if not x.startswith("-")]
    around = "--no-verify" in rest or what == "commit" and any(re.match(r"[aqsv]*n", x) for x in flags) or given.get("HUSKY") == "0" or "SKIP" in given or any(x.lower().startswith("core.hookspath=") for x in set_)
    if what in HOOKS and around and has_hooks(root, what):
        return f"This `git {what}` goes around the checks that the project runs at that moment."
    if what == "push":
        names = [x for x in rest if not x.startswith("-")][1:] or ["HEAD"] * ("--tags" not in rest)
        names = [x.lstrip("+").split(":")[-1] for x in names if x.startswith("+") or "f" in short or "--force" in rest]
        names = [ask(root, "symbolic-ref", "--short", "HEAD").strip() if x in ("HEAD", "@") else re.sub("^refs/heads/", "", x) for x in names]
        over = next((x for x in names if x in ("main", "master", "trunk", "develop", "production")), "")
        if over:
            return f"This overwrites `{over}` for everybody, with whatever others have pushed there."
    lost, mine = [], next((x for r, x in before.items() if os.path.realpath(r) == os.path.realpath(root)), None)
    if what == "reset" and "--hard" in rest or what in ("switch", "checkout") and ("f" in short or {"--force", "--discard-changes"} & set(rest)):
        lost = uncommitted(root)[0]
    elif what == "checkout" and not ({"b", "B", "t"} & set(short) or {"--orphan", "--track"} & set(rest)) or what == "restore" and ("--worktree" in rest or "W" in short or not ("--staged" in rest or "S" in short)):
        lost = uncommitted(here, *paths)[0] if paths else []
    elif what == "clean" and ("f" in short or "--force" in rest) and not ({"n", "i"} & set(short) or {"--dry-run", "--interactive"} & set(rest)):
        lost = cleaned(here, root, rest)
        keys = [x for x in lost if re.search(watchdawg.KEYS, x, re.I)] if {"x", "X"} & set(short) else []
        if keys:
            return f"This deletes {shown(keys[0])} too, and git has no copy of it."
        mine = uncommitted(root)[1] if mine is None else mine  # what git ignores can be made again
    elif what == "stash" and rest and rest[0] in ("drop", "clear"):
        return "What lies in the stash is gone after this." if ask(root, "stash", "list") else ""
    # what the agent wrote itself since the request may go. What lay there before belongs to the user
    if mine is not None:
        lost = [x for x in lost if x in mine or any(y.startswith(x) or x.startswith(y) for y in mine if y.endswith("/") or x.endswith("/"))]
    if lost:
        return "This throws away changes that were never committed" + " and were there before this work began" * (mine is not None) + f": {shown(lost[0])}" + (f" and {len(lost) - 1} more." if len(lost) > 1 else ".")
    return ""
