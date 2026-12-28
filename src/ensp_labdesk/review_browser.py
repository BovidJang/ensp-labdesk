"""Serve one immutable draft to the local browser. Stop after its first decision or expiry."""
from __future__ import annotations

import secrets
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class ReviewServer(ThreadingHTTPServer):
    def __init__(self, page: bytes):
        super().__init__(("127.0.0.1", 0), ReviewHandler)
        self.page = page
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"
        self.route = "/" + secrets.token_urlsafe(32)
        self.deadline = time.monotonic() + 600
        self.served = threading.Event()
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.decision = "expired"

    def handle_error(self, request, client_address):
        # A closed tab must not write a traceback or the review URL into an MCP log.
        pass


class ReviewHandler(BaseHTTPRequestHandler):
    server: ReviewServer
    timeout = 5

    def log_message(self, *args):
        pass

    def reply(self, code, body=b""):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def valid(self):
        s = self.server
        return (self.path == s.route and self.headers.get("Host") == s.host
                and not s.done.is_set() and time.monotonic() < s.deadline)

    def do_GET(self):
        if not self.valid():
            self.reply(404)
            return
        self.reply(200, self.server.page)
        self.server.served.set()

    def do_POST(self):
        s = self.server
        if (not self.valid() or not s.served.is_set() or self.headers.get("Origin") != s.origin
                or self.headers.get("Content-Length") != "8"):
            self.reply(403)
            return
        decision = self.rfile.read(8)
        if decision not in (b"approved", b"rejected"):
            self.reply(400)
            return
        with s.lock:
            if not self.valid():
                self.reply(409)
                return
            self.reply(204)
            s.decision = decision.decode("ascii")
            s.done.set()


def run(page: bytes):
    with ReviewServer(page) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True)
        thread.start()
        try:
            if not webbrowser.open_new_tab(server.origin + server.route):
                return "unavailable"
            server.done.wait(max(0, server.deadline - time.monotonic()))
            return server.decision
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    print(run(sys.stdin.buffer.read()), flush=True)
