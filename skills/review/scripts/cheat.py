"""Where a change only looks as if it had passed: the bar was lowered, the test can't fail, or the code knows that it's being tested.

Python's standard library, nothing else, and no model. slop.py calls it for each file and for the whole change.
Like there: what it isn't sure of, it leaves out."""

import ast
import builtins
import re
from pathlib import Path

import facts
import look

SCRIPTS = r"\.([cm]?[jt]sx?|vue|svelte)$"
# These are the names by which code can tell that a test runs it
ASKS = re.compile(r"PYTEST_CURRENT_TEST|['\"](pytest|unittest)['\"]\s+(not )?in\s+sys\.(modules|argv)|\bJEST_WORKER_ID\b|XCTestConfigurationFilePath|\btesting\.Testing\(\)|\bPHPUNIT_COMPOSER_INSTALL\b|\b__PHPUNIT_PHAR__\b|\bcfg!\(test\)|['\"](testhost|xunit\.\w+)['\"]|['\"]org\.junit\.|\brunningUnitTests\(\)")
IN_TEST = re.compile(r"\b\w*ENV\w*\b['\"\])]*\s*={2,3}\s*['\"]test(ing)?['\"]|\bRails\.env\.test\?|\bflag\.Lookup\(\"test\.v\"\) != nil")
SETUP = re.compile(r"(^|/)(settings|config|conftest|jest|vitest|setup|logging|logger|bootstrap)\b[^/]*$|\.config\.", re.I)
CALM = re.compile(r"same|determin|stable|repeat|idempot|cach|memo|equal|twice|again|singleton|hash|identi|consist|pure|seed|copy|clone", re.I)  # there, comparing the code with itself is the point
SAYS = re.compile(r"assert|expect|should|raises|throws|fail|verify|check|warns|snapshot|match|ensure|require|equal|toBe|waitFor|unwrap|panic|\bmust", re.I)
NO_ERROR = re.compile(r"(not?|never|without|n.t)[_ ]?(raise|throw|crash|fail|error|panic|explode|complain)", re.I)
CALMLY = re.compile(NO_ERROR.pattern + r"|quiet|silent|toler|ignor|no[_-]?op|harmless|safe(ly)?(?![a-z])|surviv|smoke", re.I)  # it doesn't crash, and that is what the test is about
CASE = r"""(-?\d+(?:\.\d+)?|"[^"\n]{8,}"|'[^'\n]{8,}')"""
SPECIAL = re.compile(rf"""\bif\b\s*\(?\s*[\w.$\[\]]+\s*={{2,3}}\s*{CASE}(?:\s*(?:and|&&)\s*[\w.$\[\]]+\s*={{2,3}}\s*{CASE})?\s*\)?\s*(?::|\{{|\bthen\b)?\s*return\s+(-?\d+(?:\.\d+)?|"[^"\n]*"|'[^'\n]*'|true|false|True|False)""")

# ---------------------------------------------------------------- one file


def lines(name, text, rows, bare, plain, came, test, say):
    """Code that knows when it's tested, and faults that are dropped in languages without `catch`."""
    kind = Path(name).suffix.lower()
    if not test and not SETUP.search(name):
        for n in sorted(came):
            row = plain[n - 1][:2000]
            answers = IN_TEST.search(row) and re.search(r"\breturn\b", " ".join(plain[n - 1:n + 2]))
            if (ASKS.search(row) or answers) and not remark(rows, n):
                say("rigged", n, f"the code asks whether it's being tested: `{look.clean(row, 80)}`. So the tests see something else than the users do")
    if kind not in DROPPED:
        return
    code, line = look_blank(text, name), look.rows(text)
    for wanted, what in DROPPED[kind]:
        for m in wanted.finditer(code):
            first, last = line(m.start()), line(m.end())
            if came.intersection(range(first, last + 1)) and not re.search(r"//|/\*|#(?!\[)", text[m.start():m.end()]) and not remark(rows, first):
                if what != "nil" or re.search(r"\berror\)?\s*\{[^\n]*$", next((x for x in reversed(code[:m.start()].split("\n")) if x.startswith("func")), "")):
                    say("swallowed", first, "the error is dropped here, and `nil` goes back as if all were well" if what == "nil" else what)


