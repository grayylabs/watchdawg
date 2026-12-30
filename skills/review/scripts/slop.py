"""What in new code looks finished and isn't. Facts that a program can see in the lines that are new, for whoever just wrote them.

Python's standard library and git, nothing else, and no model. It reads and runs nothing of the project.
Its points reach an agent in the middle of its work, so it leaves out what it isn't sure of: a false alarm costs more here than a miss."""

import ast
import difflib
import re
import subprocess
from collections import namedtuple
from pathlib import Path

import facts
import look

# kind: for grouping. heavy: it hides a fault, so it is named once more at the end if it's still there. early: worth saying right after the edit
Point = namedtuple("Point", "kind name line what")
KINDS = {  # kind: (heavy, early, what to do about it)
    "secret": (True, True, "Take it out, read it from the environment, and tell the user that it was in the file"),
    "rule": (True, True, "The project's own rule, from .watchdawg/RULES.md"),
    "left out": (True, True, "Write the code that belongs there"),
    "swallowed": (True, True, "Handle it, let it go up, or write beside it why nobody has to know"),
    "silenced": (True, True, "Solve what it warns about, or write the reason on that line"),
    "unsafe": (True, True, "Do it the safe way"),
    "no check": (True, True, "Check the result, and see it fail once with the code broken"),
    "leftover": (True, True, "Take it out"),
    "claim": (True, False, "Run it now, or say plainly that it wasn't run"),
    "tests changed": (True, False, "Was the old expectation wrong, or is the code? If the request doesn't change that behaviour, put the check back"),
    "still used": (True, False, "Change these places too"),
    "missing": (True, False, "Look up what it is really called, or whether it exists at all"),
    "placeholder": (True, False, "Write the real thing, or tell the user what is missing"),
    "drifted": (False, False, "Does the same change belong there? If not, say why"),
    "exists": (False, True, "If it does the same, use that one"),
    "copy": (False, False, "Use the one that is there, or say why it takes two"),
    "unused": (False, False, "Take it out, or use it"),
    "package": (False, False, "Can the language, or a package that is already here, do it? If it's needed, say so to the user"),
    "file": (False, False, "Did the request ask for it? If not, take it away"),
    "layout": (False, False, "Put it back, it only makes the change harder to read"),
    "grown": (False, False, "Would a part of it stand better on its own?"),
    "echo": (False, True, "Take it out. A comment is for what the code can't say"),
    "diary": (False, True, "Take it out. What changed is in git"),
}
SCRIPTS = r"\.([cm]?[jt]sx?|vue|svelte)$"
BRACES = r"\.([cm]?[jt]sx?|vue|svelte|java|kts?|cs|php|swift|scala|dart|cc|cpp|cxx|hpp|mm)$"
TESTS = look.TEST
LEFT_OUT = re.compile(r"(\.\.\.|…)\s*\(?(the )?(rest|existing|remaining|other|previous|same|unchanged)\b|^\W*((the )?(rest|remainder) of (the )?(\w+ )?(code|file|function|class|component|implementation|method)s?|existing (code|implementation|logic))\b.{0,40}$|\b(code|rest|remains|stays) (here |is )?(omitted|unchanged)( for brevity)?\W*$", re.I)
STAND_IN = re.compile(r"\b(todo|fixme)\b\W{0,3}(implement|finish|complete|add (the )?(real|actual|proper)|replace|handle)\b|\bin (a )?(real|production)[- ](\w+ )?(app\w*|implementation|system|code|world|scenario|environment)\b|\bin production,? (this|you|we|it)\b|"
                      r"\b(placeholder|stub|dummy|mock|simplified|fake) (implementation|logic|version|response|data)\b|\bfor now,? (we |just |only |it |this )*(return|use|hard-?code|assume|skip|ignore|fake|mock|stub)|\b(hard-?coded|simulated?|faked?|stubbed|mocked) (it )?for now\b|\bnot (yet implemented|implemented yet)\b|^\W*not implemented\W*$|"
                      r"\b(replace|fill in) (this |it )?with (the |your )?(actual|real|own)\b", re.I)
STAND_IN_CODE = re.compile(r"""(throw new \w*Error|panic|fatalError|raise \w+)\(\s*['"`](todo|not (yet )?implemented|implement me|unimplemented)|\b(todo|unimplemented)!\(|['"`](your|my|insert)[-_ ](\w+[-_ ])?(api[-_ ]?key|secret|token|password)([-_ ]here)?['"`]|\blorem ipsum\b""", re.I)
DIARY = re.compile(r"^\W*((this (was|has been|is now) )?(newly |just )?(added|changed|updated|removed|renamed|moved|replaced|refactored|fixed|modified|extracted|new)\b.{0,60}\b(as requested|per (the |your )?(request|review|feedback|instructions?)|from the (old|previous|original)|in (this|the last) (change|commit|pr|version|update)|instead of the old)\b|"
                   r"(new|added|changed|updated|modified|fixed)(:|!| [-–—]) \w|(removed|deleted):? .{0,60}\b(code|function|method|import|variable|check|logic|no longer (needed|used))\W*$|(as requested|per (your|the user'?s?) (request|feedback)))", re.I)
