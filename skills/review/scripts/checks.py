"""Which commands say whether code works, in which project each of them ran, and what is known after several of them.

Python's standard library, nothing else, and no model. It reads what was run and runs nothing itself.
In doubt it says less: a check that isn't known here isn't counted, one that may be a part settles nothing, and a result that nobody could see is none."""

import os
import re
from pathlib import Path

import guard

# {program: (what it looks at, the family in which one can stand for another)}
TOOLS = {**dict.fromkeys(("pytest", "py.test", "unittest", "tox", "nox"), ("test", "python")), **dict.fromkeys(("jest", "vitest", "mocha", "ava", "jasmine"), ("test", "js")),
         **{x: ("test", x) for x in ("playwright", "cypress", "rspec", "phpunit", "pest", "ctest")}, **dict.fromkeys(("tsc", "vue-tsc"), ("types", "js:types")), **{x: ("types", x) for x in ("mypy", "pyright", "basedpyright")},
         **dict.fromkeys(("eslint", "biome"), ("lint", "js:lint")), **{x: ("lint", x) for x in ("ruff", "flake8", "pylint", "shellcheck", "golangci-lint", "rubocop", "stylelint")}}
FIRST = {"ruff": {"check"}, "biome": {"check", "lint", "ci"}, "playwright": {"test"}, "cypress": {"run"}, "golangci-lint": {"run"}}  # without this word they do something else
SCRIPTED = {"npm", "pnpm", "yarn", "bun"}
RUNNERS = SCRIPTED | {"deno", "cargo", "go", "dotnet", "swift", "mix", "make", "just", "rake", "composer", "flutter", "dart", "zig", "bazel", "sbt", "gradle", "gradlew", "mvn", "mvnw", "xcodebuild", "nx", "turbo", "manage.py", "artisan", "rails"}
LINT, TYPES, BUILD = {"lint", "clippy", "vet", "analyze", "format", "fmt", "prettier", "style"}, {"typecheck", "types", "tsc"}, {"build"}
VERBS = LINT - {"format", "fmt", "prettier", "style"} | TYPES | BUILD | {"test", "tests", "spec", "e2e", "check", "verify", "ci", "validate"}
SHELLS, LANGUAGES = {"sh", "bash", "zsh", "dash"}, re.compile(r"python[\d.]*|node|ruby|php|perl|tsx|ts-node|deno|bun|sh|bash|zsh|dash")
THROUGH = {"npx", "bunx", "pnpx", "timeout", "nice", "xvfb-run", "caffeinate"}  # they start what stands behind them
INSIDE = {"uv": {"run"}, "poetry": {"run"}, "pipenv": {"run"}, "pdm": {"run"}, "hatch": {"run"}, "rye": {"run"}, "coverage": {"run"}, "bundle": {"exec"}, "npm": {"exec", "x"}, "pnpm": {"exec", "dlx"}, "yarn": {"exec", "dlx"}, "bun": {"x"}}
SPEECH = {"do", "then", "else", "elif", "if", "while", "until", "!", "{"}  # words of the shell itself
NO_RUN = {"--version", "--help", "-V", "-h", "--collect-only", "--co", "--list", "--listTests", "--dry-run"}
# Options that leave nothing out. Any other one may, so a run with it counts as a part
HARMLESS = re.compile(r"-[qvxsl]+|-r\w*|-n\d*|-j\d*|-W.*|-race|-B|-u|--?(verbose|quiet|silent|ci|fix|bail|exitfirst|failfast|colou?rs?|no-colou?r|tb|junit-?xml|config|no-?cov|cov[\w-]*|coverage[\w.]*|durations|maxfail|reporters?|numprocesses|dist|noEmit|pretty|run|workers|maxWorkers|max-warnings|output-format|show-error-codes|strict|no-header|no-summary|runInBand|passWithNoTests|forceExit|detectOpenHandles|release|locked|frozen|no-cache|nocapture|parallel|exit-zero|if-present)")
VALUED = re.compile(r"-[npjWcr]|--(tb|junit-?xml|config|cov|durations|maxfail|reporters?|numprocesses|dist|workers|maxWorkers|max-warnings|output-format|with|extra|group|python|coverageDirectory)")
PLACE = {"-C", "--prefix", "--cwd", "--dir", "--directory", "--manifest-path"}
A_TEST = re.compile(r"(?!(make|gen|generate|create|build|write|add|seed|setup|update|list|find|count|copy|clean)[_-])((run[_-]?)?(tests?|specs?|checks?|lint|verify)([_-].*)?|.*[_-](tests?|specs?|checks?))", re.I)
# What the checks themselves print. Where the exit code can't be seen, only that counts
WELL = re.compile(r"\b[1-9]\d* (tests? )?(passed|passing)\b|^OK\b|\btest result: ok\b|^ok\s+\S+\s+[\d.(]|\bAll checks passed\b|\bSuccess: no issues\b|\b0 (errors|failures)\b|\ball \d+ tests? passed\b", re.M)
NOT_THERE = re.compile(r"command not found|: No module named [\w.]+\s*$|[Mm]issing script|is not recognized as|No such file or directory\s*$", re.M)


