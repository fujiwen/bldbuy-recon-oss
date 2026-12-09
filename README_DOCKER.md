# 拓易云对账通 Docker 部署指南

## 快速开始

### 前置要求

- Docker 24.0+
- Docker Compose v2.20+

### 1. 克隆项目

```bash
git clone <repo-url> bldbuy_Recon_Flask
cd bldbuy_Recon_Flask
```

### 2. 配置环境变量（可选）

```bash
cp .env.example .env
# 编辑 .env，修改 SECRET_KEY 等敏感配置
```

### 3. 构建并启动

```bash
# 构建镜像并启动所有服务
docker compose up -d

# 查看服务状态
docker compose ps

# 查看日志
docker compose logs -f
```

启动后访问: **http://localhost:15002**

### 4. 停止服务

```bash
docker compose down
```

---

## 离线部署（无互联网环境）

### 构建离线包（在有网络的机器上）

```bash
# 构建全部镜像并打包
./build-offline.sh all

# 或仅构建一体化镜像
./build-offline.sh allinone

# 或仅构建应用镜像 + Redis
./build-offline.sh app && ./build-offline.sh redis
```

构建完成后生成 `bldbuy-recon-offline-YYYYMMDD.tar.gz`，包含镜像 tar 文件 + 安装脚本。

### 安装到目标机器

```bash
# 1. 传输压缩包到目标服务器
scp bldbuy-recon-offline-*.tar.gz user@server:/opt/

# 2. 解压
tar xzf bldbuy-recon-offline-*.tar.gz
cd docker-offline-package

# 3. 一体化部署（单容器含 Redis + Flask + Celery）
./install-offline.sh allinone

# 4. 或选择多容器部署
./install-offline.sh multi

# 5. 查看状态 / 停止 / 日志
./install-offline.sh status
./install-offline.sh stop
./install-offline.sh logs
```

### 部署模式对比

| 模式 | 命令 | 容器数 | 适用场景 |
|------|------|--------|----------|
| 一体化 | `./install-offline.sh allinone` | 1 | 单机、资源有限、快速试用 |
| 多容器 | `./install-offline.sh multi` | 3 | 生产环境、可独立扩容/重启 |

### 镜像列表

| 镜像名 | Dockerfile | 基础镜像 | 说明 |
|--------|-----------|---------|------|
| `bldbuy-recon:latest` | `Dockerfile` | alpine:latest | Flask + Celery |
| `bldbuy-redis:latest` | `Dockerfile.redis` | alpine:latest | Redis 7 |
| `bldbuy-recon-allinone:latest` | `Dockerfile.allinone` | alpine:latest | 全部内置 |

---

## 服务架构

```
┌──────────────────────────────────────────┐
│               Docker Compose             │
│                                          │
│  ┌──────────┐  ┌──────────┐  ┌───────┐  │
│  │  Flask   │  │  Celery  │  │ Redis │  │
│  │  :15002  │  │  Worker  │  │ :6379 │  │
│  └────┬─────┘  └────┬─────┘  └───┬───┘  │
│       │              │            │       │
│       └──────────────┴────────────┘       │
│              bldbuy-network               │
│                                           │
│  ┌──────────────────────────────────┐     │
│  │  共享卷: uploads / outputs / logs │     │
│  └──────────────────────────────────┘     │
└──────────────────────────────────────────┘
```

| 服务 | 容器名 | 端口 | 说明 |
|------|--------|------|------|
| `redis` | bldbuy-redis | 6379 (仅本地) | Celery 消息代理 |
| `flask-app` | bldbuy-flask | 15002 | Web 应用 |
| `celery-worker` | bldbuy-celery | - | 异步任务处理 |

---

## 常用命令

```bash
# 重新构建（代码有变更时）
docker compose build
docker compose up -d

# 查看实时日志
docker compose logs -f flask-app
docker compose logs -f celery-worker

# 只重启某个服务
docker compose restart flask-app

# 进入容器调试
docker compose exec flask-app bash
docker compose exec celery-worker bash

# 查看资源使用
docker stats bldbuy-flask bldbuy-celery bldbuy-redis

# 完全清理（含数据卷）
docker compose down -v
```

---

## Dockerfile 支持的命令

入口脚本 `docker-entrypoint.sh` 支持三种模式：

| 命令 | 说明 |
|------|------|
| `flask` | 启动 Flask 应用（默认） |
| `celery` | 启动 Celery Worker |
| `shell` | 进入 bash 调试 |

手动运行示例：

```bash
# 构建镜像
docker build -t bldbuy-recon .

# 仅运行 Flask
docker run -p 15002:15002 --env-file .env bldbuy-recon flask

# 仅运行 Celery
docker run --env-file .env bldbuy-recon celery
```

---

## 环境变量参考

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `SECRET_KEY` | `change-me-in-production` | Flask 密钥（生产务必修改） |
| `APP_PORT` | `15002` | Flask 监听端口 |
| `REDIS_HOST` | `redis` | Redis 主机名 |
| `REDIS_PORT` | `6379` | Redis 端口 |
| `REDIS_URL` | `redis://redis:6379/0` | 完整 Redis URL |
| `CELERY_BROKER_URL` | `redis://redis:6379/0` | Celery broker URL |
| `CELERY_RESULT_BACKEND` | `redis://redis:6379/0` | Celery 结果后端 URL |
| `WORKER_CONCURRENCY` | `4` | Celery 并发数 |

---

## 生产部署建议

### 1. 使用外部 Redis

```yaml
# docker-compose.yml 中注释掉 redis 服务，修改连接地址
environment:
  - REDIS_URL=redis://your-redis-host:6379/0
```

### 2. 限制资源

```yaml
services:
  celery-worker:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
```

### 3. 健康检查 + 自动重启

已内置 `restart: unless-stopped` 和健康检查，服务异常会自动恢复。

### 4. 日志管理

```yaml
services:
  flask-app:
    logging:
      driver: "json-file"
      options:
        max-size: "50m"
        max-file: "5"
```

### 5. 备份数据卷

```bash
# 备份 outputs
docker run --rm -v bldbuy-outputs:/data -v $(pwd):/backup alpine tar czf /backup/outputs-backup.tar.gz -C /data .

# 恢复
docker run --rm -v bldbuy-outputs:/data -v $(pwd):/backup alpine tar xzf /backup/outputs-backup.tar.gz -C /data
```

---

## 故障排查

### Redis 连接失败

```bash
# 检查 Redis 状态
docker compose exec redis redis-cli ping

# 查看网络连通性
docker compose exec flask-app curl -v telnet://redis:6379
```

### Celery Worker 不处理任务

```bash
# 查看 Worker 日志
docker compose logs celery-worker

# 检查 Worker 是否注册
docker compose exec celery-worker celery -A tasks.processing_task inspect registered
```

### 文件下载失败

确保 `outputs` 卷有足够的磁盘空间，且 Flask 和 Celery 共享同一个卷。
