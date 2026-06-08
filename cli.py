#!/usr/bin/env python3
"""MemoryNote3 headless server (no GUI).

  python cli.py serve              # ZMQ only
  python cli.py serve --http       # ZMQ + HTTP API
  python cli.py version
"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import time

from bootstrap import ensure_memories_file, load_engine
from context_store import ContextStore
from version import __version__


def cmd_serve(args: argparse.Namespace) -> int:
    from zmq_server import MemoryZMQServer

    engine = load_engine()
    ctx = ContextStore()
    ensure_memories_file()

    rep = args.rep or os.environ.get("MEMORYNOTE3_ZMQ_REP", "tcp://127.0.0.1:8775")
    pub = args.pub or os.environ.get("MEMORYNOTE3_ZMQ_PUB", "tcp://127.0.0.1:8776")

    zmq_server = MemoryZMQServer(engine=engine, context_store=ctx, rep_addr=rep, pub_addr=pub)
    zmq_server.start()
    print(f"MemoryNote3 v{__version__}")
    print(f"  memories: {engine.total_count} entries")
    print(f"  ZMQ REP:  {rep}")
    print(f"  ZMQ PUB:  {pub}")

    http_server = None
    if args.http:
        from api_server import MemoryAPIServer

        port = args.http_port
        http_server = MemoryAPIServer(engine=engine, context_store=ctx, port=port)
        http_server.start()
        print(f"  HTTP API: http://127.0.0.1:{port}")

    print("Press Ctrl+C to stop.")

    stop = False

    def _handle(_sig, _frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle)

    try:
        while not stop:
            time.sleep(0.5)
    finally:
        zmq_server.stop()
        if http_server:
            http_server.stop()
        if engine.is_dirty:
            engine.save_to_file(ensure_memories_file())
            print("Saved memories.")

    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="memorynote3", description="MemoryNote3 CLI")
    sub = parser.add_subparsers(dest="command")

    p_serve = sub.add_parser("serve", help="Run ZMQ (and optional HTTP) server")
    p_serve.add_argument("--http", action="store_true", help="Also start HTTP API")
    p_serve.add_argument("--http-port", type=int, default=8777)
    p_serve.add_argument("--rep", default=None, help="ZMQ REP bind address")
    p_serve.add_argument("--pub", default=None, help="ZMQ PUB bind address")
    p_serve.set_defaults(func=cmd_serve)

    p_ver = sub.add_parser("version", help="Print version")
    p_ver.set_defaults(func=lambda _a: (print(__version__) or 0))

    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
