"""Which commands are checks of a project, whether one could see how they ended, and what is still open after several of them.

Python's standard library, nothing else, and no model. It reads what was run and runs nothing itself.
It doesn't know what the options of all these tools mean, and doesn't guess. So a failure is settled by the same command, or by the same one without the
names of files behind it, and by nothing else. And where the exit code doesn't say how a check ended, it has no result."""

import glob
import hashlib
import os
import re
from pathlib import Path

import guard
import look

TESTS = {"pytest", "py.test", "unittest", "tox", "nox", "jest", "vitest", "mocha", "ava", "jasmine", "playwright", "cypress", "rspec", "phpunit", "pest", "ctest"}
OTHERS = {"tsc", "vue-tsc", "mypy", "pyright", "basedpyright", "eslint", "biome", "ruff", "flake8", "pylint", "shellcheck", "golangci-lint", "rubocop", "stylelint"}
FIRST = {"ruff": {"check"}, "biome": {"check", "lint", "ci"}, "playwright": {"test"}, "cypress": {"run"}, "golangci-lint": {"run"}}  # without this word they do something else
SCRIPTED = {"npm", "pnpm", "yarn", "bun"}
TARGETS = {"make", "just", "rake", "mvn", "mvnw", "gradle", "gradlew"}  # they take several names of what to do, and none of files
RUNNERS = SCRIPTED | TARGETS | {"deno", "cargo", "go", "dotnet", "swift", "mix", "composer", "flutter", "dart", "zig", "bazel", "sbt", "xcodebuild", "nx", "turbo", "manage.py", "artisan", "rails"}
LINTS = re.compile(r"(.*[:_.-])?(lint|type-?check|check-types|types|tsc|clippy|vet|analyze|build|check|verify|validate|ci)([:_.-].*)?", re.I)
TESTING = re.compile(r"(run[:_.-])?(tests?|specs?|e2e|nextest)([:_.-].*)?|.*[:_.-](tests?|specs?|e2e)", re.I)
ALL_OF_IT = {"check", "verify", "ci"}  # in a project's own scripts these names stand for everything, the tests too
# What starts another program: {name: (the words that do it, how many names stand before that program)}
STARTS = {**dict.fromkeys(("npx", "bunx", "pnpx", "uvx", "nice", "xvfb-run", "caffeinate"), ((), 0)), "timeout": ((), 1), **dict.fromkeys(("uv", "poetry", "pipenv", "pdm", "hatch", "rye", "coverage"), (("run",), 0)),
          "bundle": (("exec",), 0), **dict.fromkeys(("docker", "docker-compose", "podman"), (("run", "exec"), 1)), "npm": (("exec", "x"), 0), "pnpm": (("exec", "dlx", ""), 0), "yarn": (("exec", "dlx", "run", ""), 0), "bun": (("x", "run", ""), 0)}
