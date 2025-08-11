#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import re
import time
import logging
import requests
import pymysql
import execjs
import psutil
from threading import Thread
from pymysql import Error
from urllib.parse import quote
from io import BytesIO
from PIL import Image
from base64 import b64decode

# ==================== 配置区域 ====================
# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('xmly_full.log'),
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

# 下载根路径
OUTPUT_BASE_PATH = "./downloads"

# ==================== 核心模块 ====================
class XimalayaLogin:
    """喜马拉雅登录模块"""
    def __init__(self):
        self.session = requests.Session()
        self.session.cookies = requests.cookies.RequestsCookieJar()
        self.session.verify = False
        
    class QRShowThread(Thread):
        """二维码显示线程"""
        def __init__(self, qr_data):
            super().__init__()
            self.qr_data = qr_data
            
        def run(self):
            try:
                img = Image.open(BytesIO(self.qr_data))
                img.show()
            except Exception as e:
                logger.error(f"显示二维码失败: {str(e)}")

    def check_login(self):
        """检查登录状态"""
        url = "https://www.ximalaya.com/revision/main/getCurrentUser"
        try:
            resp = self.session.get(url, timeout=10)
            return resp.json().get('ret') == 200
        except Exception as e:
            logger.warning(f"登录检查失败: {str(e)}")
            return False

    def qr_login(self):
        """二维码登录主流程"""
        # 生成二维码
        gen_url = "https://passport.ximalaya.com/web/qrCode/gen?level=L"
        try:
            resp = self.session.get(gen_url, timeout=10)
            qr_data = resp.json()
            if qr_data.get('ret') != 0:
                raise ValueError("获取二维码失败")
        except Exception as e:
            logger.error(f"二维码生成失败: {str(e)}")
            return False

        # 显示二维码
        t = self.QRShowThread(b64decode(qr_data['img']))
        t.start()
        
        # 轮询登录状态
        qrId = qr_data['qrId']
        check_url = f'https://passport.ximalaya.com/web/qrCode/check/{qrId}/{int(time.time()*1000)}'
        
        logger.info("等待扫码登录...")
        for _ in range(120):  # 最长等待120秒
            try:
                resp = self.session.get(check_url, timeout=10)
                data = resp.json()
                if data.get('ret') == 0:
                    # 关闭图片查看器进程
                    for proc in psutil.process_iter():
                        if proc.name().lower() in ['microsoft.photos.exe', 'preview.app']:
                            proc.kill()
                    logger.info("登录成功")
                    return True
                time.sleep(1)
            except Exception as e:
                logger.error(f"登录状态检查失败: {str(e)}")
                break
        return False

    def get_session(self):
        """获取已登录session"""
        if not self.check_login():
            if self.qr_login():
                return self.session
            raise RuntimeError("登录流程失败")
        return self.session

