"""
⚠️ 已废弃 — 不再使用 in-process 清理器

原因：Celery prefork pool 的子进程不继承父进程线程，APScheduler 调度线程
      在 fork 后失效；Flask debug reloader 会杀掉后台线程。导致清理器
      实际不工作。

替代方案：使用 utils/cleanup.py + 系统 crond（dcron）定时调用
      - 见 Dockerfile.allinone 中安装 dcron
      - 见 docker-cleanup-cron 中定时任务
      - 见 docker-supervisord.conf 中 [program:crond] 配置

本文件保留仅为兼容旧引用（celery_app.py），新代码不应再使用。
"""


class FileCleaner:
    """废弃的存根类，保持向后兼容"""

    def __init__(self, app):
        self.app = app

    def start(self):
        # 不再启动任何调度器
        pass

    def stop(self):
        pass

    def clean_old_files(self):
        pass
