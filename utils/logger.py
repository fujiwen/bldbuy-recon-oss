import os
import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler

def setup_logger(name, log_file, level=logging.INFO):
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    handler = RotatingFileHandler(
        log_file, 
        maxBytes=10*1024*1024,
        backupCount=5,
        encoding='utf-8'
    )
    handler.setFormatter(formatter)
    
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.addHandler(handler)
    
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    return logger

app_logger = setup_logger('app', 'logs/app.log')
task_logger = setup_logger('task', 'logs/task.log')
error_logger = setup_logger('error', 'logs/error.log', level=logging.ERROR)
cleanup_logger = setup_logger('cleanup', 'logs/cleanup.log')

def log_cleanup(session_id, action, status, details=None):
    """记录清理事件（前端倒计时触发、crond 触发、手动触发）"""
    import json
    cleanup_logger.info(json.dumps({
        'timestamp': datetime.now().isoformat(),
        'session_id': session_id,
        'action': action,  # 'frontend_countdown' / 'manual' / 'scheduled'
        'status': status,  # 'started' / 'success' / 'failed' / 'skipped'
        'details': details or {},
    }, ensure_ascii=False))

def log_processing(session_id, hotel_name, file_name, status, message):
    task_logger.info({
        'timestamp': datetime.now().isoformat(),
        'session_id': session_id,
        'hotel_name': hotel_name,
        'file_name': file_name,
        'status': status,
        'message': message
    })

def log_error(session_id, error_type, error_message, traceback=None):
    error_logger.error({
        'timestamp': datetime.now().isoformat(),
        'session_id': session_id,
        'error_type': error_type,
        'error_message': error_message,
        'traceback': traceback
    })
