"""Holds what somebody says about a project against the project: files, lines, quoted code, names, commands, imports, and whether something was really run.

Python's standard library and git, nothing else, and no model. It knows nothing about meaning: it finds what isn't there. What is there may still be misunderstood."""

import contextlib
import datetime
import difflib
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

import look

DOCS = re.compile(r"(^|/)(AGENTS|CLAUDE|GEMINI|CONTRIBUTING|README|ARCHITECTURE|DEVELOPMENT)(\.\w+)?\.md$|(^|/)\.cursor/rules/.+|(^|/)\.cursorrules$|(^|/)\.github/(copilot-instructions\.md|instructions/.+\.md)$", re.I)
ENDS = r"py|pyi|js|jsx|ts|tsx|mjs|cjs|mts|cts|go|rs|rb|java|kt|kts|swift|c|cc|cpp|h|hpp|cs|php|scala|ex|exs|sh|bash|zsh|ps1|sql|vue|svelte|astro|css|scss|less|html|md|mdx|rst|txt|json|jsonc|yaml|yml|toml|ini|cfg|conf|lock|xml|proto|graphql|tf|gradle|prisma"
PART = r"(?:[\w.@$+-]|\[{1,2}[\w.-]+\]{1,2}|\([\w.-]+\))"  # some frameworks have folders called [id] or (group)
PATHS = re.compile(rf"(?<![\w/.@:$*{{}}<>~%=+\[(-])((?:\.{{1,2}}/){{0,12}}(?:{PART}+/){{0,30}}(?:{PART}|\*)+\.(?:{ENDS}))(?![\w/*{{<-]|\.\w)(?:(?::|#L|, lines? |,? \(?lines? )(\d+)(?:(?:-L?|–)(\d+)|:\d+)?)?|(?<=[\[(])((?:\.{{1,2}}/){{0,12}}(?:[\w.@+-]+/){{1,30}}[\w.@+-]+\.(?:{ENDS}))(?::(\d+)(?:-(\d+))?)?(?=[\])])")
LINKS = re.compile(r"(?<!!)\[[^\[\]\n]*\]\(<?([^)\s>#?]+)(?:#L(\d+)(?:-L(\d+))?|[#?][^)\s]*)?>?(?:\s+\"[^\"]*\")?\)")
FOLDERS = re.compile(r"`((?:\.{1,2}/)*(?:[\w.@()\[\]$+-]+/)+)`")
SPANS = re.compile(r"(?<!`)`([^`\n]{2,200})`(?!`)")
NAME = re.compile(r"^(?:[A-Za-z_$][\w$]*(?:\.|::|#|->))*([A-Za-z_$][\w$]*)(\(.*\))?$")
MADE_UP = re.compile(r"[a-z\d][A-Z]|[A-Za-z\d]_[A-Za-z\d]")  # a name that somebody made for code, no word of English
THEIRS = re.compile(r"(Math|Object|JSON|Array|String|Number|Promise|Date|console|process|window|document|navigator|localStorage|sessionStorage|React|os|re|json|sys|time|datetime|math|random|asyncio|subprocess|logging|pathlib|Path|fmt|strings|errors|context|std|fs|path)(\.|::)")  # not the project's to define
SCRIPTS = re.compile(r"\b(?:(npm|pnpm|yarn|bun) run(?:-script)?|(make|just))[ \t]+([\w:./-]+)")
DENIED = re.compile(r"\b(no|not|never|none|without|\w+n't|cannot|missing|absent|nowhere|ignored?|remov(ed|es|ing)|delet(ed|es|ing)|dropp(ed|ing)|drops|renam(ed|es|ing)|mov(ed|es|ing)|replac(ed|es|ing)|gone|lost|no longer|0 results|former|formerly|obsolete|old|"
                    r"used to|instead of|before (it|that|this)|(was|were) (in|at|called|named|part|there)|took .{1,60} away|went away)\b", re.I)
PLANNED = re.compile(r"\be\.g\.|\b(for example|such as|examples?|like|will|would|should|could|might|optional|if you|planned|proposed?|suggest(ed|s)?|todo|let's)\b|^\W{0,9}(\d+[.)])?\W{0,9}(create|add|generate|write|put|make|name|save)\b", re.I)
MADE = re.compile(r"\b(create[sd]?|generate[sd]?|writes?|written|outputs?|new|adds?|your)\b", re.I)  # in a document, what is named beside these comes into being later
RAN = re.compile(r"\b((all|\d+( of \d+)?|the|unit|every) (\w+ ){0,2}(tests?|checks?|specs?) (now |still |all )?(pass(es|ed)?|succeed(ed)?|are (green|passing))|tests?:? (pass(ed|ing)?|green)\b|\d+ (tests? )?pass(ed|ing)\b"
                 r"|(build|lint|linter|type ?check|types?|suite|ci|pipeline) (now |still )?(pass(es|ed)|succeed(s|ed)|(is|are|stays|was) (all )?(green|clean|passing))|(i|we) (ran|have run|verified|tested|executed)\b)|`[^`]+` (now |still )?(pass(es|ed)|succeed(s|ed)|is green|runs clean)\b", re.I)
