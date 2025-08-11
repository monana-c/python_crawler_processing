#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/21 10:22
# @Author  : CUI liuliu
# @File    : xmly_get_data2.py

# xmly_data.py
import requests
import pymysql
import logging
import time
from pymysql import Error
from xmly_sign import get_auth_info

########可用，已调试成功

# ========== 配置部分 ==========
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
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': 'root123456',
    'database': 'crawler_data',
    'charset': 'utf8mb4'
}


# ========== 核心功能 ==========
class XimalayaCrawler:
    def __init__(self):
        self.auth_info = None
        self.request_count = 0  # 请求计数器
        self.refresh_auth()

    def refresh_auth(self):
        """刷新认证信息"""
        logger.info("正在更新认证信息...")
        self.auth_info = get_auth_info()
        self.request_count = 0  # 重置计数器

    def get_headers(self):
        """生成请求头（每2次请求刷新签名）"""
        self.request_count += 1

        # 每2次请求后刷新签名
        if self.request_count % 2 == 0:
            self.refresh_auth()

        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)...",
            "Referer": "https://www.ximalaya.com/album/2881558",
            "Cookie": "; ".join([f"{k}={v}" for k, v in self.auth_info["cookies"].items()]),
            "xm-sign": self.auth_info["xm_sign"]
        }

    def crawl_page(self, page_num):
        """爬取单页数据"""
        params = {
            "albumId": 41973522,    #  博主节目ID
            "pageNum": str(page_num),
            "sort": "1",
            "pageSize": "30"
        }

        try:
            response = requests.get(
                url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                headers=self.get_headers(),
                params=params,
                timeout=15
            )
            response.raise_for_status()
            print(response.status_code,response.json())
            return response.json()
        except Exception as e:
            logger.error(f"第 {page_num} 页请求失败: {str(e)}")
            return None

    def run(self, start_page=10, end_page=20):
        """主运行逻辑"""
        try:
            conn = pymysql.connect(**DB_CONFIG)
            logger.info("数据库连接成功")

            for page in range(start_page, end_page + 1):
                logger.info(f"正在处理第 {page} 页...")
                data = self.crawl_page(page)

                if not data:
                    continue

                tracks = data.get("data", {}).get("tracks", [])
                if tracks:
                    self.save_to_db(conn, tracks)
                    time.sleep(1)  # 请求间隔

        except Error as e:
            logger.error(f"数据库错误: {str(e)}")
        finally:
            if conn and conn.open:
                conn.close()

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