# 拓易云对账通 — 功能清单与限制说明

## 一、功能清单

### 1. 文件上传与处理

| 功能 | 端点 | 说明 |
|------|------|------|
| 浏览器上传 | `POST /upload` | 通过浏览器表单上传 Excel 文件，异步处理 |
| API 上传 | `POST /api/upload` | 通过 API 上传，同步等待处理完成，直接返回下载链接 |
| 任务进度查询 | `GET /status/<task_id>` | 返回步骤状态、实时日志、进度百分比 |
| 错误详情查询 | `GET /api/error/<session_id>` | 返回会话的错误类型、消息、堆栈信息 |

### 2. 处理流程（6 步骤）

| 步骤 | 名称 | 说明 |
|------|------|------|
| 1 | 文件验证 | 检查文件格式和必要列 |
| 2 | 解析数据 | 读取 Excel 并自动检测标题行（49-69 行范围） |
| 3 | 数据分组与预处理 | 按供应商分组、品类分类、退货负值处理 |
| 4 | 生成供应商文件 | 为每个供应商生成对账单 Excel |
| 5 | 创建压缩包 | 打包所有文件为 ZIP |
| 6 | 清理与完成 | 清理临时文件 |

### 3. 输出模式

| 模式 | 说明 |
|------|------|
| `single` | 每个供应商一个独立 Excel 文件 |
| `by_tax_all` | 按税率分组生成多个文件 |

### 4. 确认函生成

- 可选生成 Word 格式的对账确认函
- 包含品类汇总表（员餐/非员餐分类）
- 支持 6 大品类：干货、海鲜、酒类、饮料、水、其它

### 5. 下载功能

| 端点 | 说明 |
|------|------|
| `GET /download/<session_id>/<filename>?token=xxx` | 下载单个文件（需签名 token） |
| `GET /download/zip/<session_id>?token=xxx` | 下载供应商明细 ZIP（需签名 token） |
| `GET /download/zip/<session_id>/letter?token=xxx` | 下载确认函 ZIP（需签名 token） |
| `POST /cleanup/<session_id>` | 清理会话文件 |

### 6. 前端展示

| 页面 | 说明 |
|------|------|
| `/` | 首页（功能介绍） |
| `/app` | 应用页面（上传表单） |
| `/result/<session_id>` | 处理结果页面 |
| `/error/<session_id>` | 错误报告页面 |
| `/status/<task_id>` | 任务状态页面（步骤指示器 + 实时日志） |

### 7. 安全防护

| 防护层 | 机制 | 适用端点 |
|--------|------|----------|
| CSRF Token | Flask-WTF，每次请求携带动态 Token | `/upload` |
| API Key | `X-API-Key` 请求头认证 | `/api/upload` |
| 速率限制（浏览器） | 每分钟 10 次上传 | `/upload` |
| 速率限制（API） | 每分钟 5 次上传 | `/api/upload` |
| 全局速率限制 | 每天 200 次 / 每小时 50 次 | 所有端点 |
| 文件类型白名单 | 仅允许 `.xlsx` 和 `.xls` | 所有上传端点 |
| 文件大小限制 | 最大 50MB | 所有上传端点 |

### 8. 退货数据处理

- 自动识别退货数据文件 `退货数据.xlsx`
- 退货金额自动转为负值
- 通过 `退货标记` 列区分正常数据和退货数据
- 退货行在 Excel 中用粉色背景标记（`#FFCCCC`）

### 9. 异步任务处理

- Celery 5.3 + Redis 7.0 异步处理
- 任务超时 30 分钟
- 实时进度反馈（前端每 2 秒轮询）
- 临时文件自动清理（5 分钟）

### 10. PWA 支持

- Service Worker 离线缓存
- 离线页面
- 桌面安装支持

---

## 二、限制说明

### 1. 并发限制

