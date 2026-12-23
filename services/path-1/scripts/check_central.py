"""Run Central's existing live contract function against an isolated loopback demo."""
import argparse
import asyncio
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import build_opener, ProxyHandler


def main(argv=None):
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("central", type=Path, nargs="?", default=root.parent / "central",
                        help="Central service directory (defaults to the sibling central directory)")
    central = parser.parse_args(argv).central.resolve()
    test = central / "tests/contract/test_path_contract.py"
    if not test.is_file():
        parser.error(f"Cannot find {test}. Pass the local services/central directory.")

    with TemporaryDirectory(prefix="path1-contract-") as temp:
        run_contract(root, central, test, Path(temp) / "contract.sqlite3")


def run_contract(root, central, test, database):
    token = secrets.token_urlsafe(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PATH1_DATABASE=str(database), JEV_API_KEY="", BERRI_SERVICE_TOKEN=token,
               NO_PROXY="127.0.0.1,localhost")
    process = subprocess.Popen(
        [sys.executable, "-B", "-m", "uvicorn", "app.main:create_app", "--factory",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        env=env, cwd=root,
    )
    try:
        opener = build_opener(ProxyHandler({}))
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Demo server stopped before health check")
            try:
                with opener.open(url + "/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError("Demo failed to start")
        # This process imports Central's app package; the Path 1 app runs in the child.
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(central))
        os.environ.update(CONTRACT_PATH_1_URL=url, CONTRACT_PATH_1_TOKEN=token,
                          NO_PROXY="127.0.0.1,localhost")
        suite = runpy.run_path(str(test))
        asyncio.run(suite["test_live_path_service"]("path_1"))
        print("PASS: Central test_live_path_service(path_1) over HTTP")
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


if __name__ == "__main__":
    main()
