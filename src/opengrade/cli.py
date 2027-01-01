"""命令行入口：open-grade [--port 8765] [--data 目录]"""
import argparse
import os
import secrets
import socket
import sys
import threading
import webbrowser


def free_port(host, port):
    for p in range(port, port + 20):
        with socket.socket() as s:
            if os.name == "posix":  # 刚关掉又打开时，沿用原来的端口
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):  # Windows 终端默认编码印不出中文
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if argv[:1] == ["plugin"]:
        from . import plugin_cli
        return plugin_cli.main(argv[1:])
    parser = argparse.ArgumentParser(prog="open-grade", description="OpenGrade 阅卷台。写插件请看 open-grade plugin --help")
    parser.add_argument("--host", default="127.0.0.1", help="默认只允许本机访问；填 0.0.0.0 时局域网可访问，并自动启用访问口令")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data", help="数据目录，默认为用户目录下的 OpenGrade数据")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    parser.add_argument("--demo", action="store_true", help="启动时建一场演示考试")
    args = parser.parse_args(argv)
    if args.data:
        os.environ["OPENGRADE_HOME"] = args.data

    import uvicorn

    from .app import create_app
    from .store import home

    port = free_port(args.host, args.port)
    if port is None:
        print(f"端口 {args.port} 到 {args.port + 19} 都被占用了，请用 --port 换一个。", file=sys.stderr)
        return 1
    local = args.host in ("127.0.0.1", "localhost", "::1")
    token = None if local else os.environ.get("OPENGRADE_TOKEN") or secrets.token_urlsafe(18)
    url = f"http://127.0.0.1:{port}/" + (f"?token={token}" if token else "")
    page = url
    if args.demo:
        page = f"{url}#/demo"      # 由网页来建，好按浏览器的语言选演示卷
    print(f"\n  OpenGrade 已启动 Running at：{url}\n  数据目录 Data folder：{home()}")
    if token:
        print("  局域网设备请把 127.0.0.1 换成这台电脑的 IP，并保留 token。口令等于全部权限，不要外传。\n  On other devices, replace 127.0.0.1 with this computer's IP and keep the token private.")
    print("  关闭这个窗口就会停止。Close this window to stop.\n", flush=True)
    if not args.no_open:
        threading.Timer(1.0, webbrowser.open, [page]).start()
    uvicorn.run(create_app(token, port), host=args.host, port=port, log_level="warning")
    return 0
