# -*- coding: utf-8 -*-
"""
数据模型：兵种、武器/装备、加点选项、超频、加点推荐、任务类型、标签、素材
"""
from app import db


# ---------- 兵种 ----------
class DwarfClass(db.Model):
    """兵种：侦察兵、工程师、枪手、钻机手"""
    __tablename__ = "dwarf_classes"
    id = db.Column(db.Integer, primary_key=True)
    name_cn = db.Column(db.String(32), nullable=False)
    name_en = db.Column(db.String(32), nullable=False)
    slug = db.Column(db.String(32), unique=True, nullable=False)
    order = db.Column(db.Integer, default=0)
    weapons = db.relationship("Weapon", back_populates="dwarf_class", lazy="dynamic")


# 装备类型常量（与前端一致）
EQUIPMENT_TYPES = [
    ("primary", "主武器"),           # 固定 5 项加点，每项 2~3 选 1
    ("secondary", "副武器"),         # 固定 5 项加点，每项 2~3 选 1
    ("pickaxe", "十字镐"),           # 全职业共用，2 项加点，每项 1~3 选 1
    ("support_tool", "支援工具"),    # 3~4 项加点不定，每项 1~3 选 1
    ("exploration_tool", "探险工具"), # 3~4 项加点不定，每项 1~3 选 1
    ("grenade", "手雷"),             # 无加点，每职业 4 种，每方案选 1 种
    ("armor", "护甲"),               # 固定 4 项加点，每项 1~3 选 1
]


# ---------- 武器/装备 ----------
class Weapon(db.Model):
    """
    武器/装备：名称、描述、图标、基础属性(JSON)。
    主/副武器、十字镐、支援/探险工具、手雷、护甲 均用此表；weapon_type 兼容旧字段。
    """
    __tablename__ = "weapons"
    id = db.Column(db.Integer, primary_key=True)
    dwarf_class_id = db.Column(db.Integer, db.ForeignKey("dwarf_classes.id"), nullable=True)  # 十字镐为 null 表示共用
    weapon_type = db.Column(db.String(16), nullable=False)  # 兼容：primary | secondary，其他类型用 equipment_type
    equipment_type = db.Column(db.String(32), nullable=False, default="primary")
    tier_count = db.Column(db.Integer, default=5)
    # 每层选项数，如 {1: 3, 2: 2, 3: 2, 4: 3, 5: 1}，主/副武器每层 2 或 3，其余 1~3
    choices_per_tier = db.Column(db.JSON, default=dict)
    name_cn = db.Column(db.String(64), nullable=False)
    slug = db.Column(db.String(64), nullable=False)
    description = db.Column(db.Text)
    image_url = db.Column(db.String(256))   # 装备图标文件名，assets/weapons/
    picture_url = db.Column(db.String(256)) # 装备大图文件名，assets/weapons/
    # {"属性名": {"type":"float"|"percent","value":n}}，兼容历史 int
    base_attributes = db.Column(db.JSON, default=dict)
    order = db.Column(db.Integer, default=0)

    dwarf_class = db.relationship("DwarfClass", back_populates="weapons")
    tier_options = db.relationship("WeaponTierOption", back_populates="weapon", lazy="dynamic")
    overclocks = db.relationship("Overclock", back_populates="weapon", lazy="dynamic")
    recommendations = db.relationship("BuildRecommendation", back_populates="weapon", lazy="dynamic")
    articles = db.relationship("WeaponArticle", back_populates="weapon", lazy="dynamic")


# ---------- 词条（与加点项图标文件名对应，图标名=词条名）----------
class Entry(db.Model):
    """词条：名称与 assets/icons 下图标文件名（不含扩展名）一致，存词条专属描述"""
    __tablename__ = "entries"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(128), nullable=False, unique=True)  # 与图标文件名（去扩展名）一致
    icon_filename = db.Column(db.String(128), nullable=True)  # 实际文件名含扩展名，如 伤害+2.png
    description = db.Column(db.Text)  # 词条专属描述


# ---------- 加点选项（每层 1~3 选 1，主/副为 2~3 选 1）----------
class WeaponTierOption(db.Model):
    """某一层的某一个选项：图标、描述、效果(JSON)。icon_url 仅存文件名，图片放在 assets/icons/"""
    __tablename__ = "weapon_tier_options"
    id = db.Column(db.Integer, primary_key=True)
    weapon_id = db.Column(db.Integer, db.ForeignKey("weapons.id"), nullable=False)
    tier = db.Column(db.Integer, nullable=False)
    choice_index = db.Column(db.Integer, nullable=False)
    name_cn = db.Column(db.String(64))
    name_en = db.Column(db.String(64))
    icon_url = db.Column(db.String(256))  # 仅存文件名，如 option_1.png，图片在 assets/icons/
    description = db.Column(db.Text)
    effect = db.Column(db.JSON, default=dict)

    weapon = db.relationship("Weapon", back_populates="tier_options")


