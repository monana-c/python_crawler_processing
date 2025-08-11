from playwright.sync_api import sync_playwright
import time
import os


def get_auth_info(album_id):
    """获取Cookie和xm-sign"""
    user_data_dir = os.path.abspath("./chrome_profile")  # 使用绝对路径

    with sync_playwright() as p:
        try:
            # 使用持久化用户目录启动浏览器
            context = p.chromium.launch_persistent_context(
                user_data_dir=user_data_dir,
                headless=False,  # 调试时可设为False
                args=["--disable-blink-features=AutomationControlled"]
            )

            auth_info = {
                "cookies": {},
                "xm_sign": None
            }

            # 监听网络请求
            page = context.new_page()

            def handle_request(request):
                if "xm-sign" in request.headers:
                    auth_info["xm_sign"] = request.headers["xm-sign"]
                if not auth_info["cookies"]:
                    cookies = context.cookies()
                    auth_info["cookies"] = {c["name"]: c["value"] for c in cookies}

            page.on("request", handle_request)

            # 访问目标页面
            page.goto(f"https://www.ximalaya.com/album/{album_id}", wait_until="networkidle")
            time.sleep(3)

            # 关闭资源
            page.close()
            context.close()

            return auth_info

        except Exception as e:
            print(f"浏览器操作异常: {str(e)}")
            raise