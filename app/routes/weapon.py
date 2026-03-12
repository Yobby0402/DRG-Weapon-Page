# -*- coding: utf-8 -*-
"""方式一：按兵种 → 武器 → 查看该武器的加点推荐列表"""
from flask import Blueprint, render_template, abort, url_for
from app.models import DwarfClass, Weapon, BuildRecommendation, Entry, Overclock, OVERCLOCK_TYPES
from app.routes.admin import _normalize_effect

weapon_bp = Blueprint("weapon", __name__)

CLASS_CHARACTER_IMAGE_BY_SLUG = {
    "scout": "sccot.png",
    "engineer": "engin.png",
    "gunner": "gunner.png",
    "driller": "drewer.png",
}


def _apply_effects_py(base_attrs, effects):
    """服务端计算属性：所有数值统一用 float，显示时整数部分为 0 的省略小数"""
    attrs = {}
    if base_attrs and isinstance(base_attrs, dict):
        for k, v in base_attrs.items():
            if isinstance(v, dict) and "value" in v:
                attrs[k] = {"type": v.get("type", "float"), "value": float(v["value"])}
            else:
                attrs[k] = {"type": "float", "value": float(v) if isinstance(v, (int, float)) else 0.0}
    if not effects or not isinstance(effects, list):
        return attrs
    for e in effects:
        if not e or e.get("textOnly"):
            continue
        attr_name = e.get("attr") or e.get("attribute")
        if e.get("op") == "add":
            if not attr_name:
                continue
            from_val = e.get("fromValue")
            to_val = e.get("value")
            if from_val is None and to_val is None:
                continue
            from_val = float(from_val) if from_val is not None else None
            to_val = float(to_val) if to_val is not None else None
            if attr_name not in attrs:
                attrs[attr_name] = {"type": e.get("dataType", "float"), "value": from_val if from_val is not None else 0.0}
            if from_val is not None and to_val is not None:
                delta = to_val - from_val
                attrs[attr_name]["value"] = (attrs[attr_name]["value"] or 0) + delta
            elif to_val is not None:
                attrs[attr_name]["value"] = to_val
        elif e.get("op") == "modify" and attr_name and attr_name in attrs:
            delta = float(e.get("value") or 0)
            if e.get("change") == "decrease":
                delta = -delta
            attrs[attr_name]["value"] = (attrs[attr_name]["value"] or 0) + delta
    return attrs


@weapon_bp.route("/class/<class_slug>")
def class_weapons(class_slug):
    """选择兵种后：列出该兵种的主武器与副武器"""
    dwarf_class = DwarfClass.query.filter_by(slug=class_slug).first_or_404()
    weapons = Weapon.query.filter_by(dwarf_class_id=dwarf_class.id).order_by(Weapon.weapon_type, Weapon.order, Weapon.id).all()
    primary = [w for w in weapons if w.weapon_type == "primary"]
    secondary = [w for w in weapons if w.weapon_type == "secondary"]
    class_character_image = CLASS_CHARACTER_IMAGE_BY_SLUG.get(dwarf_class.slug)
    all_classes = DwarfClass.query.order_by(DwarfClass.order, DwarfClass.id).all()
    current_class_index = 0
    for idx, cls in enumerate(all_classes):
        if cls.id == dwarf_class.id:
            current_class_index = idx
            break

    prev_class_url = ""
    next_class_url = ""
    class_nav_items = []
    class_count = len(all_classes)
    if class_count > 1:
        prev_cls = all_classes[(current_class_index - 1) % class_count]
        next_cls = all_classes[(current_class_index + 1) % class_count]
        prev_class_url = url_for("weapon.class_weapons", class_slug=prev_cls.slug)
        next_class_url = url_for("weapon.class_weapons", class_slug=next_cls.slug)

    for idx, cls in enumerate(all_classes):
        diff = (idx - current_class_index) % class_count if class_count else 0
        if diff == 0:
            nav_dir = "current"
        elif diff <= class_count / 2:
            nav_dir = "next"
        else:
            nav_dir = "prev"
        class_nav_items.append({
            "slug": cls.slug,
            "name_cn": cls.name_cn,
            "url": url_for("weapon.class_weapons", class_slug=cls.slug),
            "is_current": cls.id == dwarf_class.id,
            "nav_dir": nav_dir,
        })

    return render_template(
        "weapon/class_weapons.html",
        dwarf_class=dwarf_class,
        primary_weapons=primary,
        secondary_weapons=secondary,
        class_character_image=class_character_image,
        class_nav_items=class_nav_items,
        prev_class_url=prev_class_url,
        next_class_url=next_class_url,
    )


