#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import time

import requests
import pymysql
import logging
from pymysql import Error

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('../xmly_downloader.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# MySQL数据库配置
DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'data_sql',
    'charset': 'utf8mb4'
}

# 下载根路径
OUTPUT_BASE_PATH = r"F:\喜马拉雅\0527"

headers  = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-encoding": "gzip, deflate, br, zstd",
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
    "cache-control": "no-cache",
    "connection": "keep-alive",
    "cookie": "_xmLog=h5&548e6b47-c857-4192-9c7b-68f8979f2aaa&process.env.sdkVersion; wfp=ACM0ZGNiY2M0ZDdiZDdlODg1rKh_kYjYbeR4bXdlYl93d3c; HWWAFSESID=7d986e2226620034df; HWWAFSESTIME=1747730675974; DATE=1734915997254; crystal=U2FsdGVkX1+8cvmSq/RPWnZtgepSV42QpyPKsGdwDQXjaGRTqF94DvVq5dcT3A5VcR7OQtaTRVndfa7CkU+Hv1U3p1j34wmRS9ZdqbMtf67deucvDXJUtBmoZ3UIO0/IyPo9gmkHXwLCjjN+5tbGL2BYp51UyztQt7BhD6K4ZXa40J9Haeu+AWhf5AXCxbeEsd33Fg/4Ab74Ia/2SZEKbeFC1P/b/rOnq5JUpfE/sWRoSS7W5AXVNPhdm/ndAIeh; xm-page-viewid=ximalaya-web; Hm_lvt_4a7d8ec50cfd6af753c4f8aee3425070=1746686818,1747648565,1747730699; HMACCOUNT=729E70C6BD6ECEC7; impl=www.ximalaya.com.login; Hm_lpvt_4a7d8ec50cfd6af753c4f8aee3425070=1747730711; cmci9xde=U2FsdGVkX1+mFocYm5YtT+hhvGoa3adXbhWpFSpvtg7QU05V5qncE/kWc3cDPzmPPVwlHUZgEVzkbrU3r6SmVg==; pmck9xge=U2FsdGVkX1+fi8nMMoZeuDXzbkEEo7Ash0dHYnPurh8=; assva6=U2FsdGVkX1+TO1iNsajnnRtquGweOuoRDtN4qFUbPdM=; assva5=U2FsdGVkX19Js0jjxdxqiFtXoFN6j4JccB/WkVBln/bkrvIeQAhF4pH5/e2vLn3Mp9Vel51xje304PlpAOPBdg==; vmce9xdq=U2FsdGVkX1+do7EuuHJZgBuxKJSAjsDuGtniDupv5nI/+X37RvA11SA/YHCJgT4Zl0Cj++woEWDwsgViQ0RuXfkApysap9j0PDI9HoX4xc5lJd19tB5ZNJuqYnPgYwjsFNp+D5S7lZmfFcZhlWQGPoslqtIzPifxMgpTsqs4k8Q=",
    "host": "www.ximalaya.com",
    "pragma": "no-cache",
    "sec-ch-ua": "\"Chromium\";v=\"136\", \"Microsoft Edge\";v=\"136\", \"Not.A/Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36 Edg/136.0.0.0"
}

def safe_filename(filename):
    """生成安全文件名（保留中文）"""
    illegal_chars = ['\\', '/', ':', '*', '?', '"', '<', '>', '|', '\n', '\r']
    cleaned = filename.strip()
    for char in illegal_chars:
        cleaned = cleaned.replace(char, '_')
    return cleaned[:100]  # 限制文件名长度

def fetch_pending_tracks(conn):
    """获取待下载的track记录"""
    query = """
    SELECT trackId, albumTitle, title 
    FROM xmly_data 
    WHERE download_state = FALSE 
      AND (download_link IS NULL OR download_link = '')
    """
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(query)
            return cursor.fetchall()
    except Error as e:
        logger.error(f"查询待下载记录失败: {str(e)}")
        return []

