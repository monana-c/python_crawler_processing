#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/7/10 11:20
# @Author  : CUI liuliu
# @File    : xmly_getData_xlsx0710test.py

# !/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/7/10 10:46
# @Author  : CUI liuliu
# @File    : xmly_getData_xlsx0710.py

import requests
import pymysql
import logging
import time
import random
import pandas as pd
from pymysql import Error
from xmly_sign_test import get_auth_info, refresh_auth, close_browser

# ========== 配置参数 ==========
xlsx_path = r"E:\喜马拉雅\test.xlsx"
SHEET_NAME = "Sheet1"
MIN_DELAY = 3  # 最小延迟（秒）
MAX_DELAY = 8  # 最大延迟（秒）
MAX_RETRIES = 3  # 最大重试次数

# ========== 日志配置 ==========
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('xmly_crawler.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'data_sql',
    'charset': 'utf8mb4'
}


class XimalayaCrawler:
    def __init__(self):
        self.auth_info = {}
        # 存储专辑信息及其元数据
        self.albums = []
        self.load_albums_from_excel()
        logger.info(f"共加载 {len(self.albums)} 个喜马拉雅专辑及其元数据")

    def load_albums_from_excel(self):
        """从Excel读取专辑链接及附加元数据，只保留平台为喜马拉雅的行"""
        try:
            df = pd.read_excel(xlsx_path, sheet_name=SHEET_NAME)
            # 预期表头
            # 内容分类、二级领域/场景示例、主要特点/关键词、形式、性别、年龄、方言、录制方式、是否带背景音、平台、专辑链接
            for idx, row in df.iterrows():
                platform = str(row.get('平台', '')).strip()
                if platform != '喜马拉雅':
                    continue
                link = row.get('专辑链接', '')
                album_id = str(link).split('/')[-1].strip()
                if not album_id.isdigit():
                    logger.warning(f"第 {idx} 行无效专辑链接: {link}")
                    continue
                # 获取其他元数据
                metadata = {
                    'content_category': row.get('内容分类', ''),
                    'scene_example': row.get('二级领域/场景示例', ''),
                    'keywords': row.get('主要特点/关键词', ''),
                    'form': row.get('形式', ''),
                    'gender': row.get('性别', ''),
                    'age': row.get('年龄', ''),
                    'dialect': row.get('方言', ''),
                    'recording_mode': row.get('录制方式', ''),
                    'has_background': row.get('是否带背景音', ''),
                    'platform': platform,
                    'album_link': link
                }
                self.albums.append({'album_id': album_id, 'metadata': metadata})
                logger.info(f"加载专辑 {album_id}，元数据: {metadata}")
        except Exception as e:
            logger.error(f"读取Excel失败: {str(e)}")
            raise

    def init_auth_for_album(self, album_id):
        """为专辑初始化认证信息（带重试）"""
        for attempt in range(MAX_RETRIES):
            try:
                self.auth_info[album_id] = get_auth_info(album_id)
                logger.info(f"专辑 {album_id} 认证信息初始化成功")
                return True
            except Exception as e:
                logger.error(f"专辑 {album_id} 认证信息初始化失败（尝试 {attempt + 1}/{MAX_RETRIES}）: {str(e)}")
                self.random_delay(5, 10)
        return False

    def get_headers(self, album_id):
        """获取当前专辑的请求头"""
        if album_id not in self.auth_info or not self.auth_info[album_id]:
            logger.warning(f"专辑 {album_id} 认证信息缺失，尝试初始化...")
            if not self.init_auth_for_album(album_id):
                logger.error(f"无法获取专辑 {album_id} 的认证信息，跳过")
                return None
        auth_data = self.auth_info.get(album_id)
        if not auth_data:
            return None
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36",
            "Referer": f"https://www.ximalaya.com/album/{album_id}",
            "Cookie": "; ".join([f"{k}={v}" for k, v in auth_data["cookies"].items()]),
            "xm-sign": auth_data["xm_sign"]
        }

    def crawl_page(self, album_id, page_num):
        """爬取单页数据（每次请求前刷新认证）"""
        # 每次请求前刷新认证
        try:
            logger.info(f"请求第{page_num}页前，刷新认证...")
            self.auth_info[album_id] = refresh_auth(album_id)
            logger.info(f"专辑 {album_id} 认证刷新成功")
        except Exception as e:
            logger.error(f"刷新专辑 {album_id} 认证失败: {str(e)}")
            return None

        headers = self.get_headers(album_id)
        if not headers:
            return None
        params = {"albumId": album_id, "pageNum": str(page_num), "sort": "1", "pageSize": "30"}
        try:
            logger.info(f"请求专辑 {album_id} 第 {page_num} 页数据...")
            resp = requests.get(
                url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                headers=headers,
                params=params,
                timeout=30
            )
            resp.raise_for_status()

            # 检查响应是否有效
            data = resp.json()
            if data.get("ret") != 200:
                logger.error(f"API返回错误: {data.get('msg', '未知错误')}")
                return None

            return data
        except Exception as e:
            logger.error(f"第 {page_num} 页请求失败: {str(e)}")
            return None

    def random_delay(self, min_delay=MIN_DELAY, max_delay=MAX_DELAY):
        delay = random.uniform(min_delay, max_delay)
        logger.info(f"随机延迟 {delay:.1f} 秒...")
        time.sleep(delay)

    def run(self):
        """主运行逻辑"""
        try:
            conn = pymysql.connect(**DB_CONFIG)
            logger.info("数据库连接成功")
            for album in self.albums:
                album_id = album['album_id']
                meta = album['metadata']
                logger.info(f"开始处理专辑：{album_id}")
                if not self.init_auth_for_album(album_id):
                    logger.error(f"专辑 {album_id} 认证初始化失败，跳过")
                    continue
                for page in range(1, 21):
                    logger.info(f"处理第 {page} 页...")
                    data = None
                    for attempt in range(MAX_RETRIES):
                        data = self.crawl_page(album_id, page)
                        if data:
                            break
                        logger.warning(f"第{page}页爬取失败，重试 {attempt + 1}/{MAX_RETRIES}")
                        self.random_delay(3, 6)
                    if not data:
                        logger.error(f"第 {page} 页爬取失败，跳过")
                        continue
                    tracks = data.get("data", {}).get("tracks", [])
                    if not tracks:
                        logger.warning(f"第 {page} 页没有找到音轨数据")
                        continue
                    logger.info(f"获取到 {len(tracks)} 条音轨数据")
                    self.save_to_db(conn, tracks, meta)
                    self.random_delay()
            close_browser()
        except Error as e:
            logger.error(f"数据库错误: {str(e)}")
        finally:
            if conn and conn.open:
                conn.close()
            close_browser()
            logger.info("任务完成，浏览器已关闭")

    def save_to_db(self, conn, tracks, meta):
        """数据库存储逻辑，插入附加元数据"""
        insert_sql = """
            INSERT IGNORE INTO xmly_data 
            (trackId, title, albumTitle, anchorName, anchorId,
             content_category, scene_example, keywords, form,
             gender, age, dialect, recording_mode, has_background,
             platform, album_link)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        try:
            with conn.cursor() as cursor:
                for track in tracks:
                    values = [
                        track.get('trackId'),
                        track.get('title'),
                        track.get('albumTitle'),
                        track.get('anchorName'),
                        track.get('anchorId'),
                        meta['content_category'],
                        meta['scene_example'],
                        meta['keywords'],
                        meta['form'],
                        meta['gender'],
                        meta['age'],
                        meta['dialect'],
                        meta['recording_mode'],
                        meta['has_background'],
                        meta['platform'],
                        meta['album_link'],
                    ]
                    cursor.execute(insert_sql, values)
                conn.commit()
            logger.info(f"成功插入 {len(tracks)} 条记录（包含元数据）")
        except Error as e:
            logger.error(f"数据库插入失败: {str(e)}")
            conn.rollback()
            raise


if __name__ == "__main__":
    crawler = XimalayaCrawler()
    crawler.run()