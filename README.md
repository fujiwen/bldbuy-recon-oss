# 拓易云对账通 — 酒店供应商自动化对账工具

基于酒店收货明细的自动化对账工具：解析 Excel 报表，按供应商智能分组，生成对账单与确认函。从 Excel 到可交付文件，耗时从几天缩短到几分钟。

![拓易云对账通首页](docs/screenshots/home.png)

## 功能特性

- 支持上传 Excel 收货明细文件（`.xlsx`、`.xls`），单文件最大 50 MB
- 按供应商自动分组整理，支持「按供应商」与「按供应商 + 税率」两种拆分方式
- 自动识别退货记录、区分员工餐厅与非员工消费
- 自动计算汇总数据（小计金额、税额、价税合计）
- 为每个供应商生成正式对账确认函
- 生成的 Excel 可在线预览，支持多工作表切换
- 支持批量下载（ZIP 压缩包）
- 异步处理，支持多用户并发；文件约 5 分钟后自动清理
- 支持 PWA，可安装到桌面，独立窗口运行、自动更新

![核心功能](docs/screenshots/features.png)

## 工作流程

![三步完成对账](docs/screenshots/workflow.png)

1. **上传报表**：上传「收货单商品明细」Excel，填写酒店基本信息。
2. **智能解析**：系统自动识别明细结构，按供应商分组、计算汇总、标记退货、区分员餐。
3. **下载结果**：按供应商下载对账单，可选生成确认函，一键打包 ZIP。

## 技术栈

- **后端**：Flask 3.0
- **任务队列**：Celery 5.3
- **消息代理**：Redis 7.0
- **数据处理**：pandas 2.3 / openpyxl 3.1
- **前端**：Bootstrap 5.3

## 安装与部署

### 1. 环境要求

- Python 3.10+
- Redis 6.0+
- 可选：Docker 20.10+ 与 Docker Compose v2

依赖版本见 `requirements.txt`。

### 2. 本地开发部署

```bash
git clone <你的仓库地址>
cd bldbuy_Recon_Flask

python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

启动 Redis：

```bash
# macOS
brew install redis && brew services start redis

# Ubuntu / Debian
sudo apt update && sudo apt install -y redis-server
sudo systemctl enable --now redis-server

redis-cli ping                    # 输出 PONG 即正常
```

配置环境变量：

```bash
cp .env.example .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # 生成 SECRET_KEY
python3 -c "import secrets; print(secrets.token_hex(32))"   # 生成 API_KEY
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

创建数据目录：

```bash
mkdir -p uploads outputs logs
```

> `.env`、`*.xlsx`、`*.log` 及上述目录均已被 `.gitignore` 排除，可能含真实业务数据，请勿提交到仓库。

启动服务（二选一）：

```bash
# 方式 A：一键脚本（推荐）
chmod +x start.sh
./start.sh start       # 同时拉起 Flask 与 Celery Worker
./start.sh status
./start.sh logs
./start.sh stop

# 方式 B：手动启动（两个终端）
celery -A tasks.processing_task worker --loglevel=info --concurrency=4
python app.py
```

浏览器打开 <http://localhost:15002>。默认端口是 **15002**，可用 `APP_PORT` 覆盖。

![上传页面](docs/screenshots/upload.png)

### 3. Docker 部署

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f