def update_download_info(conn, track_id, download_link):
    """更新下载链接和状态"""
    update_sql = """
    UPDATE xmly_data 
    SET download_link = %s, download_state = TRUE 
    WHERE trackId = %s
    """
    try:
        with conn.cursor() as cursor:
            cursor.execute(update_sql, (download_link, track_id))
        conn.commit()
        logger.info(f"更新成功: TrackID {track_id}")
    except Error as e:
        logger.error(f"数据库更新失败: {str(e)}")
        conn.rollback()
        raise

def download_audio(url, save_path):
    """下载音频文件"""
    try:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with requests.get(url, stream=True, timeout=30) as r:
            r.raise_for_status()
            with open(save_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
        return True
    except Exception as e:
        logger.error(f"下载失败: {str(e)}")
        if os.path.exists(save_path):
            os.remove(save_path)
        return False

def process_tracks(conn):
    """处理下载流程"""
    tracks = fetch_pending_tracks(conn)
    if not tracks:
        logger.info("没有需要下载的任务")
        return

    logger.info(f"发现 {len(tracks)} 条待下载记录")

    for track in tracks:
        track_id = track['trackId']
        api_url = f"https://www.ximalaya.com/revision/play/tracks?trackIds={track_id}"

        try:
            # 获取下载链接
            response = requests.get(api_url, headers=headers, timeout=15)
            response.raise_for_status()
            data = response.json()

            download_url = data.get('data', {}).get('tracksForAudioPlay', [{}])[0].get('src')
            if not download_url:
                logger.warning(f"TrackID {track_id} 无有效下载链接")
                continue

            # 更新数据库
            update_download_info(conn, track_id, download_url)

            # 准备下载路径（关键修改部分）
            safe_album = safe_filename(track['albumTitle'])
            safe_title = safe_filename(track['title']) + ".m4a"
            download_path = os.path.join(OUTPUT_BASE_PATH, safe_album, safe_title)

            # 处理重复文件名
            counter = 1
            while os.path.exists(download_path):
                new_name = f"{safe_filename(track['title'])}_{counter}.m4a"
                download_path = os.path.join(OUTPUT_BASE_PATH, safe_album, new_name)
                counter += 1

            # 执行下载
            if download_audio(download_url, download_path):
                logger.info(f"下载成功: {download_path}")
                # 更新保存路径
                with conn.cursor() as cursor:
                    cursor.execute(
                        "UPDATE xmly_data SET save_path = %s WHERE trackId = %s",
                        (download_path, track_id))
                    conn.commit()
            else:
                # 下载失败时重置状态
                with conn.cursor() as cursor:
                    cursor.execute(
                        "UPDATE xmly_data SET download_state = FALSE WHERE trackId = %s",
                        (track_id,))
                    conn.commit()
            time.sleep(2)

        except requests.exceptions.RequestException as e:
            logger.error(f"请求失败 TrackID {track_id}: {str(e)}")
        except (KeyError, IndexError, ValueError) as e:
            logger.error(f"数据解析失败 TrackID {track_id}: {str(e)}")
        except Error as e:
            logger.error(f"数据库操作失败 TrackID {track_id}: {str(e)}")

def main():
    try:
        conn = pymysql.connect(**DB_CONFIG)
        logger.info("数据库连接成功")
        process_tracks(conn)
    except Error as e:
        logger.error(f"数据库连接失败: {str(e)}")
    finally:
        if 'conn' in locals() and conn.open:
            conn.close()
            logger.info("数据库连接已关闭")

if __name__ == "__main__":
    logger.info("=== 下载任务开始 ===")
    from datetime import datetime

    # 记录程序开始时间
    start_time = datetime.now()
    main()
    logger.info("=== 下载任务结束 ===")
    end_time = datetime.now()
    logger.info(f"程序开始时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"程序结束时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")

    # 计算并打印运行时长
    duration = end_time - start_time
    logger.info(f"程序运行时长: {duration}")