SAME = (("npx",), ("bunx",), ("uvx",), ("uv", "run"), ("poetry", "run"), ("bundle", "exec"), ("pnpm", "exec"), ("yarn", "exec"))  # `npx jest` is `jest`
SHELLS, LANGUAGES = {"sh", "bash", "zsh", "dash"}, re.compile(r"python[\d.]*|node|ruby|php|perl|tsx|ts-node|deno|bun|sh|bash|zsh|dash")
LOUD = {"pytest": {"-v", "-vv", "-q", "-qq"}, "py.test": {"-v", "-vv", "-q"}, "unittest": {"-v", "-q"}, "go": {"-v"}, "ctest": {"-V", "-VV", "-Q"}}  # how much it prints changes nothing. Elsewhere `-v` may be the version
NO_RUN = re.compile(r"--(version|help|collect-only|co|list|listTests|dry-run|no-run|fixtures|clearCache|init|showConfig)|-DskipTests\S*|-Dmaven\.test\.skip\S*")
READS = {"echo", "printf", "ls", "cat", "grep", "rg", "head", "tail", "wc", "date", "pwd", "true", "sleep", "set"}  # they change nothing, unless what they print goes into a file
GIT_READS = {"status", "diff", "log", "show", "add", "commit", "push", "branch", "rev-parse"}
A_TEST = re.compile(r"(?!(make|gen|generate|create|build|write|add|seed|setup|update|list|find|count|copy|clean)[_-])((run[_-]?)?(tests?|specs?|checks?|lint|verify)([_-].*)?|.*[_-](tests?|specs?|checks?))", re.I)
# What a check prints at its end. Read only behind `| tail`, which shows the end
WELL = re.compile(r"\b[1-9]\d* (tests? )?(passed|passing)\b|^OK\b|\btest result: ok\b|^ok\s+\S+\s+[\d.(]|\bAll checks passed\b|\bSuccess: no issues\b|\b0 (errors|failures)\b|\ball \d+ tests? passed\b", re.M)
ILL = re.compile(r"(?<!\b0 )(?<!\bno )\b(errors?|fail(ed|ures?|ing)?)\b(?!\s*[:=]\s*0)", re.I)
CUT = re.compile(r"^\s*Tests:?\s+\d", re.M), re.compile(r"^\s*Test (Suites|Files):?\s", re.M)  # Jest and Vitest say above their tests whether every file could be read at all
NOT_THERE = re.compile(r"[^\n]*(command not found|: No module named [\w.]+|is not recognized as|[Nn]o such file or directory[^\n]*)[^\n]*")


def steps(command, base, deep=0):
    """The single commands in a line, also those handed to a shell: [{folder, words, good, bad, tail, writes}].
    good: if the whole line ends well, this one did. bad: if the whole line ends badly, this one or one with the same mark did.
    tail: nothing but `| tail` stands between, which shows how it ended. writes: what it prints goes into a file."""
    out, before, now, skip, stack, last, taken, depth, strict, writes = [], [], [], "", [], base, 0, 0, False, False
    for w in [*guard.words(command), ";"]:
        if set(w) <= set(";&|()<>\n") and set(w) & set("<>"):  # where the output goes
            now, skip = now[:-1] if now and now[-1].isdigit() else now, w
        elif skip:
            writes |= ">" in skip and "&" not in skip and w != "/dev/null"
            skip = ""
        elif not guard.sign(w):
            now.append(w)
        else:
            taken += "(" in w and bool(now) and now[-1].endswith("$") or bool(taken) and w.count("(")  # what stands in $( ) hands over what it prints, and not how it ended
            odd = bool(taken) or depth > 0
            while now and now[0] in guard.SPEECH:
                depth = max(0, depth + (now[0] in ("for", "while", "until", "if", "case", "{")) - (now[0] in ("done", "fi", "esac", "}")))
                odd, now = odd or now[0] not in ("done", "fi", "esac", "}"), now[1:]
            strict |= now[:1] == ["set"] and any(re.fullmatch(r"-[a-z]*e[a-z]*", x) for x in now[1:])
            if now and now[0] in ("cd", "pushd"):
                to = next((x for x in now[1:] if not x.startswith("-") or x == "-"), "~")
                stack, last, base = stack + [base] * (now[0] == "pushd"), base, last if to == "-" else os.path.join(base, os.path.expanduser(to))
            elif now and now[0] == "popd":
                base = stack.pop() if stack else base
            if now or odd:
                out.append({"folder": base, "words": now, "odd": odd, "sign": out[-1]["after"] if out else "", "after": "", "writes": writes})
            now, writes = [], False
            for bracket in w:
                if bracket == "(":
                    before.append(base)
                elif bracket == ")" and before:  # a cd in brackets ends with them
                    base = before.pop()
            taken = max(0, taken - w.count(")"))
            if out:
                between = re.sub(r"[()]", "", w)
                out[-1]["after"] += "&&" if strict and between and not between.strip(";\n") else between
    ends = [x["after"].strip("\n") or "\n" for x in out]  # what stands between one and the next
    if ends:
        ends[-1] = "" if ends[-1] == "&&" and strict else ends[-1].rstrip(";\n")
    line, all_ = 0, []
    for n, x in enumerate(out):
        clean = not any(y["odd"] for y in out[n:]) and x["sign"].strip("\n") != "||"
        x["good"] = clean and all(y == "&&" for y in ends[n:-1]) and not ends[-1]
        x["tail"] = clean and ends[n:] == ["|", ""] and out[n + 1]["words"][:1] == ["tail"]
        line += n > 0 and ends[n - 1] != "&&"
        x["bad"] = line if x["good"] else None
        if x["words"] and x["words"][0] not in ("pushd", "popd"):
            all_ += inside(x, deep)
    return all_


