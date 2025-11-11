import asyncio
import time

from playwright.sync_api import BrowserContext, BrowserType, Page, sync_playwright
import pickle
def save_storage(context, path):
    storage = context.storage_state()
    with open(path, 'wb') as file:
        #file.write(storage)
        pickle.dump(storage, file)
    print(f"Storage state saved to {path}")


def load_storage(path):
    with open(path, 'rb') as file:
        storage = pickle.load(file)
        #context.set_storage_state(storage)
    print(f"Storage state loaded from {path}")
    return storage


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False,chromium_sandbox=False)


        # 初次使用浏览器上下文并保存数据
        #context = await browser.new_context()
        #page = await context.new_page()
        #await page.goto('https://www.xiaohongshu.com')

        # 执行登录或其他操作
        # ...
        #time.sleep(30)

        # 保存上下文数据
        #await save_storage(context, 'xhs_session.pkl')
        #await browser.close()

        # 重新启动浏览器并加载上下文数据
        context = browser.new_context(storage_state=load_storage('xhs_session.pkl'))
        context.add_init_script(path="libs/stealth.min.js")
        page = context.new_page()

        page.goto('https://www.xiaohongshu.com')
        page.wait_for_load_state("domcontentloaded")
        # 验证会话是否保持
        page.wait_for_timeout(50000000)

        browser.close()



main()

#aa = load_storage('xhs_session.pkl')
#print (aa)

