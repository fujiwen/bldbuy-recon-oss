#!/bin/bash
# ========================================
# 拓易云对账通 离线镜像构建脚本
# ========================================
# 功能：
#   1. 构建应用镜像 (bldbuy-recon)
#   2. 构建 Redis 镜像 (bldbuy-redis)
#   3. 构建一体化镜像 (bldbuy-recon-allinone)
#   4. 导出为 .tar 文件
#   5. 打包部署文件
#
# 使用方法:
#   chmod +x build-offline.sh
#   ./build-offline.sh              # 构建全部
#   ./build-offline.sh app          # 仅构建应用镜像
#   ./build-offline.sh allinone     # 仅构建一体化镜像
#   ./build-offline.sh clean        # 清理
# ========================================
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log_info()  { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_step()  { echo -e "${BLUE}[STEP]${NC} $1"; }

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="${PROJECT_DIR}/docker-offline-package"
IMAGE_TAG="${IMAGE_TAG:-latest}"
VERSION="${VERSION:-$(date +%Y%m%d)}"

# ========================================
# 构建应用镜像
# ========================================
build_app() {
    log_step "构建应用镜像 bldbuy-recon:${IMAGE_TAG}..."
    docker build \
        --network=host \
        -t "bldbuy-recon:${IMAGE_TAG}" \
        -f "${PROJECT_DIR}/Dockerfile" \
        "${PROJECT_DIR}"
    log_info "应用镜像构建完成"
}

# ========================================
# 构建 Redis 镜像
# ========================================
build_redis() {
    log_step "构建 Redis 镜像 bldbuy-redis:${IMAGE_TAG}..."
    docker build \
        --network=host \
        -t "bldbuy-redis:${IMAGE_TAG}" \
        -f "${PROJECT_DIR}/Dockerfile.redis" \
        "${PROJECT_DIR}"
    log_info "Redis 镜像构建完成"
}

# ========================================
# 构建一体化镜像
# ========================================
build_allinone() {
    local platform="${DOCKER_PLATFORM:-}"
    local platform_arg=""
    if [ -n "${platform}" ]; then
        platform_arg="--platform ${platform}"
        log_step "构建一体化镜像 bldbuy-recon-allinone:${IMAGE_TAG} (${platform})..."
    else
        log_step "构建一体化镜像 bldbuy-recon-allinone:${IMAGE_TAG}..."
    fi
    docker build \
        ${platform_arg} \
        --network=host \
        -t "bldbuy-recon-allinone:${IMAGE_TAG}" \
        -f "${PROJECT_DIR}/Dockerfile.allinone" \
        "${PROJECT_DIR}"
    log_info "一体化镜像构建完成"
}

# ========================================
# 导出镜像为 tar 文件
# ========================================
export_images() {
    log_step "导出镜像到 ${OUTPUT_DIR}/images/..."

    mkdir -p "${OUTPUT_DIR}/images"

    # 清理旧版本镜像文件（保留当前版本）
    for img_name in bldbuy-recon bldbuy-redis bldbuy-recon-allinone; do
        local old_files=$(ls "${OUTPUT_DIR}/images/${img_name}-"*.tar 2>/dev/null | grep -v "${VERSION}" || true)
        if [ -n "${old_files}" ]; then
            log_info "清理旧版本镜像: ${old_files}"
            rm -f ${old_files}
        fi
    done

    # 导出应用镜像
    if docker image inspect "bldbuy-recon:${IMAGE_TAG}" &>/dev/null; then
        log_info "导出 bldbuy-recon:${IMAGE_TAG}..."
        docker save -o "${OUTPUT_DIR}/images/bldbuy-recon-${VERSION}.tar" "bldbuy-recon:${IMAGE_TAG}"
    fi

    # 导出 Redis 镜像
    if docker image inspect "bldbuy-redis:${IMAGE_TAG}" &>/dev/null; then
        log_info "导出 bldbuy-redis:${IMAGE_TAG}..."
        docker save -o "${OUTPUT_DIR}/images/bldbuy-redis-${VERSION}.tar" "bldbuy-redis:${IMAGE_TAG}"
    fi

    # 导出一体化镜像
    if docker image inspect "bldbuy-recon-allinone:${IMAGE_TAG}" &>/dev/null; then
        log_info "导出 bldbuy-recon-allinone:${IMAGE_TAG}..."
        docker save -o "${OUTPUT_DIR}/images/bldbuy-recon-allinone-${VERSION}.tar" "bldbuy-recon-allinone:${IMAGE_TAG}"
    fi

    log_info "镜像导出完成"
}

# ========================================
# 打包部署文件
# ========================================
package_deploy() {
    log_step "打包部署文件..."

    mkdir -p "${OUTPUT_DIR}"

    # 复制部署脚本和配置
    cp "${PROJECT_DIR}/install-offline.sh" "${OUTPUT_DIR}/"
    cp "${PROJECT_DIR}/docker-compose.offline.yml" "${OUTPUT_DIR}/docker-compose.yml"
    cp "${PROJECT_DIR}/.env.example" "${OUTPUT_DIR}/.env.example"
    chmod +x "${OUTPUT_DIR}/install-offline.sh"

    log_info "部署文件打包完成"
}

# ========================================
# 生成说明文档
# ========================================
generate_readme() {
    log_step "生成离线部署说明..."

    cat > "${OUTPUT_DIR}/README.txt" << 'EOF'
========================================
 拓易云对账通 离线部署包
========================================
版本: VERSION_PLACEHOLDER

目录结构:
├── images/                       # Docker 镜像文件
│   ├── bldbuy-recon-*.tar        # 应用镜像
│   ├── bldbuy-redis-*.tar        # Redis 镜像
│   └── bldbuy-recon-allinone-*.tar # 一体化镜像
├── docker-compose.yml            # 多容器编排文件
├── install-offline.sh            # 一键安装脚本
├── .env.example                  # 环境变量模板
└── README.txt                    # 本文件

部署模式:

  模式 A: 一体化部署（推荐单机使用）
    ./install-offline.sh allinone

  模式 B: 多容器部署（推荐生产环境）
    ./install-offline.sh multi

  模式 C: 手动部署
    1. docker load -i images/bldbuy-recon-*.tar
    2. docker load -i images/bldbuy-redis-*.tar
    3. docker compose up -d

访问地址: http://localhost:15002
========================================
EOF

    sed -i '' "s/VERSION_PLACEHOLDER/${VERSION}/g" "${OUTPUT_DIR}/README.txt" 2>/dev/null || \
    sed -i "s/VERSION_PLACEHOLDER/${VERSION}/g" "${OUTPUT_DIR}/README.txt"
}

# ========================================
# 压缩打包
# ========================================
create_archive() {
    local archive_name="bldbuy-recon-offline-${VERSION}.tar.gz"

    log_step "创建压缩包 ${archive_name}..."

    cd "${PROJECT_DIR}"
    tar czf "${archive_name}" -C "$(dirname "${OUTPUT_DIR}")" "$(basename "${OUTPUT_DIR}")"

    local size=$(du -sh "${archive_name}" | cut -f1)
    log_info "离线部署包已生成: ${PROJECT_DIR}/${archive_name} (${size})"
}

# ========================================
# 清理
# ========================================
clean() {
    log_step "清理构建产物..."
    rm -rf "${OUTPUT_DIR}"
    rm -f "${PROJECT_DIR}"/bldbuy-recon-offline-*.tar.gz
    log_info "清理完成"
}

# ========================================
# 显示镜像信息
# ========================================
show_info() {
    echo ""
    echo "========================================"
    echo "  构建完成的镜像"
    echo "========================================"
    docker images --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}" | grep -E "bldbuy|REPOSITORY" || true
    echo ""
    echo "离线部署包: ${PROJECT_DIR}/bldbuy-recon-offline-${VERSION}.tar.gz"
    echo ""
    echo "部署方法:"
    echo "  1. 将 bldbuy-recon-offline-${VERSION}.tar.gz 传输到目标服务器"
    echo "  2. tar xzf bldbuy-recon-offline-${VERSION}.tar.gz"
    echo "  3. cd docker-offline-package"
    echo "  4. ./install-offline.sh allinone    # 一体化部署"
    echo "  5. ./install-offline.sh multi       # 多容器部署"
    echo ""
}

# ========================================
# 主流程
# ========================================
main() {
    echo ""
    echo "========================================"
    echo "  拓易云对账通 离线镜像构建工具"
    echo "========================================"
    echo ""

    case "${1:-all}" in
        app)
            build_app
            export_images
            ;;
        redis)
            build_redis
            export_images
            ;;
        allinone)
            build_allinone
            export_images
            ;;
        clean)
            clean
            exit 0
            ;;
        all)
            build_app
            build_redis
            build_allinone
            export_images
            ;;
        *)
            echo "用法: $0 {all|app|redis|allinone|clean}"
            exit 1
            ;;
    esac

    package_deploy
    generate_readme
    create_archive
    show_info
}

main "$@"
