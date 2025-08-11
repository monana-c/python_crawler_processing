from playwright.sync_api import sync_playwright
import requests
import logging
import time
import random

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('xmly_sign_debug.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def get_xm_sign(page, context):
    """获取喜马拉雅 xm-sign 认证信息"""
    # 获取浏览器ID (来自localStorage)
    browser_id = page.evaluate('() => localStorage.getItem("xm-browser-id")')

    # 获取会话ID (来自Cookie)
    cookies = context.cookies()
    session_cookie = next((c for c in cookies if c['name'] == '1&_token'), None)
    session_id = session_cookie['value'] if session_cookie else None

    if not browser_id:
        logger.error("无法获取浏览器ID")
        return None

    if not session_id:
        logger.error("无法获取会话ID")
        return None

    # 组合成 xm-sign
    xm_sign = f"{browser_id}&&{session_id}"
    logger.info(f"生成xm-sign: {xm_sign}")
    return xm_sign


def main():
    album_id = "71174735"  # 替换为您的专辑ID
    api_url = f"https://www.ximalaya.com/revision/album/v1/getTracksList?albumId={album_id}&pageNum=1&sort=1&pageSize=30"

    with sync_playwright() as p:
        # 启动浏览器
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # 访问专辑页面
        logger.info(f"访问专辑页面: https://www.ximalaya.com/album/{album_id}")
        page.goto(
            f"https://www.ximalaya.com/album/{album_id}",
            wait_until="networkidle",  # 等待网络空闲
            timeout=60000
        )

        # 等待页面加载完成
        time.sleep(3)

        # 获取认证信息
        xm_sign = get_xm_sign(page, context)

        if not xm_sign:
            logger.error("无法获取xm-sign，退出")
            return

        # 获取cookies用于请求头
        cookies = context.cookies()
        cookie_header = "; ".join([f"{c['name']}={c['value']}" for c in cookies])

        # 构造请求头
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36",
            "Referer": f"https://www.ximalaya.com/album/{album_id}",
            "Cookie": cookie_header,
            "xm-sign": xm_sign
        }

        # 发送API请求
        logger.info(f"发送API请求: {api_url}")
        try:
            response = requests.get(api_url, headers=headers, timeout=30)
            response.raise_for_status()

            # 检查响应
            data = response.json()
            if data.get("ret") == 200:
                tracks = data.get("data", {}).get("tracks", [])
                logger.info(f"成功获取 {len(tracks)} 条音轨数据")
                for track in tracks[:3]:  # 打印前3条记录
                    logger.info(f"音轨ID: {track.get('trackId')}, 标题: {track.get('title')}")
            else:
                logger.error(f"API返回错误: {data.get('msg', '未知错误')}")
        except Exception as e:
            logger.error(f"API请求失败: {str(e)}")

        # 关闭浏览器
        browser.close()
        logger.info("浏览器已关闭")


if __name__ == "__main__":
    main()