import asyncio
from playwright.async_api import async_playwright

async def get_xm_sign_from_request():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)  # 用 headless=False，方便调试
        page = await browser.new_page()

        xm_sign_holder = {}

        # 监听请求，拦截含有 xm-sign 的请求头
        async def log_request(route, request):
            headers = request.headers
            if 'xm-sign' in headers:
                xm_sign_holder['xm-sign'] = headers['xm-sign']
                print("✅ 捕获到 xm-sign:", headers['xm-sign'])
            await route.continue_()

        await page.route("**/*", log_request)

        await page.goto("https://www.ximalaya.com/album/2881558", wait_until="networkidle")
        await asyncio.sleep(5)  # 给页面一点时间触发请求

        await browser.close()
        return xm_sign_holder.get('xm-sign')

# 示例调用
if __name__ == "__main__":
    xm_sign = asyncio.run(get_xm_sign_from_request())
    print("最终提取到的 xm-sign:", xm_sign)
