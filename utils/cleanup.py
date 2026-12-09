#!/usr/bin/env python3
"""
独立运行的文件清理脚本 —— 供前端在倒计时结束后调用
不挂载在任何应用进程内，单次执行完毕即退出

调用场景: result.html 倒计时 5 分钟结束后，前端通过 POST /cleanup/<session_id>
          调用 utils/cleanup.py 的核心逻辑（实际接口封装在 app.py 中）

用法:
    python3 utils/cleanup.py            # 执行一次清理（所有过期文件）
"""
import os
import sys
import fcntl
import shutil
import argparse
from datetime import datetime, timedelta
from pathlib import Path

# 项目根目录
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

# 日志目录
LOG_DIR = PROJECT_DIR / 'logs'
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / 'cleanup.log'

# 默认配置
DEFAULT_CLEANUP_HOURS = float(os.environ.get('FILE_CLEANUP_HOURS', '0.0833'))  # 5 分钟
UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', str(PROJECT_DIR / 'uploads'))
OUTPUT_FOLDER = os.environ.get('OUTPUT_FOLDER', str(PROJECT_DIR / 'outputs'))
LOCK_PATH = os.environ.get('CLEANUP_LOCK_PATH', '/tmp/bldbuy_cleaner.lock')


def log(msg: str):
    ts = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = f'[{ts}] {msg}'
    print(line, flush=True)
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def clean_directory(directory: str, cutoff_time: datetime) -> int:
    """清理指定目录下过期的文件/文件夹，返回删除数量"""
    if not os.path.exists(directory):
        return 0
    count = 0
    try:
        for item in os.listdir(directory):
            item_path = os.path.join(directory, item)
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(item_path))
            except OSError:
                continue
            if mtime < cutoff_time:
                try:
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path)
                    else:
                        os.remove(item_path)
                    count += 1
                    log(f'  已删除: {item_path}')
                except OSError as e:
                    log(f'  [WARN] 删除失败: {item_path} - {e}')
    except OSError as e:
        log(f'[ERROR] 读取目录失败 {directory}: {e}')
    return count


def run_cleanup() -> int:
    """执行一次清理，使用文件锁防止并发"""
    lock_fd = None
    try:
        lock_fd = open(LOCK_PATH, 'w')
        fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (IOError, OSError, BlockingIOError):
        log('[SKIP] 另一个清理任务正在运行')
        return 0

    try:
        now = datetime.now()
        cutoff = now - timedelta(hours=DEFAULT_CLEANUP_HOURS)

        log(f'开始清理 | 截止: {cutoff.strftime("%Y-%m-%d %H:%M:%S")} | 阈值: {DEFAULT_CLEANUP_HOURS * 60:.1f}分钟')

        uploads_cleaned = clean_directory(UPLOAD_FOLDER, cutoff)
        outputs_cleaned = clean_directory(OUTPUT_FOLDER, cutoff)

        total = uploads_cleaned + outputs_cleaned
        if total == 0:
            log(f'清理完成 | 无过期文件 | uploads={uploads_cleaned}, outputs={outputs_cleaned}')
        else:
            log(f'清理完成 | 删除: uploads={uploads_cleaned}, outputs={outputs_cleaned}, 总计={total}')
        return total
    finally:
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            lock_fd.close()


if __name__ == '__main__':
    run_cleanup()

