from __future__ import annotations

import argparse

import uvicorn

from .cli import run_cli
from .web import create_app


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Armbian USB 串口管理工具")
    subparsers = parser.add_subparsers(dest="mode")

    subparsers.add_parser("cli", help="启动 CLI 菜单")

    web_parser = subparsers.add_parser("web", help="启动 Web 服务")
    web_parser.add_argument("--host", default="127.0.0.1", help="监听地址")
    web_parser.add_argument("--port", default=8765, type=int, help="监听端口")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    mode = args.mode or "cli"

    if mode == "cli":
        return run_cli()

    if mode == "web":
        app = create_app()
        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
        return 0

    parser.error(f"未知模式: {mode}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
