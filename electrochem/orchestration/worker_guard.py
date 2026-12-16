"""Linux exec trampoline: arm parent-death signal before importing solver."""
import ctypes
import os
import signal
import sys


def main():
    parent = int(sys.argv[1])
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform != 'linux' or libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
        raise RuntimeError('parent death fencing unavailable')
    if os.getppid() != parent:
        raise SystemExit(125)
    os.execvp(sys.argv[2], sys.argv[2:])

if __name__ == '__main__':
    main()
