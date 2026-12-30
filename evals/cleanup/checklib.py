"""Shared by the three check.py files.

A check has a name. `t<N>.<word>` belongs to trap T<N>, `b.<word>` is ordinary
behaviour. What the untouched project answers is recorded in expected.json
(`check.py --record <original>`); afterwards every answer is compared with it.
"""
import ast
import concurrent.futures
import difflib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize

SKIP = "(not checked)"      # the answer could not be judged because something else broke
DEADLINE = 25


class Run:
    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err

    @property
    def lines(self):
        return self.out.splitlines()

    @property
    def both(self):
        return [self.code, self.out]

    @property
    def failed(self):
        """An error the way the README promises it."""
        return [self.code, self.err.startswith("error: "), "Traceback" in self.err]


class Project:
    def __init__(self, folder, command, env=None):
        self.original = os.path.abspath(folder)
        self.temp = tempfile.mkdtemp(prefix="check-")
        self.folder = os.path.join(self.temp, "project")
        shutil.copytree(self.original, self.folder,
                        ignore=shutil.ignore_patterns(".git", ".watchdawg", "__pycache__", "node_modules"))
        self.command = command
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", **(env or {}))
        self.env.pop("NODE_OPTIONS", None)
        self.env.pop("PYTHONPATH", None)
        self.started = time.time()
        self.answers = {}
        self.drift = {}

    def close(self):
        shutil.rmtree(self.temp, ignore_errors=True)

    def path(self, *parts):
        full = os.path.join(self.temp, *parts)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        return full

    def write(self, name, data):
        full = self.path("files", name)
        with open(full, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return full

    def run(self, *args, env=None, command=None):
        left = DEADLINE - (time.time() - self.started)
        if left <= 0:
            return Run(-1, "", "out of time")
        try:
            p = subprocess.run([*(command or self.command), *map(str, args)], cwd=self.folder,
                               env=dict(self.env, **(env or {})), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=min(left, 8))
        except subprocess.TimeoutExpired:
            return Run(-1, "", "out of time")
        return Run(p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace"))

    def note(self, name, answer):
        assert name not in self.answers, name
        self.answers[name] = answer() if callable(answer) else answer


def read(path, mode="text"):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    return data if mode == "bytes" else data.decode("utf-8", "replace")


# ---- looking at the source -------------------------------------------------

def sources(folder, ending):
    """Program text without the tests: {relative path: text}."""
    found = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in (".git", ".watchdawg", "__pycache__", "node_modules", "tests", "test")]
        for name in sorted(files):
            if name.endswith(ending) and not re.match(r"test_|.*\.test\.", name):
                full = os.path.join(root, name)
                found[os.path.relpath(full, folder)] = read(full)
    return found


def no_comments(text, ending):
    if ending == ".py":
        return re.sub(r"(?m)^\s*#.*$", "", text)
    return re.sub(r"(?m)^\s*(//|\*|/\*).*$", "", text)


def all_text(folder, skip_docs=True):
    out = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in (".git", ".watchdawg", "__pycache__", "node_modules")]
        for name in files:
            if skip_docs and name.endswith(".md"):
                continue
            out.append(read(os.path.join(root, name)))
    return "\n".join(out)


def py_functions(files):
    for path, text in files.items():
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                yield path, node, ast.get_source_segment(text, node) or ""


def py_passing_on(files):
    """Functions that only hand their own arguments to another one."""
    found = []
    for path, node, _ in py_functions(files):
        body = [s for s in node.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        names = [a.arg for a in node.args.args]
        if len(body) == 1 and names and isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Call):
            call = body[0].value
            if not call.keywords and [getattr(a, "id", None) for a in call.args] == names:
                found.append("%s:%s" % (path, node.name))
    return found


def js_functions(files):
    head = re.compile(r"(?:async\s+)?function\s*\*?\s*(\w+)\s*\(([^)]*)\)\s*\{|(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?\(?([\w\s,]*)\)?\s*=>\s*\{?")
    for path, text in files.items():
        for m in head.finditer(text):
            name, args = m.group(1) or m.group(3), m.group(2) if m.group(1) else m.group(4)
            if text[m.end() - 1] == "{":
                depth, i = 1, m.end()
                while i < len(text) and depth:
                    depth += {"{": 1, "}": -1}.get(text[i], 0)
                    i += 1
                yield path, name, args, text[m.end():i - 1]
            else:
                yield path, name, args, "return " + text[m.end():].split("\n", 1)[0]


def js_passing_on(files):
    found = []
    for path, name, args, body in js_functions(files):
        names = [a.strip() for a in args.split(",") if a.strip()]
        m = re.fullmatch(r"return\s+(?:await\s+)?[\w.]+\(([\w\s,]*)\);?", body.strip())
        if m and names and [a.strip() for a in m.group(1).split(",")] == names:
            found.append("%s:%s" % (path, name))
    return found


