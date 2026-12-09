# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

拓易云对账通是一个基于 Flask 的自动化对账工具，用于处理拓易云系统的收货明细数据。核心功能：
- 解析 Excel 收货明细文件（自动检测标题行位置）
- 按供应商分组并支持多种输出模式（单文件/按税率分组）
- 生成对账单和对账确认函（Word 格式）
- 支持退货数据合并处理
- 异步任务处理，支持实时进度反馈

## 常用命令

### 开发环境启动

```bash
# 1. 启动 Redis（消息队列）
brew services start redis

# 2. 启动 Celery Worker（异步任务处理器）
celery -A tasks.processing_task worker --loglevel=info --concurrency=$(nproc)

# 3. 启动 Flask 应用（新终端）
python app.py

# 或使用一键启动脚本
./start.sh
```

应用默认运行在 http://localhost:15002

### Docker 部署

```bash
# 在线部署（使用 Docker Compose）
docker-compose up -d

# 离线部署（适用于无网络环境）
cd docker-offline-package
./install-offline.sh

# 构建离线安装包
./build-offline.sh
```

### 测试

```bash
# 运行所有测试
pytest tests/

# 运行特定测试
pytest test_upload.py -v
pytest test_real_upload.py -v

# 测试文件上传流程
python test_upload.py
```

### 代码质量

```bash
# 代码格式化
black utils/ tasks/ app.py config.py

# 代码检查
flake8 utils/ tasks/ app.py --max-line-length=100 --ignore=E501,W503
```

## 架构概览

### 技术栈

- **后端框架**: Flask 3.0（Web 服务）
- **任务队列**: Celery 5.3 + Redis 7.0（异步处理）
- **数据处理**: pandas 2.3 + openpyxl 3.1（Excel 处理）
- **前端**: Bootstrap 5.3 + 原生 JavaScript
- **文档生成**: python-docx（Word 对账确认函）

### 核心架构模式

**异步处理模型**：
1. Flask 接收文件上传，创建 session_id，提交 Celery 任务
2. Celery Worker 执行数据处理，通过 `update_state` 报告进度
3. 前端轮询 `/status/<task_id>` 获取实时进度
4. 处理完成后返回结果，用户下载生成的文件

**数据处理管道**：
```
Excel 文件 → ExcelParser（解析） → DataProcessor（分组/计算） → ExcelGenerator（生成）
```

### 核心模块职责

| 模块 | 职责 | 关键方法 |
|------|------|----------|
| `app.py` | Flask 路由，文件上传，任务提交 | `upload()`, `task_status()` |
| `tasks/processing_task.py` | Celery 任务定义，编排整个处理流程 | `process_receipt_task()` |
| `utils/excel_parser.py` | Excel 解析，自动检测标题行，退货数据处理 | `detect_header_row()`, `parse_receipt_only()` |
| `utils/data_processor.py` | 按供应商分组，计算汇总，品类分类 | `group_by_supplier()`, `calculate_summary()` |
| `utils/excel_generator.py` | 生成对账单 Excel 和 Word 确认函 | `create_supplier_file()`, `create_confirmation_letters()` |
| `config.py` | 配置管理（开发/生产环境） | `Config`, `DevelopmentConfig` |
| `config_data/category_mapping.py` | 商品分类映射规则 | `CATEGORY_MAPPING` |

### 数据流详解

**处理流程**（`tasks/processing_task.py`）：
1. **文件验证**：检查必填列是否存在
2. **Excel 解析**：`ExcelParser` 读取数据，自动检测标题行（49-69 行范围）
3. **退货处理**：合并退货数据，将退货金额转为负值
4. **数据分组**：`DataProcessor.group_by_supplier()` 按供应商分组
5. **预处理**：`prepare_supplier_df()` 进行品类分类和退货负值处理
6. **文件生成**：
   - `single` 模式：每个供应商一个 Excel 文件
   - `by_tax_all` 模式：按税率分组生成多个文件
7. **确认函生成**（可选）：生成 Word 格式的对账确认函
8. **打包下载**：生成 ZIP 压缩包

**关键数据结构**：
- `supplier_data_cache`: 字典，缓存每个供应商的 DataFrame、汇总数据、品类汇总
- `results`: 字典，包含生成的文件列表、ZIP 文件路径、处理摘要

### API 路由

**文件上传与处理**：
- `POST /upload` - 上传 Excel 文件，返回 session_id 和 task_id
- `GET /status/<task_id>` - 查询任务状态和进度（返回 JSON）

