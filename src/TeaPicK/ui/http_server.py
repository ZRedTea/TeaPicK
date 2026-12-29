from __future__ import annotations

import shutil
import socket
from pathlib import Path

NO_CACHE_HEADERS: dict[str, str] = {
    "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
}


def clear_webview_http_cache(webview_cache_dir: Path) -> None:
    """仅清理 WebView2 的 HTTP/代码缓存目录，保留 Local Storage 等用户偏好数据。"""
    default_dir = Path(webview_cache_dir) / "EBWebView" / "Default"
    for name in ("Cache", "Code Cache"):
        target = default_dir / name
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)


def _is_port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", int(port)))
            return True
        except OSError:
            return False


def build_no_cache_server_class():
    """构建带强制禁缓存响应头的 BottleServer 子类，防止 WebView2 缓存旧版前端资源。"""
    import json
    import os
    import threading

    import bottle
    from webview import _state
    from webview.http import (
        BottleServer,
        SSLWSGIRefServer,
        ThreadedAdapter,
        _get_random_port,
        logger,
    )
    from webview.util import abspath, is_app, is_local_url

    class NoCacheBottleServer(BottleServer):
        @classmethod
        def start_server(
            cls,
            urls: list[str],
            http_port: int | None,
            keyfile: None = None,
            certfile: None = None,
        ) -> tuple[str, str | None, BottleServer]:
            apps = [u for u in urls if is_app(u)]
            server = cls()

            if len(apps) > 0:
                app = apps[0]
                common_path = "."
            else:
                local_urls = [u.split("#")[0] for u in urls if is_local_url(u)]
                common_path = os.path.commonpath(local_urls) if len(local_urls) > 0 else None
                if common_path is not None and not os.path.isdir(abspath(common_path)):
                    common_path = os.path.dirname(common_path)
                logger.debug(f"Common path for local URLs: {common_path}")
                server.root_path = abspath(common_path) if common_path is not None else None
                logger.debug(f"HTTP server root path: {server.root_path}")
                app = bottle.Bottle()

                @app.post(f"/js_api/{server.uid}")
                def js_api():
                    bottle.response.headers["Access-Control-Allow-Origin"] = "*"
                    bottle.response.headers["Access-Control-Allow-Methods"] = (
                        "PUT, GET, POST, DELETE, OPTIONS"
                    )
                    bottle.response.headers["Access-Control-Allow-Headers"] = (
                        "Origin, Accept, Content-Type, X-Requested-With, X-CSRF-Token"
                    )

                    body = json.loads(bottle.request.body.read().decode("utf-8"))
                    if body["uid"] in server.js_callback:
                        return json.dumps(server.js_callback[body["uid"]](body))
                    logger.error(f'JS callback function is not set for window {body["uid"]}')

                @app.route("/")
                @app.route("/<file:path>")
                def asset(file="index.html"):
                    if not server.root_path:
                        return ""
                    return bottle.static_file(
                        file or "index.html",
                        root=server.root_path,
                        etag=False,
                        headers=NO_CACHE_HEADERS,
                    )

            server.root_path = abspath(common_path) if common_path is not None else None
            if http_port is not None and _is_port_available(http_port):
                server.port = int(http_port)
            else:
                server.port = _get_random_port()

            if keyfile and certfile:
                server_adapter = SSLWSGIRefServer()
                server_adapter.port = server.port
                setattr(server_adapter, "pywebview_keyfile", keyfile)
                setattr(server_adapter, "pywebview_certfile", certfile)
            else:
                server_adapter = ThreadedAdapter

            server.thread = threading.Thread(
                target=lambda: bottle.run(
                    app=app,
                    server=server_adapter,
                    port=server.port,
                    quiet=not _state["debug"],
                ),
                daemon=True,
            )
            server.thread.start()

            server.running = True
            protocol = "https" if keyfile and certfile else "http"
            server.address = f"{protocol}://127.0.0.1:{server.port}/"
            cls.common_path = common_path
            server.js_api_endpoint = f"{server.address}js_api/{server.uid}"

            return server.address, common_path, server

    return NoCacheBottleServer
