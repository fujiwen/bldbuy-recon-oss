#!/bin/bash

# ========================================
# 供应商对账系统 - 启动脚本
# ========================================

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 配置
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${PROJECT_DIR}/venv"
APP_PORT=${APP_PORT:-15002}
LOG_DIR="${PROJECT_DIR}/logs"
LOG_FILE="${LOG_DIR}/app.log"
PID_FILE="${PROJECT_DIR}/app.pid"
CELERY_PID_FILE="${PROJECT_DIR}/celery.pid"

# 日志函数
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE" 2>/dev/null || true
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [WARN] $1" >> "$LOG_FILE" 2>/dev/null || true
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [ERROR] $1" >> "$LOG_FILE" 2>/dev/null || true
}

# 检查是否是root用户
check_root() {
    if [ "$EUID" -ne 0 ]; then
        log_warn "建议以 root 用户运行以使用 1024 以下端口"
    fi
}

# 检查依赖
check_dependencies() {
    log_info "检查依赖..."

    # 检查Python虚拟环境（可选）
    if [ -d "$VENV_DIR" ]; then
        log_info "使用虚拟环境: $VENV_DIR"
    else
        log_warn "虚拟环境不存在，将使用系统 Python"
    fi

    # 检查Python
    if ! command -v python3 &> /dev/null && ! command -v python &> /dev/null; then
        log_error "Python 未安装"
        exit 1
    fi

    # 检查Redis（尝试启动）
    if command -v redis-cli &> /dev/null; then
        if redis-cli ping &> /dev/null; then
            log_info "Redis 已运行"
        else
            log_warn "Redis 未运行，尝试启动..."
            redis-server --daemonize yes 2>/dev/null || \
            brew services start redis 2>/dev/null || {
                log_error "无法启动 Redis，请手动启动后重试"
                exit 1
            }
        fi
    else
        log_warn "未找到 redis-cli，尝试启动 Redis..."
        redis-server --daemonize yes 2>/dev/null || \
        brew services start redis 2>/dev/null || {
            log_error "无法启动 Redis，请手动启动后重试"
            exit 1
        }
    fi

    log_info "依赖检查通过"
}

# 创建日志目录
setup_logs() {
    if [ ! -d "$LOG_DIR" ]; then
        mkdir -p "$LOG_DIR"
        chmod 755 "$LOG_DIR"
    fi
    touch "$LOG_FILE"
}

# 停止现有进程
stop_services() {
    log_info "停止现有服务..."

    # 停止Flask应用
    if [ -f "$PID_FILE" ]; then
        OLD_PID=$(cat "$PID_FILE" 2>/dev/null)
        if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
            kill "$OLD_PID" 2>/dev/null || true
            sleep 1
            kill -9 "$OLD_PID" 2>/dev/null || true
        fi
        rm -f "$PID_FILE"
    fi

    # 停止Celery Worker
    if [ -f "$CELERY_PID_FILE" ]; then
        OLD_PID=$(cat "$CELERY_PID_FILE" 2>/dev/null)
        if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
            kill "$OLD_PID" 2>/dev/null || true
            sleep 1
            kill -9 "$OLD_PID" 2>/dev/null || true
        fi
        rm -f "$CELERY_PID_FILE"
    fi

    # 清理残留进程
    pkill -f "Python.*app.py" 2>/dev/null || true
    pkill -f "celery.*worker" 2>/dev/null || true

    log_info "服务已停止"
}

