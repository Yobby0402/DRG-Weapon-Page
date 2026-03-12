# -*- coding: utf-8 -*-
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

from config import config_by_name

db = SQLAlchemy()
migrate = Migrate()


def create_app(config_name=None):
    config_name = config_name or "default"
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    db.init_app(app)
    migrate.init_app(app, db)

    from app import models  # noqa: F401 - 让 migrate 发现模型

    from app.routes.main import main_bp
    from app.routes.weapon import weapon_bp
    from app.routes.mission import mission_bp
    from app.routes.admin import admin_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(weapon_bp, url_prefix="/weapon")
    app.register_blueprint(mission_bp, url_prefix="/mission")
    app.register_blueprint(admin_bp, url_prefix="/admin")

    # 素材按名称访问：/assets/<category>/<filename>，数据库只存文件名（支持中文等 Unicode）
    from flask import send_from_directory, abort, url_for

    assets_folder = app.config["ASSETS_FOLDER"]
    allowed = app.config.get("ALLOWED_ASSET_CATEGORIES", ("icons", "weapons", "overclocks"))
    assets_max_age = int(app.config.get("ASSETS_MAX_AGE", 2592000))

    icons_category = app.config.get("ICONS_CATEGORY", "icons")
    if icons_category not in allowed:
        icons_category = "icons"
    icons_dir = assets_folder / icons_category
    if not icons_dir.is_dir() and (assets_folder / "icons").is_dir():
        icons_category = "icons"
    app.config["ICONS_CATEGORY"] = icons_category

    overclocks_category = app.config.get("OVERCLOCKS_CATEGORY", icons_category)
    if overclocks_category not in allowed:
        overclocks_category = "overclocks"
    overclocks_dir = assets_folder / overclocks_category
    if not overclocks_dir.is_dir() and (assets_folder / "overclocks").is_dir():
        overclocks_category = "overclocks"
    app.config["OVERCLOCKS_CATEGORY"] = overclocks_category

    @app.route("/assets/<category>/<path:filename>")
    def serve_assets(category, filename):
        if category not in allowed:
            abort(404)
        # 仅禁止路径穿越，保留中文等 Unicode 文件名（不用 secure_filename，否则会删掉非 ASCII）
        fn = filename.replace("\\", "/").strip()
        if ".." in fn or "/" in fn or not fn:
            abort(404)
        return send_from_directory(assets_folder / category, fn, max_age=assets_max_age)

    def asset_url(category, filename):
        if not filename or category not in allowed:
            return ""
        return url_for("serve_assets", category=category, filename=filename)

    def icon_asset_url(filename):
        if not filename:
            return ""
        return asset_url(app.config["ICONS_CATEGORY"], filename)

    def overclock_asset_url(filename):
        if not filename:
            return ""
        return asset_url(app.config["OVERCLOCKS_CATEGORY"], filename)

    app.jinja_env.globals["asset_url"] = asset_url
    app.jinja_env.globals["icon_asset_url"] = icon_asset_url
    app.jinja_env.globals["overclock_asset_url"] = overclock_asset_url
    app.jinja_env.globals["ICONS_CATEGORY"] = app.config["ICONS_CATEGORY"]
    app.jinja_env.globals["OVERCLOCKS_CATEGORY"] = app.config["OVERCLOCKS_CATEGORY"]

    import markdown
    def render_md(text):
        if not text or not isinstance(text, str):
            return ""
        return markdown.markdown(text, extensions=["extra", "nl2br"])
    app.jinja_env.filters["markdown"] = render_md

    return app