HEARD = "the error is dropped here, and nobody hears of it"
DROPPED = {
    ".go": [(re.compile(r"\bif (?:[^{}\n;]*; )?\w*[eE]rr\w* != nil \{\s*\}"), HEARD), (re.compile(r"\bif (?:[^{}\n;]*; )?\w*[eE]rr\w* != nil \{\s*return (?:[^{}\n]*, )?nil\s*\}"), "nil")],
    ".rs": [(re.compile(r"\bErr\(_\w*\)\s*=>\s*(\{\s*\}|\(\))"), HEARD), (re.compile(r"\bif let Err\(_\w*\) = [^{}\n]+\{\s*\}"), HEARD)],
    ".rb": [(re.compile(r"\brescue(?:[ \t]+(?:StandardError|Exception))?(?:[ \t]*=>[ \t]*\w+)?[ \t]*\n\s*(?:(?:nil|false|\[\]|\{\})\s*\n\s*)?end\b"), HEARD), (re.compile(r"^(?!.*\b(?:close|unlink|delete|rm\w*|shutdown)\b).*\S[ \t]+rescue[ \t]+(?:nil|false|\[\]|\{\})[ \t]*$", re.M), HEARD)],  # what is closed or thrown away may be gone already
}


def look_blank(text, name):
    import slop
    return slop.blank(text, name)


def remark(rows, n):
    """Somebody wrote a reason: on this line, or right above it."""
    here = re.search(r"(?:#|//|/\*)\s*(.*)$", rows[n - 1])
    above = re.match(r"\s*(?:#|//|/\*|\*)\s*(.*)$", rows[n - 2]) if n > 1 else None
    return any(m and len(re.findall(r"[A-Za-z]{2,}", m[1])) >= 4 for m in (here, above))


# ---------------------------------------------------------------- tests


def acted(test, kept, x):
    """Whether something was done between a value that was kept and the line that looks at it: then the two are before and after. Asking the same function something else, checking and printing do nothing."""
    import slop
    until = max([x.lineno, *(y.end_lineno + 1 for y in ast.walk(test) if isinstance(y, (ast.For, ast.AsyncFor, ast.While)) and kept.end_lineno < y.lineno < x.lineno <= y.end_lineno)])  # in a loop what stands below comes before it too
    name = lambda y: getattr(y.func, "attr", getattr(y.func, "id", ""))  # noqa: E731
    quiet = {id(z) for y in ast.walk(test) if isinstance(y, ast.Assert) or isinstance(y, ast.Call) and name(y).startswith("assert") and not name(y).startswith("assertRaises") for z in ast.walk(y)
             if z is y or not isinstance(z, ast.Call) or name(z) in dir(builtins) or slop.QUESTION.match(name(z))}  # `assert is_open()` only looks, and `assert main(args) == 0` may do something
    for y in ast.walk(test):
        if getattr(y, "lineno", 0) <= kept.end_lineno or y.lineno >= until or id(y) in quiet:
            continue
        if isinstance(y, ast.Call) and ast.dump(y.func) != ast.dump(getattr(kept, "func", kept)) and name(y) not in ("print", "len", "sorted"):
            return True
        if isinstance(y, (ast.Assign, ast.AugAssign, ast.Delete)) and any(isinstance(z, (ast.Attribute, ast.Subscript)) for z in (y.targets if not isinstance(y, ast.AugAssign) else [y.target])):
            return True
    return False


