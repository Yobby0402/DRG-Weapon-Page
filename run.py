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
    app.run(
        host=os.environ.get("HOST", Config.HOST),
        port=int(os.environ.get("PORT", Config.PORT)),
        debug=app.config.get("DEBUG", True),
    )
