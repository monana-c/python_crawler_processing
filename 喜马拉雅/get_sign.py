#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/21 9:57
# @Author  : CUI liuliu
# @File    : get_sign.py
# xmly_sign.py
import asyncio
from playwright.sync_api import sync_playwright  # 改为同步API

def get_xm_sign():
    """同步方式获取xm-sign"""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)  # 生产环境用无头模式
        page = browser.new_page()
        xm_sign_holder = {}

        # 拦截请求捕获签名
        def log_request(route, request):
            if 'xm-sign' in request.headers:
                xm_sign_holder['xm-sign'] = request.headers['xm-sign']
                route.continue_()
            else:
                route.continue_()

        page.route("**/*", log_request)
        page.goto("https://www.ximalaya.com/album/2881558", wait_until="networkidle")
        page.wait_for_timeout(3000)  # 等待3秒
        browser.close()
        print(xm_sign_holder.get('xm-sign'))
        return xm_sign_holder.get('xm-sign')