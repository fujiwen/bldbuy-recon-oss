#!/usr/bin/env python3
import requests
import json
import time

BASE_URL = "http://localhost:15002"

# 先查询状态
task_id = "e34ea1af-c3db-4b11-ae76-9762e68ecbf2"

for i in range(3):
    time.sleep(1)
    try:
        status_resp = requests.get(f"{BASE_URL}/status/{task_id}", timeout=5)
        print(f"[{i+1}] 状态码: {status_resp.status_code}")
        print(f"响应: {json.dumps(status_resp.json(), ensure_ascii=False)}")
    except Exception as e:
        print(f"[{i+1}] 错误: {e}")
    
    # 直接用Celery查询
    from celery.result import AsyncResult
    from tasks import celery
    task = AsyncResult(task_id)
    print(f"  Celery state: {task.state}")
    print(f"  Celery backend type: {type(task.backend).__name__}")