VERBS = set("get set create make return call loop iterate check initialize initialise init define declare import add increment decrement update assign print log export open close render filter sort map parse convert calculate compute fetch load save send handle validate remove delete instantiate build start stop append push".split())
SMALL = set("the a an of to for in on and or with from is are this that we it its if by all each every our then now into as at be new through over up out current given function variable value method class constant instance object".split())
REASON = re.compile(r"\b(because|since|so that|so it|must|never|not|n't|otherwise|until|unless|before|after|only|first|avoid|prevent|workaround|legacy|see|note|bug|why|when|while|even|still|may|might|should|http)\b|https?:|#\d+|\d{3,}", re.I)
SECRETS = re.compile(r"\bAKIA[0-9A-Z]{16}\b|\b[sr]k_live_[0-9A-Za-z]{16,}|\bsk-(ant|proj)-[\w-]{20,}|\bgh[pousr]_[0-9A-Za-z]{36}|\bgithub_pat_\w{40,}|\bxox[abps]-[\w-]{20,}|\bAIza[\w-]{35}\b|-----BEGIN ((RSA|EC|DSA|OPENSSH) )?PRIVATE KEY-----")
QUIET = [  # (files, what switches a check off)
    (r".", re.compile(r"eslint-disable[\w-]*(?! (no-console|max-len|camelcase)\b)(?![\w-])|biome-ignore(?=\s*$)|@ts-(ignore|expect-error|nocheck)\b|#\s*type:\s*ignore(\[[\w, -]*\])?|#\s*pyright:\s*ignore(\[[\w, ]*\])?|#\s*noqa\b(?!:\s*(E(?!722)|W|N|D|I|C9|F401)\d*)(:\s*[A-Z]+\d+(,\s*[A-Z]+\d+)*)?|//\s*nolint(:[\w,]+)?|rubocop:disable|@SuppressWarnings\([^)]*\)|#\[allow\([^)]*\)\]")),
    (r"\.ya?ml$", re.compile(r"continue-on-error:\s*true|\|\|\s*true\b")),
    (r"(^|/)package\.json$", re.compile(r"--passWithNoTests|\|\|\s*true\b|\|\|\s*exit 0")),
    (r"\.[cm]?tsx?$", re.compile(r"\bas any\b|\bas unknown as\b|<any>|:\s*any\b(?=\s*[,;)=\]])")),
]
UNSAFE = [
    (re.compile(r"\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b|\bInsecureSkipVerify\s*:\s*true\b|NODE_TLS_REJECT_UNAUTHORIZED['\"]?\]?\s*[:=]\s*['\"]?0"), "the other side's certificate isn't checked"),
    (re.compile(r"""\bshell\s*=\s*True\b(?=.*(\bf["']|["']\s*[+%]|\.format\())|(\bf["']|["']\s*[+%]|\.format\().*\bshell\s*=\s*True\b|\bexec(Sync)?\(\s*(`[^`]*\$\{|["'][^"']*["']\s*\+)"""), "a command is put together from text, so whoever controls the text runs commands"),
    (re.compile(r"""\.(execute|executemany|query|raw|\$queryRawUnsafe|exec)\(\s*(f["']{1,3}[^"']*\b(SELECT|INSERT|UPDATE|DELETE)\b.*\{|`[^`]*\b(SELECT|INSERT|UPDATE|DELETE)\b[^`]*\$\{|["'][^"']*\b(SELECT|INSERT|UPDATE|DELETE)\b[^"']*["']\s*(\+|%(?!\s*\()|\.format\())""", re.I), "a database query is put together from text. Pass the values as parameters"),
    (re.compile(r"(?i)\b(token|secret|password|passwd|session_?id|nonce|otp|api_?key|salt)\w*\s*[:=].*(\bMath\.random\(|\brandom\.(choices?|randint|random|sample|getrandbits)\()"), "a secret from a random source that can be guessed"),
]
LEFTOVER = re.compile(r"^\s*(debugger;?|breakpoint\(\)|(import i?pdb; ?)?i?pdb\.set_trace\(\)|binding\.pry|dd\(.*\);)\s*$|\b(it|test|describe|context|suite)\.only\(")
FOCUS = re.compile(r"^\s*(fdescribe|fit)\(\s*['\"`]")
VERSIONS = re.compile(r"[-_. ]?(new|old|v\d+|backup|bak|copy|fixed|improved|enhanced|updated|final|refactored|orig(inal)?|temp|tmp|simple|better|\d)$", re.I)
USUAL = set("main init setup teardown handler render default index register config configure middleware loader action layout head links meta test tests start stop close open load save create update delete remove execute process parse format validate build clean reset clear apply handle forward upgrade downgrade "
            "getServerSideProps getStaticProps getStaticPaths generateMetadata generateStaticParams props state styles schema router routes logger client server app settings options context provider container wrapper".split())
