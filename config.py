import os
import secrets
from datetime import timedelta

# ============================================================
# 安全配置：生产环境必须通过环境变量设置密钥
# 未配置时使用随机值启动，但会打印警告
# ============================================================
_env_secret = os.environ.get('SECRET_KEY', '')
if not _env_secret:
    _env_secret = secrets.token_hex(32)
    print(f'[WARNING] SECRET_KEY 未配置，已生成随机值。生产环境请务必通过环境变量设置 SECRET_KEY')

class Config:
    SECRET_KEY = _env_secret

    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
    OUTPUT_FOLDER = os.path.join(os.path.dirname(__file__), 'outputs')
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024
    ALLOWED_EXTENSIONS = {'xlsx', 'xls'}

    DATA_START_ROW = 51
    FILE_CLEANUP_HOURS = 0.0833  # 5分钟

    LOG_FOLDER = os.path.join(os.path.dirname(__file__), 'logs')
    LOG_LEVEL = 'INFO'

    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
    CELERY_TASK_TRACK_STARTED = True
    CELERY_TASK_TIME_LIMIT = 30 * 60

    SCHEDULER_API_ENABLED = True
    SCHEDULER_TIMEZONE = 'Asia/Shanghai'

    # API Key for /api/upload endpoint
    API_KEY = os.environ.get('API_KEY', '')

class DevelopmentConfig(Config):
    DEBUG = True
    CELERY_BROKER_URL = 'redis://localhost:6379/0'
    CELERY_RESULT_BACKEND = 'redis://localhost:6379/0'

class ProductionConfig(Config):
    DEBUG = False
    CELERY_BROKER_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')

_flask_env = os.environ.get('FLASK_ENV', 'development')

config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig if _flask_env == 'development' else ProductionConfig,
}