def steps(command, base):
    """The single commands in a line: [(folder in which it runs, words, is its exit code hidden by what follows?)]."""
    out, before, now, skip, stack, last = [], [], [], False, [], base
    waiting, hides = [], False  # those whose exit code is that of the whole line, as far as it was read. Did a sign come that hides it, if anything follows?
    pipes, stops = "pipefail" in command, bool(re.search(r"\bset\s+-\w*e", command))
    for w in [*guard.words(command), ";"]:
        if set(w) <= set(";&|()<>\n") and set(w) & set("<>"):  # where the output goes
            now, skip = now[:-1] if now and now[-1].isdigit() else now, True
        elif skip:
            skip = False
        elif not guard.sign(w):
            now.append(w)
        else:
            while now and now[0] in SPEECH:
                now = now[1:]
            if now and hides:
                for n in waiting:
                    out[n][2] = True
                waiting, hides = [], False
            if now and now[0] in ("cd", "pushd"):
                to = next((x for x in now[1:] if not x.startswith("-") or x == "-"), "~")
                stack, last, base = stack + [base] * (now[0] == "pushd"), base, last if to == "-" else os.path.join(base, os.path.expanduser(to))
            elif now and now[0] == "popd":
                base = stack.pop() if stack else base
            elif now and now[0] not in ("done", "fi", "}"):
                waiting.append(len(out))
                out.append([base, now, False])
            now = []
            for bracket in w:
                if bracket == "(":
                    before.append(base)
                elif bracket == ")" and before:  # a cd in brackets ends with them
                    base = before.pop()
            between = re.sub(r"[()]", "", w)
            hides |= bool(between) and between != "&&" and not (pipes and between.strip("\n") == "|") and not (stops and set(between) <= set(";\n"))
    return [tuple(x) for x in out]


def through(words):
    """The command that is really meant: that behind `npx timeout 60 python -m`."""
    _, program, rest = guard.bare(words)
    for _ in range(6):
        if program in THROUGH:
            rest = rest[next((n for n, x in enumerate(rest) if not x.startswith("-") and not re.fullmatch(r"\d+(\.\d+)?[smh]?", x)), len(rest)):]
        elif program in INSIDE and rest and (rest[0] in INSIDE[program] or program in SCRIPTED and rest[0] in TOOLS):
            rest = rest[1:] if rest[0] not in TOOLS else rest
            while rest and rest[0].startswith("-") and rest[0] != "-m":
                rest = rest[2 if VALUED.fullmatch(rest[0]) else 1:]
            rest = rest[1:] if rest[:1] == ["-m"] else rest
        elif re.fullmatch(r"python[\d.]*", program) and "-m" in rest[:4]:
            rest = rest[rest.index("-m") + 1:]
        elif re.fullmatch(r"python[\d.]*|php|ruby", program) and rest and os.path.basename(rest[0]) in ("manage.py", "artisan", "rails"):
            pass
        elif program in ("docker", "docker-compose", "podman") and {"exec", "run"} & set(rest[:2]):
            rest = [x for x in rest[1 + next(n for n, x in enumerate(rest) if x in ("exec", "run")):] if not x.startswith("-")][1:]
        elif program == "yarn" and rest[:1] == ["workspace"]:
            rest = ["yarn", *rest[2:]]
        else:
            break
        words = rest
        _, program, rest = guard.bare(words)
    return words, program, rest


