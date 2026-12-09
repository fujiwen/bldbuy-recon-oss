#!/usr/bin/env python3
import requests
import json
import time

BASE_URL = "http://localhost:15002"

# 先上传文件获取task_id
with open("示例收货明细.xlsx", 'rb') as f:
    files = {'file': ('test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    data = {'hotel_name': '测试酒店', 'output_mode': 'single'}
    response = requests.post(f"{BASE_URL}/upload", files=files, data=data)
    
if response.status_code == 200:
    task_id = response.json()['task_id']
    print(f"任务ID: {task_id}")
    
    # 多次查询状态
    for i in range(5):
        time.sleep(2)
        status_resp = requests.get(f"{BASE_URL}/status/{task_id}")
        print(f"\n[{i+1}] 状态查询:")
        print(f"  状态码: {status_resp.status_code}")
        print(f"  响应: {json.dumps(status_resp.json(), ensure_ascii=False, indent=2)}")
else:
    print(f"上传失败: {response.text}")
