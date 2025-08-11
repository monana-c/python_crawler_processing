#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/6/4 10:35
# @Author  : CUI liuliu
# @File    : qzd_filter0.2.py
import time
from selenium import webdriver
from selenium.webdriver.edge.options import Options
from urllib.parse import urlparse
import pymysql

# === 数据库配置 ===
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'root123456',
    'database': 'crawler_data',
    'charset': 'utf8mb4'
}

# === 提取 filters 和 city_id 的函数 ===
def extract_parts(url):
    parsed = urlparse(url)
    parts = parsed.path.strip("/").split("/")
    if len(parts) < 2:
        return None, None
    filters = parts[-2]
    city_id = parts[-1]
    return filters, city_id

# === 写入数据库 ===
def insert_filter(filters):
    try:
        conn = pymysql.connect(**db_config)
        with conn.cursor() as cursor:
            sql = "INSERT INTO qzd_filter (filters) VALUES (%s)"
            cursor.execute(sql, (filters,))
        conn.commit()
        print(f"✅ 插入成功: {filters}")
    except Exception as e:
        print(f"❌ 插入失败: {e}")
    finally:
        conn.close()

# === 主程序 ===
def main():
    edge_options = Options()
    edge_options.use_chromium = True
    edge_options.debugger_address = "127.0.0.1:9222"  # 连接调试端口

    # 指定 msedgedriver.exe 路径
    driver_path = r"D:\edgedriver_win64\msedgedriver.exe"  # 替换为你的 msedgedriver 路径
    driver = webdriver.Edge(executable_path=driver_path, options=edge_options)  # 手动指定 EdgeDriver 路径

    print("✅ 已连接到已打开的 Edge 浏览器。开始监听跳转...")

    last_url = ""

    try:
        while True:
            current_url = driver.current_url
            if current_url != last_url and "/lib/" in current_url:
                last_url = current_url
                filters, city_id = extract_parts(current_url)
                if filters:
                    print(f"🌐 当前页面: {current_url}")
                    print(f"🔍 filters: {filters} | city_id: {city_id}")
                    insert_filter(filters)
            time.sleep(1)
    except Exception as e:
        print(f"🛑 程序异常退出: {e}")
    finally:
        driver.quit()


if __name__ == '__main__':
    main()