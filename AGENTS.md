# AGENTS

## 全局规则

- **必须使用中文回复**。
- 拓易云对账通：Flask + Celery + Redis 的 Web 工具，解析 Excel 收货明细 → 按供应商分组 → 生成对账单/对账确认函。
- Flask 默认端口 `15002`（可用 `APP_PORT` 环境变量覆盖），访问 `http://localhost:15002`。
- 代码仓库根目录：项目根目录（clone 后的目录）。

## 启动与停止（推荐 `start.sh`）

```bash
brew services start redis          # 必须先起 Redis
./start.sh start                   # 同时拉起 Flask + Celery（写 PID 到 app.pid / celery.pid）
./start.sh stop | restart | status | logs
```

手动方式（开发调试时用）：

```bash
# 终端 1
celery -A tasks.processing_task worker --loglevel=info --concurrency=$(nproc)
# 终端 2
python app.py
```

注意：`celery_app.py` **不是** Celery 入口，真实入口在 `tasks/__init__.py`（`celery = Celery('tasks', ...)`）。命令必须用 `-A tasks.processing_task`，不要写成 `-A celery_app`。

## 关键架构事实

- **请求流程**：`POST /upload` → `app.py:upload()` → `process_receipt_task.delay()` → Celery Worker → `tasks/processing_task.py:process_receipt_task` → 写文件到 `outputs/<session_id>/`。
- **Excel 标题行自动检测**：`ExcelParser.detect_header_row()` 在第 49–69 行（0-based）扫描关键列名（`收货日期`, `供应商/备用金报销账户`, `商品分类`）。`config.DATA_START_ROW = 51` 只是参考值，实际标题行由检测得到。
- **退货处理**：`ExcelParser.parse_receipt_only()` 会在原表内自动检测 `退货合计金额(结算)` 等退货列并把退货行复制为负值；独立的退货数据文件 `退货数据.xlsx` 路径硬编码在 `app.py:14`（`RETURN_FILE_PATH`），文件需放在项目根目录。退货行在生成的对账单中用红底色（`excel_generator._apply_sheet_formatting`）。
- **数据流缓存**：`processing_task.py` 一次性预处理所有供应商到 `supplier_data_cache`，再生成 Excel 与确认函，避免重复 pandas 计算。
- **必填列**（在 `processing_task.REQUIRED_COLUMNS`）若缺失，任务以 `error: FileValidationError` 返回，前端 `/status/<task_id>` 会把 `result.error` 转成 `FAILURE` 状态。
- **PWA**：`/sw.js` 由 `app.py:sw.js()` 直接从 `static/` 提供（不能改路由前缀，否则 Service Worker 作用域错位）。`/offline` 是 PWA 离线页。

## 运行测试

`tests/` 目录是空的。集成测试脚本都在**项目根目录**的 `test_*.py`（`requests` 形式），且它们硬编码了 **错的端口 `5001`**——运行前先改成 `15002`，或者直接启动 Flask 后改 `BASE_URL`：

```bash
# 例：替换全部测试脚本里的端口
sed -i '' 's/localhost:5001/localhost:15002/g' test_*.py
pytest test_upload.py -v          # 单文件（要先 pip install pytest）
pytest --cov=.                    # 覆盖率（需 pytest-cov）
```

## 代码规范（项目特定）

- 4 空格缩进，行长 100（`flake8 --max-line-length=100 --ignore=E501,W503`）。
- 导入顺序：标准库 → 第三方 → 本地。
- 所有 Flask 路由必须用 `try/except` 包裹，错误用 `log_error()` 记录，返回 JSON `{'error': ...}`。
- Celery 任务失败时用 `traceback.format_exc()` 入 `error.log`。
- 类名 `PascalCase`、函数/变量 `snake_case`、常量 `UPPER_SNAKE_CASE`、私有方法前缀 `_`。
- 新增函数要加类型注解 + docstring。

## 重要配置文件

| 文件 | 作用 |
|------|------|
| `config.py` | `MAX_CONTENT_LENGTH=50MB`、`FILE_CLEANUP_HOURS=0.0833`（约 5 分钟）、`CELERY_TASK_TIME_LIMIT=30*60`、`DATA_START_ROW=51`（仅参考） |
| `tasks/__init__.py` | Celery 实例 + 性能配置（`worker_prefetch_multiplier=1`、`task_acks_late=True`、`task_soft_time_limit=25*60`） |
| `config_data/category_mapping.py` | 四级商品分类 → 大品类（干货/海鲜/酒类/饮料/水/其它）+ 部门（员餐/非员餐）映射，匹配顺序按定义顺序 |
| `utils/logger.py` | `app.log` / `task.log` / `error.log` 三份 `RotatingFileHandler`（10MB × 5 备份） |
| `utils/file_cleaner.py` | `APScheduler` 每 5 分钟清理 `uploads/` 和 `outputs/` 中超过 `FILE_CLEANUP_HOURS` 的内容 |
| `.env.example` | 环境变量模板（`APP_PORT=15002`、`REDIS_URL`、`WORKER_CONCURRENCY=4`） |

