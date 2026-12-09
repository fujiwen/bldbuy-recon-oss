# 客户端配置指南

本文档说明如何配置本地电脑连接远程服务器上的 Celery Worker 和 Redis。

## 1. 服务器信息

在连接之前，需要准备以下服务器信息:

| 配置项 | 说明 | 示例值 |
|--------|------|--------|
| 服务器 IP | 远程服务器地址 | 192.168.1.100 |
| Redis 端口 | Redis 服务端口 | 6379 |
| Redis 密码 | Redis 认证密码 (如有) | your_password |

## 2. 配置本地环境变量

### 方法一：创建 .env 文件

在项目根目录创建 `.env` 文件:

```bash
# 复制示例配置
cp .env.example .env

# 编辑配置
nano .env
```

`.env.example` 文件内容:
```bash
# Redis 连接配置
# 格式: redis://[:password@]host:port/db
REDIS_URL=redis://localhost:6379/0

# 如果服务器有密码:
# REDIS_URL=redis://:your_password@192.168.1.100:6379/0

# Celery Broker 和 Result Backend
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/0

# 修改为实际服务器地址 (有密码)
CELERY_BROKER_URL=redis://:password@192.168.1.100:6379/0
CELERY_RESULT_BACKEND=redis://:password@192.168.1.100:6379/0
```

### 方法二：直接修改 config.py

编辑 `config.py`:
```python
class ProductionConfig(Config):
    DEBUG = False
    CELERY_BROKER_URL = 'redis://:password@192.168.1.100:6379/0'
    CELERY_RESULT_BACKEND = 'redis://:password@192.168.1.100:6379/0'
```

## 3. 启动本地 Flask 应用

确保配置文件中的 `config_name` 为 `production`:

```python
# app.py
if __name__ == '__main__':
    app.run(debug=False, host='0.0.0.0', port=5001)
```

或者使用环境变量:
```bash
export FLASK_ENV=production
python3 app.py
```

## 4. 验证连接

### 测试 Redis 连接

在服务器上:
```bash
# 查看连接数
redis-cli clients list | wc -l
```

在本地电脑测试:
```bash
# 如果安装了 redis-cli
redis-cli -h 192.168.1.100 ping
# 应返回 PONG
```

### 检查 Celery Worker 状态

```bash
celery -A tasks.processing_task inspect ping --broker=redis://:password@192.168.1.100:6379/0
```

## 5. 网络要求

### 本地电脑需要能访问:
- 服务器的 Redis 端口 (默认 6379)

### 防火墙配置

在服务器上确保已开放 Redis 端口:
```bash
# UFW (Ubuntu)
sudo ufw allow from 192.168.1.x to any port 6379

# 或允许所有 (不推荐)
sudo ufw allow 6379/tcp
```

## 6. 注意事项

### 文件存储位置

**重要**: Excel 文件处理流程:

1. **上传阶段**: 文件上传到本地 `uploads/` 文件夹
2. **处理阶段**: 文件通过 Celery 任务处理
3. **下载阶段**: 生成的文件在服务器 `outputs/` 文件夹

**问题**: 当前架构下，生成的文件存储在**服务器**上，但 Flask 应用在**本地**。

### 解决方案

#### 方案 A：共享存储 (推荐)

将服务器的 `outputs` 文件夹挂载到本地:

```bash
# macOS
sshfs user@192.168.1.100:/path/to/outputs /local/mount/point -oauto_cache,reconnect

# 或使用 NFS/Samba
```

#### 方案 B：修改为本地存储

修改 `tasks/processing_task.py`，使任务在本地执行:

```python
# 不推荐，违背分布式设计初衷
```

#### 方案 C：FTP/S3 传输 (高级)

使用 FTP 或对象存储传输生成的文件。

### 推荐架构

```
┌─────────────────────────────────────────────────────────────┐
│                        服务器 (192.168.1.100)                 │
│  ┌──────────────┐  ┌──────────────┐  �────────────────────┐  │
│  │   Redis      │  │  Celery      │  │  outputs/ 文件夹   │  │
│  │  (消息队列)   │  │  Worker      │  │  (共享存储/Samba)  │  │
│  └──────────────┘  └──────────────┘  └────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                              │
                         (Redis 协议)
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                      本地电脑 (客户端)                        │
│  ┌──────────────┐  ┌──────────────────────────────────────┐ │
│  │   Flask      │  │  上传文件 → uploads/ (临时)          │ │
│  │   App        │  │  下载文件 ← 共享存储 (outputs/)       │ │
│  │  :5001       │  └──────────────────────────────────────┘ │
│  └──────────────┘                                            │
└─────────────────────────────────────────────────────────────┘
```

## 7. 完整部署检查清单

### 服务器端
- [ ] Redis 已安装并运行
- [ ] Redis 配置密码 (生产环境)
- [ ] Celery Worker 已启动
- [ ] 防火墙已开放 6379 端口
- [ ] outputs 文件夹可通过网络访问

### 本地客户端
- [ ] 已安装项目依赖
- [ ] .env 文件已配置远程 Redis 地址
- [ ] Flask 应用可正常启动
- [ ] 可通过 `celery inspect ping` 验证连接
- [ ] 已配置共享存储访问 outputs 文件夹

## 8. 故障排除

### 问题: `redis.ConnectionError`

```
Error: Unable to connect to 'redis://192.168.1.100:6379/0'
```

解决方案:
1. 检查服务器 IP 是否正确
2. 检查 Redis 是否运行: `redis-cli ping`
3. 检查防火墙: `sudo ufw status`
4. 检查 Redis 绑定地址: `redis-cli config get bind`

### 问题: 任务已提交但不执行

解决方案:
1. 检查 Celery Worker 是否运行
2. 使用 Flower 监控任务队列
3. 检查 Redis 是否有积压任务

### 问题: 无法下载生成的文件

解决方案:
1. 确认 outputs 文件夹已共享
2. 检查下载路径权限
3. 确认服务器上的文件是否生成
