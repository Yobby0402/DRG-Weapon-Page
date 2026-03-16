# -*- coding: utf-8 -*-
"""管理端：装备录入与编辑，素材按文件名存放在 assets 目录"""
import json
import os
import re
from pathlib import Path
from flask import Blueprint, request, redirect, url_for, render_template, flash, jsonify, current_app

from app import db
from app.models import (
    DwarfClass,
    Weapon,
    WeaponArticle,
    WeaponTierOption,
    Overclock,
    Entry,
    BuildRecommendation,
    Tag,
    MissionType,
    BuildRecommendationTag,
    BuildRecommendationMission,
    EQUIPMENT_TYPES,
    OVERCLOCK_TYPES,
)

admin_bp = Blueprint("admin", __name__)

def _allowed_asset_categories():
    return tuple(current_app.config.get("ALLOWED_ASSET_CATEGORIES", ("icons", "weapons", "overclocks")))


def _icons_category():
    return current_app.config.get("ICONS_CATEGORY", "icons")


def _icon_basename(value):
    """表单中的图片名只存文件名，去掉路径"""
    if not value or not isinstance(value, str):
        return None
    v = value.strip()
    if not v:
        return None
    return os.path.basename(v.replace("\\", "/"))


def _normalize_numeric_type(value):
    """数值类型标准化：仅保留 float / percent，兼容历史 int。"""
    return "percent" if value == "percent" else "float"


def _normalize_base_attributes(attrs):
    """转为 {"属性名": {"type": "float"|"percent", "value": n}}，兼容历史 int。"""
    if not attrs or not isinstance(attrs, dict):
        return {}
    out = {}
    for k, v in attrs.items():
        if isinstance(v, dict) and "type" in v and "value" in v:
            entry = dict(v)
            entry["type"] = _normalize_numeric_type(v.get("type"))
            try:
                entry["value"] = float(v.get("value"))
            except (TypeError, ValueError):
                entry["value"] = 0.0
            out[k] = entry
        else:
            out[k] = {"type": "float", "value": float(v) if isinstance(v, (int, float)) else 0.0}
    return out


def _normalize_effect(effect):
    """将 effect 转为列表格式，并将 dataType 标准化为 float/percent（兼容历史 int）。"""
    if not effect:
        return []
    if isinstance(effect, list):
        out = []
        for item in effect:
            if not isinstance(item, dict):
                continue
            normalized = dict(item)
            if "dataType" in normalized:
                normalized["dataType"] = _normalize_numeric_type(normalized.get("dataType"))
            out.append(normalized)
        return out
    if isinstance(effect, dict):
        out = []
        for k, v in effect.items():
            if isinstance(v, dict) and "op" in v:
                out.append(v)
            else:
                out.append({"op": "add", "attr": k, "value": float(v) if isinstance(v, (int, float)) else 0.0, "dataType": "float"})
        return out
    return []


def _parse_int_or(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _build_unique_slug(model, name, fallback_prefix):
    base_slug = re.sub(r"[^\w-]", "-", (name or "").strip()).strip("-").lower()
    if not base_slug:
        base_slug = f"{fallback_prefix}-{model.query.count() + 1}"
    slug = base_slug
    idx = 1
    while model.query.filter_by(slug=slug).first():
        slug = f"{base_slug}-{idx}"
        idx += 1
    return slug


# ---------- 素材说明 ----------
@admin_bp.route("/assets")
def asset_list():
    return render_template("admin/asset_list.html")


# ---------- 素材列表 API（供选择器预览）----------
ALLOWED_IMAGE_EXT = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})


@admin_bp.route("/api/assets-list")
def api_assets_list():
    """按分类返回 assets 目录下的图片列表，用于管理端带预览的选择器。"""
    category = request.args.get("category", "").strip()
    if category not in _allowed_asset_categories():
        return jsonify([])
    folder = Path(current_app.config["ASSETS_FOLDER"]) / category
    if not folder.is_dir():
        return jsonify([])
    result = []
    base = Path(current_app.config["ASSETS_FOLDER"])
    for path in sorted(folder.iterdir()):
        if path.is_file() and path.suffix.lower() in ALLOWED_IMAGE_EXT:
            name = path.name
            if ".." in name or "/" in name or "\\" in name:
                continue
            result.append({
                "filename": name,
                "url": url_for("serve_assets", category=category, filename=name),
            })
    return jsonify(result)