# 超频模组类型（无暇 / 均衡 / 不稳定）
OVERCLOCK_TYPES = [
    ("clean", "无暇超频模组"),
    ("balanced", "均衡超频模组"),
    ("unstable", "不稳定超频模组"),
]


# ---------- 超频模组（仅主武器、副武器有）----------
class Overclock(db.Model):
    """名称、类型、描述、图标、属性修改。icon_url 仅存文件名，图片放在 assets/overclocks/"""
    __tablename__ = "overclocks"
    id = db.Column(db.Integer, primary_key=True)
    weapon_id = db.Column(db.Integer, db.ForeignKey("weapons.id"), nullable=False)
    name_cn = db.Column(db.String(64), nullable=False)
    overclock_type = db.Column(db.String(32), nullable=True)  # clean | balanced | unstable
    icon_url = db.Column(db.String(256))  # 仅存文件名，图片在 assets/overclocks/
    description = db.Column(db.Text)
    effect = db.Column(db.JSON, default=dict)
    traits = db.Column(db.JSON, default=list)  # [{"text":"大幅增加子弹数","positive":true}, ...]

    weapon = db.relationship("Weapon", back_populates="overclocks")


# ---------- 标签 ----------
class Tag(db.Model):
    __tablename__ = "tags"
    id = db.Column(db.Integer, primary_key=True)
    name_cn = db.Column(db.String(32), nullable=False)
    slug = db.Column(db.String(32), unique=True, nullable=False)


# ---------- 任务类型 ----------
class MissionType(db.Model):
    __tablename__ = "mission_types"
    id = db.Column(db.Integer, primary_key=True)
    name_cn = db.Column(db.String(32), nullable=False)
    slug = db.Column(db.String(32), unique=True, nullable=False)


# ---------- 武器文章（与具体加点配置解耦） ----------
class WeaponArticle(db.Model):
    __tablename__ = "weapon_articles"
    id = db.Column(db.Integer, primary_key=True)
    weapon_id = db.Column(db.Integer, db.ForeignKey("weapons.id"), nullable=False)
    title = db.Column(db.String(128), nullable=False)
    content = db.Column(db.Text, nullable=False)
    order = db.Column(db.Integer, default=0)

    weapon = db.relationship("Weapon", back_populates="articles")
    recommendations = db.relationship("BuildRecommendation", back_populates="article", lazy="dynamic")


# ---------- 加点推荐 ----------
class BuildRecommendation(db.Model):
    __tablename__ = "build_recommendations"
    id = db.Column(db.Integer, primary_key=True)
    weapon_id = db.Column(db.Integer, db.ForeignKey("weapons.id"), nullable=False)
    article_id = db.Column(db.Integer, db.ForeignKey("weapon_articles.id"), nullable=True)
    title = db.Column(db.String(128), nullable=False)
    short_description = db.Column(db.String(512))
    article_content = db.Column(db.Text)  # 补充说明（Markdown）
    tier_reasons = db.Column(db.JSON, nullable=True)  # 每项加点选择原因 {"1":"md", "2":"md", ...}
    build_config = db.Column(db.JSON, nullable=False)  # {"selected": {"1": opt_id, ...}, "overclockId": id}
    order = db.Column(db.Integer, default=0)

    weapon = db.relationship("Weapon", back_populates="recommendations")
    article = db.relationship("WeaponArticle", back_populates="recommendations")
    tags = db.relationship(
        "Tag",
        secondary="build_recommendation_tags",
        backref=db.backref("recommendations", lazy="dynamic"),
    )
    mission_types = db.relationship(
        "MissionType",
        secondary="build_recommendation_missions",
        backref=db.backref("recommendations", lazy="dynamic"),
    )


class BuildRecommendationTag(db.Model):
    __tablename__ = "build_recommendation_tags"
    recommendation_id = db.Column(db.Integer, db.ForeignKey("build_recommendations.id"), primary_key=True)
    tag_id = db.Column(db.Integer, db.ForeignKey("tags.id"), primary_key=True)


class BuildRecommendationMission(db.Model):
    __tablename__ = "build_recommendation_missions"
    recommendation_id = db.Column(db.Integer, db.ForeignKey("build_recommendations.id"), primary_key=True)
    mission_type_id = db.Column(db.Integer, db.ForeignKey("mission_types.id"), primary_key=True)
