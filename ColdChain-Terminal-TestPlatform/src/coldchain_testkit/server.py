"""Launch the TCP ingest service and HTTP API."""
from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
import threading

from .http_api import make_http_server
from .service import ColdChainService
from .tcp_server import make_tcp_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Cold-chain TCP ingest + REST API demo server")
    parser.add_argument("--host", default="127.0.0.1", help="bind address; use 0.0.0.0 only on a trusted network")
    parser.add_argument("--http-port", type=int, default=8000)
    parser.add_argument("--tcp-port", type=int, default=1001)
    parser.add_argument("--db", default=os.getenv("COLDCHAIN_DB", "data/coldchain.db"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    service = ColdChainService(
        args.db,
        device_key=os.getenv("COLDCHAIN_DEVICE_KEY", "demo-device-key"),
        username=os.getenv("COLDCHAIN_USER", "admin"),
        password=os.getenv("COLDCHAIN_PASSWORD", "coldchain123"),
        offline_after_ms=int(os.getenv("COLDCHAIN_OFFLINE_MS", "30000")),
    )
    tcp = make_tcp_server(args.host, args.tcp_port, service)
    http = make_http_server(args.host, args.http_port, service)
    tcp_thread = threading.Thread(target=tcp.serve_forever, name="tcp-ingest", daemon=True)
    tcp_thread.start()
    print(f"TCP ingest listening on {args.host}:{args.tcp_port}", flush=True)
    print(f"HTTP API listening on http://{args.host}:{args.http_port}", flush=True)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        print("Stopping ColdChain server...")
    finally:
        http.shutdown()
        http.server_close()
        tcp.shutdown()
        tcp.server_close()
        tcp_thread.join(timeout=2)


if __name__ == "__main__":
    main()