| 项目 | 限制 | 说明 |
|------|------|------|
| 同时上传 | 每分钟 10 次（浏览器）/ 5 次（API） | 防止恶意刷接口 |
| Celery Worker 并发 | 取决于启动参数 `--concurrency` | 建议设置为 3 |
| 任务超时 | 30 分钟 | 超时后任务强制终止 |
| API 同步等待 | 最长 5 分钟 | 超时返回 `task_id` 供后续查询 |

> **关于并发限制的常见误解**：上传速率限制（10/分钟、5/分钟）**只控制请求提交频率**，不会影响已经在处理的任务。**真正决定处理并发能力的是 Celery Worker 的 `--concurrency` 参数**（当前默认 2，可通过环境变量 `WORKER_CONCURRENCY` 提高）。例如：当前 concurrency=2 时，系统可以同时处理 2 个任务，第 3 个任务进入 Redis 队列等待，并不会被限速卡住。提高处理速度的方法是调高 `WORKER_CONCURRENCY`（建议 = CPU 核心数）。

### 2. 文件限制

| 项目 | 限制 | 说明 |
|------|------|------|
| 文件格式 | `.xlsx`、`.xls` | 其他格式拒绝上传 |
| 文件大小 | 最大 50MB | 超过拒绝上传 |
| 标题行位置 | 第 49-69 行 | 自动检测，超出范围无法识别 |
| 必要列 | 12 列 | 收货日期、收货单号、商品名称等 |

### 3. 数据限制

| 项目 | 限制 | 说明 |
|------|------|------|
| 品类分类 | 6 大类 | 干货、海鲜、酒类、饮料、水、其它 |
| 部门分类 | 2 类 | 员餐、非员餐 |
| 退货数据文件 | 硬编码路径 | `退货数据.xlsx`（项目根目录） |
| 临时文件保留 | 5 分钟 | 自动清理过期文件 |

### 4. 部署限制

| 项目 | 限制 | 说明 |
|------|------|------|
| Python 版本 | 3.9+ | 推荐 3.14 |
| Redis | 必需 | 消息队列和结果后端 |
| 端口 | 默认 15002 | 可通过 `APP_PORT` 环境变量修改 |
| 离线部署 | 支持 | 提供 Docker 离线安装包 |

### 5. API 限制

| 项目 | 限制 | 说明 |
|------|------|------|
| 认证方式 | API Key | 通过环境变量 `API_KEY` 配置 |
| 请求头 | `X-API-Key` | 必须携带有效的 API Key |
| 同步等待 | 最长 5 分钟 | 超时返回 202 状态码 |
| 错误处理 | 返回 JSON | 包含错误类型、消息、建议 |

### 6. 已知限制

1. **退货数据文件路径硬编码** — `退货数据.xlsx` 固定在项目根目录，无法通过配置修改
2. **标题行检测范围固定** — 仅扫描第 49-69 行，超出范围的文件无法处理
3. **品类分类规则固定** — 6 大品类和关键词映射硬编码在 `config_data/category_mapping.py`
4. **无用户认证系统** — 浏览器端仅依赖 CSRF Token，无登录机制
5. **日志存储** — 错误日志写入文件，无数据库存储，重启后可能丢失
6. **临时文件清理** — 5 分钟后自动清理，无法恢复已清理的文件

---

## 三、环境变量配置

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `FLASK_ENV` | 运行环境 | `development` |
| `SECRET_KEY` | Flask 密钥 | `dev-secret-key-change-in-production` |
| `CELERY_BROKER_URL` | Celery 消息队列 | `redis://localhost:6379/0` |
| `CELERY_RESULT_BACKEND` | Celery 结果后端 | `redis://localhost:6379/0` |
| `APP_PORT` | Flask 端口 | `15002` |
| `API_KEY` | API 认证密钥 | 空（必须配置） |

---

## 五、API 上传调用实例

`/api/upload` 端点提供同步处理能力：上传文件 → 等待处理完成 → 直接返回下载链接。适合脚本/系统集成场景。

### 1. 端点信息

