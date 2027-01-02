"""New code that could be less: the database asked once for each thing in a loop, and functions that the language or an installed package has already.

Python's standard library, nothing else, and no model. These are offers to whoever writes the code. So it names only what is there in every version that is still in use, and where the
body looks like that thing too. Whether the two really do the same, whoever writes the code has to see."""

import ast
import itertools
import re
from pathlib import PurePosixPath

import look

APART = re.compile(r"(^|/)(migrations?|seeds?|seeders?|scripts|bin|fixtures|alembic|examples?)/|(^|/)(seed|migrate)[^/]*$", re.I)  # here things run once, and nobody waits
IN_PARTS = re.compile(r"(?-i:(?<![a-zA-Z])page|Page|(?<![a-zA-Z])tables?\b|Tables?\b)|offset|cursor|batch|chunk|attempt|retr(y|ies)|(?-i:(?<![a-zA-Z])tries|(?<=[a-z])Tries)|shard|statement|migration|sql|quer(y|ies)|tenant|schema", re.I)  # such a loop does already what it's told to do, or can't do it at once
ANSWERS = set("first one one_or_none all scalar scalar_one scalar_one_or_none count get exists first_or_404 one_or_404 get_or_404".split())  # only here such a chain really asks
SQL = re.compile(r"\s*(SELECT|INSERT)\b", re.I)
FINDS = "findUnique|findUniqueOrThrow|findFirst|findFirstOrThrow|findMany|findOne|findOneBy|findById|findByPk|findAll|findBy|countDocuments"
ASKS = re.compile(rf"\bawait\s+(?:(?:this\.)?(?:prisma|tx|trx|db|database|orm)(?:\.\w+){{1,2}}|(?:this\.)?\w*[rR]epo(?:sitory)?)\.(?:{FINDS}|create|insertOne)\(|\bawait\s+(?:[A-Z]\w*|(?:this\.)?\w+Model)\.(?:{FINDS})\(|"
                  r"\bawait\s+(?:this\.)?(?:db|pool|client|conn|connection|knex|sql)\.(?:query|execute|all|get|run)\(\s*[\"'`]\s*(?i:SELECT|INSERT)\b|\bawait\s+(?:this\.)?supabase\s*\.from\([^)]*\)\s*\.(?:select|insert)\(")
EACH = re.compile(r"\bfor\s+(?:await\s*)?\(\s*(?:const|let|var)\s+(\{[^}]{0,200}\}|\[[^\]]{0,200}\]|[\w$]+)\s+of\s+([^{]{0,200}?)\)\s*\{|\.(?:map|forEach|flatMap)\(\s*async\s*\(?\s*(\{[^}]{0,200}\}|\[[^\]]{0,200}\]|[\w$]+)[^=]{0,100}=>\s*")
COPIES = re.compile(r"\bJSON\.parse\(\s*JSON\.stringify\(\s*[\w$.]+\s*\)\s*\)")
WRAPPED = re.compile(r"(?<![\w$])(reactive|shallowReactive|ref|defineStore|observable|makeAutoObservable|createStore|produce|\$state|new Proxy)\b\s*(<[^>\n]{0,80}>)?\(")  # what these give back, structuredClone refuses
OWN = {  # name of a new function: (what does the same, what in its body shows that it does more or uses that already, what has to be in its body)
    "py": [(r"deep_?(copy|clone)", "copy.deepcopy", r"deepcopy|\bskip|exclude|shutil|\bpath|\bfile|_(path|file)\b", r"isinstance|json\.loads"), (r"is_?leap(_?year)?", "calendar.isleap", r"isleap", r"%\s*4"), (r"memoi[sz]e", "functools.lru_cache", r"lru_cache|functools\.cache|ttl|expire|time", r"\bin\b|try"),
           (r"gcd|greatest_common_divisor", "math.gcd", r"math\.gcd|poly", "%")],
    "js": [(r"deep_?(clone|copy)|clone_?deep", "structuredClone", r"structuredClone|function'|\"function|Symbol|cloneDeep", r"JSON\.parse|typeof|isArray|Object\.(keys|entries)|instanceof"), (r"(generate|create|make|new|random|get)?_?(uuid|guid)(_?v4)?", "crypto.randomUUID", r"randomUUID|getRandomValues|require|uuidv?\d?\(", r"Math\.random"),
           (r"pad_?(left|start|zeros?)|left_?pad|zero_?pad", "padStart", r"padStart", r"length"), (r"(parse|get)_?(query|search)_?(string|params?)", "URLSearchParams", r"URLSearchParams|\[\]|\bqs\b|useSearch|useRouter", r"split\(['\"]&"),
           (r"uniq(ue)?(_?(array|values|items))?|dedup(e|licate)?|remove_?duplicates", "[...new Set(list)]", r"new (Set|Map)|\.(id|key|name)\b|=>\s*\w+\.(?!indexOf|includes|filter|reduce)\w+", r"(?s)\b(filter|forEach|reduce|for)\b.*(indexOf|includes)")],
}
# Names of fewer than five letters aren't looked for, so `pick`, `omit` and `zip` aren't here
LODASH = set("debounce throttle groupBy keyBy chunk cloneDeep isEqual uniqBy sortBy orderBy partition difference intersection memoize merge mapValues mapKeys camelCase kebabCase snakeCase startCase sumBy maxBy minBy shuffle sampleSize isPlainObject".split())
DATES = set("addDays addMonths addWeeks addHours addMinutes subDays differenceInDays differenceInMonths differenceInHours isSameDay isSameMonth startOfDay endOfDay startOfMonth endOfMonth startOfWeek endOfWeek isWeekend eachDayOfInterval getDaysInMonth formatDistance isLeapYear".split())
PACKAGES = {"lodash": LODASH, "lodash-es": LODASH, "es-toolkit": LODASH, "underscore": {"debounce", "throttle", "groupBy", "chunk", "shuffle", "partition"}, "date-fns": DATES, "use-debounce": {"useDebounce", "useDebouncedCallback", "useThrottledCallback"},
            "usehooks-ts": {"useDebounce", "useLocalStorage", "useMediaQuery", "useInterval", "useOnClickOutside", "useCopyToClipboard", "useWindowSize"}, "react-use": {"useDebounce", "useLocalStorage", "useMedia", "useInterval", "useClickAway", "useCopyToClipboard", "useWindowSize", "usePrevious", "useToggle"}}


