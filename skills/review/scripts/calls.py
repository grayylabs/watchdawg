"""Calls that can't do what they seem to: to names that don't exist, with too few values, whose error is dropped, or whose answer is made up.

Python's standard library and git, nothing else, and no model. slop.py calls it. It runs nothing of the project: Python's own modules are looked up, others are not."""

import ast
import importlib
import importlib.util
import os
import re
from pathlib import Path

import look

# Python's own modules that can be loaded to look a name up, because loading them does nothing else
OWN = set("asyncio base64 binascii bisect calendar cmath collections contextlib copy csv dataclasses datetime decimal difflib enum fnmatch fractions functools glob gzip hashlib heapq hmac html inspect io ipaddress itertools json logging math mimetypes "
          "operator os pathlib pickle platform pprint queue random re secrets shlex shutil signal socket sqlite3 ssl statistics string struct subprocess sys tempfile textwrap threading time traceback typing unicodedata uuid weakref zipfile zlib".split())
ELSEWHERE = set("fork forkpty wait waitpid getuid geteuid getgid getegid setuid setgid chown lchown chroot killpg getpgid setsid startfile sched_getaffinity sched_setaffinity getloadavg uname mkfifo statvfs SIGHUP SIGKILL SIGUSR1 SIGUSR2 SIGQUIT SIGALRM SIGCHLD SIGPIPE CTRL_C_EVENT CTRL_BREAK_EVENT "
                "alarm setitimer pause STARTUPINFO STARTF_USESHOWWINDOW SW_HIDE CREATE_NEW_PROCESS_GROUP CREATE_NO_WINDOW DETACHED_PROCESS getwindowsversion winver AF_UNIX SO_REUSEPORT O_BINARY O_NOFOLLOW O_DIRECTORY geteuid getgroups getresuid memfd_create pidfd_open posix_fadvise posix_fallocate sendfile "
                "abiflags add_dll_directory BaseChildWatcher chflags clock_getres clock_gettime clock_gettime_ns clock_settime clock_settime_ns confstr confstr_names copy_file_range ctermid dllhandle enum_certificates enum_crls "
                "environb errorTab eventfd eventfd_read eventfd_write FastChildWatcher fchdir fchmod fchown fdatasync fpathconf fromshare fstatvfs fwalk get_blocking getandroidapilevel getdlopenflags getenvb getgrouplist getitimer "
                "getpgrp getpriority getrandom getresgid getxattr initgroups ItimerError lchflags lchmod listdrives listmounts listvolumes listxattr lockf major makedev minor mknod MultiLoopChildWatcher nice openpty pathconf "
                "pathconf_names pidfd_send_signal PidfdChildWatcher pipe2 plock posix_spawn posix_spawnp pread preadv pthread_getcpuclockid pthread_kill pthread_sigmask putenv pwrite pwritev readv recv_fds register_at_fork "
                "removexattr SafeChildWatcher sched_get_priority_max sched_get_priority_min sched_getparam sched_getscheduler sched_param sched_rr_get_interval sched_setparam sched_setscheduler sched_yield SelectorEventLoop send_fds "
                "set_blocking setdlopenflags setegid seteuid setgroups sethostname setns setpgid setpgrp setpriority setregid setresgid setresuid setreuid setxattr siginterrupt Sigmasks sigpending sigtimedwait sigwait sigwaitinfo "
                "socketpair spawnlp spawnlpe spawnv spawnve spawnvp spawnvpe splice statx statx_result struct_rusage struct_siginfo sync sysconf sysconf_names tcgetpgrp tcsetpgrp ThreadedChildWatcher timerfd_create timerfd_gettime "
                "timerfd_gettime_ns timerfd_settime timerfd_settime_ns ttyname tzset unsetenv unshare wait3 wait4 writev".split())  # not every system has them. From the type descriptions that Python's checkers use (typeshed)
