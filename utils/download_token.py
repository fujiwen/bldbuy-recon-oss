"""
下载签名 token —— app.py 和 Celery 任务共享，避免循环依赖
基于 itsdangerous，使用 Flask SECRET_KEY 签发
"""
import os
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

# 优先从环境变量取 SECRET_KEY（Docker 部署），其次 .env 加载后的 os.environ
SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
MAX_AGE = 2 * 3600  # 2 小时（远大于 5 分钟清理窗口）


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(SECRET_KEY, salt='download-v1')


def make_session_token(session_id: str) -> str:
    """签发 session 级 token（zip / letter_zip 共用）"""
    return _serializer().dumps({'sid': session_id})


def make_file_token(session_id: str, filename: str) -> str:
    """签发单文件级 token（绑定文件名，避免一个 token 通杀）"""
    return _serializer().dumps({'sid': session_id, 'f': filename})


def verify_token(token: str, session_id: str, filename: str = '') -> bool:
    """验证 token；filename='' 表示 session 级，否则单文件级"""
    if not token:
        return False
    try:
        data = _serializer().loads(token, max_age=MAX_AGE)
    except (BadSignature, SignatureExpired):
        return False
    if data.get('sid') != session_id:
        return False
    if filename and data.get('f') != filename:
        return False
    return True
