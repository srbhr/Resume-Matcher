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


def _stop_when_the_app_is_gone() -> None:
    # os.read, not sys.stdin: a thread waiting in sys.stdin.buffer.read() holds
    # that reader's lock. When the module ends by itself, the interpreter's
    # shutdown waits a second for the lock and then aborts, and the module's
    # exit code is lost.
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        # The pipe broke without a clean end. The app is gone all the same.
        pass
    # The app starts this process as the leader of its own group, so the group
    # is the backend and everything it started. It is killed outright: SIGTERM
    # to the group would end this process as well, before it could follow up
    # on a descendant that ignores the signal, and with the app gone nobody is
    # waiting for an answer. Windows has no process groups; what the backend
    # started is left running there (apps/desktop/PLAN.md, item 17).
    if sys.platform != "win32" and os.getpgid(0) == os.getpid():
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