docker compose down    # 停止并清理
```

访问 <http://localhost:15002>。如需修改密钥，将 `.env` 放在项目根目录，compose 会自动读取。

### 4. 离线 / 内网部署

适用于无法访问外网的环境，先在联网机器安装 Docker：

```bash
./build-offline.sh      # 构建镜像并打包为 tar.gz
```

将生成的离线包拷贝到目标机器后：

```bash
./install-offline.sh    # 导入镜像并启动
```

### 5. Excel 格式要求

- 支持 `.xlsx` / `.xls`，单文件最大 50 MB
- 必须包含列：`收货日期`、`供应商/备用金报销账户`、`商品分类`
- 程序会在第 49–69 行（0-based）自动检测标题行；`config.py` 中的 `DATA_START_ROW = 51` 仅作参考值

### 6. 验证安装

```bash
curl -I http://localhost:15002/                       # 应返回 200
python test_upload.py                                  # 冒烟测试（服务需已启动）
celery -A tasks.processing_task inspect ping          # Worker 连通性
```

上传接口（表单字段）：`file`、`hotel_name`（必填）、`output_mode`（`single` / `by_tax_all`）、`generate_letter`（`true` / `false`），可选 `hotel_address`、`finance_contact`、`email_address`、`employee_department`。调用 `/api/upload` 时添加请求头 `X-API-Key: <你设置的 API_KEY>`。

### 7. 关于退货数据（可选）

本项目**不附带任何真实业务数据**。如需把独立退货单合并进对账结果，请自行准备 `退货数据.xlsx` 放在项目根目录；文件不存在时会自动跳过。退货逻辑也可直接使用收货明细表内的退货列。

### 8. 安全与隐私建议

1. `.env` 含密钥，绝不提交到版本库；请使用强随机值
2. 上传的 Excel、生成结果和日志可能含商业数据，`uploads/`、`outputs/`、`logs/` 已在 `.gitignore` 中排除
3. 生产环境设置 `FLASK_ENV=production`，通过 Gunicorn/uWSGI 提供服务（Gunicorn 需自行 `pip install gunicorn`）
4. Redis 如暴露在非本机地址，务必配置密码与防火墙规则
5. 文件约 5 分钟后自动清理；也可调用 `POST /cleanup/<session_id>` 立即删除会话目录

## 使用说明

### 上传文件

1. 输入酒店名称（必填）
2. 选择输出方式
3. 选择要处理的 Excel 文件
4. 点击「开始处理」

### 查看进度

系统实时显示处理进度：文件解析 → 数据处理 → Excel 生成 → 压缩包创建。

### 下载结果

- 单独下载每个供应商的文件
- 下载 ZIP 压缩包（包含所有文件）

## 项目结构

```
bldbuy_Recon_Flask/
├── app.py                      # Flask 主应用
├── celery_app.py               # Celery 配置
├── config.py                   # 配置文件
├── requirements.txt            # Python 依赖
├── start.sh                    # 启动脚本
├── utils/                      # 工具模块
│   ├── excel_parser.py        # Excel 解析
│   ├── data_processor.py      # 数据处理
│   ├── excel_generator.py     # Excel 生成
│   ├── logger.py              # 日志工具
│   └── file_cleaner.py        # 文件清理
├── tasks/                      # 任务模块
│   └── processing_task.py     # Celery 任务
├── templates/                  # 前端模板
├── static/                     # 静态资源
├── docs/screenshots/           # 文档截图
├── uploads/                    # 上传文件目录
├── outputs/                    # 输出文件目录
└── logs/                       # 日志目录
```

## 配置说明

### 环境变量

在 `.env` 中配置：`FLASK_ENV`、`SECRET_KEY`、`API_KEY`、`APP_PORT`、`CELERY_BROKER_URL`、`CELERY_RESULT_BACKEND`。

### config.py 配置项

```python
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 最大上传文件大小
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}  # 允许的文件扩展名
DATA_START_ROW = 51                    # 数据起始行（0-based，参考值）
FILE_CLEANUP_HOURS = 0.0833            # 文件保留时间（约 5 分钟）
CELERY_TASK_TIME_LIMIT = 30 * 60       # 任务超时时间（秒）
```

日志存储在 `logs/`（`app.log`、`task.log`、`error.log`），单文件上限 10 MB，最多保留 5 个备份。

## 常见问题

| 现象 | 排查方向 |
|------|----------|
| `redis.ConnectionError` | `redis-cli ping` 检查 Redis；核对 `CELERY_BROKER_URL` |
| 任务提交后一直不执行 | 确认 Worker 已启动、连接的是同一个 Redis 库 |
| 上传报「缺少必填列」 | 检查 Excel 是否包含第 5 节列出的三列 |
| 文件上传失败 | 检查大小是否超过 50 MB、格式是否为 `.xlsx`/`.xls`、目录写权限 |
| 端口被占用 | 设置 `APP_PORT` 或停掉占用 15002 的进程 |
| 处理速度慢 | 增加 Worker 数量、使用更快硬件、减少数据量 |
| 想重置所有数据 | `rm -rf uploads/* outputs/* logs/*.log` |

## 性能优化

```bash
# 增加 Worker 数量
celery -A tasks.processing_task worker --concurrency=4

# 生产环境使用 Gunicorn
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:15002 app:app
```

Redis 集群场景可设置 `CELERY_BROKER_URL = 'redis://redis-cluster:6379/0'`。

## 开发指南

```bash
pytest test_*.py -v     # 运行测试（需先启动服务）

pip install black flake8
black utils/ tasks/ templates/
flake8 utils/ tasks/
```

交互式测试脚本位于项目根目录，默认访问端口 15002。功能边界见 `FEATURES_AND_LIMITS.md`。

## 许可证

MIT License

## 联系方式

如有问题或建议，请提交 Issue。