ROUTES = re.compile(r"(^|/)(pages|app|routes|api|migrations|versions|commands|plugins|hooks|stories|scripts|bin|examples?)/|(^|/)(__init__|conftest|setup|manage|settings|urls|admin|apps|index|main)\.\w+$|\.(stories|config)\.\w+$|\.d\.ts$")
SAYS = re.compile(r"(assert|expect|should|raises|throws|fail|verify|check|warns|snapshot|match|ensure|require|equal|toBe|waitFor|getBy|findBy)", re.I)
QUESTION = re.compile(r"_*(is|has|have|can|could|should|supports?|does|exists?|contains|matches|try)(?=[A-Z_]|$)|\w*[Ee]xists?$|\w*[Aa]vailable$|\w*_ok$")
WORD = r"[A-Za-z_$][\w$]*"
ASKS_FOR_TEXT = re.compile(r"\b(docs?|document\w*|readme|markdown|write-?up|report|guide|change-?log|notes?|plan|spec|summary|summari[sz]e|tutorial|adr|\w+\.mdx?)\b", re.I)


def fresh(old, new):
    """The numbers of the lines that are new, and the lines that went away with the place where they were."""
    a, b, came, gone = old.split("\n") if old else [], new.split("\n"), set(), []
    for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag != "equal":
            came |= set(range(j + 1, j2 + 1))
            gone += [(j + 1, x) for x in a[i:i2]]
    return came, gone


def parts(name):
    """The words in a name: fetchUserById, FETCH_USER → fetch, user, by, id."""
    return [x.lower() for x in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)]


def blank(text, name, kinds="cs"):
    """The text with nothing where its comments and strings are. What is inside of a string is no code."""
    out = list(text)
    for m in look.WORDS[Path(name).suffix.lower() in look.HASH].finditer(text):
        if m.lastgroup in kinds:
            out[m.start():m.end()] = [x if x == "\n" else " " for x in m.group()]
    return "".join(out)


def end(code, start):
    """Where the bracket at this place closes. Only in text without strings."""
    pairs, open_ = {"(": ")", "{": "}", "[": "]"}, []
    for at in range(start, len(code)):
        if code[at] in pairs:
            open_.append(pairs[code[at]])
        elif open_ and code[at] == open_[-1]:
            open_.pop()
            if not open_:
                return at
    return len(code)


# ---------------------------------------------------------------- one file


def points(name, text, old="", rules=(), new=None):
    """What stands out in the new lines of a file."""
    came = fresh(old, text)[0] if new is None else new
    if not came:
        return []
    lines, test, code = text.split("\n"), bool(TESTS.search(name)), Path(name).suffix.lower() in look.CODE
    unquoted = blank(text, name, "s").split("\n") if code else lines
    out = []
    say = lambda kind, n, what: out.append(Point(kind, name, n, what))  # noqa: E731
    for n in sorted(came):
        row = lines[n - 1][:2000]
        if SECRETS.search(row) and not re.search(r"example|fake|dummy|xxxx", row, re.I):
            say("secret", n, "a real-looking key or password stands in the file")  # and what it is stays out of the note
        for wanted, places, why in rules:
            if places.search(name) and wanted.search(row):
                say("rule", n, f"`{look.clean(row, 80)}`: {why}")
        for files, off in QUIET:
            m = re.search(files, name, re.I) and (code or files != r".") and off.search(unquoted[n - 1][:2000])
            if m and not (m.group().endswith("any") or "any" in m.group()) and not explained(row[m.end():], lines, n):
                say("silenced", n, f"a check is switched off: `{look.clean(m.group(), 60)}`")
            elif m and "any" in m.group() and not off.search(old) and not explained("", lines, n):  # where it is used already, it's how things are done here
                say("silenced", n, f"the type is switched off: `{look.clean(row, 80)}`")
    if not code:
        return out
    bare, plain = blank(text, name).split("\n"), blank(text, name, "c").split("\n")
    for n in sorted(came):
        row = plain[n - 1][:2000]
        if (LEFTOVER.search(bare[n - 1]) or re.search(SCRIPTS, name) and FOCUS.search(row)) and not (row.strip().startswith("dd(") and not name.endswith(".php")):
            say("leftover", n, f"left over from trying things out: `{look.clean(row, 60)}`")
        if test:
            continue
        if STAND_IN_CODE.search(row):
            say("placeholder", n, f"`{look.clean(row, 80)}` stands where the real thing belongs")
        for unsafe, why in UNSAFE:
            if unsafe.search(row):
                say("unsafe", n, why)
        if re.search(r"(?<![\w.$])eval\((?!\s*\))", bare[n - 1]) and re.search(SCRIPTS + r"|\.py$", name) and not re.search(r"\bdef eval|function eval", row):
            say("unsafe", n, "`eval` runs whatever text it gets")
    remarks(name, text, lines, bare, came, test, say)
    if name.endswith((".py", ".pyi")):
        python(name, text, came, test, say)
    elif re.search(BRACES, name):
        braces(name, text, came, test, say)
    return out


