# -*- coding: utf-8 -*-
"""前台入口页与占位页面"""
from flask import Blueprint, render_template, redirect, url_for, current_app, abort

from app import build_page_url
from app.models import DwarfClass

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """首页：直接进入武器加点主界面（默认首个兵种）"""
    classes = DwarfClass.query.order_by(DwarfClass.order, DwarfClass.id).all()
    if current_app.config.get("STATIC_EXPORT"):
        first_class = classes[0] if classes else None
        first_class_url = (
            build_page_url("weapon.class_weapons", class_slug=first_class.slug)
            if first_class else ""
        )
        return render_template("index.html", classes=classes, first_class_url=first_class_url)
    first_class = DwarfClass.query.order_by(DwarfClass.order, DwarfClass.id).first()
    if first_class:
        return redirect(url_for("weapon.class_weapons", class_slug=first_class.slug))
    return render_template("index.html", classes=classes, first_class_url="")


@main_bp.route("/task-combo")
def task_combo():
    """任务搭配占位页面"""
    if not current_app.config.get("ENABLE_EXPERIMENTAL_PAGES", True):
        abort(404)
    return render_template("task_combo_placeholder.html")


@main_bp.route("/diy-peripherals")
def diy_peripherals():
    """自制外设占位页面"""
    if not current_app.config.get("ENABLE_EXPERIMENTAL_PAGES", True):
        abort(404)
    return render_template("diy_peripherals_placeholder.html")
