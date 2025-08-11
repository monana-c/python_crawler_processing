#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/21 9:57
# @Author  : CUI liuliu
# @File    : xmly_get_datafail.py

# 日志配置
import requests
import pymysql
import logging
from pymysql import Error
from datetime import datetime
import requests
import pymysql
import logging
import execjs
from pymysql import Error
from get_sign import get_xm_sign
# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('xmly/xmly_crawler.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# MySQL数据库配置
DB_CONFIG = {
    'host': 'localhost',
    'port': 3306,
    'user': 'root',
    'password': 'root123456',
    'database': 'crawler_data',
    'charset': 'utf8mb4'
}

# # 加载JavaScript签名生成器
# with open("解密.js", "r", encoding="utf-8") as f:
#     js_code = f.read()
# xm_sign_js = execjs.compile(js_code)


# def generate_xm_sign():
#     """动态生成Xm-Sign签名"""
#     try:
#         print(xm_sign_js.call("getSign"))
#
#         return xm_sign_js.call("getSign")
#     except Exception as e:
#         logger.error(f"签名生成失败: {str(e)}")
#         raise


# 动态请求头
def get_headers():
    return {
        "Accept": "*/*",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Connection": "keep-alive",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
        "Referer": "https://www.ximalaya.com/album/2881558",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        "sec-ch-ua": "\\Chromium;v=\\136, \\Google",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\\Windows",
        "xm-sign": get_xm_sign()  # 动态签名
    }


def create_table(conn):
    """创建数据表"""
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS xmly_data (
        trackId INT PRIMARY KEY COMMENT '音频ID',
        title VARCHAR(255) COMMENT '音频标题',
        albumTitle VARCHAR(255) COMMENT '音频专辑名',
        anchorName VARCHAR(100) COMMENT '专辑博主名',
        anchorId INT COMMENT '博主ID',
        download_link VARCHAR(255) DEFAULT '' COMMENT '下载链接',
        download_state BOOLEAN DEFAULT FALSE COMMENT '下载状态',
        save_path VARCHAR(255) DEFAULT '' COMMENT '保存路径'
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='喜马拉雅数据表';
    """
    try:
        with conn.cursor() as cursor:
            cursor.execute(create_table_sql)
        conn.commit()
        logger.info("数据表创建/验证成功")
    except Error as e:
        logger.error(f"创建表失败: {str(e)}")
        raise

def save_to_mysql(conn, tracks):
    """保存数据到MySQL"""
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

def main():
    try:
        conn = pymysql.connect(**DB_CONFIG)
        logger.info("数据库连接成功")
        create_table(conn)

        # 分页爬取
        for page_num in range(3, 11):
            logger.info(f"正在处理第 {page_num} 页...")
            params = {
                "albumId": "2881558",
                "pageNum": str(page_num),  # 修正参数类型
                "sort": "1",
                "pageSize": "30"
            }

            try:
                response = requests.get(
                    url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                    headers=get_headers(),  # 使用动态headers
                    params=params,
                    timeout=15
                )
                response.raise_for_status()

                json_data = response.json()
                print(json_data)
                tracks = json_data.get("data", {}).get("tracks", [])

                if not tracks:
                    logger.warning(f"第 {page_num} 页无有效数据")
                    continue

                save_to_mysql(conn, tracks)
                logger.info(f"第 {page_num} 页数据入库成功")

            except requests.exceptions.RequestException as e:
                logger.error(f"请求第 {page_num} 页失败: {str(e)}")
            except ValueError as e:
                logger.error(f"JSON解析失败: {str(e)}")

    except Error as e:
        logger.error(f"数据库错误: {str(e)}")
    except Exception as e:
        logger.error(f"运行时错误: {str(e)}")
    finally:
        if conn and conn.open:
            conn.close()
            logger.info("数据库连接已关闭")


if __name__ == "__main__":
    logger.info("=== 爬虫开始运行 ===")
    main()
    logger.info("=== 爬虫运行结束 ===")