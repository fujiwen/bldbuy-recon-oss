#!/usr/bin/env python3
import requests
import time

BASE_URL = "http://localhost:15002"

# 测试1: 检查Flask是否运行
print("=== 测试1: 检查Flask服务 ===")
try:
    response = requests.get(f"{BASE_URL}/")
    if response.status_code == 200:
        print("✓ Flask服务正常运行")
    else:
        print(f"✗ Flask服务返回状态码: {response.status_code}")
except Exception as e:
    print(f"✗ 无法连接Flask服务: {e}")

# 测试2: 模拟上传请求（不带文件）
print("\n=== 测试2: 测试上传接口（不带文件）==")
try:
    response = requests.post(f"{BASE_URL}/upload", data={
        'hotel_name': '测试酒店',
        'output_mode': 'single'
    })
    if response.status_code == 400:
        print("✓ 上传接口正常工作（正确返回400，缺少文件）")
    else:
        print(f"✗ 意外的状态码: {response.status_code}")
except Exception as e:
    print(f"✗ 请求失败: {e}")

print("\n=== 测试完成 ===")
