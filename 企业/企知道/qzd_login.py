#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/6/4 11:09
# @Author  : CUI liuliu
# @File    : qzd_login.py


from selenium import webdriver
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.edge.options import Options
import pickle
import time

driver_path = r"D:\edgedriver_win64\msedgedriver.exe"  # 确保路径正确
options = Options()
options.use_chromium = True

# 使用 EdgeService 来指定 msedgedriver 路径
service = EdgeService(executable_path=driver_path)

# 创建 WebDriver 实例
driver = webdriver.Edge(service=service, options=options)
driver.get('https://qiye.qizhidao.com')

# 手动登录后
time.sleep(60)  # 等待你手动登录
cookies = driver.get_cookies()  # 获取 cookies
with open('cookies.pkl', 'wb') as f:
    pickle.dump(cookies, f)  # 保存 cookies
print("✅ Cookies 已保存！")
driver.quit()