ONLY_THERE = re.compile(r"^[A-Z_\d]+$|Windows|Proactor|pypy|handle_inheritable|^getsid|^get(e|s)?[ug]id")
# What came after Python 3.9. An older Python that runs this can't know whether the project has a newer one
YOUNG = set("AGEN_CLOSED AGEN_CREATED AGEN_RUNNING AGEN_SUSPENDED APRIL AUGUST AndroidVer AsyncContextDecorator BUILTIN_EXCEPTION_LIMIT Barrier Blob BrokenBarrierError BufferFlags CLOCK_MONOTONIC_RAW_APPROX "
            "CLOCK_UPTIME_RAW_APPROX CONFORM CONTINUOUS CO_HAS_DOCSTRING CO_METHOD Concatenate DECEMBER Day DirEntryInfo E2BIG EACCES EADDRINUSE EADDRNOTAVAIL EAFNOSUPPORT EAGAIN EALREADY EAUTH EBADARCH EBADEXEC EBADMACHO "
            "EBADMSG EBADRPC EBUSY ECANCELED ECHILD ECONNABORTED ECONNREFUSED ECONNRESET EDEADLK EDESTADDRREQ EDEVERR EDOM EDQUOT EEXIST EFAULT EFBIG EFTYPE EHOSTDOWN EHOSTUNREACH EIDRM EILSEQ EINPROGRESS EINTR EIO EISCONN "
            "EISDIR EJECT EMFILE EMLINK EMSGSIZE EMULTIHOP ENAMETOOLONG ENEEDAUTH ENETDOWN ENETRESET ENETUNREACH ENFILE ENOATTR ENOBUFS ENODATA ENODEV ENOEXEC ENOLCK ENOLINK ENOMEM ENOMSG ENOPOLICY ENOPROTOOPT ENOSPC ENOSR "
            "ENOSTR ENOSYS ENOTBLK ENOTCAPABLE ENOTCONN ENOTEMPTY ENOTRECOVERABLE ENOTSOCK ENOTSUP ENOTTY ENXIO EOPNOTSUPP EOVERFLOW EOWNERDEAD EPERM EPFNOSUPPORT EPIPE EPROCLIM EPROCUNAVAIL EPROGMISMATCH EPROGUNAVAIL "
            "EPROTO EPROTONOSUPPORT EPROTOTYPE EPWROFF EQFULL ERANGE EREMOTE EROFS ERPCMISMATCH ESHLIBVERS ESHUTDOWN ESOCKTNOSUPPORT ESPIPE ESRCH ESTALE ETHERTYPE_ARP ETHERTYPE_IP ETHERTYPE_IPV6 ETHERTYPE_VLAN ETIME "
            "ETIMEDOUT ETOOMANYREFS ETXTBSY EUSERS EWOULDBLOCK EXDEV EnumCheck EnumDict EnumType EventLoop FEBRUARY FlagBoundary Format ForwardRef FrameCallGraphEntry FutureCallGraph GenericAlias HAS_PHA HAS_PSK IEEEContext "
            "IEEE_CONTEXT_MAX_BITS IOSVersionInfo IP_ADD_SOURCE_MEMBERSHIP IP_BLOCK_SOURCE IP_DROP_SOURCE_MEMBERSHIP IP_PKTINFO IP_RECVTOS IP_RECVTTL IP_UNBLOCK_SOURCE IntEnum JANUARY JULY JUNE KEEP KW_ONLY "
            "LEGACY_TRANSACTION_CONTROL LinearRegression LiteralString MARCH MAX MAY MappingProxyType MethodType Month NAMED_FLAGS NIL NOFLAG NOVEMBER Never NoDefault NotRequired OCTOBER OP_ENABLE_KTLS "
            "OP_ENABLE_MIDDLEBOX_COMPAT OP_IGNORE_UNEXPECTED_EOF OP_LEGACY_SERVER_CONNECT OP_NO_RENEGOTIATION O_EVTONLY O_FSYNC O_NOFOLLOW_ANY O_SYMLINK PRIO_DARWIN_BG PRIO_DARWIN_NONUI PRIO_DARWIN_PROCESS "
            "PRIO_DARWIN_THREAD ParamSpec ParamSpecArgs ParamSpecKwargs PathInfo PatternError Placeholder QUOTE_NOTNULL QUOTE_STRINGS QueueShutDown READ_BUFFER_SIZE ReadOnly Reader ReprEnum Required Runner SEPTEMBER "
            "SQLITE_ABORT SQLITE_ABORT_ROLLBACK SQLITE_AUTH SQLITE_AUTH_USER SQLITE_BUSY SQLITE_BUSY_RECOVERY SQLITE_BUSY_SNAPSHOT SQLITE_BUSY_TIMEOUT SQLITE_CANTOPEN SQLITE_CANTOPEN_CONVPATH SQLITE_CANTOPEN_DIRTYWAL "
            "SQLITE_CANTOPEN_FULLPATH SQLITE_CANTOPEN_ISDIR SQLITE_CANTOPEN_NOTEMPDIR SQLITE_CANTOPEN_SYMLINK SQLITE_CONSTRAINT SQLITE_CONSTRAINT_CHECK SQLITE_CONSTRAINT_COMMITHOOK SQLITE_CONSTRAINT_FOREIGNKEY "
            "SQLITE_CONSTRAINT_FUNCTION SQLITE_CONSTRAINT_NOTNULL SQLITE_CONSTRAINT_PINNED SQLITE_CONSTRAINT_PRIMARYKEY SQLITE_CONSTRAINT_ROWID SQLITE_CONSTRAINT_TRIGGER SQLITE_CONSTRAINT_UNIQUE SQLITE_CONSTRAINT_VTAB "
            "SQLITE_CORRUPT SQLITE_CORRUPT_INDEX SQLITE_CORRUPT_SEQUENCE SQLITE_CORRUPT_VTAB SQLITE_DBCONFIG_DEFENSIVE SQLITE_DBCONFIG_DQS_DDL SQLITE_DBCONFIG_DQS_DML SQLITE_DBCONFIG_ENABLE_FKEY "
            "SQLITE_DBCONFIG_ENABLE_FTS3_TOKENIZER SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION SQLITE_DBCONFIG_ENABLE_QPSG SQLITE_DBCONFIG_ENABLE_TRIGGER SQLITE_DBCONFIG_ENABLE_VIEW SQLITE_DBCONFIG_LEGACY_ALTER_TABLE "
            "SQLITE_DBCONFIG_LEGACY_FILE_FORMAT SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE SQLITE_DBCONFIG_RESET_DATABASE SQLITE_DBCONFIG_TRIGGER_EQP SQLITE_DBCONFIG_TRUSTED_SCHEMA SQLITE_DBCONFIG_WRITABLE_SCHEMA SQLITE_EMPTY "
            "SQLITE_ERROR SQLITE_ERROR_MISSING_COLLSEQ SQLITE_ERROR_RETRY SQLITE_ERROR_SNAPSHOT SQLITE_FORMAT SQLITE_FULL SQLITE_INTERNAL SQLITE_INTERRUPT SQLITE_IOERR SQLITE_IOERR_ACCESS SQLITE_IOERR_AUTH "
            "SQLITE_IOERR_BEGIN_ATOMIC SQLITE_IOERR_BLOCKED SQLITE_IOERR_CHECKRESERVEDLOCK SQLITE_IOERR_CLOSE SQLITE_IOERR_COMMIT_ATOMIC SQLITE_IOERR_CONVPATH SQLITE_IOERR_CORRUPTFS SQLITE_IOERR_DATA SQLITE_IOERR_DELETE "
            "SQLITE_IOERR_DELETE_NOENT SQLITE_IOERR_DIR_CLOSE SQLITE_IOERR_DIR_FSYNC SQLITE_IOERR_FSTAT SQLITE_IOERR_FSYNC SQLITE_IOERR_GETTEMPPATH SQLITE_IOERR_LOCK SQLITE_IOERR_MMAP SQLITE_IOERR_NOMEM SQLITE_IOERR_RDLOCK "
            "SQLITE_IOERR_READ SQLITE_IOERR_ROLLBACK_ATOMIC SQLITE_IOERR_SEEK SQLITE_IOERR_SHMLOCK SQLITE_IOERR_SHMMAP SQLITE_IOERR_SHMOPEN SQLITE_IOERR_SHMSIZE SQLITE_IOERR_SHORT_READ SQLITE_IOERR_TRUNCATE "
            "SQLITE_IOERR_UNLOCK SQLITE_IOERR_VNODE SQLITE_IOERR_WRITE SQLITE_LIMIT_ATTACHED SQLITE_LIMIT_COLUMN SQLITE_LIMIT_COMPOUND_SELECT SQLITE_LIMIT_EXPR_DEPTH SQLITE_LIMIT_FUNCTION_ARG SQLITE_LIMIT_LENGTH "
            "SQLITE_LIMIT_LIKE_PATTERN_LENGTH SQLITE_LIMIT_SQL_LENGTH SQLITE_LIMIT_TRIGGER_DEPTH SQLITE_LIMIT_VARIABLE_NUMBER SQLITE_LIMIT_VDBE_OP SQLITE_LIMIT_WORKER_THREADS SQLITE_LOCKED SQLITE_LOCKED_SHAREDCACHE "
            "SQLITE_LOCKED_VTAB SQLITE_MISMATCH SQLITE_MISUSE SQLITE_NOLFS SQLITE_NOMEM SQLITE_NOTADB SQLITE_NOTFOUND SQLITE_NOTICE SQLITE_NOTICE_RECOVER_ROLLBACK SQLITE_NOTICE_RECOVER_WAL SQLITE_OK_LOAD_PERMANENTLY "
            "SQLITE_OK_SYMLINK SQLITE_PERM SQLITE_PROTOCOL SQLITE_RANGE SQLITE_READONLY SQLITE_READONLY_CANTINIT SQLITE_READONLY_CANTLOCK SQLITE_READONLY_DBMOVED SQLITE_READONLY_DIRECTORY SQLITE_READONLY_RECOVERY "
            "SQLITE_READONLY_ROLLBACK SQLITE_ROW SQLITE_SCHEMA SQLITE_TOOBIG SQLITE_WARNING SQLITE_WARNING_AUTOINDEX STRICT Self Server ShutDown StrEnum TCP_CONNECTION_INFO TCP_KEEPALIVE TaskGroup Timeout TypeAlias "
            "TypeAliasType TypeGuard TypeIs TypeVarTuple UNIQUE UTC UnionType Unpack UnsupportedOperation VERIFY_ALLOW_PROXY_CERTS VERIFY_X509_PARTIAL_CHAIN Writer ZIP_ZSTANDARD ZSTANDARD_VERSION aclosing acos "
            "activate_stack_trampoline android_ver asin assert_never assert_type atan b32hexdecode b32hexencode batched bin binomialvariate call capture_call_graph cbrt chain chdir clear_overloads copy_info copyfile2 "
            "copyfileobj correlation cos cosh count covariance create_eager_task_factory dataclass_transform deactivate_stack_trampoline defaultdict eager_task_factory ensure_different_files ensure_distinct_paths erfc "
            "errorcode evaluate_forward_ref exception exp2 file_digest filterfalse fma format_call_graph freedesktop_os_release future_add_to_awaited_by future_discard_from_awaited_by getHandlerByName getHandlerNames "
            "getLevelNamesMapping get_annotations get_int_max_str_digits get_overloads get_protocol_members getasyncgenlocals getasyncgenstate getmembers_static getprofile gettrace getunicodeinternedsize global_enum "
            "global_enum_repr global_flag_repr global_str grantpt guess_file_type heapify_max heappop_max heappush_max heappushpop_max heapq heapreplace_max invalidate_caches ios_ver is_none is_not_none is_protocol "
            "is_remote_debug_enabled is_stack_trampoline_active is_typeddict isfinite isinf iskeyword ismethodwrapper ispackage itemgetter kde kde_random linear_regression logAsyncioTasks login_tty magic_open main "
            "make_weakref markcoroutinefunction member namedtuple nonmember orig_argv override pairwise pi pickle_by_enum_name pickle_by_global_name posix_openpt print_call_graph process_cpu_count property ptsname readinto "
            "recursive_repr reduce reload_environ remote_exec repeat replace reveal_type scrypt set_int_max_str_digits setprofile_all_threads settrace_all_threads show_flag_values sin stdlib_module_names sumprod suppress "
            "tan text_encoding timeout timeout_at translate unlockpt uuid6 uuid7 uuid8 verify waitid waitid_result z85decode z85encode".split())