## API 路由（`app.py`）

| 方法 | 路由 | 说明 |
|------|------|------|
| `GET` | `/` | 首页 |
| `GET` | `/app` | 应用页 |
| `POST` | `/upload` | 上传文件（表单字段：`file`, `hotel_name` 必填；`output_mode` ∈ `single`/`by_tax_all`；`generate_letter`='true'/'false'；可选 `hotel_address`/`finance_contact`/`email_address`/`employee_department`） |
| `GET` | `/status/<task_id>` | 轮询 Celery 状态（`PROGRESS.meta` 里有 `current`/`total`/`status`） |
| `GET` | `/result/<session_id>` | 结果页 |
| `GET` | `/download/<session_id>/<filename>` | 单文件下载（**注意：`app.py:129` 路由名里含零宽空格 U+200B，复制粘贴时务必用 `app.py` 原文件里的写法**） |
| `GET` | `/download/zip/<session_id>` | 对账单 ZIP |
| `GET` | `/download/zip/<session_id>/letter` | 确认函 ZIP |
| `POST` | `/cleanup/<session_id>` | 手动删会话目录 |
| `GET` | `/error/<session_id>` | 错误报告页 |
| `GET` | `/sw.js`, `/offline` | PWA |

## 开发任务指引

- **新增功能**：在 `utils/` 加模块 → `tasks/` 加 Celery 任务 → `app.py` 加路由 → `templates/` 加 HTML → 写 `test_*.py`。
- **改 Excel 处理**：`utils/excel_parser.py`（解析）→ `utils/data_processor.py`（分组/汇总/品类）→ `utils/excel_generator.py`（输出）→ `config_data/category_mapping.py`（分类）。
- **改退货逻辑**：触点分别在 `excel_parser.parse_receipt_only()` / `parse_return_data()`、`data_processor.calculate_summary()`（负值处理）、`excel_generator._apply_sheet_formatting()`（红色标记）、`app.py:14` 的 `RETURN_FILE_PATH`。
- **改配置**：环境变量优先于 `config.py` 常量；不要把硬编码值散落到模块里。

## 部署与 Docker

- `Dockerfile` 基于 Alpine，需 `--break-system-packages`（`pandas` 编译依赖安装后会被 `apk del` 卸载）。
- `docker-compose.yml` 起 3 个服务：`redis`（7-alpine，端口 `127.0.0.1:6379`）、`flask-app`（15002）、`celery-worker`（共享 `uploads_data` / `outputs_data` / `logs_data` 卷）。
- 容器入口 `docker-entrypoint.sh` 接受第一个参数 `flask` / `celery` / `shell`，启动前会轮询 Redis。
- 生产用 `FLASK_ENV=production`；离线打包见 `build-offline.sh` / `install-offline.sh` / `docker-compose.offline.yml`。

## OpenCode / CodeGraph 提示

- 仓库已索引 CodeGraph（`.codegraph/`）。优先用 `codegraph_explore` / `codegraph_explore` CLI 找到调用关系，再用 Read/Edit 落地修改。
- `CLAUDE.md` 与本文件有内容重叠（`CLAUDE.md` 是 Claude Code 专用，OpenCode 用本 `AGENTS.md`）。
- `gstack` 技能已挂载（如 `/browse` `/qa` `/review`），按需调用。

## 已知坑

- `tests/` 空目录，测试脚本在根目录，且端口硬编码为 5001（需要改成 15002）。
- `app.py:129` 路由参数名里嵌了零宽空格 `U+200B`，从外部文档/对话复制此路径会 404；务必用文件内原行。
- 标题行扫描范围是 49–69（0-based），不是 `DATA_START_ROW=51` 这一行——前者是真实逻辑，后者是 fallback 默认值。
- `celery_app.py` 与 `tasks/__init__.py` 命名易混淆：实际 Celery 入口是 `tasks.processing_task`。
- `templates/`、`static/` 里有 `*_backup_*.html/.css` 备份文件，清理时不要误删正式版本（按 mtime 区分）。
