#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/4/18 17:52
# @Author  : CUI liuliu
# @File    : yt-db-download02.py

# !/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/4/18 17:38
# @Author  : CUI liuliu
# @File    : yt-db-download.py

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
batch_size = 50  # 每批处理的视频数量
batch_pause = 120  # 批次间暂停时间(秒)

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
def get_pending_downloads(offset=0, limit=batch_size):
    """获取未下载的视频链接，支持分页"""
    conn = None
    try:
        conn = mysql.connector.connect(**db_config)
        cursor = conn.cursor(dictionary=True)

        # 获取全部未下载视频的总数
        count_query = "SELECT COUNT(*) AS total FROM yt_vid WHERE download_state = FALSE"
        cursor.execute(count_query)
        total_count = cursor.fetchone()['total']

        # 获取当前批次的视频
        query = """
            SELECT id, video_link, yt_id 
            FROM yt_vid 
            WHERE download_state = FALSE 
            LIMIT %s OFFSET %s
        """
        cursor.execute(query, (limit, offset))
        records = cursor.fetchall()

        logger.info(f"获取到 {len(records)} 条待下载视频 (总共有 {total_count} 条未下载)")
        return records, total_count

    except mysql.connector.Error as e:
        logger.error(f"查询待下载视频时出错: {e}")
        return [], 0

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
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best',
        'outtmpl': output_template,
        'retries': 10,
        'fragment_retries': 10,
        'ignoreerrors': True,
        'noprogress': True,
        'quiet': False,
        'cookiefile': cookie_config,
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


def process_video_batch(videos):
    """处理一批视频"""
    successful = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交下载任务
        future_to_record = {executor.submit(download_video, record): record for record in videos}

        # 处理完成的任务
        for i, future in enumerate(future_to_record):
            record = future_to_record[future]
            try:
                result = future.result()
                if result:
                    successful += 1
                else:
                    failed += 1

                # 在每个视频下载后添加随机延迟，除了最后一个视频
                if i < len(videos) - 1:
                    delay = random.uniform(download_delay[0], download_delay[1])
                    logger.info(f"等待 {delay:.1f} 秒后继续下一个视频...")
                    time.sleep(delay)

            except Exception as e:
                logger.error(f"处理任务时出错: {e}")
                failed += 1

    return successful, failed


# ===================== 主函数 =====================
def main():
    logger.info("=" * 50)
    logger.info("YouTube视频下载工具启动")
    logger.info(f"下载目录: {input_path}")
    logger.info(f"并发下载线程数: {max_workers}")
    logger.info(f"每批大小: {batch_size} 个视频")
    logger.info(f"批次间暂停时间: {batch_pause} 秒")
    logger.info("=" * 50)

    # 创建下载根目录
    os.makedirs(input_path, exist_ok=True)

    offset = 0
    total_success = 0
    total_fail = 0
    batch_count = 0

    while True:
        # 获取一批待下载视频
        videos, total_count = get_pending_downloads(offset, batch_size)

        if not videos:
            logger.info("没有更多待下载的视频，程序结束")
            break

        batch_count += 1
        logger.info(f"\n开始处理第 {batch_count} 批视频 (共 {len(videos)} 个)")

        # 统计不同频道的视频数量
        channels = {}
        for record in videos:
            yt_id = record['yt_id']
            channels[yt_id] = channels.get(yt_id, 0) + 1

        logger.info("本批次视频频道统计:")
        for channel, count in channels.items():
            logger.info(f"  - {channel}: {count}个视频")

        # 处理当前批次
        batch_success, batch_fail = process_video_batch(videos)
        total_success += batch_success
        total_fail += batch_fail

        logger.info(f"第 {batch_count} 批处理完成: 成功 {batch_success} 个, 失败 {batch_fail} 个")

        # 更新偏移量
        offset += len(videos)

        # 检查是否还有未处理的视频
        if offset >= total_count:
            logger.info("所有视频已处理完毕")
            break

        # 在批次之间暂停
        logger.info(f"已处理 {offset}/{total_count} 个视频，暂停 {batch_pause} 秒后继续...")
        time.sleep(batch_pause)

    # 总结报告
    logger.info("\n" + "=" * 50)
    logger.info("下载任务全部完成")
    logger.info(f"总批次: {batch_count} 批")
    logger.info(f"总成功: {total_success} 个视频")
    logger.info(f"总失败: {total_fail} 个视频")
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