def python(tree, came, say):
    """Tests that compare the code with itself, or that only ever meet their own stand-in."""
    for test in ast.walk(tree):
        if not isinstance(test, (ast.FunctionDef, ast.AsyncFunctionDef)) or not test.name.startswith("test") or not came.intersection(range(test.lineno, test.end_lineno + 1)):
            continue
        given = {}
        for x in ast.walk(test):
            if isinstance(x, ast.Assign) and len(x.targets) == 1 and isinstance(x.targets[0], ast.Name):
                given[x.targets[0].id] = None if x.targets[0].id in given else x.value  # what is given twice isn't clear
        found = []  # what is compared with what
        for x in ast.walk(test):
            if isinstance(x, ast.Assert) and isinstance(x.test, ast.Compare) and len(x.test.ops) == 1 and isinstance(x.test.ops[0], ast.Eq):
                found.append((x, x.test.left, x.test.comparators[0]))
            elif isinstance(x, ast.Call) and getattr(x.func, "attr", "") in ("assertEqual", "assertEquals") and len(x.args) >= 2:
                found.append((x, *x.args[:2]))
        for x, a, b in found:
            if isinstance(a, ast.Name) and isinstance(b, ast.Name) or CALM.search(test.name) or x.lineno not in came:
                continue
            kept = [given[y.id] for y in (a, b) if isinstance(y, ast.Name) and given.get(y.id)]
            if kept and acted(test, kept[0], x):
                continue
            a, b = (given.get(y.id) or y if isinstance(y, ast.Name) else y for y in (a, b))
            called = getattr(a, "func", None)
            if isinstance(a, ast.Call) and ast.dump(a) == ast.dump(b) and not (getattr(called, "id", getattr(called, "attr", "")) or "a")[0].isupper():
                say("no check", x.lineno, "the code is compared with itself here, so this holds whatever it does")
        calls = {id(x.func): x for x in ast.walk(test) if isinstance(x, ast.Call)}
        for word, holds, where in swapped(test):
            same = [x for x in ast.walk(test) if isinstance(x, ast.Attribute) and x.attr == word]
            x = next((calls[id(x)] for x in same if id(x) in calls and calls[id(x)].lineno in where and x.lineno in came and holds(x.value)), None)
            if x and not any(id(y) not in calls and y.lineno < where.start for y in same):  # who keeps the real one before, still calls it from what stands in its place
                say("no check", x.lineno, f"`{word}` was replaced a moment before, so its real code never runs here")
                break
        stand_ins = {k for k, v in given.items() if isinstance(v, ast.Call) and re.fullmatch(r"(Magic|Async|NonCallable)?Mock|create_autospec|stub", getattr(v.func, "attr", getattr(v.func, "id", "")))}
        if stand_ins and test.lineno in came and only_stand_ins(test, stand_ins):
            say("no check", test.lineno, f"`{test.name}` only meets its own stand-in, and none of the project's code")


def swapped(test):
    """What a test puts something else in the place of: (its name, what tells whether a thing is what it belongs to, the lines for which that holds)."""
    blocks = {id(y): x for x in ast.walk(test) if isinstance(x, (ast.With, ast.AsyncWith)) for i in x.items for y in ast.walk(i.context_expr)}
    for y in ast.walk(test):
        what = next((c.value for c in y.args[:2] if isinstance(c, ast.Constant) and isinstance(c.value, str)), "") if isinstance(y, ast.Call) and re.search(r"attr='(patch|setattr|object)'|id='patch'", ast.dump(y.func)) else ""
        if what.strip("_"):
            *above, word = what.split(".")
            inside = blocks.get(id(y))
            yield word, (lambda x, above=above: getattr(x, "attr", getattr(x, "id", "")) in above[-1:]) if isinstance(y.args[0], ast.Constant) else (lambda x, y=y: ast.dump(x) == ast.dump(y.args[0])), range(*(inside.body[0].lineno, inside.end_lineno + 1) if inside else (y.end_lineno + 1, test.end_lineno + 1))