def inside(step, deep):
    """The step itself, or what it hands to a shell or to `watchdawg run`."""
    _, program, rest = guard.bare(step["words"])
    if program in SHELLS and rest and re.fullmatch(r"-\w*c", rest[0]):
        given = rest[1:2]
    elif re.fullmatch(r"watchdawg(\.py)?", program) or rest and os.path.basename(rest[0]) == "watchdawg.py":
        rest = rest if program.startswith("watchdawg") else rest[1:]
        given = rest[1:2] if rest[:1] == ["run"] else []
    else:
        return [step]
    if not given or deep > 3:
        return [step]
    return [dict(x, good=x["good"] and step["good"], tail=x["tail"] and step["good"] or x["good"] and step["tail"], bad=(step["bad"], x["bad"]) if step["good"] and x["good"] else None, writes=x["writes"] or step["writes"]) for x in steps(given[0], step["folder"], deep + 1)]


def known(word):
    """The tool that a word names, or nothing."""
    name = os.path.basename(word)
    return name if re.fullmatch(r"[\w./@~+-]+", word) and name in TESTS | OTHERS | RUNNERS else ""


def begins(words):
    """Where the program that does the work stands in a command, behind all that only starts it."""
    given, program, rest = guard.bare(words)
    at = len(words) - len(rest) - 1
    for _ in range(4):
        program = os.path.basename(words[at]) if 0 <= at < len(words) else ""
        verbs, names = STARTS.get(program, (None, 0))
        if verbs is None:
            break
        n, started = at + 1, not verbs or "" in verbs
        while n < len(words):
            x, behind = words[n], words[n - 1].startswith("-") and words[n - 1] != "-m" and "=" not in words[n - 1]
            if x == "compose" and program in ("docker", "podman") or x in verbs and not (started and "" not in verbs):
                started |= x in verbs
            elif x.startswith("-") and x != "-m" or re.match(r"\w+=", x):
                pass
            elif started and not names and words[n - 1] not in ("--with", "-p", "--package") and (known(x) and (program not in SCRIPTED or known(x) in TESTS | OTHERS) or x == "-m" and program == "coverage" or program not in SCRIPTED and (LANGUAGES.fullmatch(os.path.basename(x)) or os.path.basename(x) in STARTS)):
                break
            elif behind:
                pass  # the value of an option
            elif started and names:
                names -= 1
            else:
                return at
            n += 1
        if n == len(words):
            break
        at = n - (words[n] == "-m")
        if words[n] == "-m":
            break
    return at