@admin_bp.route("/api/entry-by-name")
def api_entry_by_name():
    """按词条名称（图标文件名去扩展名）返回词条信息，供装备编辑页显示词条描述"""
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify(None)
    entry = Entry.query.filter_by(name=name).first()
    if not entry:
        return jsonify(None)
    return jsonify({"name": entry.name, "description": entry.description or ""})


@admin_bp.route("/api/descriptions-list")
def api_descriptions_list():
    """返回所有加点项中出现过的描述（去重、非空），供「从已有描述中选择」使用"""
    rows = (
        db.session.query(WeaponTierOption.description)
        .filter(WeaponTierOption.description.isnot(None), WeaponTierOption.description != "")
        .distinct()
        .order_by(WeaponTierOption.description)
        .all()
    )
    return jsonify([r[0] for r in rows])


# ---------- 词条管理（图标名=词条名，扫描 icons 生成词条，单独编辑描述）----------
@admin_bp.route("/entries")
def entry_list():
    """词条列表：名称与 assets/icons 文件名（去扩展名）对应，可编辑专属描述"""
    entries = Entry.query.order_by(Entry.name).all()
    return render_template("admin/entry_list.html", entries=entries)


@admin_bp.route("/entries/scan", methods=["POST"])
def entry_scan():
    """从 assets/icons 扫描：新增词条、更新文件名、清理已不存在的图标词条"""
    icons_category = _icons_category()
    folder = Path(current_app.config["ASSETS_FOLDER"]) / icons_category
    if not folder.is_dir():
        flash("assets/icons 目录不存在", "error")
        return redirect(url_for("admin.entry_list"))
    current_stems = set()
    added = 0
    for path in folder.iterdir():
        if not path.is_file() or path.suffix.lower() not in ALLOWED_IMAGE_EXT:
            continue
        name = path.stem
        if not name or ".." in name or "/" in name:
            continue
        current_stems.add(name)
        existing = Entry.query.filter_by(name=name).first()
        if existing is None:
            db.session.add(Entry(name=name, icon_filename=path.name, description=""))
            added += 1
        elif not existing.icon_filename or existing.icon_filename != path.name:
            existing.icon_filename = path.name
    removed = 0
    for entry in Entry.query.all():
        if entry.name not in current_stems:
            db.session.delete(entry)
            removed += 1
    db.session.commit()
    msg = f"扫描完成：新增 {added} 个词条"
    if removed:
        msg += f"，清理 {removed} 个失效词条"
    flash(msg, "success")
    return redirect(url_for("admin.entry_list"))


@admin_bp.route("/entries/<int:entry_id>", methods=["GET", "POST"])
def entry_edit(entry_id):
    """单独界面编辑单个词条的描述"""
    entry = Entry.query.get_or_404(entry_id)
    if request.method == "POST":
        entry.description = request.form.get("description", "").strip() or None
        db.session.commit()
        flash("词条描述已保存", "success")
        return redirect(url_for("admin.entry_list"))
    return render_template("admin/entry_edit.html", entry=entry)


# ---------- 装备列表 ----------
@admin_bp.route("/")
def index():
    return redirect(url_for("admin.equipment_list"))


@admin_bp.route("/equipment")
def equipment_list():
    classes = DwarfClass.query.order_by(DwarfClass.order).all()
    weapons = Weapon.query.order_by(Weapon.dwarf_class_id.nullslast(), Weapon.equipment_type, Weapon.order, Weapon.id).all()
    by_class = {}
    shared = []
    for w in weapons:
        if w.dwarf_class_id is None:
            shared.append(w)
        else:
            by_class.setdefault(w.dwarf_class_id, []).append(w)
    return render_template(
        "admin/equipment_list.html",
        classes=classes,
        by_class=by_class,
        shared=shared,
        equipment_types=EQUIPMENT_TYPES,
    )


