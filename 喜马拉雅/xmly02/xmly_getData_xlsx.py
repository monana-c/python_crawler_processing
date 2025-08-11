#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/27 9:29
# @Author  : CUI liuliu
# @File    : xmly_getData_xlsx.py

import requests
import pymysql
import logging
import time
import random
import pandas as pd
from pymysql import Error
from xmly_sign import get_auth_info, refresh_auth, close_browser

# ========== 配置参数 ==========
xlsx_path = r"E:\喜马拉雅\0527节目表.xlsx"
SHEET_NAME = "Sheet1"
MIN_DELAY = 3  # 最小延迟（秒）
MAX_DELAY = 8  # 最大延迟（秒）
MAX_RETRIES = 3  # 最大重试次数
PAGES_PER_REFRESH = 10  # 每爬取多少页刷新一次认证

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
        self.album_ids = []
        self.load_album_ids()
        logger.info(f"共加载 {len(self.album_ids)} 个有效albumId")

    def load_album_ids(self):
        """从Excel读取并清洗albumId"""
        try:
            df = pd.read_excel(xlsx_path, sheet_name=SHEET_NAME)
            for link in df['专辑链接']:
                album_id = str(link).split('/')[-1].strip()
                if album_id.isdigit():
                    self.album_ids.append(album_id)
                    logger.info(f"成功提取albumId: {album_id}")
                else:
                    logger.warning(f"无效链接格式: {link}")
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
                logger.error(f"专辑 {album_id} 认证信息初始化失败（尝试 {attempt+1}/{MAX_RETRIES}）: {str(e)}")
                self.random_delay(5, 10)  # 失败后延迟更长时间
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
            logger.error(f"专辑 {album_id} 认证信息缺失")
            return None
        
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0.0.0 Safari/537.36",
            "Referer": f"https://www.ximalaya.com/album/{album_id}",
            "Cookie": "; ".join([f"{k}={v}" for k, v in auth_data["cookies"].items()]),
            "xm-sign": auth_data["xm_sign"]
        }

    def crawl_page(self, album_id, page_num):
        """爬取单页数据"""
        headers = self.get_headers(album_id)
        if not headers:
            return None
            
        params = {
            "albumId": album_id,
            "pageNum": str(page_num),
            "sort": "1",
            "pageSize": "30"
        }

        try:
            response = requests.get(
                url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                headers=headers,
                params=params,
                timeout=30
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"第 {page_num} 页请求失败: {str(e)}")
            return None

    def random_delay(self, min_delay=MIN_DELAY, max_delay=MAX_DELAY):
        """随机延迟"""
        delay = random.uniform(min_delay, max_delay)
        logger.info(f"随机延迟 {delay:.1f} 秒...")
        time.sleep(delay)

    def run(self):
        """主运行逻辑"""
        try:
            conn = pymysql.connect(**DB_CONFIG)
            logger.info("数据库连接成功")

            # 遍历所有albumId
            for album_id in self.album_ids:
                logger.info(f"开始处理专辑：{album_id}")
                
                # 初始化认证信息
                if not self.init_auth_for_album(album_id):
                    logger.error(f"专辑 {album_id} 认证信息初始化失败，跳过")
                    continue
                
                # 每个专辑爬取1-20页
                for page in range(1, 21):
                    logger.info(f"正在处理第 {page} 页...")
                    
                    # 每处理一定页数后刷新认证信息
                    if page % PAGES_PER_REFRESH == 0:
                        logger.info(f"刷新专辑 {album_id} 的认证信息...")
                        try:
                            self.auth_info[album_id] = refresh_auth(album_id)
                        except Exception as e:
                            logger.error(f"刷新认证失败: {str(e)}")
                    
                    # 尝试爬取页面
                    data = None
                    for attempt in range(MAX_RETRIES):
                        data = self.crawl_page(album_id, page)
                        if data:
                            break
                        logger.warning(f"第 {page} 页爬取失败（尝试 {attempt+1}/{MAX_RETRIES}）")
                        self.random_delay(3, 6)  # 失败后延迟

                    if not data:
                        logger.error(f"第 {page} 页爬取失败，跳过")
                        continue

                    tracks = data.get("data", {}).get("tracks", [])
                    if tracks:
                        self.save_to_db(conn, tracks)
                    
                    # 页面间随机延迟
                    self.random_delay()

                logger.info(f"专辑 {album_id} 处理完成")
                # 专辑处理完成后关闭页面
                close_browser()

        except Error as e:
            logger.error(f"数据库错误: {str(e)}")
        finally:
            if conn and conn.open:
                conn.close()
            # 关闭浏览器
            close_browser()
            logger.info("浏览器已关闭")

    def save_to_db(self, conn, tracks):
        """数据库存储逻辑"""
        insert_sql = """
               INSERT IGNORE INTO xmly_data 
                   (trackId, title, albumTitle, anchorName, anchorId)
               VALUES (%s, %s, %s, %s, %s)
               """
        try:
            with conn.cursor() as cursor:
                for track in tracks:
                    data = (
                        track.get('trackId'),
                        track.get('title'),
                        track.get('albumTitle'),
                        track.get('anchorName'),
                        track.get('anchorId')
                    )
                    cursor.execute(insert_sql, data)
                conn.commit()
            logger.info(f"成功插入 {len(tracks)} 条记录")
        except Error as e:
            logger.error(f"数据库插入失败: {str(e)}")
            conn.rollback()
            raise


if __name__ == "__main__":
    crawler = XimalayaCrawler()
    crawler.run()