def is_one(words, folder):
    """(place of the word that names the check, does it test?), or nothing if this is no check."""
    first = begins(words)
    if not 0 <= first < len(words):
        return None
    program, rest = os.path.basename(words[first]), words[first + 1:]
    if re.fullmatch(r"python[\d.]*", program) or program == "coverage" or words[first + 1:first + 2] == ["-m"]:
        at = next((n for n, x in enumerate(rest) if x == "-m" or not x.startswith("-")), None)
        if at is not None and rest[at] == "-m":
            if at + 1 >= len(rest):
                return None
            first += at + 2
        elif at is not None and known(rest[at]):
            first += at + 1
    elif program in ("php", "ruby") and rest and known(rest[0]):
        first += 1
    program, rest = os.path.basename(words[first]), words[first + 1:]
    if any(NO_RUN.fullmatch(x) for x in rest) or len(rest) == 1 and rest[0] in {"-v", "-V", "-h"} - LOUD.get(program, set()) or program in ("make", "just") and {"-n", "-q"} & set(rest):
        return None
    if known(words[first]) in TESTS | OTHERS:
        return None if program in FIRST and not FIRST[program].intersection(rest[:1]) else (first + (program in FIRST), program in TESTS)
    if program == "node" and "--test" in rest:
        return first + 1 + rest.index("--test"), True
    if known(words[first]) in RUNNERS:
        return of_runner(program, rest, first + 1)
    shown = LANGUAGES.fullmatch(program)
    at = next((n for n, x in enumerate(rest, first + 1) if not x.startswith("-")), None) if shown else first if "/" in words[first] or "." in program else None
    file = words[at] if at is not None else ""
    if file and (A_TEST.fullmatch(Path(file).name.split(".")[0]) or file.endswith(".sh") and re.search(r"(^|/)tests?/[^/]+$", file)):
        if shown and re.fullmatch(r"test_\w+\.py", Path(file).name):  # started by itself, such a file runs its tests only if it says so
            try:
                return (at, True) if "__main__" in Path(folder, file).read_text("utf-8", "replace") else None
            except OSError:
                return None
        return at, True
    return None


def of_runner(program, rest, first):
    """What `npm run lint` or `make test` is asked to do: the same answer as `is_one`."""
    names = []
    for n, x in enumerate(rest):
        if x == "--":
            break
        value = n and rest[n - 1].startswith("-") and "=" not in rest[n - 1] and n + 1 < len(rest) and not rest[n + 1].startswith("-") and program not in TARGETS  # `--filter web test`
        if not (x.startswith(("-", "+")) or value or n and rest[n - 1] in ("-x", "-C", "-f", "--prefix", "--filter", "workspace") or x == "workspace"):
            names.append(n)
    run = names and rest[names[0]] in ("run", "task") and program in SCRIPTED | {"deno", "nx", "turbo", "composer", "mix"}
    names = names[bool(run):] if program in TARGETS else names[bool(run):][:1]
    found = [(n, "test" if program == "npm" and rest[n] in ("t", "tst") and not run else rest[n]) for n in names]
    tests = [n for n, x in found if TESTING.fullmatch(x) or x in ALL_OF_IT and program in SCRIPTED | TARGETS]
    at = next(iter(tests), None) if tests else next((n for n, x in found if LINTS.fullmatch(x)), None)
    if at is None or rest[at] == "ci" and program in SCRIPTED and not run:
        return None
    return first + at, bool(tests)


def found(command, base, root_of):
    """The checks in a command. root_of: gives the project of a folder."""
    out, all_ = [], steps(command, base)
    for step in all_:
        at = is_one(step["words"], step["folder"])
        if at:
            # Where something else may have failed instead, a bad end says nothing about this one
            alone = all(y is step or y["bad"] != step["bad"] or is_one(y["words"], y["folder"]) or y["words"][0] in ("cd", "set") for y in all_)
            out.append(dict(one(step, *at, root_of), bad=step["bad"] is not None and alone))
    return out