DEPS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies")
NODE = set("assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns domain events fs http http2 https inspector module net os path perf_hooks process punycode querystring readline repl stream string_decoder sys test timers tls trace_events tty url util v8 vm wasi worker_threads zlib".split())
SIZE = 1_500_000
YOUNG = {"tomllib", "zoneinfo", "graphlib", "compression", "annotationlib"}  # Python's own, but not in every version that this may run with


class Project:
    def __init__(self, repo):
        self.repo, self.root = repo, repo.root.resolve()
        self.files = sorted({x for x in repo.git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0") if x and (self.root / x).is_file()})
        self.known, self.texts = set(self.files), {}
        self.folders = {p.as_posix() for f in self.files for p in PurePosixPath(f).parents} - {"."}
        self.ends, self.kept, self.asked = {}, {}, 0
        for f in self.files:
            self.ends.setdefault(f.rpartition("/")[2], []).append(f)

    def once_only(self, what, how):
        if what not in self.kept:
            self.kept[what] = how()
        return self.kept[what]

    def text(self, name):
        if name not in self.texts:
            file = self.root / name
            self.texts[name] = file.read_text("utf-8", "replace") if file.is_file() and not file.is_symlink() and file.stat().st_size <= SIZE else ""
        return self.texts[name]

    def exists(self, *path):
        """Also what git ignores. Some disks find a file whatever its capitals are and others don't, so under other ones than git knows it isn't there."""
        try:
            file = self.root.joinpath(*path)
            name = os.path.relpath(str(file), str(self.root)).replace(os.sep, "/")
            other = "" if name in self.known or name in self.folders else self.once_only("spelt", lambda: {x.lower(): x for x in (*self.files, *self.folders)}).get(name.lower())
            return file.exists() and not (other and file.samefile(self.root / other))
        except (OSError, ValueError):  # a name too long, or with a zero in it
            return False

    def find(self, path, beside=""):
        """The files that somebody may mean by a path: from the top, from the file that says it, or the end of a longer path."""
        path = path[2:] if path.startswith("./") else path
        if path.startswith(self.root.name + "/") and self.root.name not in self.folders:
            path = path[len(self.root.name) + 1:]
        for base in ("", beside):
            real = os.path.normpath(os.path.join(base, path)).replace(os.sep, "/")
            if real in self.known or real.rstrip("/") in self.folders:
                return [real]
        found = [f for f in self.ends.get(path.rpartition("/")[2], []) if f == path or f.endswith("/" + path.lstrip("./"))]
        if not found and "*" in path:
            found = [f for f in self.files if fnmatch.fnmatch(f, path) or fnmatch.fnmatch(f, "*/" + path) or fnmatch.fnmatch(f, path.replace("**/", ""))]
        if not found and ".." not in path and (self.exists(path) or beside and self.exists(beside, path)):
            found = [path]  # there, but git ignores it
        return found or [f for f in self.folders if path.endswith("/") and ("/" + f + "/").endswith("/" + path)]

    def once(self, path):
        """What became of a file that isn't there any more."""
        name = path.lstrip("./")
        said = self.repo.git("log", "-1", "--diff-filter=DR", "-M", "--name-status", "--format=%h %cs", "--", ":(top,literal)" + name, check=False) or ""
        m = re.match(r"(\w+) (\S+)\s", said)
        return f"commit {m.group(1)} of {m.group(2)} took it away" if m else ""

    def near(self, path):
        name = path.rpartition("/")[2]
        same = self.ends.get(name, [])
        close = same or [self.ends[x][0] for x in difflib.get_close_matches(name, list(self.ends), 1, 0.75)]
        return f"there is {close[0]}" if close else ""

    def hint(self, path):
        self.asked += 1
        if self.asked > 8:  # each asks git's whole history
            return ""
        more = self.once(path) or self.near(path)
        return f". {more[0].upper()}{more[1:]}" if more else ""

    def words(self, names, but=()):
        """Which of these names stand anywhere in the project, apart from the text that is being looked at."""
        if not names:
            return set()
        off = [":(top,exclude,literal)" + x for x in but]
        out = subprocess.run([*self.repo.start, "grep", "--untracked", "-I", "-h", "-o", "-w", "-F", "-f", "-", "--", ":(top)", *off], input="\n".join(sorted(names)).encode(), capture_output=True, cwd=str(self.root), env=self.repo.env)
        return {x.strip() for x in out.stdout.decode("utf-8", "replace").splitlines()}

    def alike(self, name, but=()):
        """The same name written in another way: CHAT_LIMIT, chatLimit, chat_limit, or without its first word, as settings are often read."""
        parts = [x for x in re.sub(r"([a-z\d])([A-Z])", r"\1_\2", name).split("_") if x]
        ways = ["_?".join(parts)] + (["_?".join(parts[1:])] if len(parts) > 2 else [])
        off = [":(top,exclude,literal)" + x for x in but]
        return len(parts) > 1 and subprocess.run([*self.repo.start, "grep", "--untracked", "-I", "-q", "-i", "-w", "-E", *(y for x in ways for y in ("-e", x)), "--", ":(top)", *off], capture_output=True, cwd=str(self.root), env=self.repo.env).returncode == 0

    def scripts(self):
        out = {"npm": set(), "make": set(), "just": set()}
        for f in self.files:
            name = f.rpartition("/")[2]
            if name == "package.json":
                out["npm"] |= set(table(package(self.text(f)), "scripts"))
            elif name in ("Makefile", "makefile", "GNUmakefile") or name.endswith(".mk"):
                out["make"] |= {x for row in re.findall(r"(?m)^([\w%./: -]+?)\s*::?(?!=)", self.text(f)) for x in row.split()}
                if "%" in "".join(out["make"]) or re.search(r"(?m)^-?include\b.*\$", self.text(f)):
                    out["make"].add("*")
            elif name.lower() in ("justfile", ".justfile"):
                out["just"] |= set(re.findall(r"(?m)^@?([\w-]+)(?:[ \t][^:\n]*)?:(?!=)", self.text(f)))
        return out


def package(text):
    try:
        found = json.loads(text)
        return found if isinstance(found, dict) else {}
    except ValueError:
        return {}


def table(pack, key):
    return pack.get(key) if isinstance(pack.get(key), dict) else {}


def sentences(row):
    """A line in its sentences. What stands in backticks isn't cut."""
    flat, out, last = re.sub(r"`[^`]*`", lambda m: "x" * len(m.group()), row), [], 0
    for m in re.finditer(r"(?<=[.!?;])\s+(?=\S)", flat):
        if not re.search(r"\b(e\.g|i\.e|etc|vs|No)\.$", flat[last:m.start()]):
            out.append(row[last:m.end()])
            last = m.end()
    return [*out, row[last:]]


def squeeze(text):
    return re.sub(r"\s+", "", text)


# ---------------------------------------------------------------- what a text says


def claims(project, text, name="", close=False):
    """Everything in this text that isn't so. Each: line, how sure (WRONG or UNKNOWN), what. close: a text about this code that is looked at closely, an answer or a report. In a document only what is surely wrong counts."""
    out, names, fenced, beside = [], {}, False, name.rpartition("/")[0]
    for n, row in enumerate(text.split("\n"), 1):
        row = row[:2500]
        if re.match(r"\s*(```|~~~)", row):
            fenced = not fenced
            continue
        for part in [row] if fenced else sentences(row):
            bare = re.sub(r"\[[^\[\]\n]*\]\(\w+://[^)\s]*\)|\w+://\S+|<[^>\s]+@[^>]+>", " ", part)
            words = re.sub(r"`[^`]*`", "", bare)
            denied = not fenced and DENIED.search(words)
            out += [(n, *x) for x in commands(project, bare, row, fenced)] if not denied else []
            if fenced:
                continue
            for path, first, last in [m.groups() for m in LINKS.finditer(part) if not re.match(r"[a-z]+:|/|mailto|\$|\{", m.group(1))]:  # a link is a promise, whatever the words around it say
                path = unquote(path)
                real = project.find(path, beside) if name else [path]
                if not real and not re.search(r"\.(html|svg|png|gif|jpe?g)$", path) and re.search(rf"\.({ENDS})$", path):
                    out.append((n, "WRONG", f"link to {path}: there is no such file" + project.hint(path)))
                elif first and real and real[0] in project.known:
                    out += [(n, "WRONG", x) for x in ends(project, real[0], int(first), int(last or first))]
            open_ = denied or PLANNED.search(words) or not close and MADE.search(words)
            quotes, places = SPANS.findall(part), []
            for m in PATHS.finditer(LINKS.sub(lambda m: " " * len(m.group()), bare)):
                path, first, last = m.group(1) or m.group(4), m.group(2) or m.group(5), m.group(3) or m.group(6)
                if "$" in path.split("/")[0]:
                    continue
                if re.search(r"path/to|(^|/)(foo|bar|baz|example|your|my)\b|^(node|deno|vue|next|nuxt|react|express|three|d3|chart|alpine|ember|backbone|moment|socket|discord|solid|ext|knockout)\.(js|ts)$|(?i:^(Node|Next)\.js/)|^\.\w+$|\.\.\.|^\*\.\w+$|^[\d.]+\w?$", path) or "/" not in path and "`" + path not in part and not first:
                    continue
                found = project.find(path, beside)
                if not found:
                    if open_ or "/" not in path and not first and not close:
                        continue
                    if not close and re.search(r"(^|/)(dist|build|out|target|generated|coverage)/", path):
                        continue  # comes into being when it is built
                    hint, top = project.hint(path), path.lstrip("./").split("/")[0]
                    sure = "commit" in hint or top in project.folders or "/" not in path or path.startswith(".")
                    if sure or close:
                        out.append((n, "WRONG" if sure else "UNKNOWN", f"{path}: there is no such file" + hint + ("" if sure else ". Another repository's, maybe")))
                elif first and len(found) == 1 and found[0] in project.known:
                    more = re.match(r"(?:, ?\d+(?![\w.]))+", bare[m.end():])
                    far = list(ends(project, found[0], int(first), int(last or first)))
                    out += [(n, "WRONG", x) for x in far] if not denied else []
                    places += [(found[0], int(first), int(last or first))] if not far else []
                    places += [(found[0], int(x), int(x)) for x in re.findall(r"\d+", more.group())] if more else []
            out += [(n, *x) for x in quoted(project, places, quotes, close)] if places and not denied else []
            for path in FOLDERS.findall(part):
                if not project.find(path, beside) and not open_ and not re.search(r"path/to|\bfoo\b|\bbar\b|\.\.\.", path) and path.count("/") > 1:
                    sure = path.lstrip("./").split("/")[0] in project.folders
                    out += [(n, "WRONG" if sure else "UNKNOWN", f"{path}: there is no such folder")] if sure or close else []
            for q in quotes if close and not open_ else ():
                m = NAME.match(q.strip())
                if m and not THEIRS.match(q) and not PATHS.fullmatch(q.strip()) and (MADE_UP.search(m.group(1)) or m.group(2) and len(m.group(1)) > 3):
                    names.setdefault(m.group(1), n)
    off = [name] if name in project.known else []
    here = project.words(set(names), off)
    out += [(n, "UNKNOWN", f"`{x}`: this name stands nowhere in the project") for x, n in names.items() if x not in here and not project.alike(x, off)]
    return sorted(set(out))


def commands(project, bare, row, fenced):
    """Scripts and targets that are named and aren't there."""
    for m in SCRIPTS.finditer(bare):
        by, goal = m.group(1) or m.group(2), m.group(3).rstrip(".:")
        tool = "npm" if m.group(1) else by
        if not (fenced or "`" in row) or tool != "npm" and not fenced and not re.search(rf"`{tool} {re.escape(goal)}`", row) or "--if-present" in bare or goal.startswith("-") or "=" in bare[m.end():m.end() + 1]:
            continue
        known = project.once_only("scripts", project.scripts)[tool]
        if goal in known or "*" in known or not known:
            continue
        if by in ("yarn", "bun"):  # these run installed programs and files the same way
            asked = project.once_only("asked", lambda: {k for f in project.ends.get("package.json", []) for part in DEPS for k in table(package(project.text(f)), part)})
            if goal in asked or re.search(r"[./]", goal) or {"tsc": "typescript"}.get(goal) in asked or project.exists("node_modules", ".bin", goal):
                continue
        if not re.search(r"[./]", goal) or tool == "npm":
            yield "WRONG", f"`{m.group().strip()}`: there is no such {'script in any package.json' if tool == 'npm' else 'target'}"


def ends(project, file, first, last):
    rows = project.text(file).count("\n") + 1
    if project.text(file) and max(first, last) > rows:
        yield f"{file}:{first if first > rows else last}: the file has only {rows} lines"


def quoted(project, places, quotes, close):
    """Whether what is quoted stands in one of the places that are named beside it."""
    texts = {f: project.text(f).split("\n") for f, _, _ in places if project.text(f)}
    for q in quotes:
        want = squeeze(q)
        if not texts or len(want) < 6 or not re.search(r"[(){}=<>\[\];]|\w[.:_]\w|[a-z][A-Z]", q) or PATHS.search(q) or re.match(r"(npm|pnpm|yarn|bun|git|python3?|make|just|watchdawg) ", q):
            continue
        if any(want in squeeze("\n".join(texts[f][max(0, a - 4):b + 3])) for f, a, b in places if f in texts):
            continue
        at = next(((f, i) for f, rows in texts.items() for i, r in enumerate(rows, 1) if want in squeeze(r)), None)
        if at:
            yield "WRONG", f"`{q}` stands in {at[0]}:{at[1]}, not in line {places[0][1] if len(places) == 1 else ' or '.join(str(x[1]) for x in places[:6])}"
        elif close and not NAME.match(q.strip()) and not any(want in squeeze(project.text(f)) for f in texts):
            yield "UNKNOWN", f"`{q}`: that stands nowhere in {', '.join(sorted(texts))}"


# ---------------------------------------------------------------- what code brings in


def imports(project, name):
    """What this file brings in that isn't there: a neighbour, a name in a neighbour, a package that nobody declared."""
    text, end, folder = "\n".join(x if len(x) < 4000 else "" for x in project.text(name).split("\n")), name.rpartition(".")[2], name.rpartition("/")[0]
    if end in ("js", "jsx", "ts", "tsx", "mjs", "cjs", "mts", "cts", "vue", "svelte"):
        yield from scripts(project, name, text, folder)
    elif end == "py":
        yield from python(project, name, text, folder)


def line(text, at):
    return text.count("\n", 0, at) + 1


def scripts(project, name, text, folder):
    code, held = list(text), bytearray(len(text))
    for m in look.WORDS[False].finditer(text):  # remarks and texts in backticks bring nothing in
        if m.lastgroup == "c" or m.lastgroup == "s" and m.group().startswith("`"):
            code[m.start():m.end()] = [x if x == "\n" else " " for x in m.group()]
        elif m.lastgroup == "s":
            held[m.start():m.end()] = b"\1" * len(m.group())
    code = "".join(code)
    packs = project.once_only("packs", lambda: {f: package(project.text(f)) for f in project.ends.get("package.json", [])})
    own = [p for f, p in packs.items() if ("/" + name).startswith(("/" + f)[:-len("package.json")])]
    declared = {k for p in own for part in DEPS for k in table(p, part)}
    ours = {str(p.get("name")) for p in packs.values()}
    alias = project.once_only("alias", lambda: {k for f in project.files if re.search(r"(^|/)((vite|vitest|webpack|rollup|metro|babel|jest|next|nuxt|craco|astro|svelte)[\w.]*\.(js|ts|mjs|cjs|mts|cts|json)|\.babelrc(\.\w+)?)$", f) for k in re.findall(r"""['"]\^?([@~#$\w][\w@/-]*)/?(?:\(\.\*\))?\$?['"]\s*:""", project.text(f))})
    roots = project.once_only("roots", lambda: {os.path.normpath(os.path.join(f.rpartition("/")[0], x)).replace(os.sep, "/") for f in project.files if re.search(r"(^|/)(tsconfig|jsconfig)[^/]*\.json$", f) for x in re.findall(r'"baseUrl"\s*:\s*"([^"]+)"', project.text(f))})
    short = project.once_only("short", lambda: tuple(k.rstrip("*") for f in project.files if re.search(r"(^|/)(tsconfig|jsconfig)[^/]*\.json$", f) for k in re.findall(r'"([^"\s]+)"\s*:\s*\[\s*"', project.text(f))))
    for m in re.finditer(r"""(?:^|[;\n])[ \t]*(?:import|export)\s+(?:type\s+)?([^'"();]{0,4000}?)\bfrom\s*['"]([^'"\n]+)['"]|\b(?:require|import)\(\s*['"]([^'"\n]+)['"]\s*\)|(?:^|\n)[ \t]*import\s+['"]([^'"\n]+)['"]""", code):
        what, goal = m.group(1) or "", (m.group(2) or m.group(3) or m.group(4)).split("?")[0]
        if held[m.start() + re.search(r"import|export|require", m.group()).start()]:
            continue  # code that is only written down in a text, as in a test of a compiler
        kinds = re.sub(r"^[\s;]*(import|export)\s+", "", m.group())
        n = line(code, m.start(2) if m.group(2) else m.start(3) if m.group(3) else m.start(4))
        if re.search(r"\btry\s*\{[^{}]{0,400}$", code[max(0, m.start() - 420):m.start(2) if m.group(2) else m.start(3) if m.group(3) else m.start(4)]):
            continue  # whoever tries it knows that it may be missing
        if goal.startswith("."):
            base = os.path.normpath(os.path.join(folder, goal)).replace(os.sep, "/")
            stem = re.sub(r"\.(m|c)?jsx?$", "", base)
            found = next((x for x in (base, *(b + e for b in (base, stem) for e in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".d.ts", ".json", ".vue", ".svelte", "/index.ts", "/index.tsx", "/index.js", "/index.jsx", "/index.mjs"))) if x in project.known), "")
            if not found:
                if not project.exists(base) and not re.search(r"(^|/)(dist|build|out|generated|\.next)(/|$)|\.(css|scss|svg|png|wasm)$", base) and not any(f.startswith((base + ".", stem + ".")) for f in project.files):
                    yield n, "WRONG", f"'{goal}': there is no such file"
                continue
            there_ = project.text(found)
            if found.endswith((".json", ".vue", ".svelte")) or not there_ or re.search(r"export\s*\*|module\.exports|exports\[|export\s*=", there_):
                continue
            for x in re.findall(r"([\w$]+)(?:\s+as\s+[\w$]+)?\s*(?:,|$)", re.sub(r"(?s)^.*?\{|\}.*$|\btype\s", "", what)) if "{" in what else []:
                if x != "default" and not re.search(rf"\b{re.escape(x)}\b", there_):
                    yield n, "WRONG", f"`{x}`: {found} has nothing of that name"
        elif own and not goal.startswith(("node:", "bun:", "#", "/", "virtual:", "http", "~", "$", "@/", "deno:", "npm:", "jsr:", "astro:", "vscode")) and not (short and goal.startswith(short)) and not any(project.exists(r, goal.split("/")[0]) or any(f.startswith((goal + "." if r == "." else f"{r}/{goal}.")) for f in project.files) for r in roots):
            pack = "/".join(goal.split("/")[:2 if goal.startswith("@") else 1])
            if pack in ("server-only", "client-only") and "next" in declared:
                continue  # Next.js answers to these itself
            if pack not in declared and not alias & {pack, goal, goal.split("/")[0]} and pack not in ours and pack.split("/")[0] not in NODE and "@types/" + pack.lstrip("@").replace("/", "__") not in declared and re.fullmatch(r"(@[\w.-]+/)?[\w.-]+", pack):
                yield n, "WRONG" if not re.match(r"type\s+[{\w*]", kinds) and not any(project.exists(x, "node_modules", pack) for x in (folder, ".", *PurePosixPath(folder).parents)) else "UNKNOWN", f"'{pack}': no package.json above this file names it"


def python(project, name, text, folder):
    import ast
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    tops, asked = project.once_only("python", lambda: declared(project))
    soft = {id(x) for t in ast.walk(tree) if isinstance(t, (ast.Try, ast.If)) for x in ast.walk(t)}  # whoever tries it knows that it may be missing
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or id(node) in soft:
            continue
        if isinstance(node, ast.ImportFrom) and node.level:
            base = PurePosixPath(folder)
            for _ in range(node.level - 1):
                base = base.parent
            yield from inner(project, node, (base / (node.module or "").replace(".", "/")).as_posix(), "." * node.level + (node.module or ""))
            continue
        for whole in [node.module] if isinstance(node, ast.ImportFrom) else [x.name for x in node.names]:
            top = whole.split(".")[0]
            if standard(top) and not any(f"{r}{top}{e}" in project.known for r in ("", "src/", folder + "/") for e in (".py", "/__init__.py")):
                continue  # Python's own, even if a file deep in the project has the same name
            if top in tops:
                if isinstance(node, ast.ImportFrom):
                    path = whole.replace(".", "/")
                    near = [re.sub(r"(/__init__)?\.pyi?$", "", f) for f in project.files if ("/" + f).endswith((f"/{path}.py", f"/{path}.pyi", f"/{path}/__init__.py"))]
                    near = near or [f for f in project.folders if ("/" + f).endswith("/" + path)]
                    beside = folder + "/" + path if top.lower().replace("_", "-") not in asked else path
                    near = [x for x in near if f"{x[:-len(path)]}__init__.py" not in project.known or x in (path, beside)]  # `import stripe` doesn't mean a stripe.py inside of a package
                    if not near and "." in whole:  # the package is here, and the module isn't
                        near = [r + path for r in ("", "src/") if r + top + "/__init__.py" in project.known]
                    said_ = [list(inner(project, node, x, whole)) for x in near]  # several may be called like this. Only what none of them has is missing
                    if said_ and all(said_):
                        yield from said_[0]
            elif asked and not standard(top) and top.lower().replace("_", "-") not in asked and not installed(project, top):
                yield node.lineno, "UNKNOWN", f"'{top}': no requirements file names it, and it isn't installed here. Some packages have another name than what they are imported by"


def declared(project):
    """What Python can find in this project, and what its requirements ask for."""
    code = [f for f in project.files if f.endswith((".py", ".pyi"))]
    tops = {re.sub(r"\.pyi?$", "", x.split("/")[0]) for x in code} | {p.rpartition("/")[2] for p in project.folders} | {re.sub(r"\.pyi?$", "", f.rpartition("/")[2]) for f in code}
    asks = re.compile(r"(^|/)(pyproject\.toml|setup\.(py|cfg)|requirements[^/]*\.(txt|in)|Pipfile|environment\.ya?ml|uv\.lock|poetry\.lock|constraints[^/]*\.txt)$|(^|/)requirements/")
    return tops, " ".join(project.text(f) for f in project.files if asks.search(f)).lower().replace("_", "-")


def inner(project, node, base, said):
    file = next((x for x in (base + ".py", base + ".pyi", base + "/__init__.py") if x in project.known), "")
    if not file and base not in project.folders and base != ".":
        if not any(f.startswith(base + ".") for f in project.files) and not project.exists(base):
            yield node.lineno, "WRONG", f"'{said}': there is no such module"
        return
    text = project.text(file) if file else ""
    folder = base if not file or file.endswith("/__init__.py") else ""
    if re.search(r"import \*|__getattr__|globals\(\)|setattr\(", text):
        return
    for x in node.names:
        if x.name != "*" and not x.name.startswith("__") and not re.search(rf"\b{re.escape(x.name)}\b", text) and not (folder and any(y in project.known or y in project.folders for y in (f"{folder}/{x.name}.py", f"{folder}/{x.name}", f"{folder}/{x.name}.pyi"))) and not list((project.root / folder).glob(x.name + ".*") if folder else ()):
            yield node.lineno, "WRONG", f"`{x.name}`: {file or base} has nothing of that name"


def standard(top):
    if top in YOUNG:
        return True
    names = getattr(sys, "stdlib_module_names", None)
    if names:
        return top in names
    import importlib.util
    try:
        found = importlib.util.find_spec(top) if top not in sys.modules else sys.modules[top].__spec__
    except (ImportError, ValueError, AttributeError):
        return top in sys.builtin_module_names
    return bool(found and (not found.origin or "site-packages" not in found.origin))


def installed(project, top):
    return any(list(project.root.glob(f"{v}/lib/python*/site-packages/{top}*")) for v in (".venv", "venv", "*/.venv"))


# ---------------------------------------------------------------- what was run


def receipts(repo):
    """What was run on which version. A run with the old tests in it, or with a probe, says nothing about the project as it is."""
    file = repo.run / "receipts.jsonl"
    rows = file.read_text("utf-8", "replace").splitlines() if file.is_file() and not file.is_symlink() else []
    return [r for r in (package(x) for x in rows) if r.get("new") and r.get("run") and isinstance(r.get("exit"), list) and r["exit"] and not r.get("keep") and not r.get("probe")]


def said(text):
    """Lines that say that something was run or passes."""
    unsure = re.compile(r"\b(not|\w+n't|never|should|would|will|if|unless|until|once|must|have to|make sure|could)\b", re.I)
    return [(n, row.strip()) for n, row in enumerate(text.split("\n"), 1) if any(RAN.search(x) and not unsure.search(re.sub(r"`[^`]*`", "", x)) for x in sentences(row[:4000]))]


PASSED = re.compile(r"""(\.\.\.\ ok                                   # unittest, cargo
    | ::.*\ PASSED(\ +\[\ *\d+%\])? | \.py\ \.+(\ +\[\ *\d+%\])?     # pytest
    | ^\s*([✓✔√]|PASS\b|ok\ +\d+\b|ok\s+\S+/\S+\s).*               # jest, vitest, mocha, TAP, go
    | ^\s*(---\ PASS:|===\ (RUN|PAUSE|CONT|NAME)\b).* | ^\.+)$""", re.X)  # lines that say nothing but that something went well
TELLS = re.compile(r"warn|deprecat|skipp|\berror|\bfail|not ok\b|[✗✕✖×]|panic|exception|traceback", re.I)
SHORT, FAILED = 4000, 12000  # characters. What is shorter is shown as it is, and of what failed at most so much
LAST = 15  # lines at the end of a run that passed. There every tool puts its sum
PATIENCE = 60  # seconds without a word


def short(text, good):
    """What an agent has to see of a check's output, and how many lines it doesn't get. It pays for each line, and again in each step after that."""
    if len(text) <= SHORT:
        return text, 0
    rows = [x.rstrip("\r").rsplit("\r", 1)[-1] for x in re.sub(r"\x1b\[[\d;]*[A-Za-z]", "", text).rstrip().split("\n")]  # colours, and bars that write over themselves
    told = [n for n, x in enumerate(rows) if x.strip() and not PASSED.search(x)]
    if good:
        keep = set(told[-LAST:]) | set([n for n in told if TELLS.search(rows[n])][:10])
    else:
        keep, room = set(), FAILED
        for some in ([n for n in told if TELLS.search(rows[n])][:30], told[::-1]):  # the faults first, wherever they stand, and then from the end
            for n in some:
                if n not in keep and room > 0:
                    keep.add(n)
                    room -= min(len(rows[n]), 1000) + 1
    out, before = [], -1
    for n in sorted(keep):
        out += ["…"] * any(x.strip() for x in rows[before + 1:n]) + [rows[n][:1000] + "…" * (len(rows[n]) > 1000)]
        before = n
    return "\n".join(out) + "\n", len(rows) - len(keep)


def shown_short(repo, call, **more):
    """Runs it, and shows an agent what matters of its output. All of it stays in .watchdawg/run/output.txt until the next one."""
    handle, log = tempfile.mkstemp(prefix="watchdawg-", suffix=".txt")
    try:
        with open(handle, "wb") as out, subprocess.Popen(call, stdout=out, stderr=subprocess.STDOUT, **more) as running:
            try:
                try:
                    code = running.wait(PATIENCE)
                except subprocess.TimeoutExpired:
                    print(f"watchdawg: still running. What it says so far stands in {log}", flush=True)
                    code = running.wait()
            except BaseException:
                running.kill()
                raise
        text = Path(log).read_bytes().decode("utf-8", "replace")
    finally:
        with contextlib.suppress(OSError):  # on Windows something that the command left running may still hold it
            os.remove(log)
    said, left = short(text, code == 0)
    if left:
        repo.run.mkdir(parents=True, exist_ok=True)
        repo.write(".gitignore", "*\n")
        said += f"watchdawg: {left} lines aren't shown. All of it: {repo.write('output.txt', text)}\n"
    print(said, end="" if not said or said.endswith("\n") else "\n", flush=True)
    return code


def run(repo, args):
    """Runs a command here, as it is, and remembers for which version of the code it ran and how it ended."""
    before = repo.tree()
    repo.release()
    begun, bash = time.time(), shutil.which("bash")  # with bash, `tests | tail` fails when the tests do
    with tempfile.TemporaryDirectory() as folder:
        given = repo.shell(args.run_, folder)
        call = [given[0], "-o", "pipefail", given[1]] if given else [bash, "-o", "pipefail", "-c", args.run_] if bash else args.run_
        # Python takes what it compiled before for right as long as the time in whole seconds and the size of a file are the same. So none is left behind, or the next run may still see the old code
        how = {"shell": not given and not bash, "cwd": str(repo.root / repo.sub), "env": dict(os.environ, PYTHONDONTWRITEBYTECODE="1")}
        code = subprocess.run(call, **how).returncode if sys.stdout.isatty() else shown_short(repo, call, **how)
    (repo.run / repo.objects).mkdir(parents=True, exist_ok=True)  # a review that began meanwhile has taken it away, or the command cleaned up all that git ignores
    repo.write(".gitignore", "*\n")
    after = repo.tree()
    names = [x for x in (repo.git("diff", "--name-only", "--no-renames", "-z", before, after, check=False) or "").split("\0") if x]
    wrote = f" ({', '.join(map(look.shown, names[:6]))}{' …' * (len(names) > 6)})" if names else ""
    with open(str(repo.run / "receipts.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"asked": "run", "new": after if after == before else "", "code": repo.code(after) if after == before else "", "in": repo.sub or ".", "exit": [code], "run": args.run_, "seconds": round(time.time() - begun, 1), "when": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
    print(f"watchdawg: exit code {code}, " + ("noted for the code as it is now" if after == before else f"but files of the project changed during the run{wrote}, so it counts for no version. Run it once more. If it writes them each time, git has to ignore them"), file=sys.stderr)
    return code


def check(repo, args):
    project, wrong, unknown, looked, seen, left = Project(repo), 0, 0, [], {}, []
    given = [(x, sys.stdin.buffer.read().decode("utf-8", "replace") if x == "-" else None) for x in args.files]
    if not given:
        docs = [f for f in project.files if DOCS.search(f) and not re.search(r"(^|/)(deps|vendor|third[-_]?party|node_modules|external|testdata|fixtures?)/", f)]
        base, _ = repo.meant(args.old or "HEAD")
        changed = sorted(repo.names(base, repo.tree())) if base and not args.all else project.files
        given = [(f, None) for f in docs + [f for f in changed if f in project.known and f not in docs]]
    for path, text in given:
        name = path
        if text is None:
            if not args.files and ((repo.root / path).is_symlink() or (repo.root / path).stat().st_size > SIZE):
                left.append(path)
                continue
            file = Path(path) if os.path.isabs(path) else (repo.root / repo.sub / path if args.files else repo.root / path)
            try:
                text = file.read_text("utf-8", "replace")
            except OSError:
                print(f"{path}: can't be read")
                return 2
            real = Path(os.path.normpath(str(file.resolve())))
            name = real.relative_to(project.root).as_posix() if project.root in real.parents else ""
        prose = path == "-" or re.search(r"\.(md|mdx|mdc|rst|adoc)$|rules$", path) or args.files and (path.endswith(".txt") or not name)
        report = args.report or path == "-"
        found = claims(project, text, name, bool(report or args.files)) if prose else sorted(set(imports(project, name))) if name in project.known and not look.MADE.search(name) else []
        looked.append(path)
        rows = []
        for n, kind, what in found:
            seen.setdefault((kind, what), []).append(f"{path}:{n}")
            if len(seen[kind, what]) == 1:
                rows.append(f"  {kind:<8} line {n}: {what}")
        wrong += sum(kind == "WRONG" for _, kind, _ in found)
        unknown += sum(kind != "WRONG" for _, kind, _ in found)
        if prose and report and said(text):
            tree = repo.tree()
            now = list({r["run"]: r for r in receipts(repo) if r["new"] == tree}.values())  # the last of each command
            for n, row in said(text):
                rows.append(f"  SAID     line {n}: {row[:140]}")
            unknown += sum(r["exit"][-1] != 0 for r in now)
            rows += [f"  {'RAN   ' if r['exit'][-1] == 0 else 'FAILED'}   `{r['run']}`, exit code {r['exit'][-1]}, {str(r.get('when'))[11:16]}, on the code as it is now" for r in now[-8:]]
            if not now:
                unknown += 1
                last = receipts(repo)[-1:]
                rows.append("  UNKNOWN  nothing was run on the code as it is now, as far as Watchdawg knows" + (f". The last was `{last[0]['run']}`, before the code changed again" if last else "") + ". Run it with: watchdawg run '<command>'")
        if rows:
            print("\n".join([path if path != "-" else "the text", *rows]))
    again = [(k, v) for k, v in seen.items() if len(v) > 1]
    if again:
        print("\nThe same elsewhere:")
        print("\n".join(f"  {what}: {len(v) - 1} more, like {', '.join(v[1:4])}" for (_, what), v in again))
    if left:
        print(f"\nNot looked at, a link or too large: {', '.join(left[:5])}")
    print(f"\nLooked at {len(looked)} text(s) and files. {wrong} wrong, {unknown} unknown. What is there may still be misunderstood: this finds only what isn't there." if looked else "Nothing to look at: no instruction files and no changes. Name a file, or - for a text on standard input")
    return 1 if wrong else 0
