# 拓易云对账通 — 拓易云自动化对账工具

一个基于拓易云收货明细数据的自动化对账工具，支持解析Excel文件、按供应商分组、生成对账单和对账确认函。

> 完整安装与部署说明见 [INSTALL.md](INSTALL.md)。

## 功能特性

- 支持上传Excel收货明细文件（.xlsx, .xls）
- 按供应商自动分组整理数据
- 支持三种输出方式：
  - 每个供应商一个独立文件
  - 单个文件，每个供应商一个工作表
  - 两种格式都生成
- 自定义酒店名称
- 自动计算汇总数据（小计金额、税额、小计价税）
- 支持批量下载（ZIP压缩包）
- 异步处理，支持多用户并发
- 自动清理过期文件（约 5 分钟）
- 详细的处理日志和错误报告

## 技术栈

- **后端**: Flask 3.0
- **任务队列**: Celery 5.3
- **消息代理**: Redis 7.0
- **定时任务**: APScheduler 3.10
- **数据处理**: pandas 2.3
- **Excel处理**: openpyxl 3.1
- **前端**: Bootstrap 5.3

## 快速开始

```bash
# 1. 依赖（建议虚拟环境）
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Redis（macOS 示例；Ubuntu 用 apt install redis-server）
brew install redis && brew services start redis
redis-cli ping                       # PONG

# 3. 配置（生成密钥后填入 .env）
cp .env.example .env

# 4. 启动
mkdir -p uploads outputs logs
chmod +x start.sh && ./start.sh start
```

浏览器访问 <http://localhost:15002>（默认端口 15002）。

Docker 用户可直接 `docker compose up -d --build`。完整配置、离线部署与安全建议见 [INSTALL.md](INSTALL.md)。

## 使用说明

### 1. 上传文件

1. 输入酒店名称（必填）
2. 选择输出方式
3. 选择要处理的Excel文件
4. 点击"开始处理"按钮

### 2. 查看进度

系统会实时显示处理进度，包括：
- 文件解析
- 数据处理
- Excel生成
- 压缩包创建

### 3. 下载结果

处理完成后，可以：
- 单独下载每个供应商的文件
- 下载ZIP压缩包（包含所有文件）

## 项目结构

```
bldbuy_Recon_Flask/
├── app.py                      # Flask主应用
├── celery_app.py               # Celery配置
├── config.py                   # 配置文件
├── requirements.txt            # Python依赖
├── start.sh                    # 启动脚本
├── utils/                      # 工具模块
│   ├── excel_parser.py        # Excel解析
│   ├── data_processor.py      # 数据处理
│   ├── excel_generator.py     # Excel生成
│   ├── logger.py              # 日志工具
│   └── file_cleaner.py        # 文件清理
├── tasks/                      # 任务模块
│   └── processing_task.py     # Celery任务
├── templates/                  # 前端模板
│   ├── base.html              # 基础模板
│   ├── index.html             # 上传页面
│   ├── result.html            # 结果页面
│   ├── task_status.html       # 状态页面
│   └── error_report.html      # 错误页面
├── static/                     # 静态资源
│   ├── css/style.css          # 样式文件
│   └── js/main.js             # JavaScript
├── uploads/                    # 上传文件目录
├── outputs/                    # 输出文件目录
├── logs/                       # 日志目录
└── INSTALL.md                  # 安装与部署指南
```

## 配置说明

### 环境变量

在 `.env` 文件中配置（可选）：

```bash
FLASK_ENV=development
SECRET_KEY=your-secret-key-here
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
```

### config.py 配置项

```python
# 文件上传配置
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 最大上传文件大小
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}  # 允许的文件扩展名

# 数据处理配置
DATA_START_ROW = 51  # 数据起始行（0-based）
FILE_CLEANUP_HOURS = 0.0833  # 文件保留时间（小时，约 5 分钟）

# Celery配置
CELERY_TASK_TIME_LIMIT = 30 * 60  # 任务超时时间（秒）
```

## 日志说明

日志文件存储在 `logs/` 目录：

- `app.log` - 应用日志
- `task.log` - 任务处理日志
- `error.log` - 错误日志

日志文件大小限制为10MB，最多保留5个备份。

## 常见问题

### 1. Redis连接失败

```bash
# 检查Redis是否运行
redis-cli ping

# 如果未运行，启动Redis
brew services start redis
```

### 2. Celery Worker无法启动

```bash
# 检查Celery配置
celery -A tasks.processing_task inspect active

# 查看Celery日志
celery -A tasks.processing_task worker --loglevel=debug
```

### 3. 文件上传失败

- 检查文件大小是否超过50MB
- 检查文件格式是否为.xlsx或.xls
- 检查uploads目录是否有写权限

### 4. 处理速度慢

- 增加Celery Worker数量
- 使用更快的硬件
- 减少文件中的数据量

## 性能优化

### 1. 增加Worker数量

```bash
celery -A tasks.processing_task worker --concurrency=4
```

### 2. 使用生产级配置

```bash
# 设置环境变量
export FLASK_ENV=production

# 使用Gunicorn启动Flask
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:15002 app:app
```

### 3. 使用Redis集群

```python
CELERY_BROKER_URL = 'redis://redis-cluster:6379/0'
CELERY_RESULT_BACKEND = 'redis://redis-cluster:6379/0'
```

## 开发指南

### 运行测试

```bash
pytest test_*.py -v
```

交互式测试脚本位于项目根目录（需先启动服务），默认访问端口 15002。

### 代码风格

```bash
# 使用black格式化代码
pip install black
black utils/ tasks/ templates/

# 使用flake8检查代码
pip install flake8
flake8 utils/ tasks/
```

## 许可证

MIT License

## 联系方式

如有问题或建议，请提交Issue。
