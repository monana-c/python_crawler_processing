#!/usr/bin/env python
# -*- coding: utf-8 -*-
import requests
import pymysql
import logging
from pymysql import Error
from datetime import datetime

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('xmly_crawler.log'),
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

# 请求头（修正后的版本）
headers = {
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Connection": "keep-alive",
    "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
    "Referer": "https://www.ximalaya.com/album/2881558",
    "Sec-Fetch-Dest": "empty",
    # "Cookie":"trackType=web; x_xmly_traffic=utm_source%3A%26utm_medium%3A%26utm_campaign%3A%26utm_content%3A%26utm_term%3A%26utm_from%3A; _xmLog=h5&328fdba8-4720-4876-947b-9602ab2ce6cc&2.4.18-alpha.0; HWWAFSESID=b9e0c49cf26dc8ec30a; HWWAFSESTIME=1747648514283; xm-page-viewid=ximalaya-web; DATE=1747724317741; wfp=ACM0MDhkMjhhMjA0MjU1MTUxqRNo3vvSjdF4bXdlYl93d3c; crystal=U2FsdGVkX19p4twekpxbP8JCjqHl4eTGdh8JJf5qFoOM3+Vmrq803IpEEnfwqa7UmA4Cnx83ODK4V62kIeM0ak7FNwfBr6P52Wpp2GX20xLuwbORrUCWbwzfmVDNoJTp3WtbpLp8b7oYm8QbHhu9ygYSHb5Jmhm/30jXZcuEGvZHF3zWQ4OvWLb7wFR6uhLUPFRBeIuSJOWZ547aHz3uqOfu1a7ZZm7iYxCSbXKR0hLvOhiyFYirCGyhgMA6iRrx; Hm_lvt_4a7d8ec50cfd6af753c4f8aee3425070=1747724318; HMACCOUNT=229DE621229F947C; impl=www.ximalaya.com.login; 1&remember_me=y; 1&_token=148420987&FD1E5F80340ND648F1132D546B72D6AF026F0E0A4B23181F31CF91EF3EA669A0E8D5A7D84AC0113ME42E43C8DC0B870_; 1_l_flag=148420987&FD1E5F80340ND648F1132D546B72D6AF026F0E0A4B23181F31CF91EF3EA669A0E8D5A7D84AC0113ME42E43C8DC0B870__2025-05-2016:24:17; login_type=code_mobile; Hm_lpvt_4a7d8ec50cfd6af753c4f8aee3425070=1747733244; cmci9xde=U2FsdGVkX19WFmoHU5gK97a9upExPbizFJfOawpaUn5wUS9/8LpOD/yP8CQS9drHtsAwUVeYBdaDoIEwCsLPGw==; pmck9xge=U2FsdGVkX1+gEdxlbYJtPzGtvVExJQlff+Coji9GCpU=; web_login=1747733244179; assva6=U2FsdGVkX19LMe+pz1LNyh+tsBV7/7f3bpj6zV11ejU=; assva5=U2FsdGVkX19uJW2mZmWj6VRlx48iMM3focfASKF4+SdDAC/uN2AaC0ZFIINulce0IGLakPPgSWxv+leSfMp7wg==; vmce9xdq=U2FsdGVkX18+yrZITZCKfgxLWs6M3z5MGzhDIYOm3/lbYUSTPlbrjIYjZHT8Ki3e5IjZm1uIlLziwzjZHACtaGlvqeoJ0PokZBU72tYAqojDIlOX965TJC8eclF88Q7MY1QUJ+eoD4FYYw3S3/E/udLidCE1yxwlgvMV1YxBTIw=",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
    "sec-ch-ua": "\\Chromium;v=\\136, \\Google",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\\Windows",
    # "xm-sign": "D2sZC/+IewPYeI4bbNpnxNMrb4pkc0CzP47iHr465KfHYX77&&RrAoVtPv_7uTzg_hIu-SeEdjPtg8eHuJ_egWH8l3eAM_1"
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
    # 初始化数据库连接
    try:
        conn = pymysql.connect(**DB_CONFIG)
        logger.info("数据库连接成功")
    except Error as e:
        logger.error(f"数据库连接失败: {str(e)}")
        return

    try:
        # 创建数据表
        create_table(conn)
        
        # 请求参数配置


        # 分页爬取
        for page_num in range(3, 11):
            logger.info(f"正在处理第 {page_num} 页...")
            base_params = {
                "albumId": "2881558",
                "pageNum": {page_num},
                "sort": "1",
                "pageSize": "30"
            }

            try:
                response = requests.get(
                    url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                    headers=headers,
                    params=base_params,
                    timeout=10
                )
                response.raise_for_status()
                
                json_data = response.json()
                print(json_data)
                tracks = json_data["data"]["tracks"]
                
                if not tracks:
                    logger.warning(f"第 {page_num} 页无有效数据")
                    continue

                    # 保存数据
                save_to_mysql(conn, tracks)
                
            except requests.exceptions.RequestException as e:
                logger.error(f"请求第 {page_num} 页失败: {str(e)}")
            except ValueError as e:
                logger.error(f"JSON解析失败: {str(e)}")
                
    finally:
        conn.close()
        logger.info("数据库连接已关闭")

if __name__ == "__main__":
    logger.info("=== 爬虫开始运行 ===")
    main()
    logger.info("=== 爬虫运行结束 ===")