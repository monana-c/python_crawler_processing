# -*- coding: utf-8 -*-
import asyncio
import time
from playwright.async_api import BrowserContext, BrowserType, Page, async_playwright
import pickle

async def save_storage(context, path):
    cookies = await context.cookies()
    print (cookies)
    with open(path, 'wb') as file:
        #file.write(storage)
        pickle.dump(cookies, file)
    print(f"Storage state saved to {path}")


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)

        # 初次使用浏览器上下文并保存数据
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto('https://www.douyin.com')

        # 弹出页面上执行登录或其他操作
        # ...
        time.sleep(60)

        # 保存上下文数据
        #print (context)
        await save_storage(context, 'dy_cookies.pkl')
        await browser.close()


asyncio.run(main())