def plain(words):
    """The same command without what makes no difference: how the tool is started, how much it prints, and the folder where it stands anyway."""
    given, program, rest = guard.bare(words)
    path = words[len(words) - len(rest) - 1]
    words = [program if known(path) or program in STARTS or LANGUAGES.fullmatch(program) else path, *rest]
    for _ in range(4):
        short = next((words[len(x):] for x in SAME if tuple(words[:len(x)]) == x and words[len(x):] and not words[len(x)].startswith("-")), None)
        if short is None and re.fullmatch(r"python[\d.]*", words[0]) and words[1:2] == ["-m"] and len(words) > 2:
            short = words[2:]
        if short is None and words[0] == "timeout" and re.fullmatch(r"[\d.]+[smhd]?", (words[1:2] or [""])[0]) and len(words) > 2:
            short = words[2:]
        if short is None:
            break
        words = [known(short[0]) or short[0], *short[1:]]
    if words[0] == "npm" and words[1:2] in (["t"], ["tst"]):
        words = [words[0], "test", *words[2:]]
    if words[0] in SCRIPTED - {"bun"} and words[1:2] == ["run"]:  # `bun test` is something else than `bun run test`
        words = [words[0], *words[2:]]
    words = [x for x in words if x not in LOUD.get(words[0], ())]
    if words[0] == "go":  # without a name it looks at one folder, and with this one at all
        words = [x for x in words if x != "./..."] if "./..." in words else [*(x for x in words if x != "."), "."]
    else:
        words = [x for x in words if x not in (".", "./")]
    return [f"{k}={v}" for k, v in given.items() if v], words


def one(step, at, tests, root_of):
    """{root, tests, same: what tells it from others, whole: the same without the names of files, label, good, tail}"""
    words, folder = step["words"], os.path.realpath(step["folder"])
    tool = next((x for x in map(known, words[:at + 1][::-1]) if x), "")
    names = [n for n in range(at + 1, len(words)) if is_file(words[n], folder)]
    places = [words[n] for n in names if "/" in words[n]] + [words[n + 1] for n, x in enumerate(words[:-1]) if x in ("-C", "--prefix", "--cwd", "--dir")] + [x.partition("=")[2] for x in words if x.startswith(("--prefix=", "--cwd=", "--dir="))]
    there = [root_of(p) for p in (os.path.join(folder, os.path.expanduser(x).partition("::")[0]) for x in places) if os.path.exists(p)]
    root = root_of(folder)
    given, line = plain(words)
    takes = tool in TESTS | OTHERS | SCRIPTED | {"go"}  # `make lint test` has no file in it, also where there is a folder `test`
    left = [x for n, x in enumerate(words) if n <= at or n not in names] if takes else words
    left = left[:-1] if left[-1] == "--" else left
    left = plain(left + ["./..."] * (tool == "go"))[1]
    id_ = lambda some: hashlib.sha256("\0".join([folder, *given, "", *some]).encode("utf-8", "replace")).hexdigest()[:16]  # noqa: E731  an id, because a value in there may be a secret
    return {"root": next((x for x in there if x and x != root), root), "tests": tests, "same": id_(line), "whole": id_(left), "label": label(words, at, folder), "good": step["good"], "tail": step["tail"]}


def is_file(word, folder):
    """Is this the name of files or of a folder? One of code counts also when it isn't there any more."""
    if word.startswith("-") or re.search(r"=|@|://|\s", word):
        return False
    path = os.path.join(folder, os.path.expanduser(word).partition("::")[0])
    return bool(word == "." or re.fullmatch(r"\./(.+/)?\.\.\.", word) or os.path.exists(path) or Path(path).suffix.lower() in look.CODE or "*" in word and next(glob.iglob(path), ""))