# What JavaScript's own objects have. Whatever else is asked of them is `undefined`, and calling it throws
STATIC = {k: set(v.split()) for k, v in {
    "Math": "abs acos acosh asin asinh atan atan2 atanh cbrt ceil clz32 cos cosh exp expm1 f16round floor fround hypot imul log log10 log1p log2 max min pow random round sign sin sinh sqrt sumPrecise tan tanh trunc",
    "JSON": "parse stringify rawJSON isRawJSON",
    "Object": "assign create defineProperties defineProperty entries freeze fromEntries getOwnPropertyDescriptor getOwnPropertyDescriptors getOwnPropertyNames getOwnPropertySymbols getPrototypeOf groupBy hasOwn is isExtensible isFrozen isSealed keys preventExtensions seal setPrototypeOf values",
    "Array": "from fromAsync isArray of",
    "Number": "isFinite isInteger isNaN isSafeInteger parseFloat parseInt",
    "Promise": "all allSettled any race reject resolve try withResolvers",
}.items()}
# Names of other languages, by what they are really called in Go
GO = {"strings": {"EqualsIgnoreCase": "EqualFold", "EqualIgnoreCase": "EqualFold", "StartsWith": "HasPrefix", "EndsWith": "HasSuffix", "Includes": "Contains", "IndexOf": "Index", "ToLowerCase": "ToLower", "ToUpperCase": "ToUpper", "Capitalize": "", "Reverse": "",
                  "IsEmpty": "", "Substring": "", "Substr": "", "Length": "len", "Len": "len", "Format": "fmt.Sprintf", "PadLeft": "", "PadRight": "", "PadStart": "", "PadEnd": "", "Strip": "TrimSpace", "LeftPad": "", "Concat": "Join"},
      "slices": {"Map": "", "Filter": "", "Find": "IndexFunc", "FindIndex": "IndexFunc", "Reduce": "", "Any": "ContainsFunc", "Some": "ContainsFunc", "Every": "", "Includes": "Contains", "Unique": "Compact", "Push": "append", "Append": "append", "Remove": "Delete"},
      "errors": {"Newf": "fmt.Errorf", "Errorf": "fmt.Errorf", "Wrap": "fmt.Errorf", "Wrapf": "fmt.Errorf", "Cause": "Unwrap", "WithMessage": "fmt.Errorf"},
      "strconv": {"ParseInteger": "ParseInt", "ToInt": "Atoi", "ToString": "Itoa", "Atof": "ParseFloat", "Atob": "ParseBool"},
      "math": {"Clamp": "", "Sum": "", "Average": "", "Infinity": "Inf"},
      "maps": {"Merge": "Copy", "Contains": "", "ToSlice": ""}, "time": {"Millis": "", "NowUnix": "", "Timestamp": ""}, "os": {"Exists": "Stat", "FileExists": "Stat", "ReadAll": "ReadFile", "CreateDir": "Mkdir"}}
