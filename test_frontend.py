#!/usr/bin/env python3
import requests
import json

BASE_URL = "http://localhost:15002"

# 测试上传并获取结果
with open("示例收货明细.xlsx", 'rb') as f:
    files = {'file': ('test.xlsx', f, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')}
    data = {'hotel_name': '测试酒店', 'output_mode': 'single'}
    resp = requests.post(f"{BASE_URL}/upload", files=files, data=data)

if resp.status_code == 200:
    task_id = resp.json()['task_id']
    print(f"任务ID: {task_id}")
    
    # 等待完成
    import time
    for i in range(20):
        time.sleep(2)
        status_resp = requests.get(f"{BASE_URL}/status/{task_id}")
        data = status_resp.json()
        if data.get('state') == 'SUCCESS':
            result = data.get('result', {})
            print(f"\n=== 任务结果 ===")
            print(f"供应商数量: {result.get('summary', {}).get('supplier_count')}")
            print(f"生成文件数: {len(result.get('files', []))}")
            print(f"ZIP文件: {result.get('zip_file')}")
            
            # 模拟前端显示逻辑
            html = "<div class='alert alert-success'><h5>处理成功！</h5></div>"
            if result.get('zip_file'):
                session_id = task_id  # 简化处理
                html += f"""
                <div class="mb-4">
                    <a href="/download/zip/{session_id}" class="btn btn-primary btn-lg w-100">
                        下载ZIP压缩包（包含所有供应商文件）
                    </a>
                </div>
                """
            print(f"\n前端显示内容预览:\n{html}")
            break
else:
    print(f"上传失败: {resp.text}")
