"""Where Windows does things another way: links, and ending everything that a command has started. Everywhere else these do the usual thing."""

import os
import shutil
import signal
import stat
import subprocess
import time
from pathlib import Path

NT = os.name == "nt"
if NT:
    import _winapi
    import ctypes
    from ctypes import wintypes


def is_link(path):
    """Also a junction, which is how npm and others link folders on Windows. Python takes it for a folder, and whoever walks into it stands in somebody's real files."""
    if os.path.islink(str(path)):
        return True
    try:
        return NT and os.lstat(str(path)).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
    except OSError:
        return False


def link(goal, at, as_git=False):
    """Makes a link. On Windows only administrators and developers may, so there a folder gets a junction and a file is copied. as_git: a file with the goal in it, as git does it there.
    True: it was copied."""
    goal, at = str(goal), str(at)
    if NT:
        goal = goal.replace("/", "\\")
        goal = goal[4:] if goal.startswith("\\\\?\\") and goal[5:6] == ":" else goal  # that is how Windows names the goal of a link that is there, and no junction can be made from it
    try:
        os.symlink(goal, at)
        return False
    except OSError:
        if not NT:
            raise
    there = os.path.abspath(os.path.join(os.path.dirname(at), goal))
    if as_git:
        Path(at).write_bytes(goal.replace("\\", "/").encode("utf-8"))
    elif os.path.isdir(there):
        _winapi.CreateJunction(there, at)
        return False
    else:
        shutil.copy2(there, at)
    return True


def rights(s):
    """What kind of file it is and who may do what. Windows knows only whether a file may be written."""
    if not NT or stat.S_ISLNK(s.st_mode):
        return s.st_mode
    return stat.S_IFMT(s.st_mode) | (0o755 if stat.S_ISDIR(s.st_mode) else 0o644 if s.st_mode & stat.S_IWRITE else 0o444)


def patiently(act):
    """Windows doesn't let go of a file at once when the program that had it open has been ended."""
    for _ in range(40 if NT else 0):
        try:
            return act()
        except PermissionError:
            time.sleep(0.05)
    return act()


def spellings(path, temp=None):
    """The ways in which programs on Windows write one place: with \\, with \\\\ in quoted text, with /, and as the bash of git sees it."""
    if not NT:
        return [str(path)]
    p = path.as_posix()
    return [str(path), str(path).replace("\\", "\\\\"), p, f"/{p[0].lower()}{p[2:]}", *([f"/tmp/{path.relative_to(temp).as_posix()}"] if temp else [])]


# ---------------------------------------------------------------- a command, and all that it starts

if NT:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    resume = ctypes.WinDLL("ntdll").NtResumeProcess
    resume.argtypes = [wintypes.HANDLE]

    class Limits(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", wintypes.DWORD), ("least", ctypes.c_size_t), ("most", ctypes.c_size_t),
                    ("active", wintypes.DWORD), ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]


def start(command, **more):
    """The command, in a group with all that it starts."""
    if not NT:
        return subprocess.Popen(command, start_new_session=True, **more)
    job = subprocess.Popen(command, creationflags=0x4, **more)  # it waits until it is in the group, or its first children could get away
    try:
        limits = Limits(flags=0x2000)  # when Watchdawg ends, by whatever, all in the group ends
        job.group = kernel.CreateJobObjectW(None, None)
        kernel.SetInformationJobObject(job.group, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        kernel.AssignProcessToJobObject(job.group, int(job._handle))
    finally:
        resume(int(job._handle))
    return job


def wait(job, seconds):
    """Its exit code. On Windows nobody could interrupt one long wait, so there it is many short ones."""
    until = time.monotonic() + seconds
    while NT and time.monotonic() < until:
        try:
            return job.wait(0.2)
        except subprocess.TimeoutExpired:
            pass
    return job.wait(max(0.0, until - time.monotonic()) if NT else seconds)


def kill(job):
    """Only what this command started."""
    if NT:
        group, job.group = job.group, None
        if group:
            kernel.TerminateJobObject(group, 1)
            kernel.CloseHandle(group)
        if job.poll() is None:
            job.kill()
        return
    try:
        os.killpg(job.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
