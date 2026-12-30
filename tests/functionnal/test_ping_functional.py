import socket
import subprocess
import sys
import time

import requests


def test_ping_functional(tmp_path):
    """Run the CLI without a reload worker and check its own HTTP server."""
    host = "127.0.0.1"
    with socket.socket() as probe:
        probe.bind((host, 0))
        port = probe.getsockname()[1]

    url = f"http://{host}:{port}/ping"
    log = tmp_path / "server.log"
    with log.open("wb") as output, requests.Session() as session:
        session.trust_env = False
        process = subprocess.Popen(
            [
                sys.executable, "-m", "rf_rag.cli.main", "serve",
                "--host", host, "--port", str(port), "--no-reload",
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise AssertionError(log.read_text(encoding="utf-8", errors="replace"))
                try:
                    response = session.get(url, timeout=1)
                except (requests.ConnectionError, requests.Timeout):
                    time.sleep(0.1)
                    continue
                break
            else:
                raise AssertionError(f"Timeout waiting for {url}: {log.read_text(errors='replace')}")

            assert process.poll() is None
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "ok"
            assert data["name"] == "rf-rag"
            assert data["version"]
        finally:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