@admin_bp.route("/equipment/new", methods=["GET", "POST"])
def equipment_new():
    if request.method == "GET":
        classes = DwarfClass.query.order_by(DwarfClass.order).all()
        return render_template(
            "admin/equipment_edit.html",
            equipment=None,
            classes=classes,
            equipment_types=EQUIPMENT_TYPES,
            tier_options_by_tier={},
            tier_options_data={},
            overclocks=[],
            overclocks_data=[],
            overclock_types=OVERCLOCK_TYPES,
            base_attributes_data={},
        )
    return _equipment_save(None)


@admin_bp.route("/equipment/<int:equipment_id>", methods=["GET", "POST"])
def equipment_edit(equipment_id):
    equipment = Weapon.query.get_or_404(equipment_id)
    if request.method == "GET":
        classes = DwarfClass.query.order_by(DwarfClass.order).all()
        opts = list(equipment.tier_options)
        tier_options_by_tier = {}
        for o in opts:
            tier_options_by_tier.setdefault(o.tier, []).append(o)
        for t in tier_options_by_tier:
            tier_options_by_tier[t].sort(key=lambda x: x.choice_index)
        tier_options_data = {}
        for t, opts_list in tier_options_by_tier.items():
            tier_options_data[t] = [
                {
                    "id": o.id,
                    "choice_index": o.choice_index,
                    "name_cn": o.name_cn or "",
                    "description": o.description or "",
                    "effect": _normalize_effect(o.effect or []),
                    "icon_url": o.icon_url or "",
                }
                for o in opts_list
            ]
        overclocks = list(equipment.overclocks)
        overclocks_data = [
            {
                "id": oc.id,
                "name_cn": oc.name_cn or "",
                "overclock_type": oc.overclock_type or "",
                "description": oc.description or "",
                "icon_url": oc.icon_url or "",
                "effect": _normalize_effect(oc.effect or []),
                "traits": oc.traits or [],
            }
            for oc in overclocks
        ]
        base_attributes_data = _normalize_base_attributes(equipment.base_attributes or {})
        return render_template(
            "admin/equipment_edit.html",
            equipment=equipment,
            classes=classes,
            equipment_types=EQUIPMENT_TYPES,
            tier_options_by_tier=tier_options_by_tier,
            tier_options_data=tier_options_data,
            overclocks=overclocks,
            overclocks_data=overclocks_data,
            overclock_types=OVERCLOCK_TYPES,
            base_attributes_data=base_attributes_data,
        )
    return _equipment_save(equipment)