class XimalayaCrawler:
    """核心爬取模块"""
    def __init__(self):
        # 初始化登录会话
        self.login = XimalayaLogin()
        self.session = self.login.get_session()
        
        # 加载JS签名生成器
        with open("解密.js", "r", encoding="utf-8") as f:
            self.js_ctx = execjs.compile(f.read())
            
        # 数据库连接
        self.conn = pymysql.connect(**DB_CONFIG)
        
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.conn.close()
        logger.info("数据库连接已关闭")

    def generate_xm_sign(self):
        """生成动态签名"""
        try:
            return self.js_ctx.call("getSign")
        except Exception as e:
            logger.error(f"签名生成失败: {str(e)}")
            raise

    def get_headers(self):
        """生成请求头"""
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Referer": "https://www.ximalaya.com/",
            "xm-sign": self.generate_xm_sign()
        }

    def create_table(self):
        """创建数据表"""
        sql = """
        CREATE TABLE IF NOT EXISTS xmly_data (
            trackId INT PRIMARY KEY COMMENT '音频ID',
            title VARCHAR(255) COMMENT '音频标题',
            albumTitle VARCHAR(255) COMMENT '音频专辑名',
            anchorName VARCHAR(100) COMMENT '专辑博主名',
            anchorId INT COMMENT '博主ID',
            download_link VARCHAR(255) DEFAULT '' COMMENT '下载链接',
            download_state BOOLEAN DEFAULT FALSE COMMENT '下载状态',
            save_path VARCHAR(255) DEFAULT '' COMMENT '保存路径'
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
        try:
            with self.conn.cursor() as cursor:
                cursor.execute(sql)
            self.conn.commit()
            logger.info("数据表初始化完成")
        except Error as e:
            logger.error(f"数据库初始化失败: {str(e)}")
            raise

    def crawl_album(self, album_id="2881558", max_page=10):
        """爬取专辑数据"""
        base_params = {
            "albumId": album_id,
            "sort": "1",
            "pageSize": "30"
        }
        
        for page in range(1, max_page+1):
            logger.info(f"正在爬取第 {page} 页...")
            params = {**base_params, "pageNum": str(page)}
            
            try:
                resp = self.session.get(
                    url="https://www.ximalaya.com/revision/album/v1/getTracksList",
                    headers=self.get_headers(),
                    params=params,
                    timeout=15
                )
                resp.raise_for_status()
                
                data = resp.json()
                tracks = data.get('data', {}).get('tracks', [])
                
                if not tracks:
                    logger.warning(f"第 {page} 页无数据")
                    continue
                
                self.save_tracks(tracks)
                time.sleep(1)  # 请求间隔
                
            except Exception as e:
                logger.error(f"第 {page} 页处理失败: {str(e)}")

    def save_tracks(self, tracks):
        """保存数据到数据库"""
        sql = """
        INSERT IGNORE INTO xmly_data 
            (trackId, title, albumTitle, anchorName, anchorId)
        VALUES (%s, %s, %s, %s, %s)
        """
        try:
            with self.conn.cursor() as cursor:
                for track in tracks:
                    cursor.execute(sql, (
                        track.get('trackId'),
                        track.get('title'),
                        track.get('albumTitle'),
                        track.get('anchorName'),
                        track.get('anchorId')
                    ))
            self.conn.commit()
            logger.info(f"成功入库 {len(tracks)} 条记录")
        except Error as e:
            self.conn.rollback()
            logger.error(f"数据库写入失败: {str(e)}")

    def download_audios(self):
        """下载未完成音频"""
        # 查询待下载记录
        sql = """
        SELECT trackId, albumTitle, title 
        FROM xmly_data 
        WHERE download_state = 0 
          AND (download_link IS NULL OR download_link = '')
        """
        try:
            with self.conn.cursor(pymysql.cursors.DictCursor) as cursor:
                cursor.execute(sql)
                tracks = cursor.fetchall()
        except Error as e:
            logger.error(f"查询失败: {str(e)}")
            return

        for track in tracks:
            track_id = track['trackId']
            try:
                # 获取下载链接
                api_url = f"https://www.ximalaya.com/revision/play/tracks?trackIds={track_id}"
                resp = self.session.get(api_url, headers=self.get_headers(), timeout=15)
                resp.raise_for_status()
                
                data = resp.json()
                download_url = data.get('data', {}).get('tracksForAudioPlay', [{}])[0].get('src')
                
                if not download_url:
                    logger.warning(f"TrackID {track_id} 无有效链接")
                    continue
                
                # 更新数据库
                self.update_download_info(track_id, download_url)
                
                # 下载文件
                self.save_audio(track, download_url)
                time.sleep(2)  # 下载间隔
                
            except Exception as e:
                logger.error(f"TrackID {track_id} 处理失败: {str(e)}")

    def update_download_info(self, track_id, download_url):
        """更新下载信息"""
        update_sql = """
        UPDATE xmly_data 
        SET download_link = %s, download_state = TRUE 
        WHERE trackId = %s
        """
        try:
            with self.conn.cursor() as cursor:
                cursor.execute(update_sql, (download_url, track_id))
            self.conn.commit()
        except Error as e:
            self.conn.rollback()
            raise

    def safe_filename(self, name):
        """生成安全文件名"""
        return quote(name.strip().replace('/', '_'))

    def save_audio(self, track, url):
        """保存音频文件"""
        album_dir = os.path.join(OUTPUT_BASE_PATH, self.safe_filename(track['albumTitle']))
        os.makedirs(album_dir, exist_ok=True)
        
        file_name = f"{self.safe_filename(track['title'])}.m4a"
        save_path = os.path.join(album_dir, file_name)
        
        try:
            resp = self.session.get(url, stream=True, timeout=30)
            resp.raise_for_status()
            
            with open(save_path, 'wb') as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
            
            # 更新保存路径
            with self.conn.cursor() as cursor:
                cursor.execute(
                    "UPDATE xmly_data SET save_path = %s WHERE trackId = %s",
                    (save_path, track['trackId'])
                )
            self.conn.commit()
            logger.info(f"下载成功: {file_name}")
            
        except Exception as e:
            if os.path.exists(save_path):
                os.remove(save_path)
            logger.error(f"下载失败: {str(e)}")
            self.update_download_state(track['trackId'], False)

    def update_download_state(self, track_id, state):
        """更新下载状态"""
        try:
            with self.conn.cursor() as cursor:
                cursor.execute(
                    "UPDATE xmly_data SET download_state = %s WHERE trackId = %s",
                    (state, track_id)
                )
            self.conn.commit()
        except Error as e:
            self.conn.rollback()

# ==================== 主程序 ====================
if __name__ == "__main__":
    logger.info("=== 程序启动 ===")
    
    try:
        with XimalayaCrawler() as crawler:
            # 初始化数据库
            crawler.create_table()
            
            # 爬取专辑数据
            crawler.crawl_album(max_page=10)
            
            # 下载音频文件
            crawler.download_audios()
            
    except Exception as e:
        logger.error(f"主程序异常: {str(e)}")
    finally:
        logger.info("=== 程序结束 ===")