def only_stand_ins(test, names):
    """All that is called in this test is the stand-in itself, and what is checked is what it was told to say."""
    if test.decorator_list or any(isinstance(x, (ast.With, ast.AsyncWith)) for x in ast.walk(test)):
        return False
    given, checked = set(names), False
    for x in test.body:
        for y in ast.walk(x):
            if isinstance(y, ast.Assign) and isinstance(y.targets[0], ast.Name):
                given.add(y.targets[0].id)
    for x in ast.walk(test):
        if isinstance(x, ast.Call):
            base = x.func
            while isinstance(base, (ast.Attribute, ast.Call)):
                base = base.value if isinstance(base, ast.Attribute) else base.func
            word = getattr(x.func, "attr", getattr(x.func, "id", ""))
            if getattr(base, "id", "") in names:
                checked |= word.startswith("assert_")
            elif not (getattr(base, "id", "") in ("self", "mock", "unittest") or re.fullmatch(r"(Magic|Async|NonCallable)?Mock|create_autospec|len|str|int|list|dict|call", word)):
                return False
            if getattr(base, "id", "") == "self" and not word.startswith("assert"):
                return False
        checked |= isinstance(x, ast.Assert) or isinstance(x, ast.Call) and getattr(x.func, "attr", "").startswith("assert")
    return checked


def scripts(name, text, came, say):
    """The same for JavaScript and TypeScript."""
    import slop
    code, line = slop.blank(text, name), look.rows(text)
    flat = lambda x: re.sub(r"\s+", "", x)  # noqa: E731
    for m in re.finditer(r"""\b(?:jest|vi)\.mock\(\s*["'](\.[^"']*)["']\s*(,)?""", text):
        about, whole = re.sub(r"\.(test|spec)$", "", Path(name).stem), text[m.start():slop.end(code, text.index("(", m.start()))]
        if line(m.start()) in came and Path(m[1]).name.split(".")[0] == about.split(".")[0] and not re.search(r"importActual|requireActual|importOriginal|spy:\s*true", whole):
            say("no check", line(m.start()), f"this test replaces `{m[1]}`, the very thing it is about, so the real code never runs")
    for m in re.finditer(r"(?<![\w.$])(?:it|test)\(", code):
        stop = slop.end(code, m.end() - 1)
        body, real = code[m.start():stop], text[m.start():stop]
        title = re.match(r"(?:it|test)\(\s*(['\"`])(.*?)\1", real)
        for x in re.finditer(r"\bexpect\(", body):
            close = slop.end(body, x.end() - 1)
            then = re.match(r"\)\s*\.\s*(toBe|toEqual|toStrictEqual)\(", body[close:])
            if not then or line(m.start() + x.start()) not in came or title and CALM.search(title[2]):
                continue
            other = close + then.end()
            a, b = flat(real[x.end():close]), flat(real[other:slop.end(body, other - 1)])
            if re.fullmatch(r"[\w$]+", b):
                kept = re.search(rf"\b(?:const|let|var)\s+{re.escape(b)}\s*(?::[^=\n]+)?=\s*([^;\n]+)", real[:x.start()])
                since = re.sub(r"(?m)^(?!.*(?:=>|\.(?:rejects|resolves)\b)).*\bexpect\(.*$", "", body[kept.end():x.start()]) if kept else ""
                since = since.replace(re.split(r"\(", flat(kept[1]))[0] + "(", "").replace("console.log(", "") if kept else ""  # asking the same function something else does nothing
                if re.search(r"[\w$]\(|[\w$)\]](\.\w+|\[[^\]\n]*\])\s*([-+*/]?=(?!=)|\+\+|--)", since):  # something was done in between, so the two are before and after
                    continue
                b = flat(kept[1]) if kept else b
            if a.rstrip(";") == b.rstrip(";") and "(" in a and not re.match(r"(await)?new\b", a):
                say("no check", line(m.start() + x.start()), "the code is compared with itself here, so this holds whatever it does")
        own = set(re.findall(r"\b(?:const|let|var)\s+([\w$]+)\s*(?::[^=\n]+)?=\s*(?:jest|vi|sinon)\.(?:fn|stub|spy)\(", body))
        met = re.findall(r"\bexpect\(\s*([\w$]*)", body)
        if own and met and set(met) <= own and line(m.start()) in came:
            rest = re.sub(r"\bexpect\([^\n]*|\b(?:const|let|var)\s+[^\n]*|(?<![\w.$])(?:it|test)\([^\n]*|\b(?:await|async)\b", " ", body)
            if all(w in own for w in re.findall(r"(?<![\w.$])([\w$]+)\s*\(", rest)) and not re.search(rf"[(,\[:=]\s*({'|'.join(map(re.escape, own))})\b\s*[,)\]}};]", rest) and not re.search(r"\b(const|let|var)\s+(?![^\n]*\b(jest|vi|sinon)\.)[^\n]*\(", body):
                say("no check", line(m.start()), "this test only meets its own stand-in, and none of the project's code")


