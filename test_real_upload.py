#!/usr/bin/env python3
import requests
import time

BASE_URL = "http://localhost:15002"
TEST_FILE = "示例收货明细.xlsx"

print("=== 实际文件上传测试 ===")
print(f"测试文件: {TEST_FILE}")

# 检查文件是否存在
import os
if not os.path.exists(TEST_FILE):
    print(f"✗ 文件不存在: {TEST_FILE}")
    exit(1)

print(f"文件大小: {os.path.getsize(TEST_FILE) / 1024 / 1024:.2f} MB")

# 上传文件
print("\n正在上传文件...")
try:
    with open(TEST_FILE, 'rb') as f:
        files = {'file': (TEST_FILE, f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
        data = {
            'hotel_name': '测试酒店',
            'output_mode': 'single'
        }
        response = requests.post(f"{BASE_URL}/upload", files=files, data=data, timeout=30)
    
    print(f"响应状态码: {response.status_code}")
    
    if response.status_code == 200:
        result = response.json()
        if result.get('success'):
            task_id = result['task_id']
            session_id = result['session_id']
            print(f"✓ 文件上传成功！")
            print(f"  会话ID: {session_id}")
            print(f"  任务ID: {task_id}")
            
            # 轮询任务状态
            print("\n正在等待任务处理完成...")
            max_retries = 30
            for i in range(max_retries):
                time.sleep(2)
                status_response = requests.get(f"{BASE_URL}/status/{task_id}")
                status_data = status_response.json()
                
                print(f"  状态: {status_data.get('state')} - {status_data.get('status', '')}")
                
                if status_data.get('state') == 'SUCCESS':
                    print("\n✓ 任务处理成功！")
                    result_data = status_data.get('result', {})
                    print(f"  供应商数量: {result_data.get('summary', {}).get('supplier_count')}")
                    print(f"  总记录数: {result_data.get('summary', {}).get('total_records')}")
                    print(f"  生成文件数: {len(result_data.get('files', []))}")
                    break
                elif status_data.get('state') == 'FAILURE':
                    print(f"\n✗ 任务失败: {status_data.get('error')}")
                    break
            else:
                print("\n⚠ 任务超时")
        else:
            print(f"✗ 上传失败: {result.get('error')}")
    else:
        print(f"✗ 请求失败: {response.text}")
        
except Exception as e:
    print(f"✗ 发生错误: {e}")
    import traceback
    traceback.print_exc()

print("\n=== 测试完成 ===")
