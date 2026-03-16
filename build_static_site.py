# -*- coding: utf-8 -*-
"""
导出 GitHub Pages 可用的静态站：
1. 保留现有 Flask 作为后台管理与内容源；
2. 将前台页面渲染为静态 HTML；
3. 导出兵种切换所需的 JSON 数据；
4. 复制前台依赖的素材到 docs/。
"""
from __future__ import annotations

import argparse
import os
import shutil
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = ROOT_DIR / "docs"
MANAGED_DIRS = ("assets", "data", "mission", "weapon", "task-combo", "diy-peripherals")
MANAGED_FILES = ("index.html", ".nojekyll", "README.md")


def _normalize_path_prefix(value: str) -> str:
    if not value:
        return ""
    normalized = value.strip()
    if not normalized or normalized == "/":
        return ""
    if not normalized.startswith("/"):
        normalized = "/" + normalized
    return normalized.rstrip("/")


def _ignore_copy(_dir: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        if name in {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}:
            ignored.add(name)
        elif name.endswith((".pyc", ".pyo", ".pyd")):
            ignored.add(name)
    return ignored


def _remove_managed_targets(output_dir: Path) -> None:
    for dirname in MANAGED_DIRS:
        target = output_dir / dirname
        if target.exists():
            shutil.rmtree(target)
    for filename in MANAGED_FILES:
        target = output_dir / filename
        if target.exists():
            target.unlink()


def _copy_assets(output_dir: Path) -> None:
    shutil.copytree(ROOT_DIR / "assets", output_dir / "assets", ignore=_ignore_copy)


def _write_output_file(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _html_output_path(output_dir: Path, export_url: str) -> Path:
    relative = export_url.strip("/")
    if not relative:
        return output_dir / "index.html"
    return output_dir / relative / "index.html"


def _export_page(client, request_path: str, export_url: str, output_dir: Path) -> None:
    response = client.get(request_path, follow_redirects=True)
    if response.status_code != 200:
        raise RuntimeError(f"导出页面失败: {request_path} -> HTTP {response.status_code}")
    _write_output_file(_html_output_path(output_dir, export_url), response.data)


def _export_json(client, request_path: str, output_path: Path) -> None:
    response = client.get(request_path, follow_redirects=True)
    if response.status_code != 200:
        raise RuntimeError(f"导出 JSON 失败: {request_path} -> HTTP {response.status_code}")
    _write_output_file(output_path, response.data)


def _build_app(base_path: str):
    os.environ["STATIC_EXPORT"] = "1"
    os.environ["SITE_BASE_PATH"] = base_path
    os.environ.setdefault("FLASK_ENV", "production")
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{ROOT_DIR / 'instance' / 'drg.db'}")

    from app import create_app

    return create_app("production")


def _collect_routes(app):
    from app.models import BuildRecommendation, DwarfClass, MissionType, Tag, Weapon

    page_routes: list[tuple[str, str]] = [
        ("/", "/"),
        ("/mission", "/mission/"),
    ]
    json_routes: list[tuple[str, Path]] = []

    if app.config.get("ENABLE_EXPERIMENTAL_PAGES"):
        page_routes.extend([
            ("/task-combo", "/task-combo/"),
            ("/diy-peripherals", "/diy-peripherals/"),
        ])

    classes = DwarfClass.query.order_by(DwarfClass.order, DwarfClass.id).all()
    weapons = Weapon.query.order_by(Weapon.id).all()
    recommendations = BuildRecommendation.query.order_by(BuildRecommendation.weapon_id, BuildRecommendation.id).all()
    mission_types = MissionType.query.order_by(MissionType.id).all()
    tags = Tag.query.order_by(Tag.id).all()

    for dwarf_class in classes:
        page_routes.append(
            (f"/weapon/class/{dwarf_class.slug}", f"/weapon/class/{dwarf_class.slug}/")
        )
        json_routes.append(
            (
                f"/weapon/class/{dwarf_class.slug}/payload",
                DEFAULT_OUTPUT_DIR / "data" / "weapon-class" / f"{dwarf_class.slug}.json",
            )
        )

    for weapon in weapons:
        page_routes.extend([
            (f"/weapon/{weapon.id}", f"/weapon/{weapon.id}/"),
            (f"/weapon/{weapon.id}/recommendations", f"/weapon/{weapon.id}/recommendations/"),
        ])

    for recommendation in recommendations:
        page_routes.append(
            (
                f"/weapon/{recommendation.weapon_id}/recommendation/{recommendation.id}",
                f"/weapon/{recommendation.weapon_id}/recommendation/{recommendation.id}/",
            )
        )

    for mission_type in mission_types:
        page_routes.append(
            (f"/mission/by-mission/{mission_type.slug}", f"/mission/by-mission/{mission_type.slug}/")
        )

    for tag in tags:
        page_routes.append(
            (f"/mission/by-tag/{tag.slug}", f"/mission/by-tag/{tag.slug}/")
        )

    return page_routes, json_routes


def _write_static_readme(output_dir: Path, base_path: str) -> None:
    base_text = base_path or "/"
    content = (
        "# 静态站导出目录\n\n"
        "这个目录由 `build_static_site.py` 生成，用于 GitHub Pages 或其他纯静态托管。\n\n"
        f"- 当前导出使用的站点前缀: `{base_text}`\n"
        "- 包含前台页面、兵种切换 JSON 数据以及素材文件。\n"
        "- 不包含 Flask 后台；后台仍然使用项目根目录下的原始应用运行。\n"
    )
    (output_dir / "README.md").write_text(content, encoding="utf-8")


def build(output_dir: Path, base_path: str) -> None:
    app = _build_app(base_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    _remove_managed_targets(output_dir)
    _copy_assets(output_dir)

    with app.app_context():
        page_routes, json_routes = _collect_routes(app)
        client = app.test_client()

        for request_path, export_url in page_routes:
            _export_page(client, request_path, export_url, output_dir)

        for request_path, output_path in json_routes:
            relative_output_path = output_dir / output_path.relative_to(DEFAULT_OUTPUT_DIR)
            _export_json(client, request_path, relative_output_path)

    (output_dir / ".nojekyll").write_text("", encoding="utf-8")
    _write_static_readme(output_dir, base_path)
    print(f"静态站已生成: {output_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="导出 GitHub Pages 静态站")
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_DIR),
        help="输出目录，默认是项目下的 docs/",
    )
    parser.add_argument(
        "--base-path",
        default="",
        help="站点路径前缀，例如 GitHub Pages 项目站点可填 /仓库名",
    )
    args = parser.parse_args()

    output_dir = Path(args.output).resolve()
    base_path = _normalize_path_prefix(args.base_path)
    build(output_dir, base_path)


if __name__ == "__main__":
    main()