# 启动Flask应用
start_flask() {
    log_info "启动 Flask 应用..."

    cd "$PROJECT_DIR"

    # 激活虚拟环境（如果存在）
    if [ -d "$VENV_DIR" ]; then
        source "$VENV_DIR/bin/activate"
    fi

    # 设置环境变量
    export FLASK_ENV=production
    export PYTHONPATH="${PROJECT_DIR}:${PYTHONPATH:-}"

    # 启动Flask
    nohup python3 app.py >> "$LOG_FILE" 2>&1 &
    APP_PID=$!

    echo "$APP_PID" > "$PID_FILE"

    # 等待应用启动
    sleep 3

    if kill -0 "$APP_PID" 2>/dev/null; then
        log_info "Flask 应用已启动 (PID: $APP_PID)"
        echo -e "${BLUE}应用地址: http://localhost:${APP_PORT}${NC}"
        echo -e "${BLUE}日志文件: ${LOG_FILE}${NC}"
    else
        log_error "Flask 应用启动失败"
        tail -20 "$LOG_FILE"
        exit 1
    fi

    # 退出虚拟环境（如果之前激活了）
    if [ -d "$VENV_DIR" ]; then
        deactivate 2>/dev/null || true
    fi
}

# 启动Celery Worker（可选）
start_celery() {
    log_info "启动 Celery Worker..."

    cd "$PROJECT_DIR"

    if [ -d "$VENV_DIR" ]; then
        source "$VENV_DIR/bin/activate"
    fi

    # 启动Celery Worker
    nohup celery -A tasks.processing_task worker --loglevel=info --concurrency=4 >> "${LOG_DIR}/celery.log" 2>&1 &
    CELERY_PID=$!

    echo "$CELERY_PID" > "$CELERY_PID_FILE"

    sleep 2

    if kill -0 "$CELERY_PID" 2>/dev/null; then
        log_info "Celery Worker 已启动 (PID: $CELERY_PID)"
    else
        log_warn "Celery Worker 启动失败或不需要"
    fi

    if [ -d "$VENV_DIR" ]; then
        deactivate 2>/dev/null || true
    fi
}

# 显示状态
show_status() {
    echo ""
    echo "======================================="
    echo "  服务状态"
    echo "======================================="
    echo ""

    if [ -f "$PID_FILE" ]; then
        FLASK_PID=$(cat "$PID_FILE")
        if kill -0 "$FLASK_PID" 2>/dev/null; then
            echo -e "  Flask:  ${GREEN}运行中${NC} (PID: $FLASK_PID)"
        else
            echo -e "  Flask:  ${RED}未运行${NC}"
        fi
    else
        echo -e "  Flask:  ${RED}未运行${NC}"
    fi

    if [ -f "$CELERY_PID_FILE" ]; then
        CELERY_PID=$(cat "$CELERY_PID_FILE")
        if kill -0 "$CELERY_PID" 2>/dev/null; then
            echo -e "  Celery: ${GREEN}运行中${NC} (PID: $CELERY_PID)"
        else
            echo -e "  Celery: ${RED}未运行${NC}"
        fi
    else
        echo -e "  Celery: ${RED}未运行${NC}"
    fi

    echo ""
    echo "  访问地址: http://localhost:${APP_PORT}"
    echo "  日志文件: $LOG_FILE"
    echo ""
}

# 主函数
main() {
    COMMAND=${1:-start}

    check_root
    setup_logs

    case "$COMMAND" in
        start)
            check_dependencies
            stop_services
            start_flask
            start_celery
            show_status
            ;;
        stop)
            stop_services
            log_info "所有服务已停止"
            ;;
        restart)
            stop_services
            sleep 2
            check_dependencies
            start_flask
            start_celery
            show_status
            ;;
        status)
            show_status
            ;;
        logs)
            if [ -f "$LOG_FILE" ]; then
                tail -50 "$LOG_FILE"
            else
                log_error "日志文件不存在"
            fi
            ;;
        *)
            echo "用法: $0 {start|stop|restart|status|logs}"
            echo ""
            echo "命令:"
            echo "  start   - 启动服务"
            echo "  stop    - 停止服务"
            echo "  restart - 重启服务"
            echo "  status  - 查看状态"
            echo "  logs    - 查看日志"
            exit 1
            ;;
    esac
}

main "$@"