def label(words, at, folder):
    """The command as it may be shown: the program, the words that say what it does, and files. Anything else could be a secret, and only a … stands for it."""
    _, program, rest = guard.bare(words)
    first = len(words) - len(rest) - 1
    if not re.fullmatch(r"[\w./@+-]+", program):
        return "a command"
    begin = begins(words) if at > first else first
    own = {n for n in range(first + 1, len(words)) if n <= at and (words[n] in ("-m", "--test", "run", "exec", "check", "compose", "task", "workspace") or words[n - 1] == "workspace" or known(words[n]) or n == at or n == begin and (words[n + 1:n + 2] != ["-m"] or LANGUAGES.fullmatch(os.path.basename(words[n]))) or "timeout" in map(os.path.basename, words[:n]) and re.fullmatch(r"[\d.]+[smhd]?", words[n])) or n > at and is_file(words[n], folder) and os.path.exists(os.path.join(folder, os.path.expanduser(words[n]).partition("::")[0])) or n > at and re.fullmatch(r"\./(.+/)?\.\.\.", words[n])}
    left = [n for n in range(first + 1, len(words)) if n not in own and words[n] not in LOUD.get(known(words[at]), ())]
    return " ".join([program, *(words[n] for n in sorted(own))])[:80] + " …" * bool(left)


def named_step(all_, wanted):
    """What is to be shown of a command that is no check: the step that was recognised, not the last one."""
    step = next((x for x in all_ if wanted.search(" ".join(x["words"]))), all_[-1])
    return label(step["words"], 0, step["folder"])


def follows(command, base):
    """What stands behind a check: "" nothing that could change the code, "maybe" something that could, "git" something that may put other code there and back again."""
    seen, out = False, ""
    for x in steps(command, base):
        _, program, rest = guard.bare(x["words"])
        if seen and program == "git":
            out = "git" if guard.git(rest)[2] not in GIT_READS else out
        elif seen and program != "cd" and (program not in READS or x["writes"]):
            out = out or "maybe"
        seen |= bool(is_one(x["words"], x["folder"]))
    return out


def verdict(ended_well, says_failed, printed, check, alone):
    """True: it passed. False: it failed, or one beside it did. None: nobody can tell."""
    if ended_well and check["good"]:
        return None if says_failed else True
    if says_failed and alone or not ended_well and check["bad"]:
        return False
    return True if check["tail"] and alone and ended_well and WELL.search(printed) and not ILL.search(printed) and not (CUT[0].search(printed) and not CUT[1].search(printed)) else None


def missing(told):
    """Nothing was checked, because the program, the folder or the script isn't there. That is so only if there is no other line."""
    rows = [x for x in told.strip().splitlines() if x.strip() and not re.fullmatch(r"(Error: )?Exit code \d+", x.strip())]
    return len(rows) == 1 and bool(NOT_THERE.fullmatch(rows[0].strip())) or bool(rows) and bool(re.search(r"\bMissing script: ", rows[0])) and all(re.match(r"\s*npm (error|ERR!)", x) for x in rows)


def state(runs, root, still):
    """What is known about a project after these runs. `still`: is the code as it was in that run? None: nobody knows.
    {failed: [[checks of one line]] that failed and haven't passed since, passed, stale: passed before the last change, unclear: nobody saw how it ended}"""
    broken, passed, stale, unclear = [], [], [], []  # broken: [checks of that line, those that haven't passed since]
    for run in runs:
        mine = [x for x in run["checks"] if x["root"] == root]
        well, bad = [x for x in mine if x["ok"]], [x for x in mine if x["ok"] is False]
        for line in broken:
            line[1] = [b for b in line[1] if not any(x["same"] in (b["same"], b["whole"]) for x in well)]
        again = {x["same"] for x in bad}
        broken = [x for x in broken if x[1] and not {b["same"] for b in x[1]} <= again] + [[bad, bad]] * bool(bad)
        if mine and not bad:
            now = still(run)
            (passed if now else unclear if now is None else stale).extend(well)
            unclear += [x for x in mine if now is not False and x["ok"] is None]
    return {"failed": [x[0] for x in broken], "passed": passed, "stale": stale, "unclear": unclear}


def labels(some):
    return list(dict.fromkeys(x["label"] for x in some))


def named(line):
    """The checks of a line that failed. Which of them it was, nobody knows."""
    return " or ".join(f"`{x}`" for x in labels(line))
