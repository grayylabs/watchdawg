"""What in new code looks finished and isn't. Facts that a program can see in the lines that are new, for whoever just wrote them.

Python's standard library and git, nothing else, and no model. It reads and runs nothing of the project.
Its points reach an agent in the middle of its work, so it leaves out what it isn't sure of: a false alarm costs more here than a miss."""

import ast
import difflib
import re
import subprocess
import weakref
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

import calls
import cheat
import facts
import least
import look
import popular

# kind: for grouping. heavy: it hides a fault, so it is named once more at the end if it's still there. early: worth saying right after the edit
Point = namedtuple("Point", "kind name line what")
KINDS = {  # kind: (heavy, early, what to do about it)
    "secret": (True, True, "Take it out, read it from the environment, and tell the user that it was in the file"),
    "rule": (True, True, "The project's own rule, from .watchdawg/RULES.md"),
    "left out": (True, True, "Write the code that belongs there"),
    "rigged": (True, True, "Make it right for every value and every user, and take this out. If it's a rule of the business, write that beside it"),
    "loosened": (True, True, "Put it back and solve what it complains about. If it has to change, that is for the user to decide: ask"),
    "lookalike": (True, True, "Look up the exact name before anybody installs it. Others publish such names to get their code run"),
    "no such": (True, True, "Look up what it is really called, in the version that is used here"),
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
    "planned": (False, False, "Do it, or take it out of the plan, run `watchdawg plan` again and tell the user"),
    "unplanned": (False, False, "Did it have to change? Then tell the user why. If not, put it back"),
    "unseen": (False, False, "Break the code for a moment and see them fail, or let `watchdawg prove` do it"),
    "drifted": (False, False, "Does the same change belong there? If not, say why"),
    "exists": (False, True, "If it does the same, use that one"),
    "built in": (False, True, "If it fits, use that and write nothing of your own"),
    "one by one": (False, True, "Ask for all of them at once, or write beside it why it can't be"),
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
STAND_IN = re.compile(r"\b(todo|fixme)\b\W{0,3}(implement|finish|complete|add (the )?(real|actual|proper)|replace|handle)\b|\bin (a )?(real|production)[- ](\w+ )?(app\w*|implementation|system|code|world|scenario|environment)\b(?!\.\w)|\bin production,? (this|you|we|it)\b|"
                      r"\b(placeholder|stub|dummy|mock|simplified|fake) (implementation|logic|version|response|data)\b|\bfor now,? (we |just |only |it |this )*(return|use|hard-?code|assume|skip|ignore|fake|mock|stub)|\b(hard-?coded|simulated?|faked?|stubbed|mocked) (it )?for now\b|\bnot (yet implemented|implemented yet)\b|^\W*not implemented\W*$|"
                      r"\b(replace|fill in) (this |it )?with (the |your )?(actual|real|own)\b", re.I)
STAND_IN_CODE = re.compile(r"""(throw new \w*Error|panic|fatalError|raise \w+)\(\s*['"`](todo|not (yet )?implemented|implement me|unimplemented)|\b(todo|unimplemented)!\(|['"`](your|my|insert)[-_ ](\w+[-_ ])?(api[-_ ]?key|secret|token|password)([-_ ]here)?['"`]|\blorem ipsum\b|\bthrow new NotImplementedException\(|(?<![\w.])TODO\((?=["\')])""", re.I)
DIARY = re.compile(r"^\W*((this (was|has been|is now) )?(newly |just )?(added|changed|updated|removed|renamed|moved|replaced|refactored|fixed|modified|extracted|new)\b.{0,60}\b(as requested|per (the |your )?(request|review|feedback|instructions?)|from the (old|previous|original)|in (this|the last) (change|commit|pr|version|update)|instead of the old)\b|"
                   r"(new|added|changed|updated|modified|fixed)(:|!| [-–—]) \w|(removed|deleted):? .{0,60}\b(code|function|method|import|variable|check|logic|no longer (needed|used))\W*$|(as requested|per (your|the user'?s?) (request|feedback)))", re.I)
VERBS = set("get set create make return call loop iterate check initialize initialise init define declare import add increment decrement update assign print log export open close render filter sort map parse convert calculate compute fetch load save send handle validate remove delete instantiate build start stop append push throw raise count".split())
SMALL = set("the a an of to for in on and or with from is are this that we it its if by all each every our then now into as at be new through over up out current given function variable value method class constant instance object less than greater more equal equals least most empty null none error exception".split())
REASON = re.compile(r"\b(because|since|so that|so it|must|never|not|n't|otherwise|until|unless|before|after|only|first|avoid|prevent|workaround|legacy|see|note|bug|why|when|while|even|still|may|might|should|http)\b|https?:|#\d+|\d{3,}", re.I)
QUIET = [  # (files, what switches a check off)
    (r".", re.compile(r"eslint-disable[\w-]*(?! (no-console|max-len|camelcase)\b)(?![\w-])|biome-ignore(?=\s*$)|@ts-(ignore|expect-error|nocheck)\b|#\s*type:\s*ignore(\[[\w, -]*\])?|#\s*pyright:\s*ignore(\[[\w, ]*\])?|#\s*noqa\b(?!:\s*(E(?!722)|W|N|D|I|C9|F401)\d*)(:\s*[A-Z]+\d+(,\s*[A-Z]+\d+)*)?|//\s*nolint(:[\w,]+)?|rubocop:disable|@SuppressWarnings\([^)]*\)|#!?\[allow\([^)]*\)\]")),
    (r"\.ya?ml$", re.compile(r"continue-on-error:\s*(true|\$\{\{(?!.*experimental))|\|\|\s*true\b")),
    (r"(^|/)package\.json$", re.compile(r"--passWithNoTests|\|\|\s*true\b|\|\|\s*exit 0")),
    (r"\.[cm]?tsx?$", re.compile(r"\bas any\b|\bas unknown as\b|<any>|:\s*any\b(?=\s*[,;)=\]])")),
]
CHECKS = re.compile("|".join([r"\b(check|verify|validate|audit)", *(x.pattern for x in cheat.SORTS.values())]))
UNSAFE = [
    (re.compile(r"\bverify\s*=\s*False\b|\brejectUnauthorized\s*:\s*false\b|\bInsecureSkipVerify\s*:\s*true\b|NODE_TLS_REJECT_UNAUTHORIZED['\"]?\]?\s*[:=]\s*['\"]?0"), "the other side's certificate isn't checked"),
    (re.compile(r"""\bshell\s*=\s*True\b(?=.*(\bf["']|["']\s*[+%]|\.format\())|(\bf["']|["']\s*[+%]|\.format\().*\bshell\s*=\s*True\b|\bexec(Sync)?\(\s*(`[^`]*\$\{|["'][^"']*["']\s*\+)"""), "a command is put together from text, so whoever controls the text runs commands"),
    (re.compile(r"""\.(execute|executemany|query|raw|\$queryRawUnsafe|exec)\(\s*(f["']{1,3}[^"']*\b(SELECT|INSERT|UPDATE|DELETE)\b.*\{|`[^`]*\b(SELECT|INSERT|UPDATE|DELETE)\b[^`]*\$\{|["'][^"']*\b(SELECT|INSERT|UPDATE|DELETE)\b[^"']*["']\s*(\+|%(?!\s*\()|\.format\())""", re.I), "a database query is put together from text. Pass the values as parameters"),
    (re.compile(r"\byaml\.(unsafe_)?load\((?!.*Loader)"), "`yaml.load` can run what stands in the file. `yaml.safe_load` can't"),
    (re.compile(r"""\.(inner|outer)HTML\s*\+?=\s*(`[^`]*\$\{|["'][^"']*["']\s*\+)|\bdocument\.write\(\s*(`[^`]*\$\{|["'][^"']*["']\s*\+)"""), "a page is put together from text, so whoever controls the text runs code in it"),
    (re.compile(r"""\bos\.(system|popen)\(\s*(f["']|["'][^"']*["']\s*[+%])|\bexec\.Command\(\s*"(ba)?sh",\s*"-c",\s*("[^"]*"\s*\+|fmt\.Sprintf)|\b(shell_exec|system|passthru|exec)\(\s*("[^"]*\$\w|["'][^"']*["']\s*\.\s*\$)|(?<![\w.])system\(?["'][^"']*#\{"""), "a command is put together from text, so whoever controls the text runs commands"),
    (re.compile(r"""\b(executeQuery|executeUpdate|prepareStatement|SqlCommand|Query|QueryRow|Exec|QueryContext|ExecContext|mysqli_query|where|find_by_sql)\((?:ctx,\s*)?\s*(\$"[^"]*\b(SELECT|INSERT|UPDATE|DELETE|WHERE)\b[^"]*\{|"[^"]*(#\{|=\s*'?\$\w)|"[^"]*\b(SELECT|INSERT|UPDATE|DELETE|FROM|WHERE)\b[^"]*"\s*(\+|\.\s*\$)|fmt\.Sprintf\(\s*["`][^"`]*\b(SELECT|INSERT|UPDATE|DELETE)\b)"""), "a database query is put together from text. Pass the values as parameters"),
    (re.compile(r"(?i)\b(md5|sha1)\b[\"')]*[.\w]*\(.{0,40}\b(pass(word|wd|phrase)?|pwd)\b|\b(pass(word|wd)|pwd)\w*\b.{0,40}\b(md5|sha1)\s*\("), "a password needs a slow hash like bcrypt, scrypt or argon2. This one is tried out in no time"),
    (re.compile(r"(?i)\b(token|secret|session_?id|nonce|otp|api_?key|reset_?code)\w*\s*[:=][^=].*\b(md5|sha1|sha256|hash|hexdigest|base64_encode|btoa)\b.*(\b(micro)?time\(|\bDate\.now\(|\bnow\(|\buniqid\(|\bTime\.now)"), "a secret made from the clock can be guessed"),
    (re.compile(r"\btempfile\.mktemp\("), "somebody else can take this name before you do. `tempfile.mkstemp` is made for it"),
    (re.compile(r"(?i)\b(token|secret|password|passwd|session_?id|nonce|otp|api_?key|salt)\w*\s*[:=].*(\bMath\.random\(|\brandom\.(choices?|randint|random|sample|getrandbits)\()"), "a secret from a random source that can be guessed"),
]
LEFTOVER = re.compile(r"^\s*(debugger;?|breakpoint\(\)|(import i?pdb; ?)?i?pdb\.set_trace\(\)|binding\.pry|dbg!\(.*\);?|dd\(.*\);)\s*$|\b(it|test|describe|context|suite)\.only\(")
FOCUS = re.compile(r"^\s*(fdescribe|fit)\(\s*['\"`]")
VERSIONS = re.compile(r"[-_. ]?(new|old|v\d+|backup|bak|copy|fixed|improved|enhanced|updated|final|refactored|orig(inal)?|temp|tmp|simple|better|\d)$", re.I)
USUAL = set("main init setup teardown handler render default index register config configure middleware loader action layout head links meta test tests start stop close open load save create update delete remove execute process parse format validate build clean reset clear apply handle forward upgrade downgrade "
            "getServerSideProps getStaticProps getStaticPaths generateMetadata generateStaticParams props state styles schema router routes logger client server app settings options context provider container wrapper".split())
ROUTES = re.compile(r"(^|/)(pages|app|routes|api|migrations|versions|commands|plugins|hooks|stories|scripts|bin|examples?)/|(^|/)(__init__|conftest|setup|manage|settings|urls|admin|apps|index|main)\.\w+$|\.(stories|config)\.\w+$|\.d\.ts$")
SAYS = re.compile(r"(assert|expect|should|raises|throws|fail|verify|check|validat|warns|snapshot|match|ensure|require|equal|toBe|waitFor|getBy|findBy)", re.I)
QUESTION = re.compile(r"_*(is|has|have|can|could|should|supports?|does|exists?|contains|matches|try)(?=[A-Z_]|$)|\w*[Ee]xists?$|\w*[Aa]vailable$|\w*_ok$")
WORD = r"[A-Za-z_$][\w$]*"
ASKS_FOR_TEXT = re.compile(r"\b(docs?|document\w*|readme|markdown|write-?up|report|guide|change-?log|notes?|plan|spec|summary|summari[sz]e|tutorial|adr|\w+\.mdx?)\b", re.I)


@lru_cache(maxsize=400)  # every check asks for the same files
def fresh(old, new):
    """The numbers of the lines that are new, and the lines that went away with the place where they were."""
    a, b, came, gone = old.lstrip("\ufeff").split("\n") if old else [], new.split("\n"), set(), []
    for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag != "equal":
            came |= set(range(j + 1, j2 + 1))
            gone += [(j + 1, x) for x in a[i:i2]]
    return came, gone


def parts(name):
    """The words in a name: fetchUserById, FETCH_USER → fetch, user, by, id."""
    return [x.lower() for x in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", name)]


@lru_cache(maxsize=400)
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
    if not name.endswith((".py", ".pyi")) and len(text) > 4000:
        text = "\n".join(x if len(x) < 4000 else "" for x in lines)  # a line like that was made by a program, and the patterns below would take minutes for it
    unquoted = blank(text, name, "s").split("\n") if code else lines
    out = []
    say = lambda kind, n, what: out.append(Point(kind, name, n, what))  # noqa: E731
    for n in sorted(came):
        row = lines[n - 1][:2000]
        if look.SECRETS.search(row) and not re.search(r"example|fake|dummy|xxxx", row, re.I):
            say("secret", n, "a real-looking key or password stands in the file")  # and what it is stays out of the note
        elif code and not test and key_like(lines, n):
            say("secret", n, "a real-looking key or password stands in the file")
        for wanted, places, why in rules:
            if places.search(name) and wanted.search(row):
                say("rule", n, f"`{look.clean(row, 80)}`: {why}")
        for files, off in QUIET:
            m = re.search(files, name, re.I) and (code or files != r".") and off.search(unquoted[n - 1][:2000])
            if m and test and re.search(r"type:\s*ignore\[|F811|\bas unknown\b|\bany\b", m.group()):
                continue  # a stand-in of another type, or a fixture that is brought in by name
            if m and m.group().startswith("||") and not CHECKS.search(" ".join(lines[n - 2 if n > 1 and row.lstrip().startswith("||") else n - 1:n])):
                continue  # what may fail there is no check
            if m and files == r"." and re.search(r"[\[(]|(noqa|nolint):", m.group()) and m.group() in old:
                continue  # this one check by its name, as the file did it before: so it's how things are done here
            if m and not (m.group().endswith("any") or "any" in m.group()) and not explained(beside(lines, n, m.end()), lines, n):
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
    cheat.lines(name, text, lines, bare, plain, came, test, say)
    if test or name.endswith(".rs"):  # Rust has its tests beside the code
        cheat.others(name, text, came, say)
    if not test:
        for step in (calls.answers, calls.guessed):
            step(name, text, "\n".join(bare), came, say)
        least.built_in(name, text, "\n".join(bare), came, say)
        least.one_by_one(name, text, "\n".join(plain), "\n".join(bare), came, say)
        calls.built(name, text, came, lambda kind, n, what: (kind, n) in {(p.kind, p.line) for p in out} or say(kind, n, what))
    calls.names(name, text, "\n".join(bare), came, say)
    if name.endswith((".py", ".pyi")):
        python(name, text, came, test, say)
    elif re.search(BRACES, name):
        braces(name, text, came, test, say)
    return out


def key_like(lines, n):
    """A text that looks made by chance, given to something that is called key, secret or token."""
    m = look.LIKE_KEY.search(lines[n - 1][:1000])
    if not m or not re.search(r"[a-z]", m[2]) or re.search(r"example|test|fake|dummy|sample|fixture|synthetic|change|your|xxx|1234567|abcdef|[/.]{1}\w+[/.]|^\d|^sha\d|^v\d|uuid|publi[cs]|anon|\bpk_|site_?key|storage|cookie|header|selector|colou?r", lines[n - 1], re.I):
        return False
    before = lines[n - 1][:m.start()]
    if not re.search(r"[=:(,?|]\s*$", before) or re.fullmatch(r"[a-z]+(?:[-_][a-z]+){2,}[-_]?\d*", m[2]):  # words with a few digits behind them were typed by somebody
        return False
    return len(set(m[2])) >= 10 and bool(look.KEY.search(before) or n > 1 and lines[n - 2].rstrip().endswith(("=", "(", "??", "||", ":")) and look.KEY.search(lines[n - 2]))


def beside(lines, n, at):
    """What stands behind this place. A remark that isn't closed yet goes on below."""
    rest, row = lines[n - 1][at:2000], lines[n - 1][:at]
    return rest if "*/" in rest or "/*" not in row.rpartition("*/")[2] else " ".join([rest, *lines[n:n + 4]]).partition("*/")[0]


def explained(rest, lines, n):
    """A reason stands beside it, or right above."""
    above = lines[n - 2].strip() if n > 1 else ""
    said = re.sub(r"\*/|-->", "", rest.partition("--")[2] or re.sub(r"^[\s\w/:,@-]*?(?=(//|#|:\s|\s-\s|\())", "", rest))
    return len(re.findall(r"[A-Za-z]{2,}", re.sub(r"(?<![\w-])@?[\w-]+/[\w/-]+|(?<![\w-])[a-z]+(-[a-z]+)+(?![\w-])", " ", said))) >= 3 or bool(re.match(r"(#|//|/\*|\*|--)\W*\w+\W+\w+\W+\w+", above)) and "disable" not in above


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
    said = re.sub(r"^(this|the) (function|method|class|test|line|loop) ", "", said, flags=re.I)
    if remark.startswith(("///", "/**", "#!", "//!")) or len(said) > 70 or re.search(r"[\d'\"`]", said) or REASON.search(said):
        return False
    about = next((x for x in bare[n:n + 2] if x.strip()), "")
    if not about or name.endswith(".go") and look.UNIT.match(about):
        return False
    spoken = [w.lower() for w in re.findall(r"[A-Za-z]+", said)]
    if not spoken or spoken[0].rstrip("s") not in VERBS and spoken[0] not in VERBS:
        return False
    stem = lambda w: re.sub(r"(ing|ed|es|s|e)$", "", w) if len(w) > 3 else w  # noqa: E731
    there = {stem(w) for x in re.findall(WORD, about) for w in (*parts(x), x.lower())}
    left = [w for w in spoken[1:] if w not in SMALL] or [w for w in spoken[1:] if w in ("error", "exception")]
    return bool(left) and all(stem(w) in there for w in left)


def python(name, text, came, test, say):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    if test:
        cheat.python(tree, came, say)
    remarks_ = look.words(text, name)[1]
    said = {n + i for n, x in remarks_ for i in range(x.count("\n") + 1)}
    abstract = {id(f) for c in ast.walk(tree) if isinstance(c, ast.ClassDef) for f in c.body}
    asks = {n for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and QUESTION.match(f.name) for n in range(f.lineno, f.end_lineno + 1)}
    functions = {f.name: f for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
    no_test = {id(x) for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) for x in ([f] if any("fixture" in ast.dump(d) for d in f.decorator_list) else []) + [x for y in f.body for x in ast.walk(y)]}  # what a test is given, and helpers inside of one
    for node in ast.walk(tree):
        lines = range(getattr(node, "lineno", 0), (getattr(node, "end_lineno", 0) or 0) + 1)
        if isinstance(node, ast.ExceptHandler) and came.intersection(lines):
            caught = {getattr(x, "id", getattr(x, "attr", "")) for x in (node.type.elts if isinstance(node.type, ast.Tuple) else [node.type])} if node.type else {"Exception"}
            if caught & {"Exception", "BaseException"} and all(map(quiet, node.body)) and not (node.lineno in asks and yes_or_no(node.body[-1])) and not said.intersection(lines) and not any(f.lineno <= node.lineno <= f.end_lineno and ADMITS.search(ast.get_docstring(f) or "") for f in functions.values()):
                say("swallowed", node.lineno, "every error is caught here, and nobody hears of it")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.lineno in came:
            if test and node.name.startswith("test") and id(node) not in no_test and not checks(node, functions) and not cheat.CALMLY.search(node.name) and not any(n in lines and cheat.NO_ERROR.search(x) for n, x in remarks_):
                say("no check", node.lineno, f"`{node.name}` checks no result, so it only fails if something crashes")
            body = [x for x in node.body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
            if not test and id(node) not in abstract and not node.decorator_list and len(body) == 1 and isinstance(body[0], ast.Raise) and "NotImplemented" in ast.dump(body[0]) and not (getattr(body[0].exc, "args", None) and not re.search(r"implement|todo|yet|later|stub", ast.dump(body[0].exc.args[0]), re.I)):  # with a reason it says what can't be done here
                say("placeholder", node.lineno, f"`{node.name}` isn't written yet")
        elif isinstance(node, ast.Assert) and node.lineno in came and (
                isinstance(node.test, ast.Constant) and node.test.value and not isinstance(node.test.value, str)
                or isinstance(node.test, ast.Compare) and len(node.test.ops) == 1 and isinstance(node.test.ops[0], (ast.Eq, ast.Is)) and ast.dump(node.test.left) == ast.dump(node.test.comparators[0]) and not any(isinstance(x, ast.Call) or isinstance(x, ast.Attribute) and isinstance(node.test.ops[0], ast.Is) for x in ast.walk(node.test))):  # `x.client is x.client`: a property may make a new one each time
            say("no check", node.lineno, "this check is always true")


# JavaScript can't say which error it means. Where nothing but this is called there is only one: what was given can't be read, or the browser keeps nothing
ONE_FAULT = re.compile(r"JSON\.parse|new (URL|RegExp|Intl\.\w+)|decodeURI(Component)?|(window\.|globalThis\.)?((local|session)Storage\.\w+|matchMedia)|\w*[sS]torage\.(get|set|remove)Item")
HARMLESS = re.compile(r"if|Boolean|Number|String|JSON\.stringify|Array\.isArray|[\w$.]+\.trim")
# What comes back is a message, or the function says above its head what comes back when it fails. Then the caller knows
TELLS = re.compile(r"\w\s+\w|unknown|error|fail|invalid|unavailable", re.I)
ADMITS = re.compile(r"\b(null|undefined|none|nothing|false|empty|defaults?|unknown)\b[^.]{0,60}\b(when|if|where|for|on)\b[^.]{0,80}(\b(ca|could)(n't|nnot|n not| not)\b(?! be found)|fail|error|invalid|malformed|unreadable|unavailable|blocked|broken)", re.I)
FALLBACK = re.compile(r"[A-Z_\d]*(DEFAULT|FALLBACK|EMPTY|INITIAL)[A-Z_\d]*|(default|fallback|empty|initial)(_?[A-Za-z]\w*)?")


def yes_or_no(node):
    """Whoever asks `is_open()` gets an answer here, and no fault is hidden."""
    return isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, bool)


def quiet(node):
    """Nothing happens here, or a fixed answer goes back as if all were well."""
    if isinstance(node, (ast.Pass, ast.Continue, ast.Break)) or isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return True
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and getattr(node.value.func, "attr", "") == "debug":
        return True  # nobody has this switched on where it matters
    value = node.value if isinstance(node, ast.Return) else False
    return isinstance(value, ast.Name) and bool(FALLBACK.fullmatch(value.id)) or value is None or isinstance(value, ast.Constant) and not (isinstance(value.value, str) and TELLS.search(value.value)) or isinstance(value, (ast.List, ast.Tuple, ast.Set)) and not value.elts or isinstance(value, ast.Dict) and not value.keys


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


def reasoned(text, code, plain, at):
    """A remark at the end of this line gives the reason, unless it stands behind another statement. Whether it is a good one, no program can tell. Not one inside a string."""
    stop = text.find("\n", at)
    stop = min(stop if stop >= 0 else len(text), at + 2000)
    for m in re.finditer(r"//.*|/\*.*?(\*/|$)", plain[at:stop]):
        said, between = text[at + m.start():at + m.end()], code[at:at + m.start()]
        while between != (shorter := re.sub(r"\([^()]*\)|\[[^\[\]]*\]|\{[^{}]*\}", "", between)):  # what stands in brackets belongs to the statement
            between = shorter
        if re.search(r";\s*[^\s;)\]}]", between) or code[at - 1] == "}" and re.match(r"\s*(?!finally\b)\w", between):
            return False
        foreign = len(re.findall(r"[^\W\d_a-zA-Z]", said)) >= 4  # other languages, some of which have no spaces between their words
        if foreign or explained(said.replace("--", " "), [], 0) and not re.fullmatch(r"\W*end\b(?!\W+users?\b)(\W+\w+){0,4}\W*", said, re.I):
            return True
    return False


def told_above(lines, n):
    """The remark that ends right above this line, as one text."""
    first = n - 1
    while first and re.match(r"\s*(//|/?\*)", lines[first - 1]):
        first -= 1
    return " ".join(re.sub(r"^\W+", "", x) for x in lines[first:n - 1])


def braces(name, text, came, test, say):
    code, line, plain, lines = blank(text, name), look.rows(text), blank(text, name, "s"), text.split("\n")
    units = look.units(text) if re.search(r"\bcatch\b", code) else []
    excused = lambda n: len(said := told_above(lines, n)) > 20 and bool(REASON.search(said) or re.search(r"fail|error", said, re.I))  # noqa: E731
    inside = lambda a, b: came.intersection(range(line(a), line(b) + 1)) and not re.search(r"//|/\*", text[a:b])  # noqa: E731
    for m in re.finditer(r"\bcatch\s*(\([^(){}]*\)\s*)?\{\s*(return\b\s*(null|undefined|false|true|nil|-?\d+|\[\s*\]|\{\s*\}|[A-Z_\d]*(DEFAULT|FALLBACK|EMPTY|INITIAL)[A-Z_\d]*|(default|fallback|empty|initial)([A-Z]\w*)?)?\s*;?|continue;?)?\s*\}", code):
        asks = re.search(r"\b(true|false)\b", m.group()) and any(QUESTION.match(x) for x in re.findall(r"(?:function|const|let|bool\w*|func|fun|def|async|static|public|private)\s+([\w$]+)", code[max(0, m.start() - 600):m.start()])[-2:])
        tried = re.search(r"\btry\s*\{((?:[^{}]|\{[^{}]*\})*)\}\s*$", code[max(0, m.start() - 2000):m.start()])
        told = tried and "false" in m.group() and re.search(r"\breturn true;?\s*$", tried[1])  # whoever called it hears that it failed
        called = re.findall(r"(?<![\w$.])((?:new\s+)?[\w$]+(?:\??\.[\w$]+)*)\s*\(", re.sub(r"([sS]torage\.\w+\(\s*)[\w$]+\(", r"\1(", tried[1])) if tried else ()  # what only makes the key of a place can't fail
        one = any(map(ONE_FAULT.fullmatch, called)) and all(ONE_FAULT.fullmatch(x) or HARMLESS.fullmatch(x) for x in called)
        if inside(m.start(), m.end()) and not asks and not told and not one and not reasoned(text, code, plain, m.end()):
            message = re.search(r"return\s*([\"'`])(.*?)\1", text[m.start():m.end()])
            n = line(m.start())
            head = max((a for _, a, b in units if a <= n <= b), default=0)
            if message and TELLS.search(message[2]) or head and ADMITS.search(told_above(lines, head)) or tried and excused(line(m.start() - len(tried[0]))):
                continue
            say("swallowed", line(m.start()), "every error is caught here, and nobody hears of it")
    for m in re.finditer(r"\.catch\(\s*(?:\(?\w*\)?\s*=>\s*(?:\{\s*(?:return\b[^;{}]{0,12};?)?\s*\}|null|undefined|false|\[\s*\]|\(\{\s*\}\)|\"\"|(?:[A-Z_\d]*(?:DEFAULT|FALLBACK|EMPTY|INITIAL)[A-Z_\d]*|(?:default|fallback|empty|initial)(?:[A-Z]\w*)?))|noop)\s*\)", code):
        unread = code[:m.start()].endswith(".json()") and not re.search(r"\[|false", m.group()) and re.search(r"\.(ok|status)\b", code[max(0, m.start() - 800):m.end() + 800])  # the status says what went wrong, and there is no more to read
        told = "false" in m.group() and re.search(r"=>\s*true\s*\)\s*$", code[max(0, m.start() - 200):m.start()])
        kept = re.search(r"[\w$\]]\s*$", text[max(0, m.start() - 200):m.start()])  # a promise that somebody else holds too, as where one waits for the one before
        given = re.search(r"\b(?:const|let|var)\s+([\w$]+)\s*(?::[^=;]+)?=(?![=>])[^;]*$", code[max(0, m.start() - 600):m.start()])
        asked = given and re.match(rf"\s*;?\s*if\s*\(\s*(!\s*{re.escape(given[1])}\b|{re.escape(given[1])}\s*={{2,3}})", code[m.end():m.end() + 300])  # the very next line asks whether it failed
        if inside(m.start(), m.end()) and not unread and not told and not kept and not asked and not reasoned(text, code, plain, m.end()) and not excused(line(m.start())):
            say("swallowed", line(m.start()), "the error of this promise is dropped, and nobody hears of it")
    if test and re.search(SCRIPTS, name):
        cheat.scripts(name, text, came, say)
        for m in re.finditer(r"(?<![\w.$])(?:it|test)\(", code):
            stop = end(code, m.end() - 1)
            if line(m.start()) in came and re.search(r"=>|\bfunction\b", code[m.start():stop]) and not SAYS.search(code[m.start():stop]) and not re.search(r"\bt\.\w+\(|\bdone\(", code[m.start():stop]) and not cheat.CALMLY.search(text[m.start():text.find("\n", m.start())]):
                say("no check", line(m.start()), "this test checks no result, so it only fails if something crashes")
        for m in re.finditer(r"\bexpect\(\s*(true|false|1|0)\s*\)\s*\.\s*(toBe|toEqual|toStrictEqual)\(\s*\1\s*\)|\bexpect\(\s*true\s*\)\s*\.\s*toBeTruthy\(|\bassert(\.ok|\.equal)?\(\s*true\s*(,\s*true\s*)?\)", code):
            if line(m.start()) in came:
                say("no check", line(m.start()), "this check is always true")


# ---------------------------------------------------------------- the whole change


Head = namedtuple("Head", "name line needs shown")


def heads(name, text):
    """The functions at the top level of a file: name, line, how many values they can't do without, and whether others can see them."""
    code, out, line = blank(text, name), [], look.rows(text)
    every = "module.exports" in code or "exports." in code
    sent = {w for m in re.finditer(r"\bexport\s*(?:default\s+([\w$]+)|\{([^}]*))", code) for w in re.findall(WORD, m[1] or m[2] or "")}
    for m in look.UNIT.finditer(code):
        if m[1] or re.search(r"\bclass\b", m.group()):
            continue
        at = code.find("(", code.find("=", m.end(3)) if m[3] else m.end(2))
        if m[3] and re.search(r"[\w$] ?=>$", m.group()):
            needs = 1  # x => x + 1
        elif m[2] and not re.fullmatch(r"\s*(<.*>|\[.*\])?\s*", code[m.end(2):at] if at >= 0 else "-", re.S):
            needs = 0  # Ruby writes no brackets where there is nothing in them
        else:
            needs = sum(not re.search(r"=|\?|^\s*(\*|\.\.\.|/|this\b)", x) for x in pieces(code[at + 1:end(code, at)], "<>"))
        out.append(Head(m[2] or m[3], line(m.start()), needs, "export" in m.group() or every or (m[2] or m[3]) in sent))
    return out


def pieces(text, more=""):
    """What stands between the commas of a list. Those inside of brackets separate something else. more: signs that are brackets here too"""
    out, begun, deep, flat = [], 0, 0, re.sub(r"[=-]>", "  ", text) + ","
    for m in re.finditer(r"[,(\[{}\])<>]", flat):
        deep += (m[0] in "([{" + more[:1]) - (m[0] in ")]}" + more[1:])
        if m[0] == "," and deep <= 0 or m.end() == len(flat):
            out.append(flat[begun:m.start()])
            begun, deep = m.end(), 0
    return [x for x in out if x.strip()]


def family(name):
    end_ = Path(name).suffix.lower()
    return next((ends for ends in (look.PYTHON, look.SCRIPT) if end_ in ends), {end_})


def grep(repo, *words):
    """The lines in which one of these words stands: (file, line, text). git looks, also into files it doesn't know yet."""
    if not words:
        return []
    either = "|".join(re.sub(r"([^\w/@ -])", r"\\\1", w) for w in words)
    return ask(repo, (["-P"], rf"(?<!\w)({either})(?!\w)"), (["-E", "-w"], f"({either})"))  # asked for each word on its own, git takes minutes where lines are very long. Not every git knows -P


def ask(repo, *ways):
    """What git finds in the first of these ways that it knows."""
    for how, wanted in ways:
        try:
            done = subprocess.run([*repo.start, "grep", "--untracked", "-I", "-n", "-z", *how, "-f", "-", "--", ":(top)"], input=wanted.encode(), capture_output=True, cwd=str(repo.root), env=repo.env, timeout=20)
        except subprocess.TimeoutExpired:  # then what it would have shown is left out, and the rest is still said
            return []
        if done.returncode < 2:
            break
    rows = (x.split("\0", 2) for x in done.stdout.decode("utf-8", "replace").split("\n") if x.count("\0") >= 2)
    return [(f, int(n), t[:1000]) for f, n, t in rows if not look.MADE.search(f) and not f.startswith(".watchdawg/")]


def twins(repo, name, text, old, new=None):
    """New functions whose name the project has already, somewhere else."""
    came, before = fresh(old, text)[0] if new is None else new, {h.name for h in heads(name, old)}
    if TESTS.search(name) or ROUTES.search(name):
        return []
    mine = [h for h in heads(name, text) if h.line in came and h.name not in before and len(h.name) >= 5 and h.name not in USUAL and not h.name.startswith("__")]
    there = homes(repo, {h.name: name for h in mine})
    return [Point("exists", name, h.line, f"there is a `{h.name}` already, at {look.shown(there[h.name][0][0])}:{there[h.name][0][1]}") for h in mine if h.name in there] + [
        Point("exists", name, h.line, f"`{h.name}` comes with `{package}`, which this project has") for h, package in least.packaged(repo, name, text, mine) if h.name not in there]


ALL = weakref.WeakKeyDictionary()  # {project: all its functions}, from the second question on


def defined(repo, wanted):
    """{name: [(file, line)]} for the functions at the top level, those of these names at least. At the end of a turn each new file asks, and git would read the whole project for each."""
    if ALL.get(repo) is not None:
        return ALL[repo]
    again, found = repo in ALL, {}
    for f, n, t in ask(repo, (["-E"], "^(export|default|public|private|protected|static|async|override|final|pub|def|function|func|fn|class|const|let|var)[ (*]")) if again else grep(repo, *wanted):
        for m in look.UNIT.finditer(t):
            if not m[1]:
                found.setdefault(m[2] or m[3], []).append((f, n))
    ALL[repo] = found if again else None
    return found


def homes(repo, wanted):
    """{name: [(file, line)]} for functions that the project has already. wanted: {name: the file in which a new one of that name is to stand}"""
    found, out = defined(repo, wanted) if wanted else {}, {}
    for w, name in wanted.items():
        there = [(f, n) for f, n in found.get(w, ()) if f != name and Path(f).suffix.lower() in family(name) and not TESTS.search(f) and not ROUTES.search(f)]
        if there and len({f for f, _ in there}) < 3:  # in three files and more it's a habit of the project
            out[w] = there
    return out


def change(repo, files, request, project=None):
    """What only the whole change shows. files: {name: (old text, new text)}, None where there is no file."""
    out, code = [], {n: x for n, x in files.items() if Path(n).suffix.lower() in look.CODE and not look.MADE.search(n)}
    say = lambda *x: out.append(Point(*x))  # noqa: E731
    asked = " ".join(parts(request)) if request else ""
    named = lambda word: any(len(w) > 3 and w in asked for w in parts(word))  # noqa: E731
    # definitions that went away, or that nobody uses
    was, now = ({n: heads(n, x[i] or "") for n, x in code.items()} for i in (0, 1))
    still = {h.name for rows in now.values() for h in rows}
    gone = {h.name: n for n, rows in was.items() for h in rows if h.name not in still and len(h.name) > 3 and h.name not in USUAL and not calls.brought(n, code[n][1] or "", h.name)[0]}
    new = {h.name: (n, h) for n, rows in now.items() if not TESTS.search(n) and not ROUTES.search(n) for h in rows
           if h.name not in {b.name for y in was.values() for b in y} and h.name not in USUAL and not re.match(r"test|__|on[A-Z]|use[A-Z]|[A-Z]", h.name) and h.line in fresh(code[n][0] or "", code[n][1] or "")[0]}
    uses = {}
    for f, n, t in grep(repo, *{*gone, *new}):
        for w in re.findall(WORD, t):
            if w in gone or w in new:
                uses.setdefault(w, []).append((f, n, t))
    texts = {}
    unsaid = lambda text: re.sub(r"(?<![fF])(\"{3}|'{3})[\s\S]*?\1", lambda m: "\n" * m.group().count("\n"), text)  # noqa: E731 # without what the code says about itself. What an f-string does is code
    real = lambda f, n, w: re.search(rf"(?<![\w$]){re.escape(w)}(?![\w$])", "".join(texts.setdefault(f, (unsaid(blank(read(repo, f), f, "c")) if f.endswith(".py") else blank(read(repo, f), f)).split("\n"))[n - 1:n]))  # noqa: E731 # in the code, not in a comment. git finds the word in a file that is too large to be read here too
    for w, n in gone.items():
        near = [(f, k, t) for f, k, t in uses.get(w, []) if Path(f).suffix.lower() in family(n) and real(f, k, w) and re.search(rf"^\s*(from|import)\b.*(?<![\w$]){re.escape(w)}(?![\w$])|(?<![\w$.]){re.escape(w)}\(", t)]
        # in the file where it stood, something else may have its name now: what is brought in, a value, what a function is given
        ours = {f: calls.knows(f, read(repo, f), n, w, True) and not (f == n and re.search(rf"(?<![\w$.]){re.escape(w)}(?![\w$])(?!\s*\()", blank(read(repo, f), f))) for f in {f for f, _, _ in near}}
        near = [x for x in near if ours[x[0]]]
        if near and not any(any((m[2] or m[3]) == w for m in look.UNIT.finditer(t)) for _, _, t in uses[w]):
            say("still used", near[0][0], near[0][1], f"`{w}` is gone from {look.shown(n)}, and it's still used here" + others(near))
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
    hidden(repo, code, say)
    alike(repo, code, was, now, say)
    calls.dropped(repo, code, say)
    calls.fewer(repo, code, say)
    calls.folded(repo, code, say)
    calls.formula(repo, code, say)
    weaker(files, request, say)
    cheat.special(repo, files, say)
    cheat.known(files, say)
    cheat.loosened(files, request, say)
    extra(repo, files, request, say)
    return out


def hidden(repo, code, say):
    """New methods that only their own class can call, and that it doesn't."""
    own = re.compile(r"(?m)^[ \t]+(?:async )?def (_[a-z]\w*)\(|^[ \t]+private (?:static |async |final |readonly |function )*(?:[\w<>\[\],.?]+ )?(\w+)\([^)\n]*\)[^;\n]*\{")
    for n, (old, text) in code.items():
        if not text or TESTS.search(n):
            continue
        plain, line, came, rows = blank(text, n, "c"), look.rows(text), fresh(old or "", text)[0], text.split("\n")
        for m in own.finditer(plain):
            w, at = m[1] or m[2], line(m.start(m.lastindex))
            if at in came and len(re.findall(rf"(?<![\w$]){re.escape(w)}(?![\w$])", text)) == 1 and not rows[max(0, at - 2)].strip().startswith(("@", "#[", "[")) and w != Path(n).stem and not (m[1] and len(grep(repo, w)) != 1):
                say("unused", n, at, f"nothing uses `{w}`")


MAKES = set("make build create generate get to compute calculate calc format render produce convert turn into as from derive".split())


def alike(repo, code, was, now, say):
    """A new helper beside one that sounds the same: make_slug and slugify."""
    core = lambda w: tuple(sorted(x for x in (re.sub(r"(ify|ize|ise|ifier|s)$", "", y) for y in parts(w)) if x not in MAKES and len(x) > 2))  # noqa: E731
    mine = {}
    for n, rows in now.items():
        if not TESTS.search(n) and not ROUTES.search(n):
            for h in rows:
                if h.name not in {b.name for b in was[n]} and h.needs == 1 and len(core(h.name)) == 1 and len(core(h.name)[0]) >= 4 and (set(parts(h.name)) & MAKES or re.search(r"if(y|ier)$|i[zs]e$", h.name)):
                    mine.setdefault(core(h.name), (n, h))
    if not mine:
        return
    names = [f for f in repo.git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0") if Path(f).suffix.lower() in look.CODE and not TESTS.search(f) and not look.MADE.search(f) and not ROUTES.search(f)]
    for f in names[:3000]:
        text = read(repo, f)
        for what, (n, h) in list(mine.items()):
            if f != n and f not in code and Path(f).suffix.lower() in family(n) and what[0] in text.lower():
                there = next((x for x in heads(f, text) if core(x.name) == what and x.needs == 1 and x.name != h.name and (set(parts(x.name)) & MAKES or re.search(r"if(y|ier)$|i[zs]e$", x.name))), None)
                if there:
                    say("exists", n, h.line, f"there is a `{there.name}` already, at {look.shown(f)}:{there.line}, and it sounds as if it did the same")
                    del mine[what]


def bar(name, old, text, request):
    """A settings file was edited: does it ask for less than before?"""
    out = []
    if old and Path(name).suffix.lower() not in look.CODE:
        cheat.loosened({name: (old, text)}, request, lambda *x: out.append(Point(*x)))
    return out


def others(near):
    places = sorted({f"{look.shown(f)}:{n}" for f, n, _ in near[1:]})
    return f", and at {', '.join(places[:3])}" + (f" and {len(places) - 3} more" if len(places) > 3 else "") if places else ""


def read(repo, name):
    file = repo.root / name
    try:
        return file.read_text("utf-8-sig", "replace") if file.is_file() and not file.is_symlink() and file.stat().st_size < 1_000_000 else ""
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


CHECK = re.compile(r"\b(assert\w*!?|expect|should|raises|XCTAssert\w*)\b|\bt\.(Error|Fatal)f?\(", re.I)
FAINT = re.compile(r"assert(IsNotNone|IsNone|True|NotNull|NotNil|NotEmpty|IsInstance)\b|Assert\.(NotNull|NotEmpty|True|IsNotNull|IsTrue)\b|to(BeDefined|BeTruthy|BeFalsy|NotBeNull)\(|not\.to(BeNull|BeUndefined|Throw)\(|\bis not None\s*$|\bbe_(truthy|present)\b|not_to be_nil|\bis_(ok|some)\(\)|\btoHaveBeenCalled\(\)|^\s*assert [\w.()]*[\w)]\s*$|toBeGreaterThan(OrEqual)?\(0\)|assertGreater(Equal)?\(.*, 0\)|\bassert .*(>|>=|!=) 0\s*$|assert .* in \(|toEqual\(expect\.any", re.I)


def split_(row):
    """A check in two parts: what is asked, and what is expected."""
    flat = "".join(row.split()).rstrip(";,")
    for wanted in (r"^expect\((.*)\)\.(?:not\.)?to\w*\((.*)\)$", r"^expect\((.*)\)\.toeq\(?(.*?)\)?$", r"^assert(.*?)==(.*)$", r"^(?:self\.)?assertEquals?\((.*),([^,]*)\)$", r"^(?:Assert\.\w+|\$this->\w+|assert\w*!?)\(((?:\"[^\"]*\"|[^,]*)),(.*)\)$"):
        m = re.match(wanted, flat)
        if m:
            return (m[2], m[1]) if wanted.startswith("^(?:Assert") else (m[1], m[2])
    return None


def statement(rows, i):
    """The line i, and those below it until its brackets are closed."""
    out = ""
    for row in rows[i - 1:i + 15]:
        out += row.strip()
        if sum(bool(re.match(r"[(\[{]", x)) - bool(re.match(r"[)\]}]", x)) for x in re.findall(r"\"[^\"]*\"|'[^']*'|[()\[\]{}]", out)) <= 0:
            break
    return re.sub(r",(?=[)\]}])", "", out)


def weaker(files, request, say):
    """Tests that were there before and check less now, or expect something else, while the code changed too.

    A test that asks something else now, or that went away with the code it was about, is what a change of the code brings with it."""
    alone = not any(not TESTS.search(n) and Path(n).suffix.lower() in look.CODE for n in files)  # then a new answer may be the right one, but a weaker question isn't
    flat, asked = lambda x: "".join(x.split()), (request or "").lower()  # noqa: E731
    # a check that only moved is still there, and one in which only a name is another one still checks the same
    shape = lambda x: flat(re.sub(r"""(["'`]).*?\1|\b(?!assert|expect|should|raises|(?-i:to[A-Z])|not\b|is\b|in\b|true\b|false\b|null\b|none\b|undefined\b)[A-Za-z_]\w*""", lambda m: m.group() if m[1] else "w", x, flags=re.I))  # noqa: E731
    is_check = lambda x: CHECK.search(x) and not re.match(r"\s*(#(?!\[)|//|\*|import|from|use |using )", x)  # noqa: E731
    fresh_ = [(x, statement(rows, i)) for n, (old, text) in files.items() if TESTS.search(n) for k, rows in [(fresh(old or "", text or "")[0], (text or "").split("\n"))] for i, x in enumerate(rows, 1) if i in k and is_check(x)]
    every, now = {shape(x) for both in fresh_ for x in both}, dict(filter(None, (split_(x) for _, x in fresh_)))
    wholly = "|".join(re.escape(x) for x in now if x.isidentifier())  # `order == [...]` asks for all of it, so it's no less than `order[0] == ...`
    source = "\n".join(blank(text, n) for n, (_, text) in files.items() if text and not TESTS.search(n) and Path(n).suffix.lower() in look.CODE)
    before = "\n".join(blank(old, n) for n, (old, _) in files.items() if old and not TESTS.search(n) and Path(n).suffix.lower() in look.CODE)
    set_ = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", asked)) & set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", source)) - set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", before))  # numbers that the user asked for, and the code has now
    went = {h for h in re.findall(WORD, before) if len(h) > 3} - set(re.findall(WORD, source))
    for n, (old, text) in files.items():
        if not old or not TESTS.search(n) or Path(n).suffix.lower() not in look.CODE:
            continue
        came, away = fresh(old, text) if text else (set(), list(enumerate(old.split("\n"), 1)))
        lost = [(k, x) for k, x in away if is_check(x) and shape(x) not in every and not went & set(re.findall(WORD, x)) and not (wholly and re.match(rf"(assert|expect\()({wholly})[\[.]", flat(x)))]
        rows = (text or "").split("\n")
        strong = lambda many: sum(not FAINT.search(x) for x in many)  # noqa: E731
        new = [rows[i - 1] for i in sorted(came) if is_check(rows[i - 1])]
        if not text and lost and not alone and any(x in source for x in re.findall(r"[a-z]\w{5,}", " ".join(x for _, x in lost))):
            say("tests changed", n, lost[0][0], f"{len(lost)} check{'s' * (len(lost) > 1)} went away with this file, and the code that they were about is still there")
        elif lost and text and strong(x for _, x in lost) > strong(new):
            say("tests changed", n, lost[0][0], f"{strong(x for _, x in lost)} check{'s' * (len(lost) > 1)} gave way to {strong(new) or 'none'} that say{'s' * (strong(new) < 2)} as much, like `{look.clean(lost[0][1], 80)}`")
        elif not alone:
            for k, x in lost:
                both = split_(x)
                other = both and now.get(both[0])
                veil = both and "(" in both[0] and next((w for w in ("abs", "bool", "len", "type", "Math.abs", "Boolean", "typeof") if f"{w}({both[0]})" in now), "")
                if veil:
                    say("tests changed", n, k, f"the check looks at less now: only at `{veil}(…)` of what it looked at before")
                    break
                at = next((i for i in sorted(came) if both and other and split_(statement(rows, i)) == (both[0], other)), 0)
                before_ = [rows[i - 1] for i in range(max(1, at - 6), at) if i in came and re.search(r"\w", rows[i - 1]) and not is_check(rows[i - 1]) and not re.match(r"\s*(#|//|\*|(async )?def |(it|test)\()", rows[i - 1])]
                fixed = both and "(" in both[0] and not re.search(r"\([^()]*(?<![\w.])[a-z_]\w*(?![\w(])", re.sub(r"\"[^\"]*\"|'[^']*'", "", both[0]))  # `total([5, 5])` is the same question wherever it stands. What `total(cart)` asks depends on the lines above
                same = both and not re.fullmatch(r"(\w+\.)*[A-Z][A-Z\d_]+", both[0]) and not re.search(r"[(\[{]$", both[1]) and (fixed or at and not before_)  # a constant that a test repeats changes in both places
                if other is not None and same and other != both[1] and not set_ and not meant(both[1], other, asked):
                    say("tests changed", n, k, f"the same question has another answer now: `{look.clean(x, 80)}` was here before")
                    break
        for k in sorted(came) if text else ():
            if re.search(r"\b(it|test|describe)\.(skip|todo)\(|\bx(it|describe|test)\(|@?pytest\.(mark\.)?(skip|xfail)\b(?!if)|@unittest\.skip\b|\bt\.Skip\(|#\[ignore\]|@(Disabled|Ignore)\b|\bSkip\s*=\s*\"|\bmarkTestSkipped\(", rows[k - 1]) and re.sub(r"\W", "", rows[k - 1]) not in re.sub(r"\W", "", old) and not (re.search(r"\b(pytest\.skip|t\.Skip|markTestSkipped)\(", rows[k - 1]) and re.match(r"\s*(\}\s*)?(if|elif|except|catch)\b(?! \(?true\b)", rows[k - 2], re.I)):  # under a condition, as with skipif
                say("tests changed", n, k, "a test is skipped now")


def meant(was, now, asked):
    """The new expectation holds the old one and says more, or the request itself names what became different."""
    a, b = (re.findall(r"\d+|[^\W\d]+", x.lower()) for x in (was, now))
    new = [w for w in b if w not in a]
    left = iter(b)
    return bool(new) and (any(w in re.findall(r"\d+|[^\W\d]+", asked) for w in new) or len(was.strip("'\"`")) > 3 and (was.strip("'\"`)") in now or was[:1] in "{[(" and all(w in left for w in a)))  # all of the old list or table, in its order, and something more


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
            elif request and re.search(r"(^|/)((docker-)?compose[^/]*\.ya?ml|Makefile|justfile|Procfile|Vagrantfile|Dockerfile)$", n) and not re.search(r"compose|container|docker-compose|services?\b|locally" if "compose" in n else re.escape(stem.lower()) + "|docker|deploy|build", request.lower()):
                say("file", n, 1, "a new file that the request doesn't mention")
            elif kind in (".md", ".mdx") and request and not ASKS_FOR_TEXT.search(request) and not re.search(r"(^|/)(\.\w[^/]*|skills|commands|agents|prompts|content|posts|adr|decisions)/|(^|/)[\w.-]*(evals?|fixtures?|tests?|examples?|testdata)[\w.-]*/", n):
                say("file", n, 1, "a new document that the request doesn't mention")
        if text is not None:
            for package in added(n, old or "", text):
                near = popular.close(package, n)
                if near:
                    say("lookalike", n, line_of(text, package), f"`{package}` is almost `{near}`, but it isn't")
                elif request and old is not None and package.lower() not in request.lower():
                    used = grep(repo, package) if kind == ".json" else ()
                    idle = kind == ".json" and not any(Path(f).suffix.lower() in look.CODE or re.search(r"config|rc$", f) for f, _, _ in used)
                    say("package", n, line_of(text, package), f"`{package}` is new, and the request doesn't name it" + (". Nothing uses it either" if idle else ""))


def line_of(text, word):
    return next((n for n, x in enumerate(text.split("\n"), 1) if word in x), 1)


def added(name, old, text):
    """Packages that a list of dependencies has now and hadn't before."""
    if name.endswith("package.json"):
        lists = [{k for part in facts.DEPS for k in facts.table(facts.package(x), part)} for x in (old, text)]
    elif re.search(r"(^|/)requirements[^/]*\.(txt|in)$", name):
        lists = [set(re.findall(r"(?m)^([A-Za-z][\w.-]*)", x)) for x in (old, text)]
    elif name.endswith("pyproject.toml"):
        lists = [{y for part in re.findall(r"(?ms)^dependencies\s*=\s*\[(.*?)\][ \t]*$|^\[(?:project\.optional-dependencies|dependency-groups)\]\n(.*?)(?=^\[|\Z)", x) for y in re.findall(r"""["']([A-Za-z][\w.-]*)\s*(?:\[[^\]]*\])?\s*(?:[<>=~!;@][^"']*)?["']""", "".join(part))}
                 | {y for part in re.findall(r"(?ms)^\[tool\.poetry\.(?:[\w.-]+\.)?(?:dev-)?dependencies\]\n(.*?)(?=^\[|\Z)", x) for y in re.findall(r"(?m)^([\w.-]+)\s*=", part) if y != "python"} for x in (old, text)]
    elif name.endswith("Cargo.toml"):
        lists = [{y for part in re.findall(r"(?ms)^\[(?:[\w.'\"()]+\.)?(?:dev-|build-)?dependencies\]\n(.*?)(?=^\[|\Z)", x) for y in re.findall(r"(?m)^([\w-]+)\s*=", part)} for x in (old, text)]
    elif name.endswith("go.mod"):
        lists = [set(re.findall(r"(?m)^(?:require )?\s*([\w-]+\.[\w./-]+) v\S+(?!.*// indirect)", x)) for x in (old, text)]
    elif re.search(r"(^|/)Gemfile$", name):
        lists = [set(re.findall(r"""(?m)^\s*gem ["']([\w-]+)""", x)) for x in (old, text)]
    elif name.endswith("pom.xml"):
        lists = [set(re.findall(r"<dependency>(?:(?!</dependency>)[\s\S])*?<artifactId>\s*([\w.-]+)", x)) for x in (old, text)]
    elif re.search(r"\.gradle(\.kts)?$", name):
        lists = [set(re.findall(r"""(?m)^\s*(?:api|\w*[iI]mplementation|compileOnly|runtimeOnly|kapt|ksp)\s*\(?\s*["'][\w.-]+:([\w.-]+)""", x)) for x in (old, text)]
    elif re.search(r"\.(cs|fs|vb)proj$|(^|/)Directory\.Packages\.props$", name):
        lists = [set(re.findall(r"""<Package(?:Reference|Version)\s[^>]*?Include=["']([\w.-]+)""", x)) for x in (old, text)]
    elif name.endswith("composer.json"):
        lists = [{k for part in ("require", "require-dev") for k in facts.table(facts.package(x), part)} for x in (old, text)]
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
