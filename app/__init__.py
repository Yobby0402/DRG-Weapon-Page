# -*- coding: utf-8 -*-
from urllib.parse import quote, urlsplit, urlunsplit

from flask import Flask, current_app, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

from config import config_by_name

db = SQLAlchemy()
migrate = Migrate()


STATIC_PAGE_ENDPOINTS = frozenset({
    "main.index",
    "main.task_combo",
    "main.diy_peripherals",
    "weapon.class_weapons",
    "weapon.weapon_detail",
    "weapon.recommendation_list",
    "weapon.recommendation_article",
    "mission.mission_index",
    "mission.by_mission",
    "mission.by_tag",
})


def _normalize_site_base_path(value):
    if not value:
        return ""
    normalized = str(value).strip()
    if not normalized or normalized == "/":
        return ""
    if not normalized.startswith("/"):
        normalized = "/" + normalized
    return normalized.rstrip("/")


def _apply_site_base(path: str) -> str:
    if not path:
        return current_app.config.get("SITE_BASE_PATH", "") or "/"
    if "://" in path or path.startswith(("//", "mailto:", "tel:", "#")):
        return path
    normalized_path = path if path.startswith("/") else "/" + path.lstrip("/")
    base_path = current_app.config.get("SITE_BASE_PATH", "")
    if base_path and (normalized_path == base_path or normalized_path.startswith(base_path + "/")):
        return normalized_path
    return f"{base_path}{normalized_path}" if base_path else normalized_path


def _append_trailing_slash(path: str) -> str:
    if not path or path == "/":
        return path or "/"
    parts = urlsplit(path)
    if parts.path.endswith("/"):
        return path
    return urlunsplit((parts.scheme, parts.netloc, parts.path + "/", parts.query, parts.fragment))


def build_page_url(endpoint: str, **values) -> str:
    path = url_for(endpoint, **values)
    if current_app.config.get("STATIC_EXPORT") and endpoint in STATIC_PAGE_ENDPOINTS and endpoint != "main.index":
        path = _append_trailing_slash(path)
    return _apply_site_base(path)


def build_asset_url(category: str, filename: str) -> str:
    if not filename or category not in current_app.config.get("ALLOWED_ASSET_CATEGORIES", ()):
        return ""
    path = url_for("serve_assets", category=category, filename=filename)
    return _apply_site_base(path)


def build_asset_base_url(category: str) -> str:
    if not category or category not in current_app.config.get("ALLOWED_ASSET_CATEGORIES", ()):
        return ""
    return _apply_site_base(f"/assets/{quote(category, safe='')}/")


def build_class_payload_url(class_slug: str) -> str:
    if current_app.config.get("STATIC_EXPORT"):
        slug = quote((class_slug or "").strip(), safe="")
        return _apply_site_base(f"/data/weapon-class/{slug}.json")
    path = url_for("weapon.class_weapons_payload", class_slug=class_slug)
    return _apply_site_base(path)


def create_app(config_name=None):
    config_name = config_name or "default"
    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])
    app.config["SITE_BASE_PATH"] = _normalize_site_base_path(app.config.get("SITE_BASE_PATH", ""))
    app.config["ENABLE_ADMIN"] = bool(app.config.get("ENABLE_ADMIN", False))
    app.config["ENABLE_EXPERIMENTAL_PAGES"] = bool(app.config.get("ENABLE_EXPERIMENTAL_PAGES", False))

    db.init_app(app)
    migrate.init_app(app, db)

    from app import models  # noqa: F401 - 让 migrate 发现模型

    from app.routes.main import main_bp
    from app.routes.weapon import weapon_bp
    from app.routes.mission import mission_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(weapon_bp, url_prefix="/weapon")
    app.register_blueprint(mission_bp, url_prefix="/mission")
    if app.config["ENABLE_ADMIN"]:
        from app.routes.admin import admin_bp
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

    def icon_asset_url(filename):
        if not filename:
            return ""
        return build_asset_url(app.config["ICONS_CATEGORY"], filename)

    def overclock_asset_url(filename):
        if not filename:
            return ""
        return build_asset_url(app.config["OVERCLOCKS_CATEGORY"], filename)

    app.jinja_env.globals["asset_url"] = build_asset_url
    app.jinja_env.globals["asset_base_url"] = build_asset_base_url
    app.jinja_env.globals["page_url"] = build_page_url
    app.jinja_env.globals["class_payload_url"] = build_class_payload_url
    app.jinja_env.globals["icon_asset_url"] = icon_asset_url
    app.jinja_env.globals["overclock_asset_url"] = overclock_asset_url
    app.jinja_env.globals["ICONS_CATEGORY"] = app.config["ICONS_CATEGORY"]
    app.jinja_env.globals["OVERCLOCKS_CATEGORY"] = app.config["OVERCLOCKS_CATEGORY"]
    app.jinja_env.globals["SITE_BASE_PATH"] = app.config["SITE_BASE_PATH"]
    app.jinja_env.globals["STATIC_EXPORT"] = app.config["STATIC_EXPORT"]
    app.jinja_env.globals["ENABLE_ADMIN"] = app.config["ENABLE_ADMIN"]
    app.jinja_env.globals["ENABLE_EXPERIMENTAL_PAGES"] = app.config["ENABLE_EXPERIMENTAL_PAGES"]
    app.jinja_env.globals["DISCLAIMER_TITLE"] = app.config.get("DISCLAIMER_TITLE", "使用提醒与版权声明")
    app.jinja_env.globals["SITE_FOOTER_TEXT"] = app.config.get("SITE_FOOTER_TEXT", "DRG Builds")

    import markdown
    def render_md(text):
        if not text or not isinstance(text, str):
            return ""
        return markdown.markdown(text, extensions=["extra", "nl2br"])
    app.jinja_env.filters["markdown"] = render_md

    return app