def reasoned(lines, n):
    """Somebody wrote a reason, above the line or behind it."""
    import slop
    behind = re.search(r"\s(?:#|//|/\*)(.*)$", lines[n - 1][:2000])
    return slop.explained("", lines, n) or bool(behind and "disable" not in behind[1] and len(re.findall(r"[A-Za-z]{2,}", behind[1])) >= 3)


def called(node):
    """`session.query` of a call, as far as it is made of names."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id if isinstance(node, ast.Name) else "", *reversed(parts)])


def begins(node):
    """`select` of `select(Order).where(...).limit(1)`."""
    while isinstance(node, (ast.Attribute, ast.Call)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else ""


def links(call):
    """The calls of a chain, the last one first: `session.query(User).filter_by(id=i).first()` are three."""
    while isinstance(call, ast.Call):
        yield call
        call = call.func
        while isinstance(call, ast.Attribute):
            call = call.value


def uses(node, wanted):
    return any(isinstance(x, ast.Name) and x.id in wanted for x in ast.walk(node))


def loops(tree):
    """(names that stand for one of them, what is gone through, what happens for each)"""
    for x in ast.walk(tree):
        if isinstance(x, (ast.For, ast.AsyncFor)):
            yield x.target, x.iter, x.body
        elif isinstance(x, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            yield x.generators[0].target, x.generators[0].iter, [x.key, x.value] if isinstance(x, ast.DictComp) else [x.elt]


def within(nodes):
    """All that is done here itself, and not in a function that is only written down here."""
    todo = list(nodes)
    while todo:
        x = todo.pop()
        if not isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            yield x
            todo += ast.iter_child_nodes(x)


def asked_in_python(text):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    for target, over, body in loops(tree):
        one = {x.id for x in ast.walk(target) if isinstance(x, ast.Name)}
        if IN_PARTS.search(" ".join([*one, ast.dump(over).replace("attr='query'", "")])):
            continue
        for x in within(body):
            if isinstance(x, ast.Call):
                name, every = called(x.func), list(links(x))
                if isinstance(x.func, ast.Attribute) and x.func.attr in ANSWERS and re.search(r"(^|[._])(db|session|database)\.query$|(^|\.)[A-Z]\w*\.(query|objects)\.\w+$", called(every[-1].func)):
                    name, asks = called(every[-1].func), True
                else:
                    every, asks = [x], False
                given = [y for link in every for y in (*link.args, *(k.value for k in link.keywords))]
                said = x.args[0].value if x.args and isinstance(x.args[0], ast.Constant) else ""
                asks = (asks or re.search(r"\.objects\.(get|filter|create|exclude|get_or_404)$", name)
                        or re.search(r"(^|[._])(cur|cursor|conn|connection|db|session|database)\.(execute|fetchrow|fetchval|fetch|fetch_one|scalar|scalars)$", name) and x.args and (isinstance(said, str) and SQL.match(said) or begins(x.args[0]) in ("select", "insert"))
                        or re.search(r"(^|[._])session\.get$", name) and x.args and isinstance(x.args[0], ast.Name) and x.args[0].id[:1].isupper())
                if asks and any(uses(g, one) for g in given):
                    yield x.lineno, name


def chain(code, at):
    """Where a call ends that goes on with others: `.select(…).eq(…)`. at: its first bracket"""
    import slop
    while True:
        stop = slop.end(code, at)
        more = re.compile(r"\s*\.(?!(?:then|catch|finally)\b)\w+(?:<[^()\n]{0,200}>)?\(").match(code, stop + 1)
        if not more:
            return stop
        at = more.end() - 1


def asked_in_scripts(plain, code):
    """plain: the text without its comments. code: without its strings too."""
    import slop
    line = look.rows(code)
    for m in itertools.islice(EACH.finditer(code), 300):  # no file that somebody wrote has more
        over = m[2] or re.split(r"[;{}=]", code[max(0, m.start() - 160):m.start()])[-1]
        one = m[1] or m[3]
        if IN_PARTS.search(f"{one} {over}"):
            continue
        start = m.end() - 1 if m[1] else m.end()
        stop = slop.end(code, start if code[start:start + 1] == "{" else code.index("(", m.start()))
        if stop >= len(code):
            continue
        for call in ASKS.finditer(plain, start, stop):
            first = code.rindex("(", call.start(), call.end())
            given = plain[first:chain(code, first)]
            if any(re.search(rf"(?<![\w$.]){re.escape(w)}(?![\w$])", given) for w in re.findall(r"[\w$]+", one)):
                yield line(call.start()), " ".join(re.sub(r"\(.*", "", call.group().replace("await", ""), flags=re.S).split())


def one_by_one(name, text, plain, code, came, say):
    """The database is asked once for each thing in a list."""
    import slop
    if APART.search(name):
        return
    found = asked_in_python(text) if name.endswith((".py", ".pyi")) else asked_in_scripts(plain, code) if re.search(slop.SCRIPTS, name) else ()
    lines = text.split("\n")
    for n, what in sorted(set(found)):
        if n in came and not reasoned(lines, n):
            say("one by one", n, f"`{what}` is called once for each thing in the list")


def built_in(name, text, code, came, say):
    """A new function for something that the language does already."""
    import slop
    kind = "py" if name.endswith(".py") else "js" if re.search(slop.SCRIPTS, name) else ""
    if not kind:
        return
    proxies = name.endswith(".vue") or ".svelte" in name or WRAPPED.search(text)
    lines, needs, named = text.split("\n"), {h.name: h.needs for h in slop.heads(name, text)}, set()
    for unit, first, last in look.units(text):
        body = "\n".join(lines[first - 1:last]).partition(unit)[2]  # without its own name
        for wanted, what, more, has in OWN[kind]:
            if what == "structuredClone" and proxies or reasoned(lines, first):
                continue
            if first in came and needs.get(unit, 9) <= (2 if what in ("padStart", "math.gcd") else 1) and re.fullmatch(wanted, unit, re.I) and not re.search(more, body, re.I) and re.search(has, body):
                say("built in", first, f"`{unit}` looks like `{what}`, which the language has already")
                named |= set(range(first, last + 1))
    if kind == "js" and not proxies:
        bare = code.split("\n")
        for n in sorted(came - named):
            if COPIES.search(bare[n - 1][:2000]) and not reasoned(lines, n):
                say("built in", n, "going through JSON to copy something is what `structuredClone` is for. It keeps dates and `undefined`, and refuses functions")


def packaged(repo, name, text, mine):
    """New functions that an installed package has under the same name: (head, package)."""
    import facts
    import slop
    if not re.search(slop.SCRIPTS, name) or not any(h.name in some for h in mine for some in PACKAGES.values()):
        return
    above = {(p / "package.json").as_posix() for p in PurePosixPath(name).parents}  # a package of another folder can't be used here
    there = {p for f in repo.git("ls-files", "-z", "--", *(f":(top,literal){x}" for x in sorted(above))).split("\0") if f for part in ("dependencies", "devDependencies") for p in facts.table(facts.package(slop.read(repo, f)), part)}
    for h in mine:
        package = next((p for p, has in PACKAGES.items() if p in there and h.name in has), None)
        if package and not re.search(rf"""["']{re.escape(package)}(/[^"']*)?["']""", text):  # else it wraps that one
            yield h, package