def _equipment_save(equipment):
    data = request.form
    name_cn = data.get("name_cn", "").strip()
    if not name_cn:
        flash("请填写装备名称", "error")
        return redirect(request.referrer or url_for("admin.equipment_list"))
    equipment_type = data.get("equipment_type", "primary")
    tier_count = int(data.get("tier_count") or 0)
    choices_per_tier = {}
    for t in range(1, tier_count + 1):
        cnt = data.get(f"choice_count_{t}")
        if cnt is not None:
            try:
                choices_per_tier[t] = int(cnt)
            except ValueError:
                choices_per_tier[t] = 2
        else:
            choices_per_tier[t] = 2
    dwarf_class_id = data.get("dwarf_class_id") or None
    if dwarf_class_id == "":
        dwarf_class_id = None
    else:
        try:
            dwarf_class_id = int(dwarf_class_id) if dwarf_class_id else None
        except ValueError:
            dwarf_class_id = None
    if equipment_type == "pickaxe" and dwarf_class_id is not None:
        dwarf_class_id = None
    slug = data.get("slug", "").strip() or name_cn.replace(" ", "-").lower()[:64]
    if not equipment:
        equipment = Weapon(
            name_cn=name_cn,
            slug=slug,
            weapon_type=equipment_type if equipment_type in ("primary", "secondary") else equipment_type,
            equipment_type=equipment_type,
            tier_count=tier_count,
            choices_per_tier=choices_per_tier,
            dwarf_class_id=dwarf_class_id,
            description=data.get("description", "").strip() or None,
            base_attributes={},
            order=int(data.get("order") or 0),
        )
        db.session.add(equipment)
        db.session.flush()
    else:
        equipment.name_cn = name_cn
        equipment.slug = slug
        equipment.weapon_type = equipment_type if equipment_type in ("primary", "secondary") else equipment_type
        equipment.equipment_type = equipment_type
        equipment.tier_count = tier_count
        equipment.choices_per_tier = choices_per_tier
        equipment.dwarf_class_id = dwarf_class_id
        equipment.description = data.get("description", "").strip() or None
        equipment.order = int(data.get("order") or 0)
    base_attr_str = data.get("base_attributes", "{}")
    try:
        parsed_base_attrs = json.loads(base_attr_str) if base_attr_str.strip() else {}
        equipment.base_attributes = _normalize_base_attributes(parsed_base_attrs)
    except json.JSONDecodeError:
        equipment.base_attributes = {}
    equipment.image_url = _icon_basename(data.get("icon_filename"))
    equipment.picture_url = _icon_basename(data.get("picture_filename"))
    db.session.commit()

    existing_ids = {o.id for o in equipment.tier_options}
    for key in data:
        if key.startswith("tier_") and "_name_cn" in key:
            parts = key.replace("_name_cn", "").split("_")
            if len(parts) >= 2:
                try:
                    t, c = int(parts[1]), int(parts[2])
                except (ValueError, IndexError):
                    continue
                opt_id_key = f"tier_{t}_{c}_id"
                opt_id = data.get(opt_id_key)
                if opt_id:
                    try:
                        opt_id = int(opt_id)
                    except ValueError:
                        opt_id = None
                name_cn_opt = data.get(f"tier_{t}_{c}_name_cn", "").strip()
                description_opt = data.get(f"tier_{t}_{c}_description", "").strip()
                effect_str = data.get(f"tier_{t}_{c}_effect", "{}").strip()
                try:
                    effect = json.loads(effect_str) if effect_str else {}
                except json.JSONDecodeError:
                    effect = {}
                icon_filename_opt = _icon_basename(data.get(f"tier_{t}_{c}_icon_filename"))
                if opt_id and opt_id in existing_ids:
                    opt = WeaponTierOption.query.get(opt_id)
                    if opt:
                        opt.name_cn = name_cn_opt or None
                        opt.description = description_opt or None
                        opt.effect = _normalize_effect(effect)
                        opt.icon_url = icon_filename_opt
                        existing_ids.discard(opt_id)
                else:
                    opt = WeaponTierOption(
                        weapon_id=equipment.id,
                        tier=t,
                        choice_index=c,
                        name_cn=name_cn_opt or None,
                        description=description_opt or None,
                        effect=_normalize_effect(effect),
                        icon_url=icon_filename_opt,
                    )
                    db.session.add(opt)
    db.session.commit()

    # 超频模组：优先用表单中的 overclock_indices，否则从任意 overclock_N_ 键解析索引
    overclock_indices = set()
    indices_str = data.get("overclock_indices", "").strip()
    if indices_str:
        for part in indices_str.split(","):
            part = part.strip()
            if part.isdigit():
                overclock_indices.add(int(part))
    if not overclock_indices:
        for key in data:
            if key.startswith("overclock_"):
                m = re.match(r"overclock_(\d+)_", key)
                if m:
                    overclock_indices.add(int(m.group(1)))
    existing_oc_ids = {oc.id for oc in equipment.overclocks}
    seen_oc_ids = set()
    for idx in sorted(overclock_indices):
        oc_id = data.get(f"overclock_{idx}_id", "").strip()
        oc_id = int(oc_id) if oc_id and oc_id.isdigit() else None
        name_cn = data.get(f"overclock_{idx}_name_cn", "").strip()
        if not name_cn:
            continue
        overclock_type = data.get(f"overclock_{idx}_overclock_type", "").strip() or None
        if overclock_type not in ("clean", "balanced", "unstable"):
            overclock_type = None
        description = data.get(f"overclock_{idx}_description", "").strip() or None
        icon_url = _icon_basename(data.get(f"overclock_{idx}_icon_filename"))
        effect_str = data.get(f"overclock_{idx}_effect", "[]").strip()
        try:
            effect = json.loads(effect_str) if effect_str else []
        except json.JSONDecodeError:
            effect = []
        effect = _normalize_effect(effect)
        traits_str = data.get(f"overclock_{idx}_traits", "[]").strip()
        try:
            traits = json.loads(traits_str) if traits_str else []
        except json.JSONDecodeError:
            traits = []
        if oc_id and oc_id in existing_oc_ids:
            oc = Overclock.query.get(oc_id)
            if oc and oc.weapon_id == equipment.id:
                oc.name_cn = name_cn
                oc.overclock_type = overclock_type
                oc.description = description
                oc.icon_url = icon_url
                oc.effect = effect
                oc.traits = traits
                seen_oc_ids.add(oc_id)
        else:
            oc = Overclock(
                weapon_id=equipment.id,
                name_cn=name_cn,
                overclock_type=overclock_type,
                description=description,
                icon_url=icon_url,
                effect=effect,
                traits=traits,
            )
            db.session.add(oc)
    for oc_id in existing_oc_ids:
        if oc_id not in seen_oc_ids:
            oc = Overclock.query.get(oc_id)
            if oc and oc.weapon_id == equipment.id:
                db.session.delete(oc)
    db.session.commit()

    flash("装备已保存", "success")
    return redirect(url_for("admin.equipment_edit", equipment_id=equipment.id))


