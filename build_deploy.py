# -*- coding: utf-8 -*-
"""
构建独立部署目录：
1. 复制服务运行所需代码、素材、迁移和本地数据库；
2. 生成部署目录内的运行入口 `server.py`；
3. 生成部署目录内的依赖文件和说明文档。
"""
from __future__ import annotations

import shutil
from pathlib import Path
from textwrap import dedent


ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "deploy_bundle"
MANAGED_DIRS = ("app", "assets", "migrations")
MANAGED_FILES = ("config.py", "requirements.txt", ".env.example", "server.py", "index.py", "start.sh", "README.md")


def _ignore_copy(_dir: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        if name in {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}:
            ignored.add(name)
        elif name.endswith((".pyc", ".pyo", ".pyd")):
            ignored.add(name)
    return ignored


def _remove_managed_targets() -> None:
    for dirname in MANAGED_DIRS:
        target = OUTPUT_DIR / dirname
        if target.exists():
            shutil.rmtree(target)

    for filename in MANAGED_FILES:
        target = OUTPUT_DIR / filename
        if target.exists():
            target.unlink()


def _copy_required_files() -> None:
    for dirname in ("app", "assets", "migrations"):
        shutil.copytree(ROOT_DIR / dirname, OUTPUT_DIR / dirname, ignore=_ignore_copy)

    source_instance = ROOT_DIR / "instance"
    _sync_instance_dir(source_instance, OUTPUT_DIR / "instance")

    shutil.copy2(ROOT_DIR / "config.py", OUTPUT_DIR / "config.py")
    shutil.copy2(ROOT_DIR / ".env.example", OUTPUT_DIR / ".env.example")


def _sync_instance_dir(source_dir: Path, target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    if not source_dir.exists():
        return

    for source_path in source_dir.rglob("*"):
        if source_path.is_dir():
            continue
        if source_path.name in {".DS_Store"}:
            continue
        if source_path.name.endswith((".pyc", ".pyo", ".pyd")):
            continue

        relative_path = source_path.relative_to(source_dir)
        target_path = target_dir / relative_path
        target_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(source_path, target_path)
        except PermissionError:
            print(f"跳过被占用的部署数据文件: {target_path}")


def _write_requirements() -> None:
    source_lines = (ROOT_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines()
    normalized = [line.rstrip() for line in source_lines]
    if not any(line.strip().startswith("gunicorn") for line in normalized):
        normalized.append("gunicorn>=23.0.0")
    (OUTPUT_DIR / "requirements.txt").write_text("\n".join(normalized).strip() + "\n", encoding="utf-8")


def _write_server_program() -> None:
    content = dedent(
        """
        # -*- coding: utf-8 -*-
        from __future__ import annotations

        import os
        from pathlib import Path

        from dotenv import load_dotenv

        BASE_DIR = Path(__file__).resolve().parent
        load_dotenv(BASE_DIR / ".env")

        instance_dir = BASE_DIR / "instance"
        instance_dir.mkdir(parents=True, exist_ok=True)

        if not os.environ.get("DATABASE_URL"):
            os.environ["DATABASE_URL"] = f"sqlite:///{instance_dir / 'drg.db'}"

        os.environ.setdefault("FLASK_ENV", "production")

        from app import create_app

        app = create_app("production")

        if __name__ == "__main__":
            host = os.environ.get("HOST", "0.0.0.0")
            port = int(os.environ.get("PORT") or os.environ.get("FC_CUSTOM_LISTEN_PORT") or "5000")
            app.run(host=host, port=port, debug=False)
        """
    ).lstrip()
    (OUTPUT_DIR / "server.py").write_text(content, encoding="utf-8")


def _write_fc_http_handler() -> None:
    content = dedent(
        """
        # -*- coding: utf-8 -*-
        from __future__ import annotations

        import base64
        import io
        import json
        import os
        import sys
        import urllib.parse
        from pathlib import Path

        from dotenv import load_dotenv

        BASE_DIR = Path(__file__).resolve().parent
        load_dotenv(BASE_DIR / ".env")

        instance_dir = BASE_DIR / "instance"
        instance_dir.mkdir(parents=True, exist_ok=True)

        if not os.environ.get("DATABASE_URL"):
            os.environ["DATABASE_URL"] = f"sqlite:///{instance_dir / 'drg.db'}"

        os.environ.setdefault("FLASK_ENV", "production")

        from app import create_app

        app = create_app("production")


        def _load_event(event):
            if isinstance(event, dict):
                return event
            if isinstance(event, (bytes, bytearray)):
                event = event.decode("utf-8")
            if isinstance(event, str):
                return json.loads(event or "{}")
            raise TypeError(f"Unsupported event type: {type(event)!r}")


        def _build_wsgi_environ(event_json):
            request_context = event_json.get("requestContext") or {}
            http_context = request_context.get("http") or {}
            headers = event_json.get("headers") or {}
            raw_path = http_context.get("path") or event_json.get("rawPath") or "/"
            path_info = urllib.parse.unquote(raw_path)
            query_parameters = event_json.get("queryParameters") or {}
            query_items = []
            for key, value in query_parameters.items():
                if isinstance(value, list):
                    for item in value:
                        query_items.append((key, item))
                else:
                    query_items.append((key, value if value is not None else ""))
            query_string = urllib.parse.urlencode(query_items, doseq=True)

            body = event_json.get("body", "")
            if isinstance(body, str):
                if event_json.get("isBase64Encoded"):
                    body_bytes = base64.b64decode(body) if body else b""
                else:
                    body_bytes = body.encode("utf-8")
            elif body is None:
                body_bytes = b""
            else:
                body_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")

            scheme = headers.get("X-Forwarded-Proto") or headers.get("X-Forwarded-Scheme") or "https"
            host = headers.get("Host") or request_context.get("domainName") or "localhost"
            server_name, _, server_port = host.partition(":")
            if not server_port:
                server_port = "443" if scheme == "https" else "80"

            environ = {
                "REQUEST_METHOD": http_context.get("method", "GET"),
                "SCRIPT_NAME": "",
                "PATH_INFO": path_info,
                "QUERY_STRING": query_string,
                "REQUEST_URI": path_info + (f"?{query_string}" if query_string else ""),
                "SERVER_NAME": server_name,
                "SERVER_PORT": server_port,
                "SERVER_PROTOCOL": http_context.get("protocol", "HTTP/1.1"),
                "REMOTE_ADDR": http_context.get("sourceIp", ""),
                "CONTENT_LENGTH": str(len(body_bytes)),
                "wsgi.version": (1, 0),
                "wsgi.url_scheme": scheme,
                "wsgi.input": io.BytesIO(body_bytes),
                "wsgi.errors": sys.stderr,
                "wsgi.multithread": False,
                "wsgi.multiprocess": False,
                "wsgi.run_once": False,
                "HTTP_HOST": host,
                "fc.context": request_context,
            }

            for header_name, header_value in headers.items():
                if header_value is None:
                    continue
                normalized_name = header_name.upper().replace("-", "_")
                if normalized_name == "CONTENT_TYPE":
                    environ["CONTENT_TYPE"] = str(header_value)
                elif normalized_name == "CONTENT_LENGTH":
                    environ["CONTENT_LENGTH"] = str(header_value)
                else:
                    environ[f"HTTP_{normalized_name}"] = str(header_value)

            return environ


        def _response_headers_to_dict(headers):
            headers_dict = {}
            for key, value in headers:
                if key in headers_dict:
                    headers_dict[key] = f"{headers_dict[key]},{value}"
                else:
                    headers_dict[key] = value
            return headers_dict


        def _is_text_response(content_type):
            if not content_type:
                return True
            mime = content_type.split(";", 1)[0].strip().lower()
            if mime.startswith("text/"):
                return True
            return mime in {
                "application/json",
                "application/ld+json",
                "application/javascript",
                "application/xml",
                "application/xhtml+xml",
                "application/x-www-form-urlencoded",
                "image/svg+xml",
            }


        def _call_wsgi_app(environ):
            captured = {"status": "200 OK", "headers": []}

            def start_response(status, headers, exc_info=None):
                captured["status"] = status
                captured["headers"] = headers
                return None

            result = app.wsgi_app(environ, start_response)
            try:
                body_chunks = []
                for item in result:
                    if isinstance(item, bytes):
                        body_chunks.append(item)
                    else:
                        body_chunks.append(str(item).encode("utf-8"))
                body_bytes = b"".join(body_chunks)
            finally:
                if hasattr(result, "close"):
                    result.close()

            return captured["status"], captured["headers"], body_bytes


        def _handle_fc_event(event):
            event_json = _load_event(event)
            environ = _build_wsgi_environ(event_json)
            status, headers, body_bytes = _call_wsgi_app(environ)
            headers_dict = _response_headers_to_dict(headers)
            status_code = int(status.split(" ", 1)[0])
            content_type = headers_dict.get("Content-Type") or headers_dict.get("content-type") or ""
            if _is_text_response(content_type):
                try:
                    body = body_bytes.decode("utf-8")
                    is_base64 = False
                except UnicodeDecodeError:
                    body = base64.b64encode(body_bytes).decode("ascii")
                    is_base64 = True
            else:
                body = base64.b64encode(body_bytes).decode("ascii")
                is_base64 = True

            return {
                "statusCode": status_code,
                "headers": headers_dict,
                "isBase64Encoded": is_base64,
                "body": body,
            }


        def handler(arg1, arg2):
            if isinstance(arg1, dict) and callable(arg2):
                return app(arg1, arg2)
            return _handle_fc_event(arg1)
        """
    ).lstrip()
    (OUTPUT_DIR / "index.py").write_text(content, encoding="utf-8")


def _write_start_script() -> None:
    content = dedent(
        """
        #!/bin/sh
        set -e

        export HOST="${HOST:-0.0.0.0}"
        export PORT="${PORT:-${FC_CUSTOM_LISTEN_PORT:-5000}}"

        exec python3 server.py
        """
    ).lstrip()
    (OUTPUT_DIR / "start.sh").write_text(content, encoding="utf-8", newline="\n")


def _write_deploy_readme() -> None:
    content = dedent(
        """
        # DRG 部署目录

        这个目录由项目根目录的 `build_deploy.py` 生成，可直接上传到服务器。

        ## 目录用途

        - `server.py`：部署目录内的启动入口。
        - `index.py`：阿里云函数计算内置 Python Runtime 入口，兼容 HTTP Trigger 事件对象。
        - `app/`：Flask 应用代码。
        - `assets/`：图片素材。
        - `migrations/`：数据库迁移文件。
        - `instance/`：本地 SQLite 数据库目录；如果你继续使用 SQLite，请保留其中的 `drg.db`。
        - `.env.example`：环境变量模板。
        - `start.sh`：适合 Linux / 函数计算面板的启动脚本。

        ## 服务器使用方式

        1. 安装依赖

           ```bash
           pip install -r requirements.txt
           ```

        2. 配置环境变量

           - 复制 `.env.example` 为 `.env`
           - 至少设置：

           ```env
           SECRET_KEY=请替换为随机长字符串
           HOST=0.0.0.0
           PORT=5000
           ```

           生产配置默认会关闭以下内容：

           - `/admin` 管理后台
           - 页脚中的本地调试文案与弹窗标题中的“草稿”字样

           如果要使用 PostgreSQL，请额外设置：

           ```env
           DATABASE_URL=postgresql://user:password@host:5432/dbname
           ```

           如果没有设置 `DATABASE_URL`，`server.py` 会自动回退到当前目录下的 `instance/drg.db`。

           如果你确实需要在服务器上临时开启后台，可在 `.env` 中显式设置：

           ```env
           ENABLE_ADMIN=1
           ```

        3. 启动服务

           直接运行：

           ```bash
           python server.py
           ```

           或使用 gunicorn：

           ```bash
           gunicorn -w 4 -b 0.0.0.0:5000 "server:app"
           ```

           如果是阿里云函数计算 Web Function，也可以直接把启动命令填成：

           ```bash
           bash start.sh
           ```

           `start.sh` 会优先读取平台注入的 `FC_CUSTOM_LISTEN_PORT`，没有时再回退到 `PORT` 或 `5000`。

           如果你创建的是阿里云函数计算的 Built-in Runtime，并且控制台要求填写“请求处理函数”，请填写：

           ```text
           index.handler
           ```

           此时不需要再填写 `python3 server.py` 这种启动命令。`index.handler` 的含义是：加载当前目录下的 `index.py` 文件，并调用其中名为 `handler` 的函数。这个 `handler` 已经会把 FC 传入的 HTTP 事件转换成 Flask 可识别的请求。

        4. 执行迁移（使用 PostgreSQL 或首次建库时）

           ```bash
           python -m flask --app server.py db upgrade
           ```

        ## 重新生成部署目录

        回到项目根目录执行：

        ```bash
        python build_deploy.py
        ```

        该脚本会覆盖当前目录中的受管文件，但会保留你手动放进去的 `.env`。
        """
    ).lstrip()
    (OUTPUT_DIR / "README.md").write_text(content, encoding="utf-8")


def build() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    _remove_managed_targets()
    _copy_required_files()
    _write_requirements()
    _write_server_program()
    _write_fc_http_handler()
    _write_start_script()
    _write_deploy_readme()
    print(f"部署目录已生成: {OUTPUT_DIR}")


if __name__ == "__main__":
    build()