@weapon_bp.route("/<int:weapon_id>")
def weapon_detail(weapon_id):
    """某把武器的详情：基础属性、加点选项、超频、以及推荐列表"""
    weapon = Weapon.query.get_or_404(weapon_id)
    recommendations = (
        BuildRecommendation.query.filter_by(weapon_id=weapon_id)
        .order_by(BuildRecommendation.order, BuildRecommendation.id)
        .all()
    )
    # 按 tier 分组，并为每个选项附上词条描述与 icon_stem（图标文件名去扩展名）
    tiers = {}
    for opt in weapon.tier_options:
        stem = (opt.icon_url.rsplit(".", 1)[0] if opt.icon_url else "").strip()
        setattr(opt, "icon_stem", stem)
        entry = Entry.query.filter_by(name=stem).first() if stem else None
        setattr(opt, "display_description", (entry.description if entry and entry.description else opt.description) or "")
        setattr(opt, "entry_description", (entry.description if entry else "") or "")
        tiers.setdefault(opt.tier, []).append(opt)
    for t in tiers:
        tiers[t].sort(key=lambda x: x.choice_index)
    tiers = dict(sorted(tiers.items()))
    overclocks = list(weapon.overclocks)
    # 供前端 JS 使用的 JSON：tiers 与 overclocks 含 id/name/icon/effect/display_description 等
    def opt_to_json(opt):
        return {
            "id": opt.id,
            "name_cn": opt.name_cn or "",
            "icon_url": opt.icon_url or "",
            "icon_stem": getattr(opt, "icon_stem", ""),
            "description": opt.description or "",
            "display_description": getattr(opt, "display_description", "") or opt.description or "",
            "entry_description": getattr(opt, "entry_description", "") or "",
            "effect": _normalize_effect(opt.effect or []),
        }
    def oc_to_json(oc):
        return {
            "id": oc.id,
            "name_cn": oc.name_cn or "",
            "overclock_type": getattr(oc, "overclock_type", None) or "",
            "icon_url": oc.icon_url or "",
            "description": oc.description or "",
            "effect": _normalize_effect(oc.effect or []),
            "traits": oc.traits or [],
        }
    tiers_json = {str(k): [opt_to_json(o) for o in v] for k, v in tiers.items()}
    overclocks_json = [oc_to_json(oc) for oc in overclocks]
    return render_template(
        "weapon/weapon_detail.html",
        weapon=weapon,
        tiers=tiers,
        tiers_json=tiers_json,
        overclocks=overclocks,
        overclocks_json=overclocks_json,
        recommendations=recommendations,
    )


@weapon_bp.route("/<int:weapon_id>/recommendations")
def recommendation_list(weapon_id):
    """某武器的所有加点推荐列表"""
    weapon = Weapon.query.get_or_404(weapon_id)
    recommendations = (
        BuildRecommendation.query.filter_by(weapon_id=weapon_id)
        .order_by(BuildRecommendation.order, BuildRecommendation.id)
        .all()
    )
    for rec in recommendations:
        config = rec.build_config or {}
        selected = config.get("selected") or {}
        digits = []
        tiers = {}
        for opt in weapon.tier_options:
            tiers.setdefault(opt.tier, []).append(opt)
        for t in tiers:
            tiers[t].sort(key=lambda x: x.choice_index)
        for tier in range(1, 6):
            opt_id = selected.get(str(tier))
            choice_idx = 0
            for o in tiers.get(tier, []):
                if o.id == opt_id:
                    choice_idx = o.choice_index
                    break
            digits.append(str(choice_idx) if choice_idx else "0")
        rec._build_code = "".join(digits)
        oc_id = config.get("overclockId")
        rec._overclock = None
        if oc_id:
            rec._overclock = Overclock.query.get(oc_id)
    return render_template(
        "weapon/recommendation_list.html",
        weapon=weapon,
        recommendations=recommendations,
    )