**结果下载**：
- `GET /result/<session_id>` - 查看处理结果页面
- `GET /download/<session_id>/<filename>` - 下载单个文件
- `GET /download/zip/<session_id>` - 下载供应商明细 ZIP
- `GET /download/zip/<session_id>/letter` - 下载确认函 ZIP
- `POST /cleanup/<session_id>` - 清理会话文件

**其他**：
- `GET /` - 首页
- `GET /app` - 应用页面
- `GET /error/<session_id>` - 错误报告页面
- `GET /sw.js` - Service Worker（PWA 支持）
- `GET /offline` - 离线页面（PWA）

## 配置说明

### 关键配置项（`config.py`）

```python
MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 最大上传 50MB
ALLOWED_EXTENSIONS = {'xlsx', 'xls'}   # 支持的文件格式
DATA_START_ROW = 51                     # Excel 数据起始行（0-based，会被自动检测覆盖）
FILE_CLEANUP_HOURS = 0.0833            # 临时文件保留约 5 分钟
CELERY_TASK_TIME_LIMIT = 30 * 60       # 任务超时 30 分钟
```

### 环境变量

```bash
FLASK_ENV=development|production       # 运行环境
SECRET_KEY=your-secret-key             # Flask 密钥
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0
APP_PORT=15002                         # Flask 端口
```

## 代码规范

- **导入顺序**：标准库 → 第三方库 → 本地模块
- **命名规范**：类名 `PascalCase`，函数/变量 `snake_case`，常量 `UPPER_SNAKE_CASE`
- **错误处理**：所有 API 路由必须用 try-except 包装，使用 `log_error()` 记录
- **类型注解**：新增函数需添加类型注解和 docstring
- **日志记录**：使用 `log_processing()` 记录处理进度，`log_error()` 记录错误
- **向量化处理**：数据处理优先使用 pandas 向量化操作，避免 iterrows（性能提升 5-50x）

## 开发注意事项

### 修改 Excel 处理逻辑

涉及文件：
- `utils/excel_parser.py`：解析逻辑，标题行检测
- `utils/data_processor.py`：数据分组、汇总计算、品类分类
- `utils/excel_generator.py`：Excel 文件生成
- `config_data/category_mapping.py`：商品分类映射规则

**品类分类规则**（`category_mapping.py`）：
- 6 大品类：干货、海鲜、酒类、饮料、水、其它
- 匹配方式：关键词前缀匹配（`startswith`），按定义顺序
- 特殊处理：'水' 需要精确匹配
- 部门分类：员工餐厅 → 员餐，其他 → 非员餐

### 退货数据处理

- 退货数据文件：`退货数据.xlsx`（硬编码路径，在 `app.py` 中定义）
- 退货金额自动转为负值
- 通过 `退货标记` 列区分正常数据和退货数据
- 退货行在 Excel 中用粉色背景标记（`#FFCCCC`）

### 标题行自动检测

`ExcelParser.detect_header_row()` 扫描第 49-69 行，查找包含关键列（收货日期、供应商/备用金报销账户、商品分类）的行作为标题行。避免重复调用此方法，解析时复用检测结果。

### 进度报告

Celery 任务通过 `current_task.update_state()` 报告进度：
- 0-5%：文件验证
- 5-20%：文件解析
- 20-40%：数据处理
- 40-80%：生成供应商文件
- 80-95%：创建压缩包
- 95-100%：清理临时文件

### 临时文件清理

`FileCleaner` 自动清理过期的 uploads 和 outputs 文件（默认 5 分钟）。通过 APScheduler 定期执行。

### 性能优化要点

1. **向量化操作**：使用 pandas 向量化而非 iterrows
2. **预计算缓存**：`supplier_data_cache` 避免重复计算
3. **批量写入**：Excel 生成使用 `ws.append()` 批量写入
4. **dtype 优化**：`ExcelParser._read_excel_with_dtype()` 预定义列类型
5. **标题行检测**：一次性扫描，复用结果

## 常见问题

### Redis 连接失败

```bash
redis-cli ping  # 检查 Redis 是否运行
brew services start redis  # 启动 Redis
```

### Celery Worker 无法启动

```bash
celery -A tasks.processing_task inspect active  # 检查 Worker 状态
```

### 文件处理失败

查看日志：
- `logs/app.log`：应用日志
- `logs/task.log`：任务处理日志
- `logs/error.log`：错误日志

### Excel 文件无法识别标题行

- 检查文件是否包含必要的列：收货日期、供应商/备用金报销账户、商品分类
- 标题行应在第 49-69 行范围内
- 查看 `logs/error.log` 获取详细错误信息
