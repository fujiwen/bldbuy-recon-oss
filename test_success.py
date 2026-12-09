#!/usr/bin/env python3
import requests
import json
import time

BASE_URL = "http://localhost:15002"

# 上传新文件
print("上传新文件...")
with open("示例收货明细.xlsx", 'rb') as f:
    files = {'file': ('test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    data = {'hotel_name': '测试酒店', 'output_mode': 'single'}
    response = requests.post(f"{BASE_URL}/upload", files=files, data=data)

if response.status_code == 200:
    task_id = response.json()['task_id']
    print(f"任务ID: {task_id}")
    
    # 等待任务完成
    for i in range(20):
        time.sleep(3)
        status_resp = requests.get(f"{BASE_URL}/status/{task_id}")
        data = status_resp.json()
        
        print(f"[{i+1}] 状态: {data.get('state')} - {data.get('status', '')}")
        
        if data.get('state') == 'SUCCESS':
            print("\n✓ 任务成功完成！")
            result = data.get('result', {})
            print(f"  供应商数量: {result.get('summary', {}).get('supplier_count')}")
            print(f"  生成文件数: {len(result.get('files', []))}")
            break
        elif data.get('state') == 'FAILURE':
            print(f"\n✗ 任务失败: {data.get('error')}")
            break
    else:
        print("\n⚠ 超时")
else:
    print(f"✗ 上传失败: {response.text}")
