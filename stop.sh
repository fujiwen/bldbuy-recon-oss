#!/bin/bash

echo "=== 停止收货明细处理系统 ==="

CELERY_PIDS=$(pgrep -f "celery worker")
FLASK_PIDS=$(pgrep -f "python3 app.py")

if pgrep -f "celery worker" > /dev/null; then
    echo "停止 Celery Worker..."
    pkill -9 -f "celery worker"
    echo "Celery Worker 已停止"
else
    echo "未找到运行的 Celery Worker"
fi

if pgrep -f "python3 app.py" > /dev/null; then
    echo "停止 Flask 应用..."
    pkill -9 -f "python3 app.py"
    echo "Flask 应用已停止"
else
    echo "未找到运行的 Flask 应用"
fi

echo ""
echo "=== 所有服务已停止 ==="