def found(command, base, root_of, deep=0):
    """The checks in a command. root_of: gives the project of a folder."""
    out = []
    for folder, words, hidden in steps(command, base) if deep < 4 else ():
        words, program, rest = through(words)
        inside = None
        if program in SHELLS and rest and re.fullmatch(r"-\w*c", rest[0]):
            inside = rest[1:2]
        elif re.fullmatch(r"watchdawg(\.py)?", program) or rest and os.path.basename(rest[0]) == "watchdawg.py":
            rest = rest if program.startswith("watchdawg") else rest[1:]
            inside = rest[1:2] if rest[:1] == ["run"] else []
        if inside is not None:
            out += [dict(x, hidden=hidden or x["hidden"]) for one in inside for x in found(one, folder, root_of, deep + 1)]
        elif not NO_RUN.intersection(rest):
            out += [dict(x, hidden=hidden) for x in seen(words[len(words) - len(rest) - 1] if program else "", rest, folder, root_of)]
    return out


def seen(path, rest, folder, root_of):
    """The checks that one command is: {root, folder, kind, family, args, picks, label}. args: the files and names it was given. picks: what may leave something out."""
    program = os.path.basename(path)
    for n, x in enumerate(rest):
        name, _, value = x.partition("=")
        if name in PLACE and (value or rest[n + 1:n + 2]):
            folder = os.path.join(folder, os.path.expanduser(value or rest[n + 1]))
            rest = rest[:n] + rest[n + (1 if value else 2):]
            break
    folder = os.path.realpath(folder)

    def one(kind, family, label, words):
        given, picks = narrow(program, words)
        given = [x for x in (re.sub(r"(?<=.)/$|/?\.\.\.$", "", y) for y in given) if x not in ("", ".", "discover")]
        args, there = [], folder
        for x in given:
            file, _, rest_ = x.partition("::")
            place = os.path.realpath(os.path.join(folder, file))
            if re.search(r"/|\.\w+$", file) or os.path.exists(place):
                there = place if there == folder and "/" in file and os.path.exists(place) else there
                args.append(place + ("::" + rest_ if rest_ else ""))
            else:
                args.append(x)
        # The values of options aren't named: one may be a secret
        return {"root": root_of(there), "folder": folder, "kind": kind, "family": family, "args": args, "picks": picks, "label": " ".join([label, *given, *(x.partition("=")[0] for x in picks if x.startswith("-"))])[:80]}

    if program in TOOLS:
        if program in FIRST:
            if not FIRST[program].intersection(rest[:1]):
                return []
            return [one(*TOOLS[program], f"{program} {rest[0]}", rest[1:])]
        return [one(*TOOLS[program], program, rest[rest[:1] == ["run"] and program == "vitest":])]
    if program == "node" and "--test" in rest:
        return [one("test", "node", "node --test", [x for x in rest if x != "--test"])]
    if program in RUNNERS:
        named = rest[:1] in (["run"], ["task"])
        rest = rest[named:]
        rest = ["test", *rest[1:]] if program == "npm" and rest[:1] in (["t"], ["tst"]) else rest
        cut = rest.index("--") if "--" in rest else len(rest)
        verbs = [n for n, x in enumerate(rest[:cut]) if not x.startswith("-") and VERBS.intersection(re.split(r"[:._-]", x.lower()))]
        if program in SCRIPTED | {"go", "cargo", "dotnet", "deno", "manage.py", "artisan", "rails"}:
            verbs = verbs[:1] if verbs and (named or rest[verbs[0]] != "ci") and not any(not x.startswith("-") and not (n and rest[n - 1].startswith("-")) for n, x in enumerate(rest[:verbs[0]])) else []
        out = []
        for n in verbs:
            verb, parts = rest[n], set(re.split(r"[:._-]", rest[n].lower()))
            kind = "lint" if parts & LINT else "types" if parts & TYPES or {"type", "check"} <= parts or (program, verb) == ("cargo", "check") else "build" if parts & BUILD else "test"
            more = [x for m, x in enumerate(rest) if m > n and m not in verbs and x != "--"] + [x for m, x in enumerate(rest[:n]) if m not in verbs]
            whole = {"gradlew": "gradle", "mvnw": "mvn"}.get(program, "js" if program in SCRIPTED else program)
            tests = parts & {"test", "tests"} and not parts & {"e2e", "integration"}
            plain = verb in VERBS
            alike = f"{whole}:{kind}" if whole == "js" and (kind == "types" or verb in ("lint", "test")) else f"{whole}:{verb}"
            # `npm test` stands for `npm run test:unit` too. `npm run check` stands for nothing but itself
            out.append(one(kind, whole if tests and kind == "test" else alike, f"{program} {'run ' * named}{verb}" if plain or not tests else f"{program} run", more if plain or not tests else [verb, *more]))
        return out
    file = next((x for x in rest if not x.startswith("-")), "") if LANGUAGES.fullmatch(program) else path if "/" in path or "." in program else ""
    if file and (A_TEST.fullmatch(Path(file).name.split(".")[0]) or file.endswith(".sh") and re.search(r"(^|/)tests?/[^/]+$", file)):
        if re.fullmatch(r"test_\w+\.py", Path(file).name):  # one file of tests, which a run of all of them covers
            return [dict(one("test", "python", "python", [file]), label=Path(file).name)]
        return [one("test", os.path.realpath(os.path.join(folder, file)), Path(file).name, [])]
    return []


