#!/usr/bin/env python3
"""下载并本地化 Google Fonts（Plus Jakarta Sans + JetBrains Mono）"""
import urllib.request
import os
import re

FONT_DIR = "static/fonts"
os.makedirs(FONT_DIR, exist_ok=True)

BASE_CDN = "https://cdn.jsdelivr.net/npm"

# 需要下载的字体和权重
FONTS = {
    "plus-jakarta-sans": [400, 500, 600, 700, 800],
    "jetbrains-mono": [400, 500],
}

all_css = []

for font_name, weights in FONTS.items():
    pkg = f"@fontsource/{font_name}"
    # 先获取包的版本
    try:
        url = f"{BASE_CDN}/{pkg}/package.json"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        resp = urllib.request.urlopen(req)
        pkg_json = resp.read().decode("utf-8")
        import json
        version = json.loads(pkg_json).get("version", "latest")
    except Exception:
        version = "5.0.0"

    for weight in weights:
        url = f"{BASE_CDN}/{pkg}@{version}/{weight}.css"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            resp = urllib.request.urlopen(req)
            css_content = resp.read().decode("utf-8")
        except Exception as e:
            print(f"  错误: 无法获取 {url}: {e}")
            continue

        # 只保留 latin 子集（不包含中文，但 Plus Jakarta Sans 本身不支持中文）
        blocks = re.split(r'(?=/\*\s)', css_content)
        filtered = []
        for block in blocks:
            if "latin-ext" in block.lower() or "latin" in block.lower():
                filtered.append(block)

        if not filtered:
            filtered = blocks  # 如果过滤后为空，保留全部

        filtered_css = "".join(filtered).strip()
        if not filtered_css:
            continue

        # 下载 woff2 文件
        woff2_urls = re.findall(r'url\(\./files/([^)]+\.woff2)\)', filtered_css)
        for woff2_file in woff2_urls:
            file_url = f"{BASE_CDN}/{pkg}@{version}/files/{woff2_file}"
            local_path = os.path.join(FONT_DIR, woff2_file)
            if not os.path.exists(local_path):
                try:
                    req = urllib.request.Request(file_url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req) as r:
                        with open(local_path, "wb") as f:
                            f.write(r.read())
                    size_kb = os.path.getsize(local_path) / 1024
                    print(f"  ✓ {woff2_file} ({size_kb:.1f} KB)")
                except Exception as e:
                    print(f"  ✗ {woff2_file}: {e}")

        # 修正 CSS 中的路径
        css_fixed = re.sub(r'url\(\./files/', f"url('./", filtered_css)
        all_css.append(f"/* {font_name} weight {weight} */")
        all_css.append(css_fixed)

# 写入合并后的 CSS
combined_css = "\n\n".join(all_css)
output_path = os.path.join(FONT_DIR, "fonts.css")
with open(output_path, "w") as f:
    f.write(combined_css)

print(f"\n✓ 字体文件已保存到 {FONT_DIR}/")
print(f"✓ CSS 已保存到 {output_path}")
print(f"  文件总数: {len(os.listdir(FONT_DIR)) - 1} 个字体文件")  # -1 for fonts.css