@weapon_bp.route("/<int:weapon_id>/recommendation/<int:rec_id>")
def recommendation_article(weapon_id, rec_id):
    """加点推荐展示：左侧武器+属性，右侧已选加点列 + 加点码 + Markdown 说明"""
    weapon = Weapon.query.get_or_404(weapon_id)
    rec = BuildRecommendation.query.filter_by(id=rec_id, weapon_id=weapon_id).first_or_404()
    config = rec.build_config or {}
    selected = config.get("selected") or {}
    overclock_id = config.get("overclockId")

    # 按 tier 分组选项（与 weapon_detail 一致）
    tiers = {}
    for opt in weapon.tier_options:
        stem = (opt.icon_url.rsplit(".", 1)[0] if opt.icon_url else "").strip()
        setattr(opt, "icon_stem", stem)
        entry = Entry.query.filter_by(name=stem).first() if stem else None
        setattr(opt, "display_description", (entry.description if entry and entry.description else opt.description) or "")
        setattr(opt, "entry_description", (entry.description if entry else "") or "")
        tiers.setdefault(opt.tier, []).append(opt)
    for t in tiers:
        tiers[t].sort(key=lambda x: x.choice_index)
    tiers = dict(sorted(tiers.items()))

    # 构建 tiers_json 供前端 JS 渲染加点网格
    def opt_to_json(opt):
        return {
            "id": opt.id,
            "name_cn": opt.name_cn or "",
            "icon_url": opt.icon_url or "",
            "icon_stem": getattr(opt, "icon_stem", ""),
            "description": opt.description or "",
            "display_description": getattr(opt, "display_description", "") or opt.description or "",
            "entry_description": getattr(opt, "entry_description", "") or "",
            "effect": _normalize_effect(opt.effect or []),
        }
    tiers_json = {str(k): [opt_to_json(o) for o in v] for k, v in tiers.items()}

    # 超频数据
    overclocks = list(weapon.overclocks)
    def oc_to_json(oc):
        return {
            "id": oc.id,
            "name_cn": oc.name_cn or "",
            "overclock_type": getattr(oc, "overclock_type", None) or "",
            "icon_url": oc.icon_url or "",
            "description": oc.description or "",
            "effect": _normalize_effect(oc.effect or []),
            "traits": oc.traits or [],
        }
    overclocks_json = [oc_to_json(oc) for oc in overclocks]

    # 加点码 "11211"：每层选中的 choice_index（1-based）
    build_code_digits = []
    selected_options_list = []
    effects_for_attrs = []
    for tier in range(1, 6):
        tkey = str(tier)
        opt_id = selected.get(tkey) if isinstance(selected.get(tkey), int) else None
        opts = tiers.get(tier) or []
        chosen = None
        choice_index = 0
        for o in opts:
            if o.id == opt_id:
                chosen = o
                choice_index = o.choice_index
                break
        build_code_digits.append(str(choice_index) if choice_index else "0")
        if chosen:
            selected_options_list.append({
                "id": chosen.id,
                "name_cn": chosen.name_cn or "",
                "icon_url": chosen.icon_url or "",
                "icon_stem": getattr(chosen, "icon_stem", ""),
                "effect": _normalize_effect(chosen.effect or []),
            })
            effects_for_attrs.extend(_normalize_effect(chosen.effect or []))
        else:
            selected_options_list.append(None)

    build_code = "".join(build_code_digits) if build_code_digits else ""

    # 超频效果
    overclock_obj = None
    if overclock_id:
        overclock_obj = Overclock.query.filter_by(id=overclock_id, weapon_id=weapon_id).first()
        if overclock_obj:
            effects_for_attrs.extend(_normalize_effect(overclock_obj.effect or []))
    overclock_dict = None
    if overclock_obj:
        type_label = ""
        for val, label in OVERCLOCK_TYPES:
            if overclock_obj.overclock_type == val:
                type_label = label
                break
        overclock_dict = {
            "id": overclock_obj.id,
            "name_cn": overclock_obj.name_cn or "",
            "overclock_type": overclock_obj.overclock_type or "",
            "overclock_type_label": type_label,
            "icon_url": overclock_obj.icon_url or "",
            "description": overclock_obj.description or "",
            "effect": _normalize_effect(overclock_obj.effect or []),
            "traits": overclock_obj.traits or [],
        }

    attrs_computed = _apply_effects_py(weapon.base_attributes or {}, effects_for_attrs)
    tier_reasons = rec.tier_reasons or {}
    linked_article = rec.article
    article_content = None
    article_title = None
    if linked_article and (linked_article.content or "").strip():
        article_content = linked_article.content
        article_title = linked_article.title or None
    elif (rec.article_content or "").strip():
        article_content = rec.article_content

    return render_template(
        "weapon/recommendation_article.html",
        weapon=weapon,
        recommendation=rec,
        build_code=build_code,
        selected_options_list=selected_options_list,
        overclock=overclock_dict,
        attrs_computed=attrs_computed,
        tier_reasons=tier_reasons,
        tiers_json=tiers_json,
        overclocks_json=overclocks_json,
        selected_state=selected,
        article_content=article_content,
        article_title=article_title,
    )

