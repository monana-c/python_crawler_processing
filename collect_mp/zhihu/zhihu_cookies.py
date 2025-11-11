from selenium import webdriver
from selenium.webdriver.chrome.service import Service
import pickle

# 设置Chrome驱动路径
chrome_driver_path = r"D:\python\chromedriver-win64\chromedriver.exe"

# 创建Chrome浏览器实例
service = Service(chrome_driver_path)
driver = webdriver.Chrome()
# webdriver.Chrome(desired_capabilities = caps,options = self.options)


try:
    # 访问微博登录页面
    driver.get('https://www.zhihu.com/signin')

    # 手动输入用户名和密码进行登录
    print("请在浏览器中手动完成登录...")
    input("登录完成后按回车键继续...")

    # 获取所有cookies
    cookies = driver.get_cookies()

    # 将cookies保存到文件
    with open('libs/cookies.pkl', 'wb') as file:
        pickle.dump(cookies, file)

    print("Cookies已成功保存到 cookies.pkl 文件中")
finally:
    # 关闭浏览器
    driver.quit()
    print("浏览器已关闭")