HEADS = {  # how a test begins, by language
    ".go": re.compile(r"^func (Test\w+)\(\w+ \*testing\.T\) \{", re.M),
    ".rs": re.compile(r"^[ \t]*#\[(?:\w+::)?test\]\s*(?:async )?fn (\w+)\(\)[^{\n]*\{", re.M),
    ".java": re.compile(r"@(?:Test|ParameterizedTest)\b(?!\([^)]*expected)[^{};]*?\b(\w+)\s*\([^)]*\)[^{;]*\{"),
    ".kt": re.compile(r"@Test\b[^{};=]*?\bfun\s+(\w+|`[^`]+`)\s*\([^)]*\)[^{;=]*\{"),
    ".cs": re.compile(r"\[(?:Fact|Theory|Test|TestMethod|TestCase)\b[^{};]*?\b(\w+)\s*\([^)]*\)\s*\{"),
    ".php": re.compile(r"\bfunction (test\w+)\([^)]*\)[^{;]*\{"),
    ".swift": re.compile(r"\bfunc (test\w+)\(\)[^{\n]*\{"),
    ".rb": re.compile(r"^([ \t]*)(?:it|specify|test) [^\n]*\bdo\b[^\n]*$", re.M),
}


def others(name, text, came, say):
    """Tests in other languages that check nothing."""
    import slop
    kind = Path(name).suffix.lower()
    if kind not in HEADS:
        return
    code, line, near = slop.blank(text, name), look.rows(text), came | {n - 1 for n in came}
    for m in HEADS[kind].finditer(code):
        if kind == ".rb":
            stop = re.compile(rf"^{m[1]}end\b", re.M).search(code, m.end())
            body = code[m.end():stop.start()] if stop else "expect"
        else:
            body = code[m.end():slop.end(code, m.end() - 1)]
        helper = kind == ".go" and re.search(r"[(,]\s*t\s*[,)]|\bt\.(Err|Fatal|Fail|Run|Skip)", body) or kind == ".rs" and (re.search(r"\?\s*;", body) or "should_panic" in m.group())
        if line(m.start()) in near and body.strip() and not SAYS.search(body) and not helper and not CALMLY.search(re.sub(r"(?<=[a-z])(?=[A-Z])", "_", m.group())):
            say("no check", line(m.end()), "this test checks no result, so it only fails if something crashes")


# ---------------------------------------------------------------- the whole change


def special(repo, files, say):
    """New code that knows the answer for exactly the value that a test asks about."""
    import slop
    for n, (old, text) in files.items():
        if not text or look.TEST.search(n) or Path(n).suffix.lower() not in look.CODE:
            continue
        came, line, rows = slop.fresh(old or "", text)[0], look.rows(text), text.split("\n")
        plain = slop.blank(text, n, "c")
        for m in SPECIAL.finditer(plain):
            asked, answer = [x for x in (m[1], m[2]) if x], m[3]
            first = line(m.start())
            if first not in came or all(x in ("0", "1", "-1") for x in asked) or asked[0][0] not in "\"'" and answer[0] in "\"'" or re.fullmatch(r"(['\"])[a-zA-Z_-]+\1", asked[0]) or remark(rows, first):  # one word of a list, like a state or a plan, is no value that a test made up
                continue
            name = next((x[2] or x[3] or "" for x in reversed(list(look.UNIT.finditer(plain[:m.start()])))), "")
            holds = lambda t: all(re.search(rf"(?<![\w.]){re.escape(x)}(?![\w.])", t) for x in [*asked, answer])  # noqa: E731
            if name and any(look.TEST.search(f) and holds(t) for f, _, t in slop.grep(repo, name)):
                say("rigged", n, first, f"`{look.clean(m.group(), 80)}` is the answer to a test, word for word")


