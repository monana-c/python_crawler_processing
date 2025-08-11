#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/21 9:24
# @Author  : CUI liuliu
# @File    : xmly_test02.py

import asyncio
from playwright.async_api import async_playwright
import requests

async def get_xm_sign():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto("https://www.ximalaya.com/album/2881558")
        # 等待页面加载完成
        await page.wait_for_load_state("networkidle")
        # 提取 xm-sign
        xm_sign = await page.evaluate("() => window.du_web_sdk.getSessionID()")
        await browser.close()
        return xm_sign

def fetch_tracks(xm_sign):
    url = "https://www.ximalaya.com/revision/album/v1/getTracksList?albumId=2881558&pageNum=1&pageSize=30"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36 Edg/136.0.0.0",
        "xm-sign": xm_sign,
        # 添加必要的 Cookie
        "Cookie": "trackType=web; x_xmly_traffic=utm_source%3A%26utm_medium%3A%26utm_campaign%3A%26utm_content%3A%26utm_term%3A%26utm_from%3A; _xmLog=h5&328fdba8-4720-4876-947b-9602ab2ce6cc&2.4.18-alpha.0; HWWAFSESID=b9e0c49cf26dc8ec30a; HWWAFSESTIME=1747648514283; xm-page-viewid=ximalaya-web; DATE=1747724317741; wfp=ACM0MDhkMjhhMjA0MjU1MTUxqRNo3vvSjdF4bXdlYl93d3c; crystal=U2FsdGVkX19p4twekpxbP8JCjqHl4eTGdh8JJf5qFoOM3+Vmrq803IpEEnfwqa7UmA4Cnx83ODK4V62kIeM0ak7FNwfBr6P52Wpp2GX20xLuwbORrUCWbwzfmVDNoJTp3WtbpLp8b7oYm8QbHhu9ygYSHb5Jmhm/30jXZcuEGvZHF3zWQ4OvWLb7wFR6uhLUPFRBeIuSJOWZ547aHz3uqOfu1a7ZZm7iYxCSbXKR0hLvOhiyFYirCGyhgMA6iRrx; Hm_lvt_4a7d8ec50cfd6af753c4f8aee3425070=1747724318; HMACCOUNT=229DE621229F947C; impl=www.ximalaya.com.login; 1&remember_me=y; 1&_token=148420987&FD1E5F80340ND648F1132D546B72D6AF026F0E0A4B23181F31CF91EF3EA669A0E8D5A7D84AC0113ME42E43C8DC0B870_; 1_l_flag=148420987&FD1E5F80340ND648F1132D546B72D6AF026F0E0A4B23181F31CF91EF3EA669A0E8D5A7D84AC0113ME42E43C8DC0B870__2025-05-2016:24:17; login_type=code_mobile; Hm_lpvt_4a7d8ec50cfd6af753c4f8aee3425070=1747790708; cmci9xde=U2FsdGVkX189hm3Tky8RqKwnkTx9lv1Hw2o3a+/PJu2UV55GZpD0wg2XRoxNwg+3HzvyIZFJANo6BmNjXht4iA==; pmck9xge=U2FsdGVkX1862pDSxgRREmtKCHsohJOY99/ZJl5DfsM=; assva6=U2FsdGVkX188LPOuWo4RLuT4bIw9nVa/kxTbgXgnzms=; assva5=U2FsdGVkX19S7jZqvIUGJ2qqopOU4TkNS95X6kowEw1K/CXq0eUv240Ns9/FFOEluPEhXkDwtmG4wnI6j1ZcJA==; web_login=1747790709179; vmce9xdq=U2FsdGVkX1/ULo/GZWLSvVlk2iH+CbDr/2HNrZXM/8OeCFLgKkIHqXKkLIf6DptePxyxMAuGl76Onsl+Ot+G/p+EM2t8EXyKeR/JZbzDKG1UenheqfG6pr3jTQa1skBgFtdlotxrfIz2x3wcBdbzou8LVwm3fmACFM/uI0TFklA="
    }
    response = requests.get(url, headers=headers)
    print(response.json())

async def main():
    xm_sign = await get_xm_sign()
    fetch_tracks(xm_sign)

asyncio.run(main())