| 项目 | 说明 |
|------|------|
| URL | `POST /api/upload` |
| 认证 | 请求头 `X-API-Key: <你的 API Key>` |
| 速率限制 | 每分钟 5 次 |
| 超时 | 最长同步等待 5 分钟，超时返回 202 + `task_id` 供后续查询 |
| 文件大小 | 最大 50MB |
| 文件格式 | `.xlsx`、`.xls` |

### 2. 请求参数（multipart/form-data）

| 字段 | 必填 | 说明 |
|------|------|------|
| `file` | 是 | Excel 收货明细文件 |
| `hotel_name` | 是 | 酒店名称 |
| `output_mode` | 否 | `single`（默认）/ `by_tax_all` |
| `generate_letter` | 否 | `true` / `false`（默认），是否生成对账确认函 |
| `hotel_address` | 否 | 酒店地址 |
| `finance_contact` | 否 | 财务联系人 |
| `email_address` | 否 | 邮箱地址 |
| `employee_department` | 否 | 员工部门（默认 `员工餐厅`） |

### 3. cURL 调用示例

**基础调用（无确认函）**：

```bash
curl -X POST http://localhost:15002/api/upload \
  -H "X-API-Key: your-secret-api-key-here" \
  -F "file=@/path/to/收货明细.xlsx" \
  -F "hotel_name=北京希尔顿酒店" \
  -F "output_mode=single"
```

**生成确认函**：

```bash
curl -X POST http://localhost:15002/api/upload \
  -H "X-API-Key: your-secret-api-key-here" \
  -F "file=@/path/to/收货明细.xlsx" \
  -F "hotel_name=北京希尔顿酒店" \
  -F "output_mode=by_tax_all" \
  -F "generate_letter=true" \
  -F "hotel_address=北京市朝阳区建国路1号" \
  -F "finance_contact=张财务" \
  -F "email_address=finance@hotel.com" \
  -F "employee_department=员工餐厅"
```

### 4. 响应示例

**成功响应（200）**：

```json
{
  "success": true,
  "session_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "summary": {
    "hotel_name": "北京希尔顿酒店",
    "supplier_count": 12,
    "total_records": 3456,
    "return_records": 23,
    "file_count": 12
  },
  "download": {
    "zip": "/download/zip/a1b2c3d4-...?token=abc123...",
    "letter_zip": "/download/zip/a1b2c3d4-.../letter?token=abc123..."
  }
}
```

**超时响应（202）**：

```json
{
  "success": false,
  "error": "processing_timeout",
  "message": "处理超时（>300秒），请稍后通过 /status/<task_id> 查询进度",
  "task_id": "celery-task-uuid",
  "session_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

**认证失败（401）**：

```json
{
  "error": "API Key 无效或缺失"
}
```

**未配置 API Key（503）**：

```json
{
  "error": "API 未配置，请联系管理员"
}
```

**处理失败（400/500）**：

```json
{
  "success": false,
  "error": "processing_failed",
  "message": "缺少必要列：收货日期",
  "error_detail": {
    "type": "ValidationError",
    "message": "缺少必要列：收货日期",
    "title": "文件格式不正确",
    "suggestion": "请确保您的 Excel 表格包含所有必要的列后重新上传。"
  }
}
```

### 5. Python 调用示例

```python
import requests

API_URL = "http://localhost:15002/api/upload"
API_KEY = "your-secret-api-key-here"