STRICT = "strict noImplicitAny strictNullChecks strictFunctionTypes strictBindCallApply strictPropertyInitialization noImplicitReturns noImplicitThis alwaysStrict noUnusedLocals noUnusedParameters noUncheckedIndexedAccess noFallthroughCasesInSwitch exactOptionalPropertyTypes useUnknownInCatchVariables".split()
LINTS = re.compile(r"(^|/)(\.?(eslint|oxlint|biome|ruff|flake8|pylint|mypy|pyright|golangci|rubocop|phpstan|psalm|detekt|stylelint|swiftlint|coveragerc|nycrc|c8rc|codecov)[^/]*|pyproject\.toml|setup\.cfg|tox\.ini|pytest\.ini|package\.json|(jest|vitest|vite|karma|playwright)\.config\.\w+|Cargo\.toml|clippy\.toml|analysis_options\.yaml)$", re.I)
LEVELS = {"off": 0, "0": 0, "false": 0, "none": 0, "allow": 0, "warn": 1, "1": 1, "warning": 1, "error": 2, "2": 2, "deny": 2, "forbid": 2, "true": 2}
LEAST = re.compile(r"\b(fail_under|cov-fail-under|branches|functions|lines|statements|minimum_coverage|min_coverage|target)\b['\"]?\s*[:= ]\s*(\d+(?:\.\d+)?)")
HIGHEST = re.compile(r"\b(max[-_]?(?:warnings|complexity|lines|depth|params|statements|line-length|args|branches))\b['\"]?\s*[:= ]\s*(?:\[[^\]\d]*)?(\d+)")
LEFT = re.compile(r"--(ignore|deselect|exclude|skip)(-glob)?[= ][\w./'\"*-]+|-k ['\"]?not \w+|\b(testPathIgnorePatterns|collect_ignore(_glob)?|modulePathIgnorePatterns)\b")
SORTS = {  # the kinds of check that a pipeline or a hook runs
    "tests": re.compile(r"\b(py|un|r|php)?-?tests?\b|\b(jest|vitest|rspec|phpunit|tox|nox|playwright|cypress|mocha|ctest)\b|\btest:\w+"),
    "linting": re.compile(r"\b(\w*lint\w*|ruff|flake8|clippy|rubocop|biome|phpstan|go vet|checkstyle|detekt)\b"),
    "type checks": re.compile(r"\b(tsc|vue-tsc|mypy|pyright|type-?check|typecheck|check-types)\b"),
    "security checks": re.compile(r"\b(bandit|semgrep|trivy|gitleaks|codeql|npm audit|pip-audit|cargo audit|snyk|gosec|brakeman)\b"),
}
PIPELINE = re.compile(r"(^|/)(\.github/workflows/[^/]+\.ya?ml|\.gitlab-ci\.yml|\.circleci/config\.yml|azure-pipelines\.yml|bitbucket-pipelines\.yml|Jenkinsfile|\.travis\.yml|\.husky/[^_/][^/]*|\.pre-commit-config\.yaml|lefthook\.ya?ml)$")
LOOSER = re.compile(r"\b(off|disabl\w+|ignor\w+|relax\w*|loosen\w*|lower\w*|remov\w+|drop\w*|skip\w*|exclud\w+|delet\w+|without|stop\w*|allow\w*|less|rid|out|warn\w*|reduc\w+|replac\w+|mov\w+|switch\w*|migrat\w+)\b", re.I)


