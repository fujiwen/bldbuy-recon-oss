#!/bin/bash
# ========================================
# 拓易云对账通 离线安装脚本（目标机器执行）
# ========================================
# 用法:
#   ./install-offline.sh allinone    # 一体化部署（单容器）
#   ./install-offline.sh multi       # 多容器部署（Flask + Celery + Redis）
#   ./install-offline.sh status      # 查看服务状态
#   ./install-offline.sh stop        # 停止服务
#   ./install-offline.sh logs        # 查看日志
# ========================================
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log_info()  { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/docker-compose.yml"
IMAGES_DIR="${SCRIPT_DIR}/images"

# ========================================
# 预检查
# ========================================
pre_check() {
    log_info "环境检查..."

    if ! command -v docker &>/dev/null; then
        log_error "未检测到 Docker，请先安装 Docker"
        exit 1
    fi

    if ! docker info &>/dev/null; then
        log_error "Docker 未运行，请先启动 Docker 服务"
        exit 1
    fi

    log_info "Docker 版本: $(docker --version)"
    log_info "Docker Compose 版本: $(docker compose version 2>/dev/null || echo '未安装')"
    log_info "环境检查通过"
}

# ========================================
# 导入镜像
# ========================================
load_images() {
    local mode="$1"

    if [ ! -d "$IMAGES_DIR" ]; then
        log_error "镜像目录不存在: ${IMAGES_DIR}"
        exit 1
    fi

    log_info "从 ${IMAGES_DIR} 导入镜像..."

    case "$mode" in
        allinone)
            # 只导入一体化镜像
            local tar_file=$(ls "${IMAGES_DIR}"/bldbuy-recon-allinone-*.tar 2>/dev/null | head -1)
            if [ -z "$tar_file" ]; then
                log_error "未找到一体化镜像文件"
                exit 1
            fi
            log_info "导入: $(basename "$tar_file")"
            docker load -i "$tar_file"
            ;;
        multi)
            # 导入应用镜像 + Redis 镜像
            for tar_file in "${IMAGES_DIR}"/*.tar; do
                # 跳过多容器模式不需要的一体化镜像
                if echo "$tar_file" | grep -q "allinone"; then
                    continue
                fi
                log_info "导入: $(basename "$tar_file")"
                docker load -i "$tar_file"
            done
            ;;
    esac

    log_info "镜像导入完成"
}

# ========================================
# 配置环境变量
# ========================================
setup_env() {
    if [ ! -f "${SCRIPT_DIR}/.env" ]; then
        if [ -f "${SCRIPT_DIR}/.env.example" ]; then
            log_info "从模板创建 .env 文件..."
            cp "${SCRIPT_DIR}/.env.example" "${SCRIPT_DIR}/.env"
            log_warn "请编辑 .env 文件，修改 SECRET_KEY 等配置"
        fi
    else
        log_info "使用已有 .env 配置"
    fi
}

# ========================================
# 一体化部署
# ========================================
deploy_allinone() {
    log_info "===== 一体化部署模式 ====="

    load_images "allinone"
    setup_env

    # 停止已有容器
    docker rm -f bldbuy-allinone 2>/dev/null || true

    log_info "启动一体化容器..."
    docker run -d \
        --name bldbuy-allinone \
        --restart unless-stopped \
        -p 15002:15002 \
        -v bldbuy-uploads:/app/uploads \
        -v bldbuy-outputs:/app/outputs \
        -v bldbuy-logs:/app/logs \
        -e SECRET_KEY="${SECRET_KEY:-change-me-in-production}" \
        bldbuy-recon-allinone:latest

    log_info "等待服务启动..."
    sleep 5

    if curl -sf http://localhost:15002/ > /dev/null 2>&1; then
        log_info "一体化部署成功！访问 http://localhost:15002"
    else
        log_warn "服务可能仍在启动中，请稍后访问或查看日志: docker logs bldbuy-allinone"
    fi
}

# ========================================
# 多容器部署
# ========================================
deploy_multi() {
    log_info "===== 多容器部署模式 ====="

    load_images "multi"
    setup_env

    cd "$SCRIPT_DIR"

    # 停止已有服务
    docker compose -f "${COMPOSE_FILE}" down 2>/dev/null || true

    log_info "启动多容器服务..."
    docker compose -f "${COMPOSE_FILE}" up -d

    log_info "等待服务就绪..."
    local max_wait=30
    local waited=0
    while [ $waited -lt $max_wait ]; do
        if curl -sf http://localhost:15002/ > /dev/null 2>&1; then
            log_info "多容器部署成功！访问 http://localhost:15002"
            return 0
        fi
        sleep 1
        waited=$((waited + 1))
    done

    log_warn "服务可能仍在启动中，请稍后访问或查看日志: docker compose logs -f"
}

# ========================================
# 状态查看
# ========================================
show_status() {
    echo ""
    echo "===== 容器状态 ====="
    docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}" | grep -E "bldbuy|NAMES" || echo "无运行中的容器"
    echo ""

    if docker ps --format "{{.Names}}" | grep -q "bldbuy-allinone"; then
        echo "===== 一体化容器日志（最近 15 行）====="
        docker logs --tail 15 bldbuy-allinone 2>&1
    elif docker ps --format "{{.Names}}" | grep -q "bldbuy-flask"; then
        echo "===== Flask 日志（最近 10 行）====="
        docker logs --tail 10 bldbuy-flask 2>&1
        echo ""
        echo "===== Celery 日志（最近 10 行）====="
        docker logs --tail 10 bldbuy-celery 2>&1
    fi
}

# ========================================
# 停止服务
# ========================================
stop_services() {
    log_info "停止服务..."

    # 停一体化容器
    docker stop bldbuy-allinone 2>/dev/null && docker rm bldbuy-allinone 2>/dev/null || true

    # 停多容器服务
    if [ -f "$COMPOSE_FILE" ]; then
        cd "$SCRIPT_DIR"
        docker compose -f "${COMPOSE_FILE}" down 2>/dev/null || true
    fi

    log_info "服务已停止"
}

# ========================================
# 主入口
# ========================================
main() {
    case "${1:-help}" in
        allinone)
            pre_check
            deploy_allinone
            ;;
        multi)
            pre_check
            deploy_multi
            ;;
        status)
            show_status
            ;;
        stop)
            stop_services
            ;;
        logs)
            docker compose -f "${COMPOSE_FILE}" logs -f 2>/dev/null || \
            docker logs -f bldbuy-allinone 2>/dev/null || \
            log_error "无运行中的服务"
            ;;
        help|--help|-h)
            echo ""
            echo "拓易云对账通 离线安装脚本"
            echo ""
            echo "用法: $0 <命令>"
            echo ""
            echo "命令:"
            echo "  allinone    一体化部署（单容器，含 Redis+Flask+Celery）"
            echo "  multi       多容器部署（Flask + Celery + Redis 独立容器）"
            echo "  status      查看服务运行状态"
            echo "  stop        停止所有服务"
            echo "  logs        查看实时日志"
            echo ""
            ;;
        *)
            log_error "未知命令: $1"
            echo "请使用: $0 {allinone|multi|status|stop|logs}"
            exit 1
            ;;
    esac
}

main "$@"
