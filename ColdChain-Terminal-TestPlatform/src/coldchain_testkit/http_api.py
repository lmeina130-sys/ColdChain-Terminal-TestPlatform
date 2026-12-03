"""Small REST API used as the software-under-test for the integration tests."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import re
from urllib.parse import parse_qs, urlparse

from .service import ColdChainService


def make_handler(service: ColdChainService):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ColdChainTestServer/1.0"

        def log_message(self, fmt: str, *args) -> None:
            logging.getLogger("coldchain.http").info("%s - %s", self.address_string(), fmt % args)

        def _send(self, status: int, payload) -> None:
            body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict:
            raw_length = self.headers.get("Content-Length", "0")
            try:
                length = int(raw_length)
            except ValueError as exc:
                raise ValueError("invalid Content-Length") from exc
            if not 0 < length <= 65536:
                raise ValueError("request body must be 1..65536 bytes")
            try:
                value = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("invalid JSON body") from exc
            if not isinstance(value, dict):
                raise ValueError("JSON object required")
            return value

        def _token(self) -> str | None:
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return None
            return auth[7:].strip()

        def _authorized(self) -> bool:
            return service.authenticate(self._token())

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if path == "/health":
                self._send(200, {"ok": True})
                return
            if not self._authorized():
                self._send(401, {"error": "login required"})
                return
            if path == "/api/dashboard":
                self._send(200, service.dashboard())
                return
            if path == "/api/devices":
                self._send(200, service.list_devices())
                return
            if path == "/api/alarms":
                self._send(200, service.list_alarms())
                return
            match = re.fullmatch(r"/api/devices/([A-Za-z0-9_-]{1,48})/history", path)
            if match:
                query = parse_qs(parsed.query)
                try:
                    limit = int(query.get("limit", ["100"])[0])
                except ValueError:
                    self._send(400, {"error": "limit must be an integer"})
                    return
                result = service.history(match.group(1), limit)
                if result is None:
                    self._send(404, {"error": "device not found"})
                else:
                    self._send(200, result)
                return
            self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            if path == "/api/login":
                try:
                    body = self._body()
                except ValueError as exc:
                    self._send(400, {"error": str(exc)})
                    return
                username = body.get("username")
                password = body.get("password")
                if not isinstance(username, str) or not isinstance(password, str):
                    self._send(400, {"error": "username and password must be strings"})
                    return
                token = service.login(username, password)
                if token is None:
                    self._send(401, {"error": "invalid credentials"})
                else:
                    self._send(200, {"token": token})
                return
            if path == "/api/logout":
                if not self._authorized():
                    self._send(401, {"error": "login required"})
                    return
                token = self._token()
                service.logout(token or "")
                self._send(200, {"ok": True})
                return
            self._send(404, {"error": "not found"})

        def do_PUT(self) -> None:
            if not self._authorized():
                self._send(401, {"error": "login required"})
                return
            path = urlparse(self.path).path.rstrip("/")
            try:
                body = self._body()
            except ValueError as exc:
                self._send(400, {"error": str(exc)})
                return
            match = re.fullmatch(r"/api/devices/([A-Za-z0-9_-]{1,48})/threshold", path)
            if match:
                try:
                    updated = service.update_threshold(match.group(1), body)
                except ValueError as exc:
                    self._send(400, {"error": str(exc)})
                    return
                if updated:
                    self._send(200, {"ok": True})
                else:
                    self._send(404, {"error": "device not found"})
                return
            match = re.fullmatch(r"/api/alarms/(\d+)/ack", path)
            if match:
                updated = service.acknowledge_alarm(int(match.group(1)))
                self._send(200, {"ok": True} if updated else {"error": "alarm not found"})
                return
            self._send(404, {"error": "not found"})

        def do_DELETE(self) -> None:
            self._send(405, {"error": "method not allowed"})

    return Handler


def make_http_server(host: str, port: int, service: ColdChainService) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(service))
