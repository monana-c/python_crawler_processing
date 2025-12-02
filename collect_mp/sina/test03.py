# -*- coding: utf-8 -*-
import time
import pickle
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


def login_weibo_and_save_cookie():
    """登录微博并保存cookie到文件"""

    print("🚀 启动Chrome浏览器进行登录...")

    # Chrome选项设置
    chrome_options = Options()
    # 注释掉无头模式，以便可以看到登录过程
    # chrome_options.add_argument('--headless')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.add_argument(
        '--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36')

    try:
        # 启动浏览器
        driver = webdriver.Chrome(options=chrome_options)
        driver.maximize_window()  # 最大化窗口

        # 访问登录页面
        login_url = "https://passport.weibo.com/sso/signin?entry=wapsso&source=wapssowb&url=https%3A%2F%2Fweibo.cn"
        print(f"🌐 访问登录页面: {login_url}")
        driver.get(login_url)

        # 等待页面加载
        wait = WebDriverWait(driver, 10)
        wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))

        print("⏳ 请在浏览器中完成登录，等待30秒...")
        print("📝 请手动输入用户名和密码完成登录")

        # 等待30秒让用户手动登录
        time.sleep(30)

        # 检查是否登录成功（通过检查是否有特定的cookie或跳转）
        current_url = driver.current_url
        print(f"🔗 当前URL: {current_url}")

        # 获取所有cookies
        cookies = driver.get_cookies()
        print(f"🍪 获取到 {len(cookies)} 个cookies")
        print(cookies)

        # 检查是否有登录成功的cookie（如SUB等）
        has_login_cookie = any(cookie['name'] in ['SUB', 'SUBP', 'SSOLoginState'] for cookie in cookies)

        if has_login_cookie:
            print("✅ 检测到登录成功的cookies")

            # 保存cookies到文件
            with open('cookie.pkl', 'wb') as f:
                pickle.dump(cookies, f)
            print("💾 Cookies已保存到 cookie.pkl 文件")

            # 打印重要的cookies
            important_cookies = [cookie for cookie in cookies if
                                 cookie['name'] in ['SUB', 'SUBP', 'SSOLoginState', 'M_WEIBOCN_PARAMS']]
            for cookie in important_cookies:
                print(f"   {cookie['name']}: {cookie['value']}")

        else:
            print("❌ 未检测到登录成功的cookies，登录可能失败")
            print("获取到的cookies名称:", [cookie['name'] for cookie in cookies])

        # 关闭浏览器
        driver.quit()
        print("🔚 关闭浏览器")

        return has_login_cookie

    except Exception as e:
        print(f"❌ 登录过程中发生错误: {e}")
        if 'driver' in locals():
            driver.quit()
        return False


def cookie_with_selenium():
    """使用保存的cookie测试访问用户页面"""

    print("\n" + "=" * 50)
    print("🧪 开始测试保存的cookie...")
    print("=" * 50)

    # 等待1分钟
    print("⏳ 等待60秒...")
    time.sleep(60)

    # Chrome选项设置
    chrome_options = Options()
    # 注释掉无头模式以便观察
    # chrome_options.add_argument('--headless')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.add_argument(
        '--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36')

    try:
        # 启动浏览器
        driver = webdriver.Chrome(options=chrome_options)
        driver.maximize_window()

        # 先访问一个基础页面来设置域名
        driver.get("https://m.weibo.cn")

        # 加载保存的cookies
        print("📂 加载保存的cookies...")
        with open('cookie.pkl', 'rb') as f:
            cookies = pickle.load(f)

        # 添加cookies到浏览器
        for cookie in cookies:
            # 移除可能的问题字段
            if 'sameSite' in cookie:
                del cookie['sameSite']
            try:
                driver.add_cookie(cookie)
                print(f"   ✅ 添加cookie: {cookie['name']}")
            except Exception as e:
                print(f"   ❌ 添加cookie失败 {cookie['name']}: {e}")

        # 访问目标用户页面
        target_url = "https://m.weibo.cn/u/2656274875"
        print(f"🌐 访问目标页面: {target_url}")
        driver.get(target_url)

        # 等待页面加载
        wait = WebDriverWait(driver, 10)
        wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))

        # 检查页面内容
        page_title = driver.title
        page_url = driver.current_url
        print(f"📄 页面标题: {page_title}")
        print(f"🔗 页面URL: {page_url}")

        # 检查是否有用户内容
        page_source = driver.page_source
        if "央视新闻" in page_source or "微博" in page_source:
            print("✅ 页面加载成功，检测到有效内容")

            # 检查是否重定向到登录页
            if "passport.weibo.com" in page_url or "login" in page_url.lower():
                print("❌ 被重定向到登录页，cookie可能已失效")
                success = False
            else:
                print("✅ Cookie有效，成功访问用户页面")
                success = True

            # 保存页面截图
            driver.save_screenshot('test_result.png')
            print("📸 页面截图已保存为 test_result.png")

        else:
            print("❌ 页面内容异常")
            success = False

        # 获取当前cookies
        current_cookies = driver.get_cookies()
        print(f"🍪 当前页面cookies数量: {len(current_cookies)}")

        driver.quit()
        return success

    except Exception as e:
        print(f"❌ 测试过程中发生错误: {e}")
        if 'driver' in locals():
            driver.quit()
        return False


def main():
    """主函数"""
    print("🐦 微博登录和Cookie测试工具")
    print("=" * 50)

    # 第一步：登录并保存cookie
    print("\n步骤1: 登录微博")
    login_success = login_weibo_and_save_cookie()

    if login_success:
        # 第二步：测试cookie
        print("\n步骤2: 测试保存的cookie")
        test_success = cookie_with_selenium()

        if test_success:
            print("\n🎉 测试成功！Cookie有效，可以用于爬虫")
        else:
            print("\n💥 测试失败！Cookie可能已失效")
    else:
        print("\n💥 登录失败，无法获取有效cookie")


if __name__ == "__main__":
    main()