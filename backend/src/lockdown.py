"""The second wall: what the render process gives up before it sees a script.

Everything here works without root, because free hosts do not offer it:
  rlimits   CPU time, memory, file size and open files
  Landlock  file access: system libraries to read, one job folder to write
  seccomp   no sockets, no new processes, no touching other processes

Both are required, so a host without them renders nothing. Landlock needs a
recent kernel, and ALLOW_NO_LANDLOCK=1 is the owner's choice to go without it.
"""

import ctypes
import os
import platform
import resource
import struct

libc = ctypes.CDLL(None, use_errno=True)

EPERM, ENOSYS = 1, 38
PR_SET_DUMPABLE, PR_SET_NO_NEW_PRIVS = 4, 38

# x86-64 system call numbers.
DENIED = {
    "kill": 62, "tkill": 200, "tgkill": 234, "rt_sigqueueinfo": 129, "rt_tgsigqueueinfo": 297, "ptrace": 101, "process_vm_readv": 310, "process_vm_writev": 311,
    "pidfd_open": 434, "pidfd_getfd": 438, "pidfd_send_signal": 424, "process_madvise": 440,
    "fork": 57, "vfork": 58, "execve": 59, "execveat": 322,
    "socket": 41, "connect": 42, "accept": 43, "sendto": 44, "recvfrom": 45, "sendmsg": 46, "recvmsg": 47,
    "bind": 49, "listen": 50, "socketpair": 53, "accept4": 288, "sendmmsg": 307, "recvmmsg": 299,
    "io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427,
    "mount": 165, "umount2": 166, "pivot_root": 155, "chroot": 161, "unshare": 272, "setns": 308,
    "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsmount": 432, "mount_setattr": 442,
    "open_by_handle_at": 304, "name_to_handle_at": 303, "memfd_create": 319, "userfaultfd": 323,
    "bpf": 321, "perf_event_open": 298, "keyctl": 250, "add_key": 248, "request_key": 249,
    "init_module": 175, "finit_module": 313, "delete_module": 176, "kexec_load": 246, "personality": 135,
    "setrlimit": 160, "prlimit64": 302, "link": 86, "linkat": 265, "symlink": 88, "symlinkat": 266,
    "chmod": 90, "fchmod": 91, "fchmodat": 268, "mknod": 133, "mknodat": 259,
}  # fmt: skip


def hide_from_children() -> None:
    """Stop same-user processes reading this one's memory or /proc/<pid>/environ."""
    libc.prctl(PR_SET_DUMPABLE, 0, 0, 0, 0)


def lock_down(job_dir: str, readable: list[str], cpu_seconds: int, memory_mb: int, need_landlock: bool = True) -> dict:
    # Landlock covers only the calling thread and those it starts, so there must be no others yet.
    if len(os.listdir("/proc/self/task")) != 1:
        raise OSError("other threads are already running")
    used = resource.getrusage(resource.RUSAGE_SELF)
    cpu = int(used.ru_utime + used.ru_stime) + cpu_seconds
    for limit, value in (
        (resource.RLIMIT_CPU, cpu),
        (resource.RLIMIT_AS, memory_mb * 1024 * 1024),
        (resource.RLIMIT_FSIZE, 32 * 1024 * 1024),
        (resource.RLIMIT_NOFILE, 128),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(limit, (value, value))
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "no_new_privs refused")
    landlock = _landlock(job_dir, readable)
    if need_landlock and not landlock:
        raise OSError("this kernel has no Landlock")
    _seccomp()
    return {"seccomp": True, "landlock": landlock}


def _seccomp() -> None:
    if platform.machine() != "x86_64":
        raise OSError("the seccomp filter is written for x86-64")

    def stmt(code, k):
        return struct.pack("HBBI", code, 0, 0, k)

    def jump(code, k, yes, no):
        return struct.pack("HBBI", code, yes, no, k)

    load, equal, at_least, any_bit, ret = 0x20, 0x15, 0x35, 0x45, 0x06
    allow, errno, kill = 0x7FFF0000, 0x00050000, 0x80000000
    program = [
        stmt(load, 4), jump(equal, 0xC000003E, 1, 0), stmt(ret, kill),  # x86-64 only
        stmt(load, 0), jump(at_least, 0x40000000, 0, 1), stmt(ret, kill),  # not the x32 numbering
        # glibc falls back to clone() when clone3() is missing, and clone()'s flags can be read here.
        jump(equal, 435, 0, 1), stmt(ret, errno | ENOSYS),
        jump(equal, 56, 0, 4), stmt(load, 16), jump(any_bit, 0x00010000, 1, 0), stmt(ret, errno | EPERM), stmt(ret, allow),
    ]  # fmt: skip
    # fcntl and ioctl can choose which process gets a signal when a pipe has news. That could be the server.
    program += [
        jump(equal, 72, 0, 6), stmt(load, 24), jump(equal, 8, 2, 0), jump(equal, 10, 1, 0), jump(equal, 15, 0, 1),
        stmt(ret, errno | EPERM), stmt(ret, allow),
        jump(equal, 16, 0, 5), stmt(load, 24), jump(equal, 0x8901, 1, 0), jump(equal, 0x8902, 0, 1),
        stmt(ret, errno | EPERM), stmt(ret, allow),
    ]  # fmt: skip
    for number in DENIED.values():
        program += [jump(equal, number, 0, 1), stmt(ret, errno | EPERM)]
    program.append(stmt(ret, allow))

    code = ctypes.create_string_buffer(b"".join(program))
    fprog = ctypes.create_string_buffer(struct.pack("HxxxxxxP", len(program), ctypes.addressof(code)))
    set_filter, every_thread = 1, 1
    if libc.syscall(317, set_filter, every_thread, fprog):
        raise OSError(ctypes.get_errno(), "seccomp refused")


def _landlock(job_dir: str, readable: list[str]) -> bool:
    create, add_rule, restrict = 444, 445, 446
    version = libc.syscall(create, None, 0, 1)
    if version < 1:
        return False
    execute, write, read_file, read_dir = 1, 2, 4, 8
    everything = (1 << (13 + (version >= 2) + (version >= 3))) - 1
    attr = ctypes.create_string_buffer(struct.pack("Q", everything))
    ruleset = libc.syscall(create, attr, 8, 0)
    if ruleset < 0:
        return False
    rules = [(p, execute | read_file | read_dir) for p in readable] + [("/dev/null", read_file | write)]
    rules += [("/dev/urandom", read_file), (job_dir, everything & ~execute)]
    for path, access in rules:
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except FileNotFoundError:
            continue
        rule = ctypes.create_string_buffer(struct.pack("=Qi", access, fd))
        failed = libc.syscall(add_rule, ruleset, 1, rule, 0)
        os.close(fd)
        if failed:
            raise OSError(ctypes.get_errno(), f"Landlock rule refused for {path}")
    failed = libc.syscall(restrict, ruleset, 0)
    os.close(ruleset)
    return not failed
