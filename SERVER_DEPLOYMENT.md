# 服务器端部署指南

本文档说明如何在服务器上部署 Celery Worker 和 Redis。

## 系统要求

- Linux/macOS/Windows
- Python 3.10+
- 4GB+ RAM (根据处理文件大小调整)
- 足够的磁盘空间 (用于临时文件)

## 1. 安装依赖

```bash
# 克隆项目
git clone <your-repo-url>
cd bldbuy_recon_tools_Flask

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate  # Linux/macOS
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

## 2. 配置 Redis

### Linux (Ubuntu/Debian)
```bash
sudo apt update
sudo apt install redis-server
sudo systemctl enable redis
sudo systemctl start redis
```

### macOS
```bash
brew install redis
brew services start redis
```

### Windows
下载并安装: https://github.com/microsoftarchive/redis/releases

### 验证 Redis
```bash
redis-cli ping
# 应返回 PONG
```

**生产环境建议配置密码和绑定地址:**
```bash
# 编辑 redis.conf
sudo nano /etc/redis/redis.conf

# 修改以下配置:
# bind 127.0.0.1 -> bind 0.0.0.0  (允许外部访问)
# # requirepass foobared -> requirepass your_password
```

## 3. 启动 Celery Worker

### 方法一：直接启动
```bash
celery -A tasks.processing_task worker --loglevel=info --concurrency=4
```

### 方法二：使用 systemd 服务 (Linux)

创建服务文件:
```bash
sudo nano /etc/systemd/system/celery-worker.service
```

写入以下内容:
```ini
[Unit]
Description=Celery Worker Service
After=network.target redis.service

[Service]
Type=forking
User=www-data
Group=www-data
WorkingDirectory=/path/to/bldbuy_recon_tools_Flask
Environment="PATH=/path/to/bldbuy_recon_tools_Flask/venv/bin"
ExecStart=/path/to/bldbuy_recon_tools_Flask/venv/bin/celery -A tasks.processing_task worker --loglevel=info --concurrency=4 --pidfile=/var/run/celery/celery.pid --logfile=/var/log/celery/worker.log
ExecStop=/bin/kill -TERM $MAINPID
Restart=always

[Install]
WantedBy=multi-user.target
```

启动服务:
```bash
sudo systemctl daemon-reload
sudo systemctl enable celery-worker
sudo systemctl start celery-worker
sudo systemctl status celery-worker
```

### 方法三：使用 supervisord

创建配置文件:
```bash
sudo nano /etc/supervisor/conf.d/celery-worker.conf
```

写入以下内容:
```ini
[program:celery-worker]
command=/path/to/bldbuy_recon_tools_Flask/venv/bin/celery -A tasks.processing_task worker --loglevel=info --concurrency=4
directory=/path/to/bldbuy_recon_tools_Flask
user=www-data
autostart=true
autorestart=true
stopasgroup=true
killasgroup=true
stderr_logfile=/var/log/celery/worker.err.log
stdout_logfile=/var/log/celery/worker.out.log
```

启动:
```bash
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start celery-worker
```

## 4. 配置说明

### 端口说明
- **Redis**: 默认 6379
- **Celery**: 通过 Redis 通信，无需额外端口

### 防火墙设置

如果服务器有防火墙，需要开放 Redis 端口:
```bash
# UFW (Ubuntu)
sudo ufw allow 6379/tcp

# firewalld (CentOS)
sudo firewall-cmd --add-port=6379/tcp --permanent
sudo firewall-cmd --reload
```

### 安全建议

1. **使用密码**: 配置 Redis 认证密码
2. **限制访问**: 使用防火墙限制可访问 Redis 的 IP
3. **使用 TLS**: 生产环境建议启用 Redis TLS
4. **定期备份**: 定期备份 Redis 数据

## 5. 验证部署

在服务器上运行测试:
```bash
# 检查 Redis
redis-cli ping
# 应返回 PONG

# 检查 Celery Worker
celery -A tasks.processing_task inspect ping
# 应返回pong
```

## 6. 常见问题

### Q: Celery Worker 无法连接 Redis
A: 检查 Redis 是否运行，以及 Redis 绑定地址和防火墙设置。

### Q: 内存占用过高
A: 减少 `--concurrency` 参数值，或限制任务内存使用。

### Q: 任务执行超时
A: 修改 `CELERY_TASK_TIME_LIMIT` 配置。

## 7. 监控

### Flower 监控面板 (可选)

安装:
```bash
pip install flower
```

启动:
```bash
celery -A tasks.processing_task flower --port=5555
```

访问: http://your-server-ip:5555
