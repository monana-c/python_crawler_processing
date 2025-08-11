#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/3/25 11:24
# @Author  : CUI liuliu
# @File    : bilibili_uid.py

from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import time

# 配置参数
edge_driver_path = "D:\edgedriver_win64\msedgedriver.exe" # 替换为你的EdgeDriver路径
target_url = 'https://space.bilibili.com/456664753/upload/video'  # 替换为目标URL
div_xpath = '//div[@class="bili-video-card__title"]'
button_xpath = '//button[@class="vui_button vui_pagenation--btn vui_pagenation--btn-side"][2]'
cookie="buvid3=BECE0B7C-9C49-4D59-D451-942FD421085792268infoc; b_nut=1740619993; buvid4=A1931D95-4D58-2502-F979-661CB21705C092268-025022701-HuzfadILd36F3AH4E9HArl%2FP6q%2Fd8amYwavTXqA71fHyAS8Xt30plFNfYLhWFEKP; buvid_fp=259930278de5b926019e33dbdb7f1a9d; _uuid=D1C7A9E4-78A6-24101-2649-ECB767A56E7D86322infoc; header_theme_version=CLOSE; enable_web_push=DISABLE; DedeUserID=396929467; DedeUserID__ckMd5=9bde414cda3ce6a8; rpdid=|(Yu|m~~mY~0J'u~Ru|YYR|m; enable_feed_channel=ENABLE; bp_t_offset_396929467=1045558282963386368; CURRENT_QUALITY=64; home_feed_column=5; browser_resolution=1698-782; SESSDATA=ae868bc1%2C1758360844%2C038e9%2A32CjC93rPYu8JBGjtmM5DP89Hl2CYjH4g0csfa39bXwtPQ5IdEyNxeieUItXaJMp2dg58SVkhyVGdOS2RaZTZCd2V0bjhFcmUzMkpCekVyTFZ2LWd6aXNCOENRZUlienZ1TVQtbGlHM3Ayc1l1LWhaNVllWFVVVkY5YWNEbFFULUVqNjVZYWRPb0FBIIEC; bili_jct=a40363c0cf1d1ebfc58c32837c3c030d; sid=7cwugw8u; bili_ticket=eyJhbGciOiJIUzI1NiIsImtpZCI6InMwMyIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NDMwNjgxNDYsImlhdCI6MTc0MjgwODg4NiwicGx0IjotMX0.8Gs_B_SFarZ_0GflcoOiMGAsOpODnsaDO4hAmrm9Y54; bili_ticket_expires=1743068086; b_lsid=6ABE87ED_195CB41914A; CURRENT_FNVAL=16"
cookies = []
for cookie_str in cookie.split('; '):
    name, value = cookie_str.split('=', 1)
    cookies.append({'name': name, 'value': value})


# 初始化浏览器
service = Service(executable_path=edge_driver_path)
options = webdriver.EdgeOptions()
# options.add_argument("--headless")  # 无头模式
options.add_argument("--window-size=1280,720")  # 设置窗口大小
options.add_argument("--disable-blink-features=AutomationControlled")  # 禁用自动化检测

driver = webdriver.Edge(service=service, options=options)
driver.get('https://www.bilibili.com/')
for cookie in cookies:
    driver.add_cookie(cookie)
driver.get(target_url)

all_hrefs = []
page_count = 1

try:
    while True:
        print(f'正在处理第 {page_count} 页...')

        # 等待并获取所有a标签
        try:
            div_elements = WebDriverWait(driver, 10).until(
                EC.presence_of_all_elements_located((By.XPATH,div_xpath))
            )
            # 提取href并去重
            for div in div_elements:
                title=div.get_attribute("title")
                a_tags = div.find_elements(By.XPATH, "./a")
                new_hrefs = [a.get_attribute('href') for a in a_tags]
                all_hrefs.extend(list(set(new_hrefs)))
                print(f'本页找到 {len(new_hrefs)} 个链接')
        except TimeoutException:
            print('等待元素超时，可能已到达最后一页')
            break

        # 尝试翻页
        try:
            next_btn = WebDriverWait(driver, 10).until(
                EC.element_to_be_clickable((By.XPATH, button_xpath))
            )

            # 记录当前页面高度用于滚动判断
            last_height = driver.execute_script("return document.body.scrollHeight")

            # 滚动到按钮位置并点击
            driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth'});", next_btn)
            time.sleep(1)  # 等待滚动完成
            next_btn.click()

            # 等待页面更新（检测滚动位置变化或元素更新）
            WebDriverWait(driver, 20).until(
                lambda d: d.execute_script("return document.body.scrollHeight") != last_height
                          or len(d.find_elements(By.XPATH, a_xpath)) > len(a_elements)
            )

            page_count += 1
        except (TimeoutException, NoSuchElementException):
            print('没有找到下一页按钮，采集结束')
            break
        except Exception as e:
            print(f'翻页时发生意外错误: {str(e)}')
            break

finally:
    driver.quit()
    print('=' * 50)
    print(f'共采集 {len(all_hrefs)} 个唯一链接')
    print('示例链接：')
    for href in all_hrefs[:5]:
        print(href)
