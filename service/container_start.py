"""Container entry point. The native gateway continues to default to loopback."""
import fcntl
import os
from pathlib import Path

from gateway import Gateway, MAX_BODY, init, serve

HOME = Path("/data/state")
PORT = 8765


def main():
    os.umask(0o077)
    # Lock before initializing. Never repair or replace an existing partial state.
    with Path("/data/.instance.lock").open("a") as instance:
        fcntl.flock(instance, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not HOME.exists():
            init(HOME)
        if not (HOME / "workspace").is_dir():
            raise SystemExit("Incomplete /data/state. Check the mounted volume before starting.")
        with (HOME / "gateway.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            app = Gateway(HOME, PORT, os.environ.get("EVO_ORIGIN", ""))
            serve(app, host="0.0.0.0", port=PORT, threads=4, connection_limit=64,
                  max_request_body_size=MAX_BODY, channel_timeout=90, expose_tracebacks=False)


if __name__ == "__main__":
    main()