# ---------- 任务类型 / 标签管理 ----------
@admin_bp.route("/taxonomies")
def taxonomy_list():
    tags = Tag.query.order_by(Tag.name_cn, Tag.id).all()
    missions = MissionType.query.order_by(MissionType.name_cn, MissionType.id).all()
    return render_template("admin/taxonomy_list.html", tags=tags, missions=missions)


@admin_bp.route("/tags/new", methods=["POST"])
def tag_new():
    name = request.form.get("name_cn", "").strip()
    if not name:
        flash("标签名称不能为空", "error")
        return redirect(request.referrer or url_for("admin.taxonomy_list"))
    existing = Tag.query.filter_by(name_cn=name).first()
    if existing:
        flash("标签已存在", "error")
        return redirect(request.referrer or url_for("admin.taxonomy_list"))
    tag = Tag(name_cn=name, slug=_build_unique_slug(Tag, name, "tag"))
    db.session.add(tag)
    db.session.commit()
    flash("标签已创建", "success")
    return redirect(request.referrer or url_for("admin.taxonomy_list"))


@admin_bp.route("/missions/new", methods=["POST"])
def mission_new():
    name = request.form.get("name_cn", "").strip()
    if not name:
        flash("任务类型名称不能为空", "error")
        return redirect(request.referrer or url_for("admin.taxonomy_list"))
    existing = MissionType.query.filter_by(name_cn=name).first()
    if existing:
        flash("任务类型已存在", "error")
        return redirect(request.referrer or url_for("admin.taxonomy_list"))
    mission = MissionType(name_cn=name, slug=_build_unique_slug(MissionType, name, "mission"))
    db.session.add(mission)
    db.session.commit()
    flash("任务类型已创建", "success")
    return redirect(request.referrer or url_for("admin.taxonomy_list"))


@admin_bp.route("/tags/<int:tag_id>/delete", methods=["POST"])
def tag_delete(tag_id):
    tag = Tag.query.get_or_404(tag_id)
    linked = BuildRecommendationTag.query.filter_by(tag_id=tag.id).count()
    BuildRecommendationTag.query.filter_by(tag_id=tag.id).delete(synchronize_session=False)
    db.session.delete(tag)
    db.session.commit()
    flash(f"标签“{tag.name_cn}”已删除（清理关联 {linked} 条）", "success")
    return redirect(request.referrer or url_for("admin.taxonomy_list"))


@admin_bp.route("/missions/<int:mission_id>/delete", methods=["POST"])
def mission_delete(mission_id):
    mission = MissionType.query.get_or_404(mission_id)
    linked = BuildRecommendationMission.query.filter_by(mission_type_id=mission.id).count()
    BuildRecommendationMission.query.filter_by(mission_type_id=mission.id).delete(synchronize_session=False)
    db.session.delete(mission)
    db.session.commit()
    flash(f"任务类型“{mission.name_cn}”已删除（清理关联 {linked} 条）", "success")
    return redirect(request.referrer or url_for("admin.taxonomy_list"))