def explained(rest, lines, n):
    """A reason stands beside it, or right above."""
    above = lines[n - 2].strip() if n > 1 else ""
    return len(re.findall(r"[A-Za-z]{2,}", re.sub(r"\*/|-->", "", rest.partition("--")[2] or re.sub(r"^[\s\w/:,@-]*?(?=(//|#|:\s|\s-\s|\())", "", rest)))) >= 3 or bool(re.match(r"(#|//|/\*|\*|--)\W*\w+\W+\w+\W+\w+", above)) and "disable" not in above


def remarks(name, text, lines, bare, came, test, say):
    for n, remark in look.words(text, name)[1]:
        rows = remark.split("\n")
        if not any(n + i in came for i in range(len(rows))):
            continue
        said = re.sub(r"^\W+|\W*\*/$", "", remark).strip()
        alone = not bare[n - 1].strip()
        first = n < 2 or bare[n - 2].strip() or not lines[n - 2].strip()  # not the second line of a longer remark
        if first and any(LEFT_OUT.search(x) for x in rows):
            say("left out", n, f"`{look.clean(remark, 80)}` stands where code belongs")
        elif not test and STAND_IN.search(remark):
            say("placeholder", n, f"it says so itself: `{look.clean(remark, 80)}`")
        elif len(rows) == 1 and DIARY.search(said):
            say("diary", n, f"`{look.clean(remark, 80)}` tells what changed, not what is")
        elif len(rows) == 1 and alone and first and not test and echo(said, remark, n, bare, name):
            say("echo", n, f"`{look.clean(remark, 80)}` only repeats the code")


def echo(said, remark, n, bare, name):
    """Every word of the comment stands in the line that it is about."""
    if remark.startswith(("///", "/**", "#!", "//!")) or len(said) > 70 or re.search(r"[\d'\"`]", said) or REASON.search(said):
        return False
    about = next((x for x in bare[n:n + 2] if x.strip()), "")
    if not about or name.endswith((".go", ".rs")) and look.UNIT.match(about):
        return False
    spoken = [w.lower() for w in re.findall(r"[A-Za-z]+", said)]
    if not spoken or spoken[0].rstrip("s") not in VERBS and spoken[0] not in VERBS:
        return False
    stem = lambda w: re.sub(r"(ing|ed|es|s|e)$", "", w) if len(w) > 3 else w  # noqa: E731
    there = {stem(w) for x in re.findall(WORD, about) for w in parts(x)}
    left = [w for w in spoken[1:] if w not in SMALL]
    return bool(left) and all(stem(w) in there for w in left)


