"""Run the backend for the desktop app, and stop it when the app is gone.

Usage: backend_launcher.py <module> [arguments], the same as ``python -m``.

The app holds the other end of this process's standard input and never writes
to it. The pipe closes when the app exits, however it exits: a crash or a
force-quit cannot leave the backend running and holding its port.
"""

import os
import runpy
import signal
import sys
import threading
import time

STOP_GRACE_SECONDS = 5.0


def _stop_when_the_app_is_gone() -> None:
    while sys.stdin.buffer.read(4096):
        pass
    if sys.platform == "win32":
        os._exit(1)
    # The app starts this process as the leader of its own group, so the group
    # is the backend and everything it started (the PDF browser).
    own_group = os.getpgid(0) == os.getpid()
    if own_group:
        os.killpg(0, signal.SIGTERM)
    else:
        os.kill(os.getpid(), signal.SIGTERM)
    time.sleep(STOP_GRACE_SECONDS)
    if own_group:
        os.killpg(0, signal.SIGKILL)
    os._exit(1)


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit("usage: backend_launcher.py <module> [arguments]")
    threading.Thread(target=_stop_when_the_app_is_gone, daemon=True).start()
    sys.argv = sys.argv[1:]
    runpy.run_module(sys.argv[0], run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main()
