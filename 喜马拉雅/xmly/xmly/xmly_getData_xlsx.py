#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/27 9:29
# @Author  : CUI liuliu
# @File    : xmly_getData_xlsx.py

import requests
import pymysql
import logging
import time
import pandas as pd
from pymysql import Error
from xmly_sign import get_auth_info

# ========== 新增配置 ==========
xlsx_path = r"F:\喜马拉雅\0527节目表.xlsx" # Excel文件路径
SHEET_NAME = "Sheet1"  # 工作表名称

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
      'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'data_sql',
    'charset': 'utf8mb4'
}

class XimalayaCrawler:
    def __init__(self):
        self.auth_info = {}  # 改为字典存储不同专辑的认证信息
        self.request_count = 0
        self.album_ids = []
        self.load_album_ids()
        # 初始化第一个专辑的认证信息
        if self.album_ids:
            self.refresh_auth(self.album_ids[0])

    def refresh_auth(self, album_id):
        """刷新指定专辑的认证信息"""
        logger.info(f"正在更新专辑 {album_id} 的认证信息...")
        try:
            self.auth_info[album_id] = get_auth_info(album_id)  # 传递album_id
            self.request_count = 0
        except Exception as e:
            logger.error(f"刷新认证失败: {str(e)}")
            raise

    def load_album_ids(self):
        """从Excel读取并清洗albumId"""
        try:
            df = pd.read_excel(xlsx_path, sheet_name=SHEET_NAME)
            for link in df['链接']:
                # 清洗逻辑：取最后一个/后的内容
                album_id = str(link).split('/')[-1].strip()
                if album_id.isdigit():
                    self.album_ids.append(album_id)
                    logger.info(f"成功提取albumId: {album_id}")
                else:
                    logger.warning(f"无效链接格式: {link}")
            logger.info(f"共加载 {len(self.album_ids)} 个有效albumId")
        except Exception as e:
            logger.error(f"读取Excel失败: {str(e)}")
            raise

    def get_headers(self, album_id):
        """每次请求都生成新签名"""
        # 强制刷新签名
        self.refresh_auth(album_id)

        # 获取最新签名信息
        auth_data = self.auth_info.get(album_id)
        if not auth_data:
            raise ValueError(f"专辑 {album_id} 认证信息缺失")

        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)...",
            "Referer": f"https://www.ximalaya.com/album/{album_id}",  # 动态Referer
            "Cookie": "; ".join([f"{k}={v}" for k, v in self.auth_info[album_id]["cookies"].items()]),
            "xm-sign": self.auth_info[album_id]["xm_sign"]
        }

    def crawl_page(self, album_id, page_num):
        """爬取单页数据"""
        params = {
            "albumId": album_id,
            "pageNum": str(page_num),
            "sort": "1",
            "pageSize": "30"
        }

        try:
            response = requests.get(
                url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                headers=self.get_headers(album_id),
                params=params,
                timeout=15
            )
            response.raise_for_status()
            print(response.status_code,response.json())
            return response.json()
        except Exception as e:
            logger.error(f"第 {page_num} 页请求失败: {str(e)}")

            return None

    def run(self):
        """修改主运行逻辑"""
        try:
            conn = pymysql.connect(**DB_CONFIG)
            logger.info("数据库连接成功")

            # 遍历所有albumId
            for album_id in self.album_ids:
                logger.info(f"开始处理专辑：{album_id}")

                # 每个专辑爬取1-20页
                for page in range(1, 21):
                    logger.info(f"正在处理第 {page} 页...")
                    data = self.crawl_page(album_id, page)

                    if not data:
                        continue

                    tracks = data.get("data", {}).get("tracks", [])
                    if tracks:
                        self.save_to_db(conn, tracks)
                        time.sleep(2)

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