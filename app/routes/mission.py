# -*- coding: utf-8 -*-
"""方式二：按任务类型或标签查看所有职业的多种加点推荐"""
from flask import Blueprint, request, render_template
from app.models import DwarfClass, BuildRecommendation, MissionType, Tag

mission_bp = Blueprint("mission", __name__)


@mission_bp.route("/")
def mission_index():
    """任务/标签选择页：列出所有任务类型与标签"""
    mission_types = MissionType.query.order_by(MissionType.id).all()
    tags = Tag.query.order_by(Tag.id).all()
    return render_template("mission/index.html", mission_types=mission_types, tags=tags)


@mission_bp.route("/by-mission/<slug>")
def by_mission(slug):
    """按任务类型：每个职业列举多种推荐供选择"""
    mission_type = MissionType.query.filter_by(slug=slug).first_or_404()
    return _recommendations_by_filter(mission_type_id=mission_type.id, mission_type=mission_type)


@mission_bp.route("/by-tag/<slug>")
def by_tag(slug):
    """按标签：每个职业列举多种推荐"""
    tag = Tag.query.filter_by(slug=slug).first_or_404()
    return _recommendations_by_filter(tag_id=tag.id, tag=tag)


def _recommendations_by_filter(mission_type_id=None, mission_type=None, tag_id=None, tag=None):
    """根据任务类型或标签筛选推荐，按兵种分组，每兵种多条"""
    q = BuildRecommendation.query
    if mission_type_id is not None:
        q = q.filter(BuildRecommendation.mission_types.any(MissionType.id == mission_type_id))
    if tag_id is not None:
        q = q.filter(BuildRecommendation.tags.any(Tag.id == tag_id))
    recs = q.order_by(BuildRecommendation.weapon_id, BuildRecommendation.order).all()

    # 按兵种分组：class_id -> [ (weapon, [rec1, rec2, ...]), ... ]
    by_class = {}
    for rec in recs:
        w = rec.weapon
        cid = w.dwarf_class_id
        if cid not in by_class:
            by_class[cid] = {}
        wid = w.id
        if wid not in by_class[cid]:
            by_class[cid][wid] = (w, [])
        by_class[cid][wid][1].append(rec)

    # 转为列表并保持兵种顺序
    classes = DwarfClass.query.order_by(DwarfClass.order).all()
    result = []
    for dc in classes:
        if dc.id not in by_class:
            result.append((dc, []))
            continue
        weapons_with_recs = list(by_class[dc.id].values())
        result.append((dc, weapons_with_recs))

    return render_template(
        "mission/recommendations_list.html",
        mission_type=mission_type,
        tag=tag,
        classes_with_recommendations=result,
    )