def python(name, text, came, test, say):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    said = {n + i for n, x in look.words(text, name)[1] for i in range(x.count("\n") + 1)}
    abstract = {id(f) for c in ast.walk(tree) if isinstance(c, ast.ClassDef) for f in c.body}
    asks = {n for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and QUESTION.match(f.name) for n in range(f.lineno, f.end_lineno + 1)}
    functions = {f.name: f for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    for node in ast.walk(tree):
        lines = range(getattr(node, "lineno", 0), (getattr(node, "end_lineno", 0) or 0) + 1)
        if isinstance(node, ast.ExceptHandler) and came.intersection(lines):
            caught = {getattr(x, "id", getattr(x, "attr", "")) for x in (node.type.elts if isinstance(node.type, ast.Tuple) else [node.type])} if node.type else {"Exception"}
            if caught & {"Exception", "BaseException"} and all(map(quiet, node.body)) and not (node.lineno in asks and yes_or_no(node.body[-1])) and not said.intersection(lines):
                say("swallowed", node.lineno, "every error is caught here, and nobody hears of it")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno in came:
            if test and node.name.startswith("test") and not checks(node, functions):
                say("no check", node.lineno, f"`{node.name}` checks no result, so it only fails if something crashes")
            body = [x for x in node.body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
            if not test and id(node) not in abstract and not node.decorator_list and len(body) == 1 and isinstance(body[0], ast.Raise) and "NotImplemented" in ast.dump(body[0]):
                say("placeholder", node.lineno, f"`{node.name}` isn't written yet")
        elif isinstance(node, ast.Assert) and node.lineno in came and (
                isinstance(node.test, ast.Constant) and node.test.value and not isinstance(node.test.value, str)
                or isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 and isinstance(node.test.ops[0], (ast.Eq, ast.Is)) and ast.dump(node.test.left) == ast.dump(node.test.comparators[0]) and not any(isinstance(x, ast.Call) for x in ast.walk(node.test))):
            say("no check", node.lineno, "this check is always true")


def yes_or_no(node):
    """Whoever asks `is_open()` gets an answer here, and no fault is hidden."""
    return isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool)


def quiet(node):
    """Nothing happens here, or a fixed answer goes back as if all were well."""
    if isinstance(node, (ast.Pass, ast.Continue, ast.Break)) or isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return True
    value = node.value if isinstance(node, ast.Return) else False
    return value is None or isinstance(value, ast.Constant) or isinstance(value, (ast.List, ast.Tuple, ast.Set)) and not value.elts or isinstance(value, ast.Dict) and not value.keys


def checks(test, functions, seen=()):
    """Whether a test can fail by itself. What it calls elsewhere may check something, so then it gets the benefit of the doubt."""
    for x in ast.walk(test):
        if isinstance(x, (ast.Assert, ast.Raise)):
            return True
        if isinstance(x, ast.Call):
            called = getattr(x.func, "attr", getattr(x.func, "id", ""))
            own = isinstance(x.func, ast.Attribute) and isinstance(x.func.value, ast.Name) and x.func.value.id in ("self", "cls")
            if SAYS.search(called) or own and called not in functions or called in functions and called not in seen and functions[called] is not test and checks(functions[called], functions, (*seen, called)):
                return True
    return False


def braces(name, text, came, test, say):
    code, line = blank(text, name), look.rows(text)
    inside = lambda a, b: came.intersection(range(line(a), line(b) + 1)) and not re.search(r"//|/\*", text[a:b])  # noqa: E731
    for m in re.finditer(r"\bcatch\s*(\([^(){}]*\)\s*)?\{\s*(return\b\s*(null|undefined|false|true|nil|-?\d+|\[\s*\]|\{\s*\})?\s*;?|continue;?)?\s*\}", code):
        asks = re.search(r"\b(true|false)\b", m.group()) and any(QUESTION.match(x) for x in re.findall(r"(?:function|const|let|bool\w*|func|fun|def|async|static|public|private)\s+([\w$]+)", code[max(0, m.start() - 600):m.start()])[-2:])
        if inside(m.start(), m.end()) and not asks:
            say("swallowed", line(m.start()), "every error is caught here, and nobody hears of it")
    for m in re.finditer(r"\.catch\(\s*(?:\(?\w*\)?\s*=>\s*(?:\{\s*(?:return\b[^;{}]{0,12};?)?\s*\}|null|undefined|false|\[\s*\]|\(\{\s*\}\))|noop)\s*\)", code):
        if inside(m.start(), m.end()):
            say("swallowed", line(m.start()), "the error of this promise is dropped, and nobody hears of it")
    if test and re.search(SCRIPTS, name):
        for m in re.finditer(r"(?<![\w.$])(?:it|test)\(", code):
            stop = end(code, m.end() - 1)
            if line(m.start()) in came and re.search(r"=>|\bfunction\b", code[m.start():stop]) and not SAYS.search(code[m.start():stop]) and not re.search(r"\bt\.\w+\(|\bdone\(", code[m.start():stop]):
                say("no check", line(m.start()), "this test checks no result, so it only fails if something crashes")
        for m in re.finditer(r"\bexpect\(\s*(true|false|1|0)\s*\)\s*\.\s*(toBe|toEqual|toStrictEqual)\(\s*\1\s*\)|\bexpect\(\s*true\s*\)\s*\.\s*toBeTruthy\(|\bassert(\.ok|\.equal)?\(\s*true\s*(,\s*true\s*)?\)", code):
            if line(m.start()) in came:
                say("no check", line(m.start()), "this check is always true")


# ---------------------------------------------------------------- the whole change


Head = namedtuple("Head", "name line needs shown")


def heads(name, text):
    """The functions at the top level of a file: name, line, how many values they can't do without, and whether others can see them."""
    code, out, line = blank(text, name), [], look.rows(text)
    for m in look.UNIT.finditer(code):
        if m[1] or re.search(r"\bclass\b", m.group()):
            continue
        at = code.find("(", m.start(2) if m[2] else m.end(3))
        close = end(code, at) if at >= 0 else at
        needs, deep, word = 0, 0, ""
        for x in code[at + 1:close] + ",":
            deep += (x in "([{<") - (x in ")]}>")
            if x == "," and deep <= 0:
                needs += bool(word.strip()) and not re.search(r"=|\?|^\s*(\*|\.\.\.|/|this\b)", word)
                word, deep = "", 0
            else:
                word += x
        out.append(Head(m[2] or m[3], line(m.start()), needs, "export" in m.group() or bool(re.search(rf"\bexport\s*(default\s+{re.escape(m[2] or m[3])}\b|\{{[^}}]*\b{re.escape(m[2] or m[3])}\b)|module\.exports|exports\.", code))))
    return out


def family(name):
    end_ = Path(name).suffix.lower()
    return next((ends for ends in (look.PYTHON, look.SCRIPT) if end_ in ends), {end_})


def grep(repo, *words):
    """The lines in which one of these words stands: (file, line, text). git looks, also into files it doesn't know yet."""
    if not words:
        return []
    done = subprocess.run([*repo.start, "grep", "--untracked", "-I", "-n", "-w", "-F", "-z", *(y for w in words for y in ("-e", w)), "--", ":(top)"], capture_output=True, cwd=str(repo.root), env=repo.env, timeout=20)
    rows = (x.split("\0", 2) for x in done.stdout.decode("utf-8", "replace").split("\n") if x.count("\0") >= 2)
    return [(f, int(n), t[:1000]) for f, n, t in rows if not look.MADE.search(f) and not f.startswith(".watchdawg/")]


def twins(repo, name, text, old, new=None):
    """New functions whose name the project has already, somewhere else."""
    came, before = fresh(old, text)[0] if new is None else new, {h.name for h in heads(name, old)}
    if TESTS.search(name) or ROUTES.search(name):
        return []
    mine = [h for h in heads(name, text) if h.line in came and h.name not in before and len(h.name) >= 5 and h.name not in USUAL and not h.name.startswith("__")]
    found = grep(repo, *(h.name for h in mine))
    out = []
    for h in mine:
        there = [(f, n) for f, n, t in found if f != name and Path(f).suffix.lower() in family(name) and not TESTS.search(f) and not ROUTES.search(f) and any((m[2] or m[3]) == h.name and not m[1] for m in look.UNIT.finditer(t))]
        if there and len({f for f, _ in there}) < 3:  # in three files and more it's a habit of the project
            out.append(Point("exists", name, h.line, f"there is a `{h.name}` already, at {look.shown(there[0][0])}:{there[0][1]}"))
    return out


def change(repo, files, request, project=None):
    """What only the whole change shows. files: {name: (old text, new text)}, None where there is no file."""
    out, code = [], {n: x for n, x in files.items() if Path(n).suffix.lower() in look.CODE and not look.MADE.search(n)}
    say = lambda *x: out.append(Point(*x))  # noqa: E731
    asked = " ".join(parts(request)) if request else ""
    named = lambda word: any(len(w) > 3 and w in asked for w in parts(word))  # noqa: E731
    # definitions that went away, that ask for more than before, or that nobody uses
    was, now = ({n: heads(n, x[i] or "") for n, x in code.items()} for i in (0, 1))
    still = {h.name for rows in now.values() for h in rows}
    gone = {h.name: n for n, rows in was.items() for h in rows if h.name not in still and len(h.name) > 3 and h.name not in USUAL}
    more = {h.name: (n, h) for n, rows in now.items() for h in rows for b in was[n] if b.name == h.name and h.needs > b.needs and h.name not in USUAL and sum(x.name == h.name for x in rows) == 1}
    new = {h.name: (n, h) for n, rows in now.items() if not TESTS.search(n) and not ROUTES.search(n) for h in rows
           if h.name not in {b.name for y in was.values() for b in y} and h.name not in USUAL and not re.match(r"test|__|on[A-Z]|use[A-Z]|[A-Z]", h.name) and h.line in fresh(code[n][0] or "", code[n][1] or "")[0]}
    uses = {}
    for f, n, t in grep(repo, *{*gone, *more, *new}):
        for w in re.findall(WORD, t):
            if w in gone or w in more or w in new:
                uses.setdefault(w, []).append((f, n, t))
    texts = {}
    real = lambda f, n, w: re.search(rf"(?<![\w$]){re.escape(w)}(?![\w$])", texts.setdefault(f, blank(read(repo, f), f).split("\n") + [""])[n - 1])  # noqa: E731 # in the code, not in a comment
    for w, n in gone.items():
        near = [(f, k, t) for f, k, t in uses.get(w, []) if Path(f).suffix.lower() in family(n) and real(f, k, w) and re.search(rf"\bimport\b.*\b{re.escape(w)}\b|(?<![\w$.]){re.escape(w)}\(", t)]
        if near and not any(any((m[2] or m[3]) == w for m in look.UNIT.finditer(t)) for _, _, t in uses[w]):
            say("still used", near[0][0], near[0][1], f"`{w}` is gone from {look.shown(n)}, and it's still used here" + others(near))
    for w, (n, h) in more.items():
        near = [(f, k, t) for f, k, t in uses.get(w, []) if f not in files and Path(f).suffix.lower() in family(n) and re.search(rf"(?<![\w$.]){re.escape(w)}\(", t) and real(f, k, w) and not look.UNIT.match(t)]
        if near:
            say("still used", n, h.line, f"`{w}` needs more values than before, and this change leaves its caller {look.shown(near[0][0])}:{near[0][1]} as it was" + others(near))
    for w, (n, h) in new.items():
        above = code[n][1].split("\n")[max(0, h.line - 2)].strip()
        if len(uses.get(w, [])) == 1 and not above.startswith("@") and (not named(w) or w.startswith("_") or not h.shown and re.search(SCRIPTS, n)):
            say("unused", n, h.line, f"nothing uses `{w}`")
    for n, (old, text) in code.items():
        if not text:
            continue
        came, lost = fresh(old or "", text)
        flat = lambda x: "".join(x.split())  # noqa: E731
        if old and came and lost and "".join(flat(x) for x in old.split("\n")) == "".join(flat(x) for x in text.split("\n")) and not n.endswith((".py", ".pyi")):
            say("layout", n, min(came), "only the layout changed in this file")
        for word, line in imported(n, text, came):
            say("unused", n, line, f"`{word}` is brought in and not used")
        before = {name: last - first + 1 for name, first, last in look.units(old or "")}
        for name, first, last in look.units(text):
            size = last - first + 1
            if not TESTS.search(n) and size > 80 and size - before.get(name, size) >= 30:
                say("grown", n, first, f"`{name}` grew from {before[name]} to {size} lines")
        if project:
            for line, kind, what in facts.imports(project, n):
                if kind == "WRONG" and line in came:
                    say("missing", n, line, what)
    weaker(files, say)
    extra(repo, files, request, say)
    return out


def others(near):
    places = sorted({f"{look.shown(f)}:{n}" for f, n, _ in near[1:]})
    return f", and at {', '.join(places[:3])}" + (f" and {len(places) - 3} more" if len(places) > 3 else "") if places else ""


def read(repo, name):
    file = repo.root / name
    try:
        return file.read_text("utf-8", "replace") if file.is_file() and not file.is_symlink() and file.stat().st_size < 1_000_000 else ""
    except OSError:
        return ""


def imported(name, text, came):
    """Names that a new line brings in and that stand nowhere else in the file."""
    found, code = [], blank(text, name, "c")
    if name.endswith(".py") and not re.search(r"(^|/)(__init__|conftest)\.py$", name):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return []
        soft = {id(x) for t in ast.walk(tree) if isinstance(t, (ast.Try, ast.If)) for x in ast.walk(t)}
        lines = text.split("\n")
        for x in ast.walk(tree):
            if isinstance(x, (ast.Import, ast.ImportFrom)) and x.lineno in came and id(x) not in soft and getattr(x, "module", "") != "__future__" and "#" not in "".join(lines[x.lineno - 1:x.end_lineno]):
                found += [((a.asname or a.name).split(".")[0], x.lineno) for a in x.names if a.name != "*" and a.asname != a.name]
    elif re.search(r"\.([cm]?[jt]sx?)$", name):
        line = look.rows(text)
        for m in re.finditer(r"(?m)^import\s+(?!type\b)([^'\";]+?)\s+from\b", code):
            if line(m.start()) in came:
                found += [(w, line(m.start())) for w in re.findall(r"([\w$]+)\s*(?=,|\}|$)", re.sub(r"[\w$*]+\s+as\s+", "", m[1])) if w not in ("React", "type")]
    return [(w, n) for w, n in found if len(re.findall(rf"(?<![\w$]){re.escape(w)}(?![\w$])", code)) == 1]


def weaker(files, say):
    """Tests that were there before and check less now, or something else, while the code changed too."""
    if not any(not TESTS.search(n) and Path(n).suffix.lower() in look.CODE for n in files):
        return
    flat = lambda x: "".join(x.split())  # noqa: E731
    # a check that only moved is still there, and one in which only a name is another one still checks the same
    shape = lambda x: flat(re.sub(r"""(["'`]).*?\1|\b(?!assert|expect|should|raises|(?-i:to[A-Z])|not\b|is\b|in\b|true\b|false\b|null\b|none\b|undefined\b)[A-Za-z_]\w*""", lambda m: m.group() if m[1] else "w", x, flags=re.I))  # noqa: E731
    every = {shape(x) for n, (old, text) in files.items() if TESTS.search(n) for k in [fresh(old or "", text or "")[0]] for i, x in enumerate((text or "").split("\n"), 1) if i in k}
    for n, (old, text) in files.items():
        if old and TESTS.search(n) and Path(n).suffix.lower() in look.CODE:
            lost = [(k, x) for k, x in (fresh(old, text)[1] if text else enumerate(old.split("\n"), 1)) if re.search(r"\b(assert\w*|expect|should|raises)\b", x) and not re.match(r"\s*(#|//|import|from)", x) and shape(x) not in every]
            if lost:
                say("tests changed", n, lost[0][0], f"{len(lost)} check{'s' if len(lost) > 1 else ''} that {'were' if len(lost) > 1 else 'was'} here before {'are' if len(lost) > 1 else 'is'} changed or gone, like `{look.clean(lost[0][1], 80)}`")
        came = fresh(old or "", text)[0] if text else ()
        for k in sorted(came) if TESTS.search(n) and old else ():
            if re.search(r"\b(it|test|describe)\.(skip|todo)\(|\bx(it|describe|test)\(|@?pytest\.(mark\.)?(skip|xfail)\b|@unittest\.skip|\bt\.Skip\(|#\[ignore\]|@(Disabled|Ignore)\b", text.split("\n")[k - 1]):
                say("tests changed", n, k, "a test is skipped now")


def extra(repo, files, request, say):
    """Files and packages that nobody asked for."""
    stems = {}
    for f in repo.git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"):
        stems.setdefault((f.rpartition("/")[0], Path(f).suffix.lower()), set()).add(Path(f).stem.lower())
    for n, (old, text) in files.items():
        folder, stem, kind = n.rpartition("/")[0], Path(n).stem, Path(n).suffix.lower()
        if old is None and text is not None:
            first = VERSIONS.sub("", stem)
            if first and first != stem and kind in look.CODE and not ROUTES.search(n) and first.lower() in stems.get((folder, kind), ()) and stem.lower() not in (request or "").lower():
                say("file", n, 1, f"a second version beside {look.shown(f'{folder}/{first}{kind}'.lstrip('/'))}")
            elif kind in (".md", ".mdx") and request and not ASKS_FOR_TEXT.search(request) and not re.search(r"(^|/)(\.\w[^/]*|skills|commands|agents|prompts|content|posts|adr|decisions)/", n):
                say("file", n, 1, "a new document that the request doesn't mention")
        if old is not None and text is not None and request:
            for package in added(n, old, text):
                if package.lower() not in request.lower():
                    used = grep(repo, package) if kind == ".json" else ()
                    idle = kind == ".json" and not any(Path(f).suffix.lower() in look.CODE or re.search(r"config|rc$", f) for f, _, _ in used)
                    say("package", n, 1, f"`{package}` is new, and the request doesn't name it" + (". Nothing uses it either" if idle else ""))


def added(name, old, text):
    """Packages that a list of dependencies has now and hadn't before."""
    if name.endswith("package.json"):
        lists = [{k for part in facts.DEPS for k in facts.table(facts.package(x), part)} for x in (old, text)]
    elif re.search(r"(^|/)requirements[^/]*\.(txt|in)$", name):
        lists = [set(re.findall(r"(?m)^([A-Za-z][\w.-]*)", x)) for x in (old, text)]
    elif name.endswith("pyproject.toml"):
        lists = [{y for part in re.findall(r"(?ms)^(?:dependencies|\w+)\s*=\s*\[(.*?)^?\]", x) for y in re.findall(r"""["']([A-Za-z][\w.-]*)\s*(?:\[[^\]]*\])?\s*[<>=~!]""", part)} for x in (old, text)]
    else:
        return []
    return sorted(lists[1] - lists[0])


def shown(found, most=12):
    """The points as text, the heavy ones first. What is of one kind and in one file is one point."""
    order, groups = list(KINDS), {}
    for p in sorted(set(found), key=lambda p: (order.index(p.kind), p.name, p.line)):
        groups.setdefault((p.kind, p.name), []).append(p)
    out = []
    for (kind, name), same in list(groups.items())[:most]:
        alike, other = ([p for p in same[1:] if (p.what == same[0].what) == x] for x in (True, False))
        more = [f" (also line {', '.join(str(p.line) for p in alike[:6])}{' and more' if len(alike) > 6 else ''})"] * bool(alike)
        more += [f"; line {p.line}: {p.what}" for p in other[:4]] + [f"; and {len(other) - 4} more"] * (len(other) > 4)
        out.append(f"- {look.shown(name)}:{same[0].line} {same[0].what}{''.join(more)}. {KINDS[kind][2]}.")
    if len(groups) > most:
        out.append(f"- and {len(groups) - most} more of these")
    return "\n".join(out)