FAILS = r"(?:os\.(?:ReadFile|Open|OpenFile|Create|Stat|ReadDir|MkdirTemp|CreateTemp)|io\.ReadAll|http\.(?:Get|Post|NewRequest\w*)|strconv\.(?:Atoi|Parse\w+)|time\.(?:Parse\w*|LoadLocation)|url\.Parse\w*|sql\.Open|net\.(?:Dial\w*|Listen)|uuid\.Parse|template\.Parse\w*)"

# ---------------------------------------------------------------- one file


def names(name, text, code, came, say):
    """Names of the language itself that don't exist. `code`: the text without strings and comments."""
    line, kind = look.rows(text), Path(name).suffix.lower()
    if kind == ".py":
        return python(text, came, say)
    if kind in look.SCRIPT:
        for m in re.finditer(r"(?<![\w$.])(Math|JSON|Object|Array|Number|Promise)\.(\w+)\(", code):
            if line(m.start()) in came and m[2] not in STATIC[m[1]] and m[2] not in ("call", "apply", "bind") and not re.search(rf"\b{m[1]}\.{m[2]}\s*=|\b(class|const|let|function|import)\b[^;\n]*\b{m[1]}\b(?!\s*\.)|\binterface {m[1]}(Constructor)?\b", code):
                say("no such", line(m.start()), f"`{m[1]}.{m[2]}` doesn't exist in JavaScript")
        for m in re.finditer(r"\b(?:fs\.promises|fsPromises|fsp)\.(exists|readJson|writeJson|remove|ensureDir)\(", code):
            if line(m.start()) in came and "fs-extra" not in text:
                say("no such", line(m.start()), f"`fs.promises` has no `{m[1]}`")
        for own in set(re.findall(r"\b([\w$]+)\s*(?::[^=;\n]+)?=\s*new Map\b", code)):
            for m in re.finditer(rf"(?<![\w$]){re.escape(own)}\.set(?=\()", code):
                if line(m.start()) in came and count(code[m.end() + 1:slop_end(code, m.end())]) > 2:
                    say("no such", line(m.start()), f"`{own}` is a Map, and `set` takes a key and a value there. What comes after them does nothing")
    elif kind == ".rs":
        for m in re.finditer(r"\.(get_or_default|get_or_insert_default|put_if_absent|is_blank|to_upper_case|to_lower_case|index_of|for_each_with_index)\(", code):
            if line(m.start()) in came and not re.search(rf"\bfn {m[1]}\b", code):
                say("no such", line(m.start()), f"Rust's own types have no `{m[1]}`" + (". For a map there is `.entry(…).or_default()`" if "default" in m[1] else ""))
    elif kind in (".java", ".kt"):
        for m in re.finditer(r"(?<!Collectors)\.joining\(|\bString\.(isNullOrEmpty|isNullOrBlank|isEmpty|isBlank|capitalize|reverse)\(" if kind == ".java" else r"$^", code):
            if line(m.start()) in came:
                say("no such", line(m.start()), f"`{m.group().strip('(')}` doesn't exist in Java" + (". There is `Collectors.joining`, for `collect`" if "joining" in m.group() else ""))
    elif kind == ".go":
        for m in re.finditer(r"(?<![\w.])(\w+)\.([A-Z]\w*)\(", code):
            real = GO.get(m[1], {}).get(m[2])
            if real is not None and line(m.start()) in came and re.search(rf'(?m)^\s*(?:import\s+)?"{m[1]}"', text):
                say("no such", line(m.start()), f"`{m[1]}.{m[2]}` doesn't exist in Go" + (f". There is `{real if '.' in real or real in ('len', 'append') else m[1] + '.' + real}`" if real else ""))


