#!/bin/sh
# ========================================
# 一体化镜像入口脚本
# 使用 supervisord 管理 Redis + Celery + Flask
# ========================================
set -e

log_info() { printf '\033[0;32m[INFO]\033[0m %s\n' "$1"; }

# 确保运行时目录存在
mkdir -p /app/uploads /app/outputs /app/logs

log_info "启动一体化服务 (Redis + Celery Worker + Flask :${APP_PORT})..."
exec /usr/bin/supervisord -c /etc/supervisord.conf
