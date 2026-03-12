# -*- coding: utf-8 -*-
"""应用配置：支持本地/局域网调试与生产部署"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-secret-change-in-production"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    HOST = os.environ.get("HOST", "0.0.0.0")
    PORT = int(os.environ.get("PORT", 5000))
    # 素材目录：图片按名称存放，数据库只存文件名。子目录：icons(加点项)、weapons(武器图标/图)、overclocks(超频)、character(职业立绘)
    ASSETS_FOLDER = BASE_DIR / "assets"
    ALLOWED_ASSET_CATEGORIES = ("icons", "icons-mod", "weapons", "overclocks", "character")
    ICONS_CATEGORY = os.environ.get("ICONS_CATEGORY", "icons-mod")
    OVERCLOCKS_CATEGORY = os.environ.get("OVERCLOCKS_CATEGORY", ICONS_CATEGORY)
    ASSETS_MAX_AGE = int(os.environ.get("ASSETS_MAX_AGE", 2592000))


class DevelopmentConfig(Config):
    DEBUG = True
    _db_path = BASE_DIR / "instance" / "drg.db"
    _db_path.parent.mkdir(parents=True, exist_ok=True)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL"
    ) or f"sqlite:///{_db_path}"


class ProductionConfig(Config):
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "")
    # 部署时请设置环境变量 DATABASE_URL（如 PostgreSQL 连接串）


config_by_name = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