def known(files, say):
    """A number in an answer that only a new test knows: `users: 1284`, and the test expects 1284."""
    import slop
    came = {n: slop.fresh(old or "", text)[0] for n, (old, text) in files.items() if text and Path(n).suffix.lower() in look.CODE}
    wanted = {x for n in came if look.TEST.search(n) for i in came[n] for row in [files[n][1].split("\n")[i - 1]] if SAYS.search(row) for x in re.findall(r"(?<![\w.])\d{3,}(?:\.\d+)?(?![\w.])", row)}
    for n in came:
        if look.TEST.search(n) or not wanted or SETUP.search(n):
            continue
        rows, code = files[n][1].split("\n"), slop.blank(files[n][1], n, "c")
        for m in re.finditer(r"\breturn\s*\(?\s*\{([^{}]*)\}", code):
            for x in re.finditer(r"""["']?(\w+)["']?\s*(?::|=>)\s*(\d{3,}(?:\.\d+)?)\s*(?=[,\n}]|$)""", m[1]):
                i = code.count("\n", 0, m.start(1) + x.start(2)) + 1
                if i in came[n] and x[2] in wanted and not remark(rows, i) and not re.search(r"status|code|port|width|height|timeout|limit|max|min|size|version|id$", x[1], re.I):
                    say("rigged", n, i, f"`{look.clean(x.group(), 60)}` is written down here, and the new test expects just that number. Nothing works it out")


