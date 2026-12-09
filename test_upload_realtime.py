#!/usr/bin/env python3
import requests
import time
import subprocess

BASE_URL = "http://localhost:15002"
TEST_FILE = "示例收货明细.xlsx"

print("=== 实时测试 ===")

# 启动日志监控
print("启动Celery日志监控...")
celery_log = subprocess.Popen(
    ["tail", "-f", "celery_worker.log"],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE
)

# 上传文件
print("上传文件...")
with open(TEST_FILE, 'rb') as f:
    files = {'file': (TEST_FILE, f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    data = {'hotel_name': '测试酒店', 'output_mode': 'single'}
    response = requests.post(f"{BASE_URL}/upload", files=files, data=data, timeout=30)

if response.status_code == 200 and response.json().get('success'):
    task_id = response.json()['task_id']
    print(f"任务已启动: {task_id}")
    
    # 轮询10次
    for i in range(10):
        time.sleep(3)
        try:
            status = requests.get(f"{BASE_URL}/status/{task_id}", timeout=5)
            data = status.json()
            print(f"[{i+1}] 状态: {data.get('state')} - {data.get('status', '')}")
            
            if data.get('state') == 'SUCCESS':
                print("\n✓ 成功！")
                celery_log.kill()
                exit(0)
            elif data.get('state') == 'FAILURE':
                print(f"\n✗ 失败: {data.get('error')}")
                celery_log.kill()
                exit(1)
        except Exception as e:
            print(f"[{i+1}] 查询错误: {e}")
    print("\n⚠ 超时")
else:
    print(f"✗ 上传失败: {response.text}")

celery_log.kill()
