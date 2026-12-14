"""Tests for the Rust-accelerated batch fetcher and Python fallback parity."""
from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from intel_sources.rust_fetcher import fetch_batch_urls, find_rust_binary, is_safe_public_url


class _StubHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path == "/feed":
            body = b'{"source":"stub","items":3}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/big":
            body = b"A" * 4096
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):  # noqa: A002
        return


@pytest.fixture()
def local_http_server():
    server = HTTPServer(("127.0.0.1", 0), _StubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


def test_ssrf_blocks_private_and_bad_schemes():
    for bad in (
        "file:///etc/passwd",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "https://user:pass@example.com/",
    ):
        ok, err = is_safe_public_url(bad)
        assert not ok
        assert err and err.startswith("SECURITY-BLOCK")


def test_python_fallback_and_rust_parity(local_http_server):
    urls = [
        f"{local_http_server}/feed",
        f"{local_http_server}/big",
        f"{local_http_server}/missing",
        "http://169.254.169.254/latest/meta-data/",
    ]
    py_res = fetch_batch_urls(
        urls,
        max_bytes=2048,
        prefer_rust=False,
        allow_loopback_for_tests=True,
    )
    assert len(py_res) == 4
    assert py_res[0].ok and py_res[0].body == '{"source":"stub","items":3}' and py_res[0].engine == "python"
    assert not py_res[1].ok and py_res[1].error == "response_too_large"
    assert not py_res[2].ok and py_res[2].status == 404
    assert not py_res[3].ok

    binary = find_rust_binary()
    if binary is None:
        pytest.skip("Rust binary not compiled yet")

    rs_res = fetch_batch_urls(
        urls,
        max_bytes=2048,
        prefer_rust=True,
        allow_loopback_for_tests=True,
    )
    assert len(rs_res) == 4
    assert [r.ok for r in rs_res] == [r.ok for r in py_res]
    assert [r.status for r in rs_res] == [r.status for r in py_res]
    assert rs_res[0].body == py_res[0].body
    assert rs_res[0].engine == "rust"
    assert rs_res[1].error == "response_too_large"
    assert rs_res[3].error and rs_res[3].error.startswith("SECURITY-BLOCK")
