# 安装与部署指南

本文档面向首次使用者，覆盖本地开发运行、Docker 一键部署和离线环境安装。

## 1. 环境要求

- Python 3.10+
- Redis 6.0+
- pip（Python 包管理器）
- 可选：Docker 20.10+ 与 Docker Compose v2（用于容器化部署）

依赖版本见 `requirements.txt`（Flask 3.0 / Celery 5.3 / pandas 2.3 / openpyxl 3.1 等）。

## 2. 本地开发部署

### 2.1 获取代码并安装依赖

```bash
git clone <你的仓库地址>
cd bldbuy_Recon_Flask

python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2.2 启动 Redis

```bash
# macOS
brew install redis
brew services start redis

# Ubuntu / Debian
sudo apt update && sudo apt install -y redis-server
sudo systemctl enable --now redis-server

# 验证
redis-cli ping                    # 输出 PONG 即正常
```

### 2.3 配置环境变量

```bash
cp .env.example .env
```

生成两个随机密钥：

```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
python3 -c "import secrets; print(secrets.token_hex(32))"
```

编辑 `.env`：

```ini
SECRET_KEY=<第一段随机字符串>       # Flask 会话密钥，必填
API_KEY=<第二段随机字符串>          # 仅 /api/upload 需要，不用 API 可留空
APP_PORT=15002
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

> 未设置 `SECRET_KEY` 时，开发模式会临时生成随机值；生产模式（`FLASK_ENV=production`）会直接报错退出。

### 2.4 创建数据目录

```bash
mkdir -p uploads outputs logs
```

> 这些目录以及 `.env`、`*.xlsx`、`*.log` 都已被 `.gitignore` 排除，_uploads / outputs / logs 中可能含有真实业务数据，请勿提交到仓库_。

### 2.5 启动服务

**方式 A：一键脚本（推荐）**

```bash
chmod +x start.sh
./start.sh start       # 同时拉起 Flask 与 Celery Worker
./start.sh status      # 查看运行状态
./start.sh logs        # 查看日志
./start.sh stop        # 停止
```

**方式 B：手动启动（两个终端）**

```bash
# 终端 1：Celery Worker（注意入口是 tasks.processing_task）
celery -A tasks.processing_task worker --loglevel=info --concurrency=4

# 终端 2：Flask
python app.py
```

### 2.6 访问

浏览器打开：<http://localhost:15002>

> 默认端口是 **15002**，可用 `APP_PORT` 环境变量覆盖。不是 5000 或 5001。

## 3. Docker 部署

仓库自带 `docker-compose.yml`，一个命令即可拉起 Redis、Flask 与 Celery Worker：

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f
```

访问 <http://localhost:15002>。停止并清理：

```bash
docker compose down
```

如需修改密钥，将 `.env` 放在项目根目录，compose 会自动读取；或在 `docker-compose.yml` 的 `environment` 中配置 `SECRET_KEY` / `API_KEY`。

## 4. 离线 / 内网部署

适用于无法访问外网的环境，需先在联网机器安装 Docker：

```bash
./build-offline.sh          # 构建镜像并打包为 tar.gz
```

将生成的离线包拷贝到目标机器后：

```bash
./install-offline.sh        # 在目标机器导入镜像并启动
```

## 5. 关于退货数据（可选）

本项目**不附带任何真实业务数据**。如需把独立退货单合并进对账结果，请自行准备 `退货数据.xlsx` 并放在项目根目录；文件不存在时会自动跳过，不影响主流程。退货逻辑也可直接使用收货明细表内的退货列。

## 6. Excel 格式要求

- 支持 `.xlsx` / `.xls`，单文件最大 50 MB。
- 必须包含列：`收货日期`、`供应商/备用金报销账户`、`商品分类`。
- 程序会在第 49–69 行（0-based）自动检测标题行；`config.py` 中的 `DATA_START_ROW = 51` 仅作参考值。

## 7. 验证安装

```bash
curl -I http://localhost:15002/                       # 应返回 200
python test_upload.py                                  # 冒烟测试（服务需已启动）
celery -A tasks.processing_task inspect ping          # Worker 连通性
```

上传接口（表单字段）：`file`、`hotel_name`（必填）、`output_mode`（`single` / `by_tax_all`）、`generate_letter`（`true` / `false`），可选 `hotel_address`、`finance_contact`、`email_address`、`employee_department`。

需要调用 `/api/upload` 时添加请求头 `X-API-Key: <你设置的 API_KEY>`。

## 8. 安全与隐私建议

1. `.env` 含密钥，绝不提交到版本库；请使用强随机值。
2. 上传的 Excel、生成结果和日志可能含商业数据，`uploads/`、`outputs/`、`logs/` 已在 `.gitignore` 中排除。
3. 生产环境设置 `FLASK_ENV=production`，并通过 Gunicorn/uWSGI 提供 Flask 服务（Gunicorn 需自行 `pip install gunicorn`）。
4. Redis 如暴露在非本机地址，务必配置密码与防火墙规则。
5. 文件在约 5 分钟后自动清理；也可调用 `POST /cleanup/<session_id>` 立即删除会话目录。

## 9. 常见问题

| 现象 | 排查方向 |
|------|----------|
| `redis.ConnectionError` | `redis-cli ping` 检查 Redis；核对 `CELERY_BROKER_URL` |
| 任务提交后一直不执行 | 确认 Worker 已启动、连接的是同一个 Redis 库 |
| 上传报“缺少必填列” | 检查 Excel 是否包含第 6 节列出的三列 |
| 端口被占用 | 设置 `APP_PORT` 或停掉占用 15002 的进程 |
| 想重置所有数据 | `rm -rf uploads/* outputs/* logs/*.log` |

更多架构说明见 `AGENTS.md` / `CLAUDE.md`，功能边界见 `FEATURES_AND_LIMITS.md`。