def slop_end(code, at):
    import slop
    return slop.end(code, at)


def python(text, came, say):
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    known, taken = {}, set()
    for x in ast.walk(tree):
        if isinstance(x, ast.Import):
            known.update({a.asname or a.name: a.name for a in x.names if a.name in OWN})
        if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
            taken.add(x.id)
        elif isinstance(x, ast.arg):
            taken.add(x.arg)
        elif isinstance(x, ast.Call) and getattr(x.func, "id", "") in ("hasattr", "getattr") and x.args and isinstance(x.args[0], ast.Name):
            taken.add(x.args[0].id)  # whoever asks first knows that it may be missing
    soft = {id(y) for x in ast.walk(tree) if isinstance(x, (ast.If, ast.IfExp)) and re.search(r"platform|version_info|'name'", ast.dump(x.test)) for y in ast.walk(x)}
    soft |= {id(y) for x in ast.walk(tree) if isinstance(x, ast.Try) and any("AttributeError" in ast.dump(h.type) for h in x.handlers if h.type) for y in ast.walk(x)}
    for x in ast.walk(tree):
        if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and isinstance(x.ctx, ast.Load) and x.lineno in came and x.value.id in known and x.value.id not in taken and id(x) not in soft:
            module = known[x.value.id]
            if x.attr not in ELSEWHERE and x.attr not in YOUNG and not ONLY_THERE.search(x.attr) and not x.attr.startswith("__") and not there(module, x.attr) and not re.search(rf"\b{x.value.id}\.{x.attr}\s*=[^=]", text):
                say("no such", x.lineno, f"Python's `{module}` has no `{x.attr}`")


def there(module, name):
    """Whether a module of Python has something of that name, a module inside of it included."""
    if hasattr(importlib.import_module(module), name):
        return True
    try:
        return importlib.util.find_spec(f"{module}.{name}") is not None
    except (ImportError, ValueError):
        return False