# ---------- 武器文章管理 ----------
@admin_bp.route("/articles")
def article_list():
    # 文章库已并入统一内容编辑，保留旧地址兼容跳转
    return redirect(url_for("admin.recommendation_list"))


@admin_bp.route("/articles/new", methods=["GET", "POST"])
def article_new():
    """新建文章入口改为：创建推荐并进入统一内容编辑页。"""
    weapon_id_raw = request.values.get("weapon_id", "").strip()
    if weapon_id_raw.isdigit():
        weapon_id = int(weapon_id_raw)
        Weapon.query.get_or_404(weapon_id)
        rec = BuildRecommendation(
            weapon_id=weapon_id,
            title="新推荐",
            short_description="",
            build_config={"selected": {}, "overclockId": None},
            order=0,
        )
        db.session.add(rec)
        db.session.commit()
        flash("已创建推荐，请在统一内容编辑页面填写加点与文章", "success")
        return redirect(url_for("admin.recommendation_edit", rec_id=rec.id))
    flash("请先选择武器，再新建内容", "error")
    return redirect(url_for("admin.recommendation_new"))


@admin_bp.route("/articles/<int:article_id>", methods=["GET", "POST"])
def article_edit(article_id):
    """独立文章编辑页已废弃：重定向到统一内容编辑。"""
    article = WeaponArticle.query.get_or_404(article_id)
    rec = (
        BuildRecommendation.query
        .filter_by(article_id=article.id)
        .order_by(BuildRecommendation.id)
        .first()
    )
    if rec:
        flash("请在统一内容编辑页面修改该文章", "success")
        return redirect(url_for("admin.recommendation_edit", rec_id=rec.id))
    flash("该文章未关联推荐，无法独立编辑。请新建推荐后在统一内容编辑中维护。", "error")
    return redirect(url_for("admin.recommendation_list", weapon_id=article.weapon_id))


@admin_bp.route("/articles/<int:article_id>/delete", methods=["POST"])
def article_delete(article_id):
    article = WeaponArticle.query.get_or_404(article_id)
    linked_recommendations = list(article.recommendations)
    for rec in linked_recommendations:
        rec.article_id = None
    db.session.delete(article)
    db.session.commit()
    flash(f"文章已删除（解除关联推荐 {len(linked_recommendations)} 条）", "success")
    return redirect(request.referrer or url_for("admin.recommendation_list"))


# ---------- 加点推荐 ----------
@admin_bp.route("/recommendations")
def recommendation_list():
    """加点推荐列表（支持按武器筛选）"""
    weapons = Weapon.query.order_by(Weapon.dwarf_class_id.nullslast(), Weapon.order, Weapon.id).all()
    weapon_id = request.args.get("weapon_id", "").strip()
    selected_weapon_id = int(weapon_id) if weapon_id.isdigit() else None
    q = BuildRecommendation.query
    if selected_weapon_id is not None:
        q = q.filter_by(weapon_id=selected_weapon_id)
    recs = q.order_by(BuildRecommendation.weapon_id, BuildRecommendation.order, BuildRecommendation.id).all()
    return render_template(
        "admin/recommendation_list.html",
        recommendations=recs,
        weapons=weapons,
        selected_weapon_id=selected_weapon_id,
    )


@admin_bp.route("/recommendations/new", methods=["GET", "POST"])
def recommendation_new():
    """新建推荐：选择武器后创建并跳转编辑"""
    weapons = Weapon.query.filter(Weapon.tier_count >= 1).order_by(Weapon.dwarf_class_id.nullslast(), Weapon.order, Weapon.id).all()
    if request.method == "POST":
        weapon_id = request.form.get("weapon_id")
        if not weapon_id or not str(weapon_id).isdigit():
            flash("请选择武器", "error")
            return redirect(url_for("admin.recommendation_new"))
        weapon_id = int(weapon_id)
        weapon = Weapon.query.get_or_404(weapon_id)
        rec = BuildRecommendation(
            weapon_id=weapon_id,
            title="新推荐",
            short_description="",
            build_config={"selected": {}, "overclockId": None},
            order=0,
        )
        db.session.add(rec)
        db.session.commit()
        flash("已创建推荐，请编辑内容", "success")
        return redirect(url_for("admin.recommendation_edit", rec_id=rec.id))
    return render_template("admin/recommendation_new.html", weapons=weapons)


