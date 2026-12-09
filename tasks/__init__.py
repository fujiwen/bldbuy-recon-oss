import os
from celery import Celery
from config import config

# Docker 环境下自动使用 redis 服务名
REDIS_URL = os.environ.get('CELERY_BROKER_URL', os.environ.get('REDIS_URL', 'redis://localhost:6379/0'))

celery = Celery('tasks', broker=REDIS_URL, backend=REDIS_URL)

celery.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Asia/Shanghai',
    enable_utc=True,
    task_track_started=True,
    task_ignore_result=False,
    result_expires=3600,
    # 性能优化配置
    worker_prefetch_multiplier=1,        # 长任务设为1，避免任务堆积
    task_acks_late=True,                 # 任务完成后才确认，防止崩溃丢失
    worker_max_tasks_per_child=100,      # 定期重启 worker 防止内存泄漏
    task_soft_time_limit=25 * 60,        # 软超时 25 分钟（抛异常）
    task_time_limit=30 * 60,             # 硬超时 30 分钟（强制终止）
)

from tasks.processing_task import process_receipt_task
