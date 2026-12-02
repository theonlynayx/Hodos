import json
import secrets
import socket
import subprocess
import sys
import time
from queue import Queue
from threading import Thread

import httpx


def test_child_serves_real_requests_and_releases_port_after_parent_pipe_closes():
    with subprocess.Popen(
        [sys.executable, "-I", "-u", "-m", "hodos", "serve"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        assert child.stdin is not None and child.stdout is not None
        input_pipe, output_pipe = child.stdin, child.stdout
        token = secrets.token_urlsafe(32)
        startup = json.dumps({"token": token, "origin": "http://127.0.0.1:1420"}).encode()
        messages: Queue[bytes] = Queue()
        Thread(target=lambda: messages.put(output_pipe.readline()), daemon=True).start()
        try:
            input_pipe.write(startup + b"\n")
            input_pipe.flush()
            port = json.loads(messages.get(timeout=10))["port"]
            assert isinstance(port, int) and 0 < port < 65536
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", timeout=1, trust_env=False
            ) as http:
                for _ in range(30):
                    try:
                        response = http.get(
                            "/v1/health", headers={"Authorization": f"Bearer {token}"}
                        )
                        break
                    except httpx.ConnectError:
                        time.sleep(0.05)
                else:
                    raise AssertionError("Engine did not accept connections")
                assert response.json() == {"status": "ok"}
                assert http.get("/v1/health").status_code == 401
                capabilities = http.get(
                    "/v1/capabilities",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=15,
                )
                assert capabilities.status_code == 200
                assert capabilities.json()["memory_total_bytes"] > 0
            input_pipe.close()
            assert child.wait(timeout=5) == 0
            with socket.socket() as probe:
                probe.settimeout(1)
                assert probe.connect_ex(("127.0.0.1", port)) != 0
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


def test_startup_rejects_non_desktop_origin_and_hides_credential():
    token = secrets.token_urlsafe(32)
    process = subprocess.run(
        [sys.executable, "-I", "-u", "-m", "hodos", "serve"],
        input=json.dumps({"token": token, "origin": "http://example.com"}).encode() + b"\n",
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert process.returncode == 1
    assert process.stdout == b""
    assert b"ValidationError" in process.stderr
    assert token.encode() not in process.stderr
