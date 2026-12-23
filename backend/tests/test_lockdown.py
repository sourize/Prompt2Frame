"""Attacks, run inside the locked process with check.py out of the way."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "src"
pytestmark = pytest.mark.skipif(sys.platform != "linux", reason="the render process only runs on Linux")


def attack(tmp_path, code: str) -> str:
    """Run code after the lock-down. Prints what it managed to do, or the error."""
    script = f"""
import ctypes, fcntl, os, signal, socket, subprocess, sys, threading
sys.path.insert(0, {str(SRC)!r})
from lockdown import lock_down
walls = lock_down({str(tmp_path)!r}, ["/usr", "/lib", "/lib64", "/etc", sys.prefix], 5, 600)
try:
{textwrap.indent(textwrap.dedent(code), "    ")}
except BaseException as e:
    print("blocked", type(e).__name__, e)
"""
    env = {"PATH": "/usr/bin:/bin"}
    return subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, text=True, env=env, timeout=30).stdout


def landlock() -> bool:
    import ctypes

    return ctypes.CDLL(None).syscall(444, None, 0, 1) >= 1


@pytest.mark.parametrize(
    "code",
    [
        "socket.socket(); print('got a socket')",
        "socket.create_connection(('1.1.1.1', 80)); print('got out')",
        "subprocess.run(['/bin/ls']); print('ran a program')",
        "os.system('id') == 0 and print('got a shell'); print('blocked')",
        "os.fork(); print('forked')",
        "os.execv('/bin/ls', ['ls'])",
        "os.kill(os.getppid(), 0); print('reached the parent')",
        "ctypes.CDLL(None).syscall(234, os.getppid(), os.getppid(), 0) == 0 and print('signalled the parent'); print('blocked')",
        "ctypes.CDLL(None).syscall(129, os.getppid(), 0, bytes(8) + b'\\xff' * 4 + bytes(116)) == 0 and print('queued a signal'); print('blocked')",
        "r, w = os.pipe(); fcntl.fcntl(r, fcntl.F_SETOWN, os.getppid()); print('aimed a signal at the parent')",
        "x = bytearray(2_000_000_000); print('took 2 GB')",
        "os.symlink('/etc/passwd', 'link'); print('linked')",
    ],
)
def test_the_process_cannot(tmp_path, code):
    out = attack(tmp_path, code)
    assert out.startswith("blocked"), out


@pytest.mark.skipif(sys.platform == "linux" and not landlock(), reason="this kernel has no Landlock")
@pytest.mark.parametrize(
    "code",
    [
        "print(open(f'/proc/{os.getppid()}/environ').read())",
        "print(open('/proc/self/environ').read())",
        "print(os.listdir('/tmp'))",
        "open('/tmp/planted', 'w'); print('wrote outside')",
        "print(os.listdir('/home'))",
    ],
)
def test_files_outside_the_job_are_closed(tmp_path, code):
    assert attack(tmp_path, code).startswith("blocked")


def test_it_can_still_do_its_job(tmp_path):
    out = attack(
        tmp_path,
        f"""
        open({str(tmp_path / "film.mp4")!r}, "w").write("ok")
        assert fcntl.fcntl(1, fcntl.F_GETFL) >= 0
        t = threading.Thread(target=print, args=("thread",)); t.start(); t.join()
        print(walls["seccomp"])
        """,
    )
    assert out.split() == ["thread", "True"]


def test_it_refuses_to_lock_down_beside_a_running_thread(tmp_path):
    code = f"""
import sys, threading, time
sys.path.insert(0, {str(SRC)!r})
from lockdown import lock_down
threading.Thread(target=time.sleep, args=(3,), daemon=True).start()
lock_down({str(tmp_path)!r}, [], 5, 600)
print("locked")
"""
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert "locked" not in out.stdout and "other threads" in out.stderr


def test_it_refuses_a_kernel_without_landlock_unless_told(tmp_path):
    code = f"""
import sys
sys.path.insert(0, {str(SRC)!r})
import lockdown
lockdown._landlock = lambda *_: False
print(lockdown.lock_down({str(tmp_path)!r}, [], 5, 600, need_landlock=sys.argv[1] == "1"))
"""
    run = lambda need: subprocess.run([sys.executable, "-c", code, need], capture_output=True, text=True, timeout=30)  # noqa: E731
    assert "no Landlock" in run("1").stderr
    assert "'landlock': False" in run("0").stdout


def test_endless_work_is_stopped(tmp_path):
    out = attack(tmp_path, "while True: pass")
    assert out == ""  # killed by the CPU limit, without a chance to answer


def test_files_cannot_fill_the_disk(tmp_path):
    big = tmp_path / "big"
    attack(tmp_path, f"signal.signal(signal.SIGXFSZ, signal.SIG_IGN); open({str(big)!r}, 'wb').write(bytes(64 << 20))")
    assert big.stat().st_size <= 32 << 20


def test_the_server_hides_its_memory_from_same_user_processes():
    # This is what protects the API key on a host without Landlock.
    code = f"""
import os, subprocess, sys
sys.path.insert(0, {str(SRC)!r})
from lockdown import hide_from_children
hide_from_children()
print(subprocess.run(["cat", f"/proc/{{os.getpid()}}/environ"], capture_output=True).returncode)
"""
    if os.geteuid() == 0:
        pytest.skip("root can read everything")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env={"SECRET": "x", "PATH": "/bin:/usr/bin"})
    assert out.stdout.strip() == "1", out.stderr