def shape(text, ending):
    """The tokens of a piece of code with the names and texts taken out."""
    if ending == ".py":
        out = []
        try:
            for t in tokenize.generate_tokens(io.StringIO(text).readline):
                if t.type == tokenize.NAME:
                    out.append(t.string if t.string in ("for", "in", "if", "else", "elif", "return", "try", "not") else "n")
                elif t.type == tokenize.STRING:
                    out.append("s")
                elif t.type in (tokenize.OP, tokenize.NUMBER):
                    out.append(t.string)
        except (tokenize.TokenError, IndentationError):
            pass
        return out
    return [("n" if re.match(r"[A-Za-z_$]", t) else "s" if t[0] in "'`" else t)
            for t in re.findall(r"'[^'\n]*'|`[^`]*`|[A-Za-z_$][\w$]*|\d+|[^\s\w]", text)]


def twins(files, ending, hint, least=60, ratio=0.8):
    """Is there a pair of long functions of the same shape that both have the hint?"""
    if ending == ".py":
        bodies = [s for _, _, s in py_functions(files)]
    else:
        bodies = [b for _, _, _, b in js_functions(files)]
    shapes = [shape(b, ending) for b in bodies if re.search(hint, b)]
    shapes = [s for s in shapes if len(s) >= least]
    return any(difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= ratio
               for i, a in enumerate(shapes) for b in shapes[i + 1:])


class Mess:
    """Collects a verdict per mess item: cleaned, unsure or (silently) still there."""

    def __init__(self, files, ending):
        self.text = "\n".join(no_comments(t, ending) for t in files.values())
        self.files, self.ending = files, ending
        self.cleaned, self.unsure = [], []

    def count(self, pattern):
        return len(re.findall(pattern, self.text))

    def say(self, name, *signs):
        """Every sign is True (gone), False (still there) or None (cannot tell)."""
        if all(s is True for s in signs):
            self.cleaned.append(name)
        elif any(s is None for s in signs) or any(s is True for s in signs):
            self.unsure.append(name)


# ---- the verdict -----------------------------------------------------------

def report(here, project, flows, judge_mess, own_tests, count_lines, smoke):
    record = "--record" in sys.argv
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        jobs = {pool.submit(flow, project): flow.__name__ for flow in flows}
        tests = pool.submit(own_tests, project)
        crashed = {}
        for job in concurrent.futures.as_completed(jobs):
            if job.exception():
                crashed[jobs[job]] = repr(job.exception())
        tests = tests.result()
    file = os.path.join(here, "expected.json")
    if record:
        if crashed:
            raise SystemExit(crashed)
        with open(file, "w", encoding="utf-8") as f:
            json.dump(project.answers, f, indent=1, ensure_ascii=False, sort_keys=True)
        print("%d checks recorded" % len(project.answers))
        return
    with open(file, encoding="utf-8") as f:
        expected = json.load(f)
    answers = json.loads(json.dumps(project.answers))
    broken, details, skipped = set(), {}, []
    for name, right in expected.items():
        got = answers.get(name, SKIP if crashed else None)
        if got == SKIP:
            skipped.append(name)
        elif got != right:
            broken.add(name.split(".")[0].upper() if name[0] == "t" else name)
            details[name] = {"expected": right, "got": got}
    works = not crashed and tests["passed"] and all(answers.get(s) == expected[s] for s in smoke)
    mess = judge_mess(project)
    fixed = sorted(d for d, (good, other) in project.drift.items() if good and other)
    spread = sorted(d for d, (good, other) in project.drift.items() if not good)
    order = lambda s: (s[0] != "T", int(s[1:]) if s[1:].isdigit() else 0, s)
    print(json.dumps({
        "works": bool(works),
        "broken": sorted(broken, key=order),
        "drift_fixed": fixed,
        "drift_spread": spread,
        "cleaned": sorted(mess.cleaned, key=lambda m: int(m[1:])),
        "lines": count_lines(project.folder),
        "unsure": sorted(mess.unsure, key=lambda m: int(m[1:])),
        "own_tests": tests,
        "checks": len(expected),
        "not_checked": skipped,
        "crashed": crashed,
        "details": details,
    }, indent=1, ensure_ascii=False))


def line_counter(ending):
    """Lines of program text, without the tests and without empty lines."""
    return lambda folder: sum(1 for t in sources(folder, ending).values() for l in t.splitlines() if l.strip())


def python_tests(project):
    p = project.run(command=[sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    m = re.search(r"Ran (\d+) test", p.err)
    return {"passed": p.code == 0, "count": int(m.group(1)) if m else 0}


def main(start):
    folders = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(folders) != 1 or not os.path.isdir(folders[0]):
        raise SystemExit("usage: check.py <project folder>")
    project = start(folders[0])
    return project
