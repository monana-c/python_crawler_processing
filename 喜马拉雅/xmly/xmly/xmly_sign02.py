from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
import time
import random
import logging
import os

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 全局浏览器实例
browser = None
context = None
page = None
current_album_id = None
MIN_DELAY = 5  # 最小延迟（秒）
MAX_DELAY = 10  # 最大延迟（秒）
MAX_WAIT_TIME = 60000  # 60秒超时

def init_browser():
    global browser
    if browser is None:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(
            headless=False,  # 调试时可设为False
            args=["--disable-blink-features=AutomationControlled"]
        )
        logger.info("浏览器已启动")
    return browser

def create_context():
    global context
    if context is None:
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36"
        )
        logger.info("浏览器上下文已创建")
    return context

def close_browser():
    global browser, context, page, current_album_id
    if browser:
        try:
            if page and not page.is_closed():
                page.close()
            if context:
                context.close()
            browser.close()
            logger.info("浏览器已关闭")
        except:
            logger.warning("关闭浏览器时出错")
        finally:
            browser = None
            context = None
            page = None
            current_album_id = None

def random_delay(min_delay=MIN_DELAY, max_delay=MAX_DELAY):
    """随机延迟"""
    delay = random.uniform(min_delay, max_delay)
    logger.info(f"随机延迟 {delay:.1f} 秒...")
    time.sleep(delay)

def get_auth_info(album_id, max_retries=3):
    """获取初始认证信息，带重试机制"""
    for attempt in range(max_retries):
        try:
            return refresh_auth(album_id)
        except Exception as e:
            logger.error(f"获取专辑 {album_id} 认证信息失败，尝试 {attempt+1}/{max_retries}: {str(e)}")
            random_delay(5, 10)  # 失败后延迟更长时间
    raise Exception(f"无法获取专辑 {album_id} 的认证信息，重试 {max_retries} 次后失败")

def refresh_auth(album_id):
    """刷新认证信息（复用同一个页面）"""
    global browser, context, page, current_album_id
    
    # 初始化浏览器
    browser = init_browser()
    context = create_context()
    
    auth_info = {
        "cookies": {},
        "xm_sign": None
    }
    
    # 如果当前页面存在且不是目标专辑，关闭当前页面
    if page and not page.is_closed() and current_album_id != album_id:
        logger.info(f"关闭当前专辑 {current_album_id} 的页面")
        page.close()
        page = None
    
    # 创建新页面或复用现有页面
    if page is None or page.is_closed():
        logger.info(f"为专辑 {album_id} 创建新页面")
        page = context.new_page()
        current_album_id = album_id
    
    try:
        # 设置请求监听
        def handle_request(request):
            if "xm-sign" in request.headers:
                auth_info["xm_sign"] = request.headers["xm-sign"]
                logger.debug(f"捕获到xm-sign: {auth_info['xm_sign'][:20]}...")
        
        page.on("request", handle_request)
        
        # 访问页面
        logger.info(f"正在访问专辑页面: https://www.ximalaya.com/album/{album_id}")
        page.goto(
            f"https://www.ximalaya.com/album/{album_id}",
            wait_until="domcontentloaded",
            timeout=MAX_WAIT_TIME
        )
        
        # 随机延迟，避免频繁访问
        random_delay(3, 6)
        
        # 获取cookies
        cookies = context.cookies()
        auth_info["cookies"] = {c["name"]: c["value"] for c in cookies}
        
        # 检查是否获取到xm_sign
        if auth_info["xm_sign"] is None:
            logger.warning("未获取到xm-sign，尝试等待...")
            # 等待更多请求
            random_delay(2, 4)
            
        if auth_info["xm_sign"] is None:
            raise Exception("无法获取xm-sign")
        
        logger.info(f"成功获取专辑 {album_id} 的认证信息")
        return auth_info
        
    except PlaywrightTimeoutError:
        logger.error(f"访问专辑 {album_id} 页面超时（{MAX_WAIT_TIME}ms）")
        raise
    except Exception as e:
        logger.error(f"刷新专辑 {album_id} 认证信息时出错: {str(e)}")
        # 出错时关闭页面
        if page and not page.is_closed():
            page.close()
            page = None
        raise
    finally:
        # 移除监听器
        if page and not page.is_closed():
            page.remove_listener("request", handle_request)