# -*- coding: utf-8 -*-
"""
本地/局域网运行入口。
  python run.py
浏览器访问: http://127.0.0.1:5000 或 http://<本机局域网IP>:5000
"""
import os
from app import create_app
from config import Config

app = create_app(os.environ.get("FLASK_ENV", "development"))

if __name__ == "__main__":
    host = os.environ.get("HOST", Config.HOST)
    port = int(os.environ.get("PORT", Config.PORT))
    debug = app.config.get("DEBUG", True)
    shown_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"[DRG] 前台地址: http://{shown_host}:{port}/")
    if app.config.get("ENABLE_ADMIN", False):
        print(f"[DRG] 管理地址: http://{shown_host}:{port}/admin/equipment")
    app.run(
        host=host,
        port=port,
        debug=debug,
    )
