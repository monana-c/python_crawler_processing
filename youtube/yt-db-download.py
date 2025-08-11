#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/4/18 17:38
# @Author  : CUI liuliu
# @File    : yt-db-download.py

# !/usr/bin/env python
# -*- coding: utf-8 -*-
# @File    : yt_downloader.py

import yt_dlp
import mysql.connector
import logging
import os
import time
import random
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

# ===================== 配置区域 =====================
# 数据库配置
db_config = {
    'host': 'localhost',
    'user': 'root',
    'password': 'root123456',
    'database': 'crawler_data'
}

# 下载配置
input_path = r"F:\原始数据未处理\音效视频\乐器"  # 下载根目录
cookie_config = r"D:\PycharmProjects\pythonProject\youtube\yt_cookie2.txt"
max_workers = 3  # 并发下载线程数
max_retries = 3  # 单个视频最大重试次数
download_delay = (5, 10)  # 下载间隔时间范围(秒)，避免请求过快
download_limit = 50  # 单次运行最大下载视频数

# 日志配置
log_dir = "./logs"
os.makedirs(log_dir, exist_ok=True)
log_file = os.path.join(log_dir, f"downloader_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")

# yt-dlp配置
cookies_file = None  # 可以设置cookies文件路径，例如 "./youtube_cookies.txt"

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
def get_pending_downloads():
    """获取所有未下载的视频链接"""
    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor(dictionary=True)

        query = """
            SELECT id, video_link, yt_id 
            FROM yt_vid 
            WHERE download_state = FALSE 
            LIMIT %s
        """

        cursor.execute(query, (download_limit,))
        records = cursor.fetchall()

        logger.info(f"获取到 {len(records)} 条待下载视频")
        return records

    except mysql.connector.Error as e:
        logger.error(f"查询待下载视频时出错: {e}")
        return []

    finally:
        if conn:
            conn.close()


def update_download_status(video_id, download_state, save_path=None):
    """更新视频的下载状态"""
    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor()

        if save_path:
            query = """
                UPDATE yt_vid 
                SET download_state = %s, save_path = %s 
                WHERE id = %s
            """
            cursor.execute(query, (download_state, save_path, video_id))
        else:
            query = """
                UPDATE yt_vid 
                SET download_state = %s 
                WHERE id = %s
            """
            cursor.execute(query, (download_state, video_id))

        conn.commit()
        logger.debug(f"更新视频 ID {video_id} 状态: {'成功' if download_state else '失败'}")
        return True

    except mysql.connector.Error as e:
        logger.error(f"更新视频状态时出错: {e}")
        return False

    finally:
        if conn:
            conn.close()


# ===================== 下载函数 =====================
def progress_hook(d):
    """进度回调处理"""
    if d['status'] == 'downloading':
        if 'total_bytes' in d and d['total_bytes'] > 0:
            percent = d['downloaded_bytes'] / d['total_bytes'] * 100
            logger.info(f"下载中: {d['filename']} - {percent:.1f}% - {d['_speed_str']}")
        else:
            logger.info(f"下载中: {d['filename']} - {d['_percent_str']} - {d['_speed_str']}")
    elif d['status'] == 'finished':
        logger.info(f"下载完成: {d['filename']}")


def download_video(record):
    """下载单个视频"""
    video_id = record['id']
    video_link = record['video_link']
    yt_id = record['yt_id']

    # 创建下载目录
    output_dir = os.path.join(input_path, yt_id)
    os.makedirs(output_dir, exist_ok=True)

    # 设置输出模板
    output_template = os.path.join(output_dir, '%(title)s.%(ext)s')

    # 设置yt-dlp选项
    ydl_opts = {
        'format': 'bestvideo+bestaudio',
        'outtmpl': output_template,
        'retries': 10,
        'fragment_retries': 10,
        'ignoreerrors': True,
        'noprogress': True,
        'quiet': False,
        'cookiefile':cookie_config,
        'verbose': False,
        'progress_hooks': [progress_hook],
        'merge_output_format': 'mp4',
        'geo_bypass': True,
        'extractor_args': {
            'youtube': {
                'player_client': ['web', 'android']
            }
        }
    }



    # 下载开始
    logger.info(f"开始下载: {video_link}")

    for attempt in range(max_retries):
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # 先获取视频信息以获取最终的文件路径
                info = ydl.extract_info(video_link, download=False)
                filename = ydl.prepare_filename(info)

                # 下载视频
                ydl.download([video_link])

                # 下载成功，更新数据库
                save_path = os.path.abspath(filename)
                update_download_status(video_id, True, save_path)

                logger.info(f"视频下载成功: {video_link}")
                logger.info(f"保存路径: {save_path}")

                return True

        except yt_dlp.utils.DownloadError as e:
            logger.warning(f"下载失败 (尝试 {attempt + 1}/{max_retries}): {e}")

            # 检查是否是致命错误
            error_msg = str(e).lower()
            fatal_errors = ["copyright", "private video", "this video is unavailable", "account terminated"]

            if any(err in error_msg for err in fatal_errors):
                logger.error(f"视频不可用 (版权/隐私/账户问题), 标记为失败: {video_link}")
                update_download_status(video_id, True, "VIDEO_UNAVAILABLE")  # 仍标记为已处理
                return False

            # 如果不是最后一次尝试，等待后重试
            if attempt < max_retries - 1:
                wait_time = (attempt + 1) * 5
                logger.info(f"等待 {wait_time} 秒后重试...")
                time.sleep(wait_time)

        except Exception as e:
            logger.error(f"未预期的错误: {e}")
            update_download_status(video_id, False)
            return False

    # 所有重试都失败
    logger.error(f"下载失败，已达最大重试次数: {video_link}")
    update_download_status(video_id, False)
    return False


# ===================== 主函数 =====================
def main():
    logger.info("=" * 50)
    logger.info("YouTube视频下载工具启动")
    logger.info(f"下载目录: {input_path}")
    logger.info(f"并发下载线程数: {max_workers}")
    logger.info("=" * 50)

    # 创建下载根目录
    os.makedirs(input_path, exist_ok=True)

    # 获取待下载视频
    pending_videos = get_pending_downloads()

    if not pending_videos:
        logger.info("没有待下载的视频，程序结束")
        return

    # 统计不同频道的视频数量
    channels = {}
    for record in pending_videos:
        yt_id = record['yt_id']
        channels[yt_id] = channels.get(yt_id, 0) + 1

    logger.info("待下载视频频道统计:")
    for channel, count in channels.items():
        logger.info(f"  - {channel}: {count}个视频")

    # 使用线程池并发下载
    successful = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交下载任务
        future_to_record = {executor.submit(download_video, record): record for record in pending_videos}

        # 处理完成的任务
        for i, future in enumerate(future_to_record):
            record = future_to_record[future]
            try:
                result = future.result()
                if result:
                    successful += 1
                else:
                    failed += 1

                # 在每个视频下载后添加随机延迟
                if i < len(pending_videos) - 1:  # 如果不是最后一个视频
                    delay = random.uniform(download_delay[0], download_delay[1])
                    logger.info(f"等待 {delay:.1f} 秒...")
                    time.sleep(delay)

            except Exception as e:
                logger.error(f"处理任务时出错: {e}")
                failed += 1

    # 总结报告
    logger.info("\n" + "=" * 50)
    logger.info("下载任务完成")
    logger.info(f"成功: {successful} 个视频")
    logger.info(f"失败: {failed} 个视频")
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