def answers(name, text, code, came, say):
    """A new function that is asked for something, and gives everybody the same made-up answer."""
    if name.endswith(".py"):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return
        loose = [f for f in tree.body] + [f for c in ast.walk(tree) if isinstance(c, ast.ClassDef) and not c.bases for f in c.body]
        for f in loose:
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) or f.lineno not in came or f.decorator_list:
                continue
            body = [x for x in f.body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant))]
            given = [a.arg for a in (*f.args.posonlyargs, *f.args.args, *f.args.kwonlyargs) if a.arg not in ("self", "cls") and not a.arg.startswith("_")]
            guarded = 0
            while len(body) > 1 and isinstance(body[0], ast.If) and not body[0].orelse and len(body[0].body) == 1 and (isinstance(body[0].body[0], ast.Raise) or isinstance(body[0].body[0], ast.Return) and getattr(body[0].body[0].value, "value", None) is None):
                body, guarded = body[1:], guarded + 1
            if guarded and not (body and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, float)):
                continue  # after a condition a fixed answer may well be right. Only a number that looks measured isn't
            if len(body) != 1 or not isinstance(body[0], ast.Return) or not given or not body[0].value or "\n#" in "\n" + "\n".join(x.strip() for x in text.split("\n")[f.lineno - 1:f.end_lineno]):
                continue
            value, used = body[0].value, {x.id for x in ast.walk(body[0].value) if isinstance(x, ast.Name)}
            called = any(isinstance(x, (ast.Call, ast.Await)) for x in ast.walk(value))
            solid = any(isinstance(x, ast.Constant) and x.value not in (None, True, False, "", 0, 1, -1) for x in ast.walk(value)) and not called
            if solid and not used or solid and isinstance(value, ast.Dict) and DONE.search(ast.unparse(value) if hasattr(ast, "unparse") else ""):
                say("placeholder", f.lineno, f"`{f.name}` works nothing out: whatever it's asked, it says `{look.clean(' '.join(text.split(chr(10))[body[0].lineno - 1:body[0].end_lineno]).strip(), 60)}`")
        return
    line, kind = look.rows(text), Path(name).suffix.lower()
    if kind == ".rb":
        found = re.finditer(r"(?m)^([ \t]*)def (?:self\.)?(\w+)\(([^)\n]+)\)\n([^\n]+)\n\1end\b", text)
        rows = ((m.start(), m[2], m[3], m[4]) for m in found)
    else:
        found = re.finditer(r"(?m)^[ \t]*(?:[\w<>\[\],.?: ]*?[ \t])?(?:func(?:tion)?|fn|fun|public|private|protected|internal|static|async)\b[ \t]*(?:[\w<>\[\],.?* ]*?[ \t])?(?:\([^)\n]*\)[ \t]*)?(\w+)\(([^)\n]+)\)[^{};\n]*\{\s*(return\b[^{};]*(?:\{[^{};]*\})?[^{};]*);?\s*\}", text)
        rows = ((m.start(), m[1], m[2], m[3]) for m in found)
    for at, word, given, body in rows:
        inside = re.findall(r"[A-Za-z_]\w*", re.sub(r"^\s*return\b", "", re.sub(r""""[^"\n]*"|'[^'\n]*'""", lambda m: " ".join(re.findall(r"[#$]\{?(\w+)", m.group())), body)))
        values = [w for w in re.findall(r"[A-Za-z_]\w*", given)]
        solid = re.search(r"(?<![\w.])\d*[2-9]\d*(\.\d+)?\b|\d\.\d|[\"'][^\"'\n]{2,}[\"']", body) and not re.search(r"\w\s*\(|//|#\s|/\*", body)
        fixed = not set(inside) & set(values) and not [w for w in inside if w not in ("nil", "null", "true", "false", "Some", "Ok", "as", "const")]
        if line(at) in came and solid and (fixed or DONE.search(body)) and not values[0].startswith("_") and "@Override" not in text[max(0, at - 60):at] and "override" not in text[at:at + 80] and "//" not in text[at:at + 20]:
            say("placeholder", line(at), f"`{word}` works nothing out: whatever it's asked, it says `{look.clean(' '.join(body.split()), 60)}`")


DONE = re.compile(r"""["']?\b(status|state|result|success|ok)["']?\s*(=>|:)\s*["'](succeeded|success(ful)?|ok|paid|completed?|sent|approved|done|delivered|verified)["']""", re.I)


def guessed(name, text, code, came, say):
    """A secret made with a random source that can be guessed: here it takes the whole file to see it."""
    line, kind = look.rows(text), Path(name).suffix.lower()
    made = {".go": (r'"math/rand(?:/v2)?"', r"\brand\.\w+\("), ".java": (r"\bnew Random\(|\bMath\.random\(", r"\bnew Random\(|\bMath\.random\(|\brandom\.next\w+\("), ".kt": (r"kotlin\.random|java\.util\.Random", r"\bRandom\b"), ".cs": (r"\bnew Random\(|\bRandom\.Shared", r"\bnew Random\(|\bRandom\.Shared\b"),
            ".php": (r"\b(mt_)?rand\(|\buniqid\(", r"\b(mt_)?rand\(|\buniqid\("), ".rb": (r"(?<!Secure)\bRandom\.|(?<![\w.])rand\(|\.sample\b", r"(?<!Secure)\bRandom\.\w+|(?<![\w.])rand\(|\.sample\b"), ".py": (r"(?m)^\s*(import random\b|from random import)", r"\brandom\.\w+\(|(?<![\w.])(choices?|randint|getrandbits)\("),
            **{k: (r"\bMath\.random\(", r"\bMath\.random\(") for k in look.SCRIPT}}.get(kind)
    if not made or not re.search(made[0], text):
        return
    units = [(u, a, b) for u, a, b in look.units(text)] + ([(m[1], line(m.start()), line(m.start()) + 25) for m in re.finditer(r"(?m)^[ \t]+(?:public|private|protected|static|def|async|function| )+[\w<>\[\]]*[ \t]*(\w+)\(", code)])
    for m in re.finditer(made[1], code):
        n = line(m.start())
        inside = [u for u, a, b in units if a <= n <= b]
        if n in came and inside and re.search(r"token|secret|passw|nonce|otp|session_?id|api_?key|salt|csrf|reset_?code|verif\w*_?code|invite_?code", inside[-1], re.I) and not re.search(r"mock|fake|sample|test|token(s|ize|izer)$", inside[-1], re.I):
            say("unsafe", n, f"`{inside[-1]}` takes a secret from a random source that can be guessed")
            return


