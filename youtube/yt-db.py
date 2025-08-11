#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/4/18 17:36
# @Author  : CUI liuliu
# @File    : yt-db.py

# !/usr/bin/env python
# -*- coding: utf-8 -*-
# @File    : yt_link_extractor.py

import yt_dlp
import mysql.connector
import logging
import os
import re
import time
from datetime import datetime
from urllib.parse import urlparse, parse_qs

# ===================== 配置区域 =====================
# 要处理的链接列表
channel_urls = [
    "https://space.bilibili.com/30279665/upload/video",
    # "https://www.youtube.com/@SamKolder/videos"
    # 添加更多YouTube频道链接
]

# 数据库配置
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'root123456',  # 更改为您的密码
    'database': 'crawler_data'  # 更改为您的数据库名
}

# 日志配置
log_dir = "./logs"
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, f"link_extractor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

# yt-dlp配置
max_videos_per_channel = 50  # 每个频道提取的最大视频数
delay_between_requests = 3  # 请求之间的延迟(秒)

# ===================== 日志配置 =====================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


# ===================== 数据库函数 =====================
def setup_database():
    """创建数据库表"""
    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        # 创建yt_vid表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS yt_vid (
                id INT AUTO_INCREMENT PRIMARY KEY,
                video_link VARCHAR(255) UNIQUE,
                yt_id VARCHAR(100),
                download_state BOOLEAN DEFAULT FALSE,
                save_path VARCHAR(255) DEFAULT NULL
            )
        """)

        conn.commit()
        logger.info("数据库表设置完成")
        return True
    except mysql.connector.Error as e:
        logger.error(f"数据库设置错误: {e}")
        return False
    finally:
        if conn:
            conn.close()


def insert_video_links(video_links):
    """将视频链接插入数据库"""
    if not video_links:
        logger.warning("没有视频链接需要插入")
        return 0

    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        # 准备批量插入
        insert_query = """
            INSERT IGNORE INTO yt_vid (video_link, yt_id)
            VALUES (%s, %s)
        """

        # 执行批量插入
        cursor.executemany(insert_query, video_links)
        conn.commit()

        inserted_count = cursor.rowcount
        logger.info(f"成功插入 {inserted_count} 条新视频链接")
        return inserted_count

    except mysql.connector.Error as e:
        logger.error(f"数据库插入错误: {e}")
        return 0
    finally:
        if conn:
            conn.close()


# ===================== 提取器函数 =====================
def extract_youtube_id(url):
    """从URL中提取YouTube频道ID"""
    pattern = r'@([^/]+)'
    match = re.search(pattern, url)
    if match:
        return match.group(1)
    else:
        # 尝试其他方式解析
        parsed_url = urlparse(url)
        if 'youtube.com' in parsed_url.netloc:
            path_parts = parsed_url.path.strip('/').split('/')
            if len(path_parts) > 0 and path_parts[0].startswith('@'):
                return path_parts[0][1:]  # 去除@符号

    return "unknown"  # 无法解析时的默认值


def extract_video_links(channel_url):
    """提取频道中的视频链接"""
    yt_id = extract_youtube_id(channel_url)
    logger.info(f"开始提取频道 {yt_id} 的视频链接: {channel_url}")

    try:
        # 设置yt-dlp选项
        ydl_opts = {
            'quiet': True,
            'extract_flat': True,
            'force_generic_extractor': False,
            'ignoreerrors': True,
            'no_warnings': True,
            # 'playlist_items': f'1:{max_videos_per_channel}'  # 限制提取的视频数量
        }

        video_links = []
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(channel_url, download=False)

            if 'entries' in info:
                for entry in info['entries']:
                    if entry and 'id' in entry and 'url' not in entry:
                        # 构建视频链接
                        video_url = f'https://www.youtube.com/watch?v={entry["id"]}'
                        video_links.append((video_url, yt_id))
                        logger.debug(f"提取到视频: {video_url}")
                    elif entry and 'url' in entry:
                        video_links.append((entry['url'], yt_id))
                        logger.debug(f"提取到视频: {entry['url']}")

        logger.info(f"频道 {yt_id} 提取完成，共 {len(video_links)} 个视频")
        return video_links

    except Exception as e:
        logger.error(f"提取视频链接时出错: {e}")
        return []


# ===================== 主函数 =====================
def main():
    logger.info("=" * 50)
    logger.info("YouTube视频链接提取工具启动")
    logger.info(f"将处理 {len(channel_urls)} 个频道")
    logger.info("=" * 50)

    # 设置数据库
    if not setup_database():
        logger.error("数据库设置失败，程序退出")
        return

    total_processed = 0
    total_inserted = 0

    # 处理每个频道
    for idx, url in enumerate(channel_urls, 1):
        logger.info(f"\n处理频道 {idx}/{len(channel_urls)}: {url}")

        # 提取视频链接
        video_links = extract_video_links(url)
        total_processed += len(video_links)

        # 插入数据库
        if video_links:
            inserted = insert_video_links(video_links)
            total_inserted += inserted
            logger.info(
                f"频道 {extract_youtube_id(url)} 处理完成: 提取了 {len(video_links)} 个链接, 新增 {inserted} 个")
        else:
            logger.warning(f"频道 {extract_youtube_id(url)} 未提取到任何视频链接")

        # 添加延迟，避免请求过快
        if idx < len(channel_urls):
            logger.info(f"等待 {delay_between_requests} 秒后继续...")
            time.sleep(delay_between_requests)

    # 总结报告
    logger.info("\n" + "=" * 50)
    logger.info(f"所有频道处理完成")
    logger.info(f"总共提取: {total_processed} 个视频链接")
    logger.info(f"总共新增: {total_inserted} 个视频链接")
    logger.info("=" * 50)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\n用户中断，程序退出")
    except Exception as e:
        logger.error(f"程序执行出错: {e}", exc_info=True)
    finally:
        logger.info("程序结束")