with open("收货明细.xlsx", "rb") as f:
    response = requests.post(
        API_URL,
        headers={"X-API-Key": API_KEY},
        files={"file": ("收货明细.xlsx", f, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "hotel_name": "北京希尔顿酒店",
            "output_mode": "single",
            "generate_letter": "false",
        },
        timeout=600,  # HTTP 客户端超时，建议大于服务端 5 分钟
    )

result = response.json()

if result.get("success"):
    print(f"处理成功！供应商数：{result['summary']['supplier_count']}")
    print(f"下载链接：http://localhost:15002{result['download']['zip']}")

    # 下载 ZIP
    zip_url = f"http://localhost:15002{result['download']['zip']}"
    zip_resp = requests.get(zip_url, headers={"X-API-Key": API_KEY})
    with open("供应商明细.zip", "wb") as out:
        out.write(zip_resp.content)
else:
    print(f"处理失败：{result.get('message')}")
    if result.get("error_detail"):
        print(f"建议：{result['error_detail'].get('suggestion')}")
```

### 6. JavaScript (Node.js) 调用示例

```javascript
const FormData = require('form-data');
const fs = require('fs');
const axios = require('axios');

const form = new FormData();
form.append('file', fs.createReadStream('收货明细.xlsx'));
form.append('hotel_name', '北京希尔顿酒店');
form.append('output_mode', 'single');
form.append('generate_letter', 'false');

axios.post('http://localhost:15002/api/upload', form, {
  headers: {
    ...form.getHeaders(),
    'X-API-Key': 'your-secret-api-key-here',
  },
  maxBodyLength: Infinity,
  maxContentLength: Infinity,
})
.then(res => {
  const result = res.data;
  if (result.success) {
    console.log(`处理成功！供应商数：${result.summary.supplier_count}`);
    console.log(`下载链接：http://localhost:15002${result.download.zip}`);
  } else {
    console.error(`处理失败：${result.message}`);
  }
})
.catch(err => {
  console.error('请求失败：', err.response?.data || err.message);
});
```

### 7. Shell 批量处理脚本

```bash
#!/bin/bash
# 批量处理多个 Excel 文件

API_KEY="your-secret-api-key-here"
API_URL="http://localhost:15002/api/upload"
HOTEL_NAME="北京希尔顿酒店"

for file in ./data/*.xlsx; do
  echo "处理: $file"
  
  response=$(curl -s -X POST "$API_URL" \
    -H "X-API-Key: $API_KEY" \
    -F "file=@$file" \
    -F "hotel_name=$HOTEL_NAME" \
    -F "output_mode=single")
  
  success=$(echo "$response" | python3 -c "import sys,json; print(json.load(sys.stdin).get('success'))")
  
  if [ "$success" = "True" ]; then
    zip_path=$(echo "$response" | python3 -c "import sys,json; print(json.load(sys.stdin)['download']['zip'])")
    echo "  ✓ 成功，下载链接: http://localhost:15002$zip_path"
  else
    error_msg=$(echo "$response" | python3 -c "import sys,json; print(json.load(sys.stdin).get('message', '未知错误'))")
    echo "  ✗ 失败：$error_msg"
  fi
done
```

### 8. 错误码速查

| HTTP 状态码 | 含义 |
|-------------|------|
| 200 | 处理成功，返回下载链接 |
| 202 | 处理超时（>5分钟），返回 `task_id` 供后续查询 |
| 400 | 参数错误 / 文件格式错误 / 缺少必要列 |
| 401 | API Key 无效或缺失 |
| 403 | 速率限制触发（每分钟超过 5 次） |
| 429 | 触发全局速率限制 |
| 500 | 服务器内部错误 |
| 503 | API Key 未配置 |

---

## 六、常用命令

```bash
# 启动 Redis
brew services start redis

# 启动 Celery Worker
celery -A tasks.processing_task worker --loglevel=info --concurrency=3

# 启动 Flask 应用
python app.py

# 或使用一键启动脚本
./start.sh

# 代码格式化
black utils/ tasks/ app.py config.py

# 代码检查
flake8 utils/ tasks/ app.py --max-line-length=100 --ignore=E501,W503

# 运行测试
pytest tests/
```

---

## 七、技术栈

- **后端框架**: Flask 3.0
- **任务队列**: Celery 5.3 + Redis 7.0
- **数据处理**: pandas 2.3 + openpyxl 3.1
- **前端**: Bootstrap 5.3 + 原生 JavaScript
- **文档生成**: python-docx（Word 对账确认函）
- **安全防护**: Flask-WTF（CSRF）、Flask-Limiter（速率限制）