@admin_bp.route("/api/tag", methods=["POST"])
def api_create_tag():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "名称不能为空"}), 400
    existing = Tag.query.filter_by(name_cn=name).first()
    if existing:
        return jsonify({"id": existing.id, "name": existing.name_cn})
    tag = Tag(name_cn=name, slug=_build_unique_slug(Tag, name, "tag"))
    db.session.add(tag)
    db.session.commit()
    return jsonify({"id": tag.id, "name": tag.name_cn})


@admin_bp.route("/api/mission", methods=["POST"])
def api_create_mission():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "名称不能为空"}), 400
    existing = MissionType.query.filter_by(name_cn=name).first()
    if existing:
        return jsonify({"id": existing.id, "name": existing.name_cn})
    mt = MissionType(name_cn=name, slug=_build_unique_slug(MissionType, name, "mission"))
    db.session.add(mt)
    db.session.commit()
    return jsonify({"id": mt.id, "name": mt.name_cn})


@admin_bp.route("/api/markdown-preview", methods=["POST"])
def api_markdown_preview():
    """Markdown 预览：管理端编辑器用，返回渲染后的 HTML。"""
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")
    if not isinstance(text, str):
        text = str(text)
    if len(text) > 200000:
        return jsonify({"error": "文本过长"}), 400
    md_filter = current_app.jinja_env.filters.get("markdown")
    html = md_filter(text) if md_filter else text
    return jsonify({"html": html})


