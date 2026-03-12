# -*- coding: utf-8 -*-
"""
初始化数据库并写入示例数据（兵种、任务类型、标签等）。
可在此基础上补充武器与推荐数据。
"""
import sys
from pathlib import Path

# 将项目根目录加入 path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app, db
from app.models import DwarfClass, MissionType, Tag

def seed():
    (Path(__file__).resolve().parent.parent / "instance").mkdir(exist_ok=True)
    app = create_app()
    with app.app_context():
        db.create_all()

        if DwarfClass.query.first():
            print("已有兵种数据，跳过 seed")
            return

        # 兵种
        for order, (name_cn, name_en, slug) in enumerate([
            ("侦察兵", "Scout", "scout"),
            ("工程师", "Engineer", "engineer"),
            ("枪手", "Gunner", "gunner"),
            ("钻机手", "Driller", "driller"),
        ], 1):
            db.session.add(DwarfClass(name_cn=name_cn, name_en=name_en, slug=slug, order=order))

        # 任务类型（示例）
        for name_cn, slug in [
            ("采矿远征", "mining"),
            ("消灭", "elimination"),
            ("护送", "escort"),
            ("点状萃取", "point_extraction"),
            ("深潜", "deep_dive"),
        ]:
            db.session.add(MissionType(name_cn=name_cn, slug=slug))

        # 标签（示例）
        for name_cn, slug in [
            ("清潮", "swarm_clear"),
            ("单体", "single_target"),
            ("控场", "crowd_control"),
            ("生存", "survival"),
        ]:
            db.session.add(Tag(name_cn=name_cn, slug=slug))

        db.session.commit()
        print("Seed 完成：兵种、任务类型、标签已写入")

if __name__ == "__main__":
    seed()
