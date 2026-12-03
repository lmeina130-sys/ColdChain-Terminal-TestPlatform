"""Threaded TCP receiver for the BC20 terminal's delimited key-value frames."""
from __future__ import annotations

import logging
import socketserver
from typing import Type

from .protocol import FrameDecoder, ProtocolError
from .service import ColdChainService


class _TCPHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        decoder = FrameDecoder()
        self.request.settimeout(90)
        peer = self.client_address
        log = logging.getLogger("coldchain.tcp")
        try:
            while True:
                chunk = self.request.recv(1024)
                if not chunk:
                    return
                try:
                    frames = decoder.feed(chunk)
                except ProtocolError as exc:
                    log.warning("rejected TCP stream from %s: %s", peer, exc)
                    return
                for raw_frame in frames:
                    try:
                        result = self.server.service.ingest_frame(raw_frame)  # type: ignore[attr-defined]
                        log.info("accepted device=%s packet=%s peer=%s",
                                 result["device_id"], result["packet_id"], peer)
                    except ProtocolError as exc:
                        log.warning("rejected frame from %s: %s", peer, exc)
        except OSError as exc:
            log.debug("TCP client %s disconnected: %s", peer, exc)


class ColdChainTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address: tuple[str, int], service: ColdChainService):
        self.service = service
        super().__init__(address, _TCPHandler)


def make_tcp_server(host: str, port: int, service: ColdChainService) -> ColdChainTCPServer:
    return ColdChainTCPServer((host, port), service)