@admin_bp.route("/recommendations/<int:rec_id>", methods=["GET", "POST"])
def recommendation_edit(rec_id):
    """统一编辑推荐：加点配置 + 标签任务 + 单推荐文章"""
    rec = BuildRecommendation.query.get_or_404(rec_id)
    weapon = rec.weapon
    tags_all = Tag.query.order_by(Tag.name_cn).all()
    missions_all = MissionType.query.order_by(MissionType.name_cn).all()
    if request.method == "POST":
        rec.title = request.form.get("title", "").strip() or "未命名"
        rec.short_description = request.form.get("short_description", "").strip() or None

        article_title = (request.form.get("article_editor_title", "").strip() or rec.title or "未命名文章")[:128]
        article_content = request.form.get("article_editor_content", "").strip()
        article_order = _parse_int_or(request.form.get("article_editor_order"), rec.order or 0)
        if not article_content:
            flash("文章内容不能为空", "error")
            return redirect(url_for("admin.recommendation_edit", rec_id=rec.id))

        target_article = rec.article
        if target_article and target_article.weapon_id != weapon.id:
            target_article = None
        if target_article is None:
            target_article = WeaponArticle(
                weapon_id=weapon.id,
                title=article_title,
                content=article_content,
                order=article_order,
            )
            db.session.add(target_article)
            db.session.flush()
            rec.article_id = target_article.id
        else:
            target_article.title = article_title
            target_article.content = article_content
            target_article.order = article_order
            rec.article_id = target_article.id

        selected = {}
        valid_option_map = {opt.id: opt.tier for opt in weapon.tier_options}
        for t in range(1, 6):
            opt_id = request.form.get(f"tier_{t}_option")
            if opt_id and str(opt_id).isdigit():
                opt_id = int(opt_id)
                if valid_option_map.get(opt_id) == t:
                    selected[str(t)] = opt_id
        overclock_id = request.form.get("overclock_id")
        if overclock_id and str(overclock_id).isdigit():
            overclock_id = int(overclock_id)
            if not Overclock.query.filter_by(id=overclock_id, weapon_id=weapon.id).first():
                overclock_id = None
        else:
            overclock_id = None
        rec.build_config = {"selected": selected, "overclockId": overclock_id}
        tier_reasons = {}
        for t in range(1, 6):
            val = request.form.get(f"tier_reason_{t}", "").strip()
            if val:
                tier_reasons[str(t)] = val
        rec.tier_reasons = tier_reasons if tier_reasons else None
        tag_ids = request.form.getlist("tag_ids")
        tag_ids = [int(x) for x in tag_ids if str(x).isdigit()]
        rec.tags = Tag.query.filter(Tag.id.in_(tag_ids)).all() if tag_ids else []
        mission_ids = request.form.getlist("mission_ids")
        mission_ids = [int(x) for x in mission_ids if str(x).isdigit()]
        rec.mission_types = MissionType.query.filter(MissionType.id.in_(mission_ids)).all() if mission_ids else []
        rec.order = _parse_int_or(request.form.get("order"), 0)
        db.session.commit()
        flash("推荐与文章已保存", "success")
        return redirect(url_for("admin.recommendation_edit", rec_id=rec.id))

    tiers_by_tier = {}
    for opt in weapon.tier_options:
        tiers_by_tier.setdefault(opt.tier, []).append(opt)
    for t in tiers_by_tier:
        tiers_by_tier[t].sort(key=lambda x: x.choice_index)
    entry_desc_map = {
        e.name: (e.description or "")
        for e in Entry.query.filter(Entry.name.isnot(None)).all()
    }
    tiers_editor_json = {}
    for t in range(1, 6):
        tier_opts = []
        for opt in tiers_by_tier.get(t, []):
            icon_stem = (opt.icon_url.rsplit(".", 1)[0] if opt.icon_url else "").strip()
            tier_opts.append({
                "id": opt.id,
                "name_cn": opt.name_cn or "",
                "choice_index": opt.choice_index,
                "icon_url": opt.icon_url or "",
                "description": opt.description or "",
                "entry_description": entry_desc_map.get(icon_stem, ""),
                "icon_stem": icon_stem,
            })
        tiers_editor_json[str(t)] = tier_opts
    overclocks = list(weapon.overclocks)
    overclock_type_label_map = dict(OVERCLOCK_TYPES)
    overclocks_editor_json = [
        {
            "id": oc.id,
            "name_cn": oc.name_cn or "",
            "icon_url": oc.icon_url or "",
            "description": oc.description or "",
            "overclock_type": oc.overclock_type or "",
            "overclock_type_label": overclock_type_label_map.get(oc.overclock_type, ""),
        }
        for oc in overclocks
    ]
    config = rec.build_config or {}
    selected = config.get("selected") or {}
    selected_state = {}
    for t in range(1, 6):
        value = selected.get(str(t))
        if isinstance(value, int):
            selected_state[str(t)] = value
        elif isinstance(value, str) and value.isdigit():
            selected_state[str(t)] = int(value)
    overclock_id = config.get("overclockId")
    overclock_state = None
    if isinstance(overclock_id, int):
        overclock_state = overclock_id
    elif isinstance(overclock_id, str) and overclock_id.isdigit():
        overclock_state = int(overclock_id)
    tier_reasons = rec.tier_reasons or {}
    linked_article = rec.article
    article_draft_title = (linked_article.title if linked_article else (rec.title or "未命名文章"))[:128]
    article_draft_content = linked_article.content if linked_article else ((rec.article_content or "").strip())
    article_draft_order = linked_article.order if linked_article else (rec.order or 0)
    return render_template(
        "admin/recommendation_edit.html",
        recommendation=rec,
        weapon=weapon,
        tiers_by_tier=tiers_by_tier,
        tiers_editor_json=tiers_editor_json,
        overclocks=overclocks,
        overclocks_editor_json=overclocks_editor_json,
        selected=selected,
        selected_state=selected_state,
        overclock_id=overclock_id,
        overclock_state=overclock_state,
        tier_reasons=tier_reasons,
        tags_all=tags_all,
        missions_all=missions_all,
        linked_article=linked_article,
        article_draft_title=article_draft_title,
        article_draft_content=article_draft_content,
        article_draft_order=article_draft_order,
    )