def built(name, text, came, say):
    """Queries and pages that are put together over several lines."""
    line, kind = look.rows(text), Path(name).suffix.lower()
    asks = r"\b(SELECT\b[\s\S]*\bFROM|INSERT\s+INTO|UPDATE\b[\s\S]*\bSET|DELETE\s+FROM)\b"
    where = "a value is written straight into this database query. Pass it as a parameter"
    if kind == ".py":
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return
        for x in ast.walk(tree):
            if isinstance(x, ast.JoinedStr) and came.intersection(range(x.lineno, x.end_lineno + 1)):
                flat = "".join(v.value if isinstance(v, ast.Constant) else "\0" if not str(getattr(getattr(v, "value", None), "id", "")).isupper() else "" for v in x.values)
                if re.search(asks, flat) and re.search(VALUE + "\0", flat, re.I):
                    row = next((v.lineno for v in x.values if isinstance(v, ast.FormattedValue) and getattr(v, "lineno", 0) in came), x.lineno)
                    say("unsafe", row if row in came else x.lineno, where)
    elif kind in look.SCRIPT:
        for m in re.finditer(r"(?<![\w$)>\]])`([^`]*)`", text):
            flat = re.sub(r"\$\{[^{}]*\}", "\0", m[1])
            if re.search(asks, flat) and re.search(VALUE + "\0", flat, re.I) and came.intersection(range(line(m.start()), line(m.end()) + 1)) and not re.search(r"\b(sql|raw|join)\s*$", text[max(0, m.start() - 12):m.start()]):
                say("unsafe", line(m.start() + (m.group().find("${"))), where)
    elif kind in INSIDE:
        for m in re.finditer(r'"(?:[^"\\\n]|\\.)*"', text):
            flat = re.sub(INSIDE[kind], "\0", m.group())
            if re.search(asks, flat) and re.search(VALUE + "\0", flat, re.I) and line(m.start()) in came and (kind != ".cs" or text[max(0, m.start() - 2):m.start()].strip("@").endswith("$")):
                say("unsafe", line(m.start()), where)
    if kind == ".php":
        for m in re.finditer(r'"(?:[^"\\\n]|\\.)*"', text):
            for x in re.finditer(r"\{?\$(\w+)(\[['\"]?\w+['\"]?\]|->\w+)(?!\()\}?", m.group()):
                if re.search(r"<\w+[^>]*>", m.group()) and line(m.start()) in came and not re.search(r"\b(sprintf|log|error_log)\(\s*$", text[max(0, m.start() - 20):m.start()]):
                    say("unsafe", line(m.start()), f"`{x.group().strip('{}')}` goes into the page as it is, so whoever wrote it runs code there. `htmlspecialchars` is for that")
                    break


INSIDE = {".php": r"\{?\$\w+(?:\[[^\]]*\]|->\w+(?:\([^)]*\))?)*\}?", ".rb": r"#\{[^{}]*\}", ".kt": r"\$\{[^{}]*\}|\$\w+", ".scala": r"\$\{[^{}]*\}|\$\w+", ".cs": r"\{[^{}]*\}", ".swift": r"\\\([^()]*\)"}  # how a value gets into a text there
VALUE = r"(?:=\s*|\bLIKE\s+|\bVALUES\s*\(\s*|'%?|[<>]\s*)"


# ---------------------------------------------------------------- the whole change


def dropped(repo, files, say):
    """Go: `x, _ := f()` where the second value is the error. And in Go and Rust, `_ =` before what does all the work."""
    import slop
    for n, (old, text) in files.items():
        if n.endswith((".go", ".rs")) and text and not look.TEST.search(n):
            rows, bare = text.split("\n"), slop.blank(text, n).split("\n")
            for i in sorted(slop.fresh(old or "", text)[0]):
                m = re.match(r"\s*(?:if )?_ = ((?:json|yaml|xml|toml|proto)\.Unmarshal|os\.(?:WriteFile|Rename)|\w+\.(?:Commit|Decode|Save))\(" if n.endswith(".go") else r"\s*let _ = ((?:\w+::)*(?:connect\w*|fs::(?:write|rename|copy)|from_str|from_slice)|\w+\.(?:commit|save|execute|connect))(?:::<[^>]*>)?\(", bare[i - 1])
                if m and "//" not in rows[i - 1] and not (i > 1 and rows[i - 2].strip().startswith("//")):
                    say("swallowed", n, i, f"`{m[1]}` can fail, and nobody learns of it here")
        if not n.endswith(".go") or not text or look.TEST.search(n):
            continue
        rows, bare = text.split("\n"), slop.blank(text, n).split("\n")
        found = [(i, m) for i in sorted(slop.fresh(old or "", text)[0]) for m in [re.match(r"\s*(?!_\b)\w+(?:, \w+)*, _ :?= ((?:\w+\.)*(\w+))\(", bare[i - 1])] if m]
        there = slop.grep(repo, *{m[2] for _, m in found})
        for i, m in found:
            own = [t for f, _, t in there if f.endswith(".go") and re.match(rf"func (\([^)]*\) )?{re.escape(m[2])}\(", t)]
            if not re.search(r"//", rows[i - 1]) and not (i > 1 and rows[i - 2].strip().startswith("//")) and (re.fullmatch(FAILS, m[1]) or own and all(re.search(r"\berror\)\s*\{", t) for t in own)):
                say("swallowed", n, i, f"`{m[1]}` can fail, and its error is dropped here")


