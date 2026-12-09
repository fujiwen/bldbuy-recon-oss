#!/bin/sh
# ========================================
# 拓易云对账通 Docker 入口脚本
# 支持三种启动模式: flask / celery / shell
# ========================================
set -e

# 颜色输出
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() {
    printf "${GREEN}[INFO]${NC} %s\n" "$1"
}

log_warn() {
    printf "${YELLOW}[WARN]${NC} %s\n" "$1"
}

# 确保运行时目录存在
mkdir -p /app/uploads /app/outputs /app/logs

# 检测 Redis 连接
check_redis() {
    local redis_host="${REDIS_HOST:-redis}"
    local redis_port="${REDIS_PORT:-6379}"
    local redis_url="redis://${redis_host}:${redis_port}/0"

    log_info "检测 Redis 连接: ${redis_host}:${redis_port}..."

    local max_retries=30
    local retry=0
    while [ $retry -lt $max_retries ]; do
        if python3 -c "
import redis
try:
    r = redis.Redis(host='${redis_host}', port=${redis_port}, socket_connect_timeout=2)
    r.ping()
    print('OK')
except Exception as e:
    exit(1)
" 2>/dev/null; then
            log_info "Redis 连接成功"
            return 0
        fi
        retry=$((retry + 1))
        log_warn "Redis 未就绪，等待重试 (${retry}/${max_retries})..."
        sleep 1
    done

    log_warn "Redis 连接失败，继续启动（Celery 任务将失败）"
    return 1
}

MODE="${1:-flask}"
APP_PORT="${APP_PORT:-15002}"
WORKER_CONCURRENCY="${WORKER_CONCURRENCY:-4}"

log_info "启动模式: ${MODE}"

case "$MODE" in
    flask)
        check_redis
        log_info "启动 Flask 应用 (端口: ${APP_PORT})..."
        exec python3 app.py
        ;;

    celery)
        check_redis
        log_info "启动 Celery Worker (并发数: ${WORKER_CONCURRENCY})..."
        exec celery -A tasks.processing_task worker \
            --loglevel=info \
            --concurrency="${WORKER_CONCURRENCY}" \
            --max-tasks-per-child=100 \
            --time-limit=1800
        ;;

    shell)
        log_info "进入调试 Shell..."
        exec /bin/sh
        ;;

    *)
        log_warn "未知启动模式: ${MODE}"
        log_info "可用模式: flask | celery | shell"
        exec "$@"
        ;;
esac