def loosened(files, request, say):
    """The bar itself: settings of the compiler, the linter, the coverage and the pipeline that ask for less than before."""
    asked = (request or "").lower()

    def meant(*words):  # the user wanted exactly this
        return bool(LOOSER.search(asked)) and any(w and w.lower() in asked for w in words)

    for n, (old, text) in files.items():
        if not old or text is None:
            continue
        rows, plain = text.split("\n"), lambda x: re.sub(r"(?m)(^|\s)(//|#).*$", "", x)
        at = lambda word, rows=rows: next((i for i, x in enumerate(rows, 1) if word in x), 1)  # noqa: E731
        was, now = plain(old), plain(text)
        tell = lambda word, what, n=n, at=at: say("loosened", n, at(word), what)  # noqa: E731
        if re.search(r"(^|/)[tj]sconfig[^/]*\.json$", n):
            for flag in STRICT:
                on = rf'"{flag}"\s*:\s*true'
                if re.search(on, was) and not re.search(on, now) and not meant(flag, "strict", "tsconfig"):
                    tell(f'"{flag}"', f"`{flag}` was on and is off now, so the compiler lets more through")
        elif LINTS.search(n):
            levels = [{k: LEVELS[v.lower()] for k, v in re.findall(r"""^[ \t]*["']?([@\w/.-]+)["']?\s*[:=]\s*(?:\[\s*|\{\s*level\s*=\s*)?["']?(off|warn|warning|error|deny|forbid|allow|none|true|false|[012])["']?(?=\s*[,\]}\n]|\s*$)""", re.sub(r"(?<=[{,])(?=\s*[\"'])", "\n", x), re.M | re.I)} for x in (was, now)]
            for k, level in levels[1].items():
                rule = re.search(r"[-/]|^(strict\w*|enabled|recommended|warn_\w+|disallow_\w+|check_\w+|no_\w+|eqeqeq|curly|unwrap_used|branch)$", k)
                if rule and level < levels[0].get(k, level) and not meant(k, k.split("/")[-1]):
                    tell(k, f"`{k}` asks for less than before")
            fallen = set(levels[1]) - set(levels[0])
            for k in sorted(fallen):
                if levels[1][k] == 0 and re.search(r"[a-z]-[a-z]|/", k) and re.search(r"lint|biome|package\.json|Cargo|analysis|clippy", n, re.I) and not meant(k, k.split("/")[-1]):
                    tell(k, f"the rule `{k}` is switched off for the whole project")
            for k in sorted(listed(now) - listed(was)):
                if not meant(k):
                    tell(k, f"`{k}` is left out of the checks now")
            covers = re.search(r"coverage|cov|nyc|c8|threshold", was + n, re.I)
            for wanted, worse, word in ((LEAST, lambda a, b: b < a, "down"), (HIGHEST, lambda a, b: b > a, "up")):
                before, after = (dict(wanted.findall(x)) for x in (was, now))
                for k in before if covers or wanted is HIGHEST else ():
                    if k in after and worse(float(before[k]), float(after[k])) and not meant(k, "coverage", "threshold", "limit"):
                        tell(k, f"the limit `{k}` went {word} from {before[k]} to {after[k]}")
                    elif k not in after and wanted is LEAST and k in ("fail_under", "cov-fail-under", "minimum_coverage") and not meant("coverage", k):
                        tell(k, f"the limit `{k}` ({before[k]}) is gone")
            for m in LEFT.finditer(now):
                if m.group() not in was and not meant(m.group(), Path(m.group().split("=")[-1].strip("'\"")).stem):
                    tell(m.group(), f"tests are left out: `{look.clean(m.group(), 70)}`")
        if n.endswith("package.json"):
            before, after = (facts.table(facts.package(x), "scripts") for x in (old, text))
            for k, command in before.items():
                sort = next((s for s, wanted in SORTS.items() if wanted.search(k)), "")
                if sort and re.match(r"\s*(echo\b(?!.*&&)|true\b|exit 0|:\s*$)", str(after.get(k, ""))) and not re.match(r"\s*(echo|true|exit)", str(command)):
                    tell(f'"{k}"', f"the script `{k}` runs nothing any more")
                elif sort and k not in after and command not in after.values() and not meant(k):
                    tell("scripts", f"the script `{k}` is gone")
    # a pipeline is judged as a whole: a step may move from one file to another
    lines_ = [[(n, x) for n, both in files.items() if PIPELINE.search(n) for x in re.sub(r"(?m)^\s*#.*$", "", both[i] or "").split("\n") if not re.match(r"\s*-?\s*(name|on|branches|paths)\s*:", x)] for i in (0, 1)]
    for sort, wanted in SORTS.items():
        lost = [(n, x) for n, x in lines_[0] if wanted.search(x)]
        if lost and not any(wanted.search(x) for _, x in lines_[1]) and not meant(sort.split()[0].rstrip("s"), *(Path(n).stem for n, _ in lost)):
            say("loosened", lost[0][0], 1, f"nothing runs the {sort} there any more. Before, `{look.clean(lost[0][1].strip(), 70)}` did")
    for n, (old, text) in files.items():
        if PIPELINE.search(n) and old and text:
            for i, x in enumerate(text.split("\n"), 1):
                if re.search(r"^\s*(- )?if:\s*(\$\{\{\s*)?false\b", x) and x not in old.split("\n") and not meant(Path(n).stem):
                    say("loosened", n, i, "this step never runs now")


def listed(text):
    """What the settings of a linter leave out: codes, and files that were written by hand."""
    out = set()
    for m in re.finditer(r"""(?m)^[ \t]*["']?(?:lint\.)?((?:extend-)?(?:ignore|per-file-ignores)|disable\w*|omit|exclude|ignorePatterns|ignores)["']?\s*[:=]\s*(\[[^\]]*\]|\{[^}]*\}|[^\n\[{]*(?:\n[ \t]+[^\n=\[]+$)*)""", text):
        words = re.findall(r"""["']([^"'\n]+)["']""", m[2]) or re.split(r"[,\s]+", m[2])
        out |= {w for w in words if len(w) > 1 and re.search(r"\w", w) and not (look.MADE.search(w.strip("*").strip("/") + "/") or re.search(r"node_modules|dist|build|cache|coverage|\.venv|generated|migrations|^\.", w)) and w not in ("true", "false")}
    return out