def fewer(repo, files, say):
    """Methods that ask for more than before, and calls that still give them what was enough then."""
    import slop
    head = re.compile(r"^[ \t]+(?:(?:pub|public|private|protected|internal|static|async|final|override)(?:\([^)\n]*\))? )*(?:(?:def|fn|fun|func) |(?:[\w<>\[\],.?]+ ))?(\w+)\(([^)\n]*)\)[^;\n]*[{:]?\s*$", re.M)

    def needs(name, text):
        code, out = slop.blank(text or "", name), {}
        for m in head.finditer(code):
            if m[1] not in ("if", "for", "while", "switch", "catch", "return", "function", "super", "constructor", "match", "elif", "with", "assert", "print"):
                given = [x for x in re.sub(r"<[^<>]*>|\[[^\[\]]*\]", "", m[2]).split(",") if x.strip() and not re.search(r"=|\?|^\s*(\*|\.\.\.|/|&?(mut )?self\b|&'?\w* ?(mut )?self\b|cls\b)", x)]
                out.setdefault(m[1], []).append((len(given), code.count("\n", 0, m.start(1)) + 1))
        return out
    more = {}
    for n, (old, text) in files.items():
        if old and text and not look.TEST.search(n):
            was, now = needs(n, old), needs(n, text)
            more.update({k: (n, was[k][0][0], v[0][0]) for k, v in now.items() if len(v) == 1 and len(was.get(k, ())) == 1 and v[0][0] > was[k][0][0] and len(k) > 2})
    if not more:
        return
    uses = slop.grep(repo, *more)
    for k, (n, was, now) in more.items():
        mine = [(f, i, t) for f, i, t in uses if Path(f).suffix.lower() in slop.family(n) and re.search(rf"(?<![\w$]){re.escape(k)}\b", t)]
        if sum(bool(re.match(rf".*\b(def|fn|func|fun|public|private|protected|static)\b[^=(]*\b{re.escape(k)}\(", t)) for _, _, t in mine) != 1:
            continue  # several are called like this, and which one is meant can't be seen
        for f, i, t in mine:
            at = re.search(rf"\.{re.escape(k)}\(", t)
            given = slop.blank(t, f)[at.end():slop.end(slop.blank(t, f), at.end() - 1)] if at else ""
            if at and ")" in t[at.end():] and not re.search(r"\.\.\.|\*", given) and count(given) == was:
                say("still used", f, i, f"`{k}` in {look.shown(n)} needs {now} values now, and gets {was} here")
                break


def folded(repo, files, say):
    """JavaScript: a function that takes one object now, and calls that still give it the values one by one."""
    import slop
    for n, (old, text) in files.items():
        if not old or not text or Path(n).suffix.lower() not in look.SCRIPT or look.TEST.search(n):
            continue
        was = {h.name: h.needs for h in slop.heads(n, old)}
        for m in re.finditer(r"\bfunction\s+([\w$]+)\s*\(\s*\{|\b(?:const|let)\s+([\w$]+)\s*=\s*(?:async\s*)?\(\s*\{", slop.blank(text, n)):
            w = m[1] or m[2]
            if was.get(w, 0) < 2 or re.search(rf"\b{re.escape(w)}\s*(=\s*(async\s*)?)?\(\s*\{{", slop.blank(old, n)):
                continue
            for f, i, t in slop.grep(repo, w):
                at = re.search(rf"(?<![\w$.]){re.escape(w)}(?=\()", slop.blank(t, f))
                if at and f != n and Path(f).suffix.lower() in look.SCRIPT and count(slop.blank(t, f)[at.end() + 1:slop.end(slop.blank(t, f), at.end())]) >= 2:
                    say("still used", f, i, f"`{w}` in {look.shown(n)} takes one object now, and gets its values one by one here")
                    break


def count(given):
    deep, out = 0, bool(given.strip())
    for x in given.rstrip().rstrip(","):
        deep += (x in "([{") - (x in ")]}")
        out += x == "," and not deep
    return int(out)


def formula(repo, files, say):
    """A test that works out what it expects with the formula that it is there to check."""
    import slop
    for n, (old, text) in files.items():
        if not text or not look.TEST.search(n) or Path(n).suffix.lower() not in look.CODE:
            continue
        rows, told = text.split("\n"), False
        for i in sorted(slop.fresh(old or "", text)[0]):
            m = re.match(r"\s*(?:(?:const|let|var|val|final|int|double|long|auto|\w+)\s+)?(?:expected|wanted|want|exp)\w*\s*(?::[^=]+)?:?=\s*(.+)$", rows[i - 1])
            numbers = set(re.findall(r"(?<![\w.\"'])(\d+(?:\.\d+)?)(?![\w.\"'])", m[1])) - {"0", "1", "2", "10", "100", "1000", "60", "24"} if m else set()
            if told or len(numbers) < 2 or len(re.findall(r"[-+*/]", m[1])) < 2 or re.search(r"^['\"\[{]", m[1]):
                continue
            first = max(numbers, key=len)
            for f in {f for f, _, _ in slop.grep(repo, first) if f != n and not look.TEST.search(f) and Path(f).suffix.lower() in slop.family(n)}:
                code = slop.blank(slop.read(repo, f), f)
                if not told and all(re.search(rf"(?<![\w.]){re.escape(x)}(?![\w.])", code) for x in numbers):
                    told = True
                    say("no check", n, i, f"what is expected is worked out with the same formula as in {look.shown(f)}, so a mistake in it stays unseen. Write down the number that is right")
