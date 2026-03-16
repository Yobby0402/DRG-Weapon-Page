# 深岩银河 - 武器加点推荐站

Flask 后端，为《深岩银河》玩家提供武器模组与加点推荐浏览：按兵种→武器查看，或按任务/标签查看各职业多种推荐。

## 本地与局域网运行

1. **安装依赖**
   ```bash
   cd DRG
   pip install -r requirements.txt
   ```

2. **初始化数据库与示例数据**
   ```bash
   # 首次需先执行迁移（会自动创建 instance 目录与 drg.db）
   set FLASK_APP=run.py
   flask db init
   flask db migrate -m "initial"
   flask db upgrade

   # 写入兵种、任务类型、标签等示例数据
   python scripts/seed_data.py
   ```
   （若未执行过迁移，也可直接运行 `python scripts/seed_data.py`，脚本内会执行 `db.create_all()` 并写入基础数据。）

3. **启动服务**
   ```bash
   python run.py
   ```
   - 本机访问: http://127.0.0.1:5000  
   - 局域网访问: http://\<你的内网IP\>:5000（本机需在 0.0.0.0 监听，已默认配置）

4. **局域网调试**
   - 确保电脑防火墙允许 5000 端口入站，或临时关闭防火墙测试。
   - 其他设备与电脑需在同一局域网。

## 部署到云服务器

1. **环境**
   - 推荐 Linux + Python 3.10+
   - 生产环境建议使用 PostgreSQL，并设置环境变量 `DATABASE_URL`。

2. **配置**
   ```bash
   export FLASK_ENV=production
   export SECRET_KEY="随机长字符串"
   export DATABASE_URL="postgresql://user:pass@host/dbname"
   ```

3. **运行方式**
   - 使用 gunicorn: `pip install gunicorn`，然后 `gunicorn -w 4 -b 0.0.0.0:5000 "run:app"`。
   - 或用 systemd / 反向代理（Nginx）绑定域名与 HTTPS。

4. **数据库**
   - 在服务器上执行 `flask db upgrade`，并用管理脚本或后台管理界面录入武器与推荐数据。

## 静态站导出（GitHub Pages）

如果你想保留当前 Flask 后台做内容管理，同时把前台部署到 GitHub Pages，可以直接使用新的静态导出脚本。

### 设计方式

- `run.py` / `app/` 继续负责本地后台管理、数据录入和内容预览。
- `build_static_site.py` 会把前台页面、兵种切换 JSON 和素材导出到 `docs/`。
- `docs/` 可以直接作为 GitHub Pages 的发布目录。
- 管理后台 `/admin` 不会导出到静态站。

### 导出命令

根路径发布（自定义域名或用户主页）：

```bash
python build_static_site.py
```

GitHub Pages 项目站点（通常路径前缀是仓库名）：

```bash
python build_static_site.py --base-path /DRG
```

如果你的 GitHub 仓库名不是 `DRG`，把 `/DRG` 改成实际仓库名即可。

### 导出结果

- `docs/index.html`：首页
- `docs/weapon/...`：武器、推荐详情等静态页面
- `docs/mission/...`：任务/标签页
- `docs/data/weapon-class/*.json`：兵种切换所需数据
- `docs/assets/...`：前台图片素材

### GitHub Pages 设置

1. 把导出的 `docs/` 提交到仓库。
2. 打开 GitHub 仓库设置中的 Pages。
3. Source 选择当前分支，再把目录设为 `/docs`。
4. 如果站点路径不是根目录，重新导出时记得带上 `--base-path /你的仓库名`。

## 项目结构

- `app/` — Flask 应用：`models.py`（兵种、武器、加点选项、超频、推荐、任务类型、标签）、`routes/`（首页、按武器、按任务/标签）、`templates/`
- `config.py` — 开发/生产配置
- `run.py` — 本地/局域网运行入口
- `scripts/seed_data.py` — 初始化示例数据
- `build_static_site.py` — 导出 GitHub Pages 静态站到 `docs/`

## 数据说明

- **武器**：基础属性用 JSON 存储，便于每把武器字段不同。
- **加点**：五层选项 + 超频，每项含图标、描述、效果（JSON）。
- **推荐**：关联武器、简短描述、标签、任务类型、详细文章，以及 `build_config`（各层选项与超频 id）。

按兵种选武器后查看该武器下的推荐列表；按任务/标签查看时，会按职业列出多种推荐供选择。

## 实现思路简述

- **数据层**：兵种 → 武器（主/副各 3 把）→ 每把武器有 5 层加点选项（每层 2 或 3 选 1）+ 若干超频；推荐与武器、标签、任务类型多对多关联，`build_config` 存具体选的选项与超频。
- **方式一**：首页选兵种 → 选武器 → 武器详情页展示基础属性、加点选项、超频、以及该武器的推荐列表 → 点某条推荐进入详细文章。
- **方式二**：从「按任务/标签查看」选任务类型或标签 → 按兵种分组展示所有匹配的推荐（每职业多种方案），点击进入对应武器的推荐文章。
- **本地/局域网**：`run.py` 默认 `host=0.0.0.0`、`port=5000`，本机与局域网设备均可访问；部署时改用 gunicorn + 反向代理绑定域名即可。

## 素材与图片

- 项目下 **assets** 目录存放所有图片，按用途分子目录：
  - **assets/icons/** — 加点项、改装选项图标
  - **assets/weapons/** — 武器图标、武器图片
  - **assets/overclocks/** — 超频模组图片
- 数据库只保存**图片文件名**（如 `deep_core.png`），访问时通过 `/assets/<分类>/<文件名>` 按名称查找。

## 管理后台（装备库录入）

- 访问：**/admin**（或首页导航「管理 · 装备库」）
- **素材说明**（/admin/assets）：说明 assets 目录结构与填写方式。
- **装备库**（/admin/equipment）：新建/编辑装备。
  - 装备类型：主武器(5 层)、副武器(5 层)、十字镐(2 层，职业选「共用」)、支援工具(3~4 层)、探险工具(3~4 层)、手雷(0 层)、护甲(4 层)。
  - 每层加点可设「几选一」：主/副为 2~3，其余为 1~3。
  - 每项可填：名称、描述、属性修改(JSON)、**图片文件名**（将图片放入对应 assets 子目录后填写文件名即可）。