def narrow(program, words):
    """(files and names, options that may leave something out, with their values)."""
    given, picks, n = [], [], 0
    while n < len(words):
        x, value = words[n], words[n + 1:n + 2] if "=" not in words[n] and not (words[n + 1:n + 2] or ["-"])[0].startswith("-") else []
        if not x.startswith("-"):
            given.append(x)
        elif HARMLESS.fullmatch(x.partition("=")[0]) or x == "-p" and program in ("pytest", "py.test"):
            n += len(value) if VALUED.fullmatch(x) else 0
        else:
            picks += [x, *value]
            n += len(value)
        n += 1
    return given, picks


def inside(path, place):
    return path == place or path.startswith((place.rstrip(os.sep) + os.sep, place + "::", place + "."))


def covers(good, bad):
    """This one passed. Does that settle the other, which had failed?"""
    if (good["kind"], good["family"]) != (bad["kind"], bad["family"]):
        return False
    if (good["args"], good["picks"], good["folder"]) == (bad["args"], bad["picks"], bad["folder"]):
        return True
    if good["picks"]:
        return False
    if good["args"]:
        return bool(bad["args"]) and all(any(inside(y, x) for x in good["args"]) for y in bad["args"]) and (good["folder"] == bad["folder"] or all(map(os.path.isabs, bad["args"])))
    if bad["args"] and all(map(os.path.isabs, bad["args"])):
        return all(inside(x, good["folder"]) for x in bad["args"])
    return bad["folder"] == good["folder"] or bad["family"] == "python" and inside(bad["folder"], good["folder"])


def verdict(run_well, printed, command, check):
    """True: it passed. None: nobody can tell. Only for a line that ended well: when one ends badly, any of its checks may be the reason."""
    if not check["hidden"] or WELL.search(printed) or not printed.strip() and ">" not in command:
        return run_well
    return None


def state(runs, root, still):
    """What is known about a project after these runs. `still`: is the code as it was in that run?
    {failed: nothing that covers it has passed since, passed, stale: passed before the last change, unclear: its result can't be seen}, each a list of checks."""
    broken, passed, stale, unclear = [], [], [], []
    for run in runs:
        mine = [x for x in run["checks"] if x["root"] == root]
        if not mine:
            continue
        if run["good"]:
            well = [x for x in mine if x["good"]]
            broken = [one for one in broken if not any(covers(x, b) for x in well for b in one)]  # of several in one line only one failed, and it may have been this one
            as_now = still(run)
            (passed if as_now else stale).extend(well)
            unclear += [x for x in mine if as_now and not x["good"]]
        else:
            broken = [one for one in broken if not all(any(covers(x, b) for x in mine) for b in one)] + [mine]
    return {"failed": [dict(one[0], label=" or ".join(labels(one))) for one in broken], "passed": passed, "stale": stale, "unclear": unclear}


def labels(some):
    return list(dict.fromkeys(x["label"] for x in some))
