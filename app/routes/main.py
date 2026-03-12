# -*- coding: utf-8 -*-
"""首页、兵种选择"""
from flask import Blueprint, render_template
from app.models import DwarfClass

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """首页：选择兵种或选择任务/标签两种入口"""
    classes = DwarfClass.query.order_by(DwarfClass.order, DwarfClass.id).all()
    return render_template("index.html", classes=classes)
