# ========================================
# 拓易云对账通 Dockerfile（应用镜像 · Alpine 版）
# 基于 alpine:latest 手动安装 Python，纯离线构建
# ========================================
FROM alpine:latest

LABEL maintainer="拓易云" \
      description="拓易云对账通 - 应用服务镜像（Alpine）"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLASK_ENV=production \
    APP_PORT=15002

WORKDIR /app

# 安装 Python 3.11 + 系统工具 + pandas 编译依赖
RUN apk add --no-cache \
        python3 \
        py3-pip \
        curl \
        tini \
        gcc \
        musl-dev \
        python3-dev \
    && rm -rf /var/cache/apk/*

# 安装 Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt \
    && apk del gcc musl-dev python3-dev

# 复制项目源码
COPY . .

# 创建运行时目录
RUN mkdir -p uploads outputs logs

# 复制入口脚本
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

EXPOSE 15002
ENTRYPOINT ["tini", "--", "/usr/local/bin/docker-entrypoint.sh"]
CMD ["flask"]
