"""python -m animora: starts the studio on this computer only, and opens it in the browser."""
from __future__ import annotations
import argparse, os, socket, sys, threading, time, webbrowser


def main() -> int:
    a = argparse.ArgumentParser(prog="animora", description="Animora Studio")
    a.add_argument("--no-browser", action="store_true")
    a.add_argument("--check", action="store_true", help="list what works on this computer, then exit")
    a.add_argument("--stop", action="store_true", help="stop a running studio")
    arg = a.parse_args()
    from .config import settings
    pid = settings.data / "animora.pid"
    if arg.stop:
        return stop(pid)
    if arg.check:
        from .hardware import capabilities, machine
        m = machine()
        print(f"{m['system']} {m['version']} | {m['chip']} | {m['memory_gb']} GB memory | {m['disk_free_gb']} GB free | {m['accelerator']}")
        for c in capabilities():
            print(f"{c['status']:>13}  {c['name']}: {c['detail']}")
        return 0
    url = f"http://127.0.0.1:{settings.port}"
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", settings.port)) == 0:
            print(f"Animora Studio is already running at {url}")
            if not arg.no_browser:
                webbrowser.open(url)
            return 0
    import uvicorn
    from .api.app import create
    pid.write_text(str(os.getpid()))
    if not arg.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()
    print(f"Animora Studio is running at {url}\nKeep this window open. Close it, or press Ctrl+C, to stop.")
    try:
        uvicorn.run(create(), host="127.0.0.1", port=settings.port, log_level="warning", server_header=False, timeout_graceful_shutdown=3)
    finally:
        pid.unlink(missing_ok=True)
    return 0


def stop(pid) -> int:
    import psutil
    try:
        p = psutil.Process(int(pid.read_text()))
        if "animora" not in " ".join(p.cmdline()):
            raise psutil.NoSuchProcess(p.pid)
        kids = p.children(recursive=True)
        for q in [*kids, p]:
            q.terminate()
        psutil.wait_procs([*kids, p], timeout=8)
        print("Animora Studio has stopped. A film that was rendering continues at the next start.")
    except (OSError, ValueError, psutil.Error):
        print("Animora Studio is not running.")
    pid.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
