#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/6/4 10:25
# @Author  : CUI liuliu
# @File    : qzd_fliter.py

from selenium import webdriver
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import pymysql
import time
from urllib.parse import urlparse
import threading
import pickle  # 用于存储和加载 cookies

# === 数据库配置 ===
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'root123456',
    'database': 'crawler_data',
    'charset': 'utf8mb4'
}

# === EdgeDriver 路径 ===
EDGEDRIVER_PATH = r"D:\edgedriver_win64\msedgedriver.exe"  # 确保路径正确

# === 目标 XPath ===
div_xpath = '//*[@id="__layout"]/div/div[2]/div/div[2]/div/div[2]/div/div[2]/div[2]/div[2]/div[1]/div/div/div[1]/div[1]'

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
    except Exception as e:
        print(f"❌ 数据库写入失败: {e}")
    finally:
        conn.close()

# === 加载 Cookie ===
def load_cookies(driver, cookie_file='cookies.pkl'):
    try:
        with open(cookie_file, 'rb') as f:
            cookies = pickle.load(f)
            for cookie in cookies:
                driver.add_cookie(cookie)
            print("✅ 成功加载 cookies")
    except FileNotFoundError:
        print("❌ Cookie 文件未找到，请手动登录并保存 cookies。")

# === 打开浏览器 ===
def run_browser():
    options = Options()
    options.use_chromium = True
    options.add_argument('--start-maximized')

    service = EdgeService(executable_path=EDGEDRIVER_PATH)
    driver = webdriver.Edge(service=service, options=options)

    driver.get('https://qiye.qizhidao.com')

    # 在加载页面之前先注入 Cookies
    load_cookies(driver)

    # 重新加载页面，确保 Cookie 生效
    driver.refresh()

    try:
        WebDriverWait(driver, 20).until(
            EC.element_to_be_clickable((By.XPATH, div_xpath))
        ).click()
        print("✅ 初始元素已点击，等待用户手动操作...")
    except Exception as e:
        print(f"❌ 找不到或无法点击元素: {e}")

    last_url = ""

    # 启动监控跳转的线程
    def monitor_url():
        nonlocal last_url
        while True:
            try:
                current_url = driver.current_url
                if current_url != last_url and "/lib/" in current_url:
                    last_url = current_url
                    filters, city_id = extract_parts(current_url)
                    if filters:
                        print(f"🌐 当前跳转: {current_url}")
                        print(f"🔍 filters: {filters} | city_id: {city_id}")
                        insert_filter(filters)
                time.sleep(1)
            except:
                break  # 浏览器关闭或错误

    monitor_thread = threading.Thread(target=monitor_url, daemon=True)
    monitor_thread.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        driver.quit()
        print("🛑 浏览器关闭，程序结束。")

if __name__ == '__main__':
    run_browser()
