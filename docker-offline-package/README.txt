========================================
 拓易云对账通 离线部署包
========================================
版本: 20260723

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
