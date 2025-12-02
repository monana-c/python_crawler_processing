# -*- coding: utf-8 -*-
# @Time    : 2025/11/14 11:05
# @Author  : monana_cui
# @File    : weibo_search0.3.py
# @Software: PyCharm
# cython: language_level=3
import random

import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime
import ftfy
from geonamescache import GeonamesCache
import cpca
import pandas as pd
import time
from urllib.parse import parse_qs, unquote, urlencode, quote
import psycopg2
from psycopg2.extras import Json
import configparser
import threading
import logging
import os
import csv
from lxml import html

'''
此版本支持搜索关键词获取文章及评论
'''

def init_logging():
    """初始化日志配置"""
    if not os.path.exists('log'):
        os.makedirs('log')

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(name)s %(levelname)s (%(filename)s:%(lineno)d) - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler('log/weibo_search_crawler.log', encoding='utf-8', mode='a')
        ]
    )
    return logging.getLogger("WeiboSearchCrawler")


logger = init_logging()

import re
from datetime import datetime


def format_datetime(date_string):
    """
    格式化微博日期时间字符串
    支持多种可能的格式：
    - 'Thu Nov 13 17:21:34 +0800 2025' (标准格式)
    - 'Thu Nov 13 17:21:34  2025' (双空格格式)
    - 'Thu Nov 13 17:21:34 2025' (单空格格式)
    - 其他变体
    """
    if not date_string:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        # 清理字符串：移除多余的空格
        cleaned_string = re.sub(r'\s+', ' ', date_string.strip())

        # 尝试多种可能的日期格式
        formats_to_try = [
            "%a %b %d %H:%M:%S %z %Y",  # 标准格式: Thu Nov 13 17:21:34 +0800 2025
            "%a %b %d %H:%M:%S %Y",  # 无时区格式: Thu Nov 13 17:21:34 2025
            "%Y-%m-%d %H:%M:%S",  # 标准格式: 2025-11-13 17:21:34
        ]

        for fmt in formats_to_try:
            try:
                parsed_datetime = datetime.strptime(cleaned_string, fmt)
                formatted_string = parsed_datetime.strftime("%Y-%m-%d %H:%M:%S")
                return formatted_string
            except ValueError:
                continue

        # 如果所有格式都失败，尝试手动解析
        try:
            # 尝试提取日期部分
            match = re.search(r'(\w{3} \w{3} \d{1,2} \d{2}:\d{2}:\d{2})\s+(\d{4})', cleaned_string)
            if match:
                time_part = match.group(1)
                year_part = match.group(2)
                # 构建标准格式
                standard_format = f"{time_part} +0800 {year_part}"
                parsed_datetime = datetime.strptime(standard_format, "%a %b %d %H:%M:%S %z %Y")
                formatted_string = parsed_datetime.strftime("%Y-%m-%d %H:%M:%S")
                return formatted_string
        except Exception:
            pass

        # 如果所有方法都失败，记录警告并返回原始字符串
        logger.warning(f"[format_datetime] 无法解析日期字符串: {date_string}")
        return date_string

    except Exception as e:
        logger.error(f"[format_datetime] 日期格式化异常: {e}, 原始字符串: {date_string}")
        return date_string


class WeiboSearchSpider():
    def __init__(self):
        # 读取配置文件
        self.config = configparser.ConfigParser()
        self.config.read('config.ini', encoding='utf-8')

        # 搜索配置
        self.keywords = self.config.get('search', 'keywords').split(',')
        self.max_pages = self.config.getint('search', 'max_pages', fallback=50)

        # 从配置文件获取cookie文件路径
        cookie_file = self.config.get('weibo', 'cookie_file')
        with open(cookie_file, 'r', encoding='utf-8') as f:
            self.base_cookie_str = f.read().strip()

        # 从基础cookie字符串中提取XSRF-TOKEN
        self.xsrf_token = self._extract_xsrf_token()

        # 评论获取配置
        self.comment_fetch_mode = self.config.get('weibo', 'comment_fetch_mode', fallback='once')
        self.comment_top_n = self.config.getint('weibo', 'comment_top_n', fallback=50)

        # 数据库配置
        self.db_config = {
            "host": self.config.get('database', 'host'),
            "port": self.config.getint('database', 'port'),
            "user": self.config.get('database', 'user'),
            "password": self.config.get('database', 'password'),
            "database": self.config.get('database', 'database')
        }
        self.schema = self.config.get('database', 'schema', fallback='ods')
        self.table_name = self.config.get('database', 'table_name', fallback='weibo_socialmedia_gas')

        # 缓存配置
        self.data_buffer = []
        self.batch_size = 10
        self.buffer_lock = threading.Lock()

        # 初始化数据库连接
        self.init_database()

        # 获取已存在的thirdid集合
        self.existing_mids = self.get_existing_mids()

        logger.info(f"[WeiboSearchSpider.__init__] 加载了 {len(self.keywords)} 个关键词: {self.keywords}")
        logger.info(f"[WeiboSearchSpider.__init__] 最大搜索页数: {self.max_pages}")
        logger.info(f"[WeiboSearchSpider.__init__] 评论获取模式: {self.comment_fetch_mode}, TopN: {self.comment_top_n}")
        logger.info(f"[WeiboSearchSpider.__init__] 数据库中已存在 {len(self.existing_mids)} 条记录")
        logger.info(f"[WeiboSearchSpider.__init__] 提取的XSRF-TOKEN: {self.xsrf_token}")

    def _extract_xsrf_token(self):
        """从基础cookie字符串中提取XSRF-TOKEN"""
        try:
            # 将cookie字符串转换为字典
            cookie_dict = {}
            for cookie in self.base_cookie_str.split('; '):
                if '=' in cookie:
                    key, value = cookie.split('=', 1)
                    cookie_dict[key] = value

            # 获取XSRF-TOKEN
            xsrf_token = cookie_dict.get('XSRF-TOKEN', '')
            logger.info(f"[WeiboSearchSpider._extract_xsrf_token] 成功提取XSRF-TOKEN: {xsrf_token}")
            return xsrf_token
        except Exception as e:
            logger.error(f"[WeiboSearchSpider._extract_xsrf_token] 提取XSRF-TOKEN失败: {e}")
            return ""

    def _build_search_cookie(self, containerid):
        """构建搜索接口的cookie"""
        try:
            # 构建搜索接口的M_WEIBOCN_PARAMS
            # lfid和fid需要双重编码
            lfid_fid_value = containerid  # 已经是编码过的，需要再次编码
            lfid_fid_encoded = quote(lfid_fid_value)

            search_params = {
                "oid": "",  # 搜索接口的oid为空
                "luicode": "10000011",
                "lfid": lfid_fid_encoded,
                "fid": lfid_fid_encoded,
                "uicode": "10000011"
            }

            # 将参数字典转换为字符串并编码
            params_str = "&".join([f"{k}={v}" for k, v in search_params.items()])
            m_weibocn_params = quote(params_str)

            # 构建完整的cookie
            full_cookie = f"{self.base_cookie_str}; M_WEIBOCN_PARAMS={m_weibocn_params}"

            logger.debug(f"[WeiboSearchSpider._build_search_cookie] 构建的搜索cookie: {full_cookie}")
            return full_cookie
        except Exception as e:
            logger.error(f"[WeiboSearchSpider._build_search_cookie] 构建搜索cookie失败: {e}")
            return self.base_cookie_str

    def _build_detail_cookie(self, note_id):
        """构建详情页和评论接口的cookie"""
        try:
            # 构建详情页的M_WEIBOCN_PARAMS
            detail_params = {
                "oid": note_id,
                "luicode": "20000061",
                "lfid": note_id,
                "uicode": "20000061",
                "fid": note_id
            }

            # 将参数字典转换为字符串并编码
            params_str = "&".join([f"{k}={v}" for k, v in detail_params.items()])
            m_weibocn_params = quote(params_str)

            # 构建完整的cookie
            full_cookie = f"{self.base_cookie_str}; M_WEIBOCN_PARAMS={m_weibocn_params}"

            logger.debug(f"[WeiboSearchSpider._build_detail_cookie] 构建的详情页cookie: {full_cookie}")
            return full_cookie
        except Exception as e:
            logger.error(f"[WeiboSearchSpider._build_detail_cookie] 构建详情页cookie失败: {e}")
            return self.base_cookie_str

    def init_database(self):
        """初始化数据库连接"""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            logger.info("[WeiboSearchSpider.init_database] Database connection initialized successfully")
        except Exception as e:
            logger.error(f"[WeiboSearchSpider.init_database] Error initializing database connection: {e}")
            self.conn = None

    def get_existing_mids(self):
        """获取数据库中已存在的所有thirdid"""
        existing_mids = set()
        try:
            if self.conn is None or self.conn.closed:
                self.init_database()

            cursor = self.conn.cursor()
            query = f"SELECT thirdId FROM {self.schema}.{self.table_name}"
            cursor.execute(query)
            results = cursor.fetchall()
            existing_mids = {str(row[0]) for row in results}
            cursor.close()
            logger.info(f"[WeiboSearchSpider.get_existing_mids] 获取到 {len(existing_mids)} 个已存在的thirdid")
        except Exception as e:
            logger.error(f"[WeiboSearchSpider.get_existing_mids] 获取已存在thirdid失败: {e}")
        return existing_mids

    def search_weibo(self, keyword, page=1):
        """
        搜索微博（使用新的接口）
        Args:
            keyword: 搜索关键词
            page: 页码
        Returns:
            包含mid、province、area的字典列表
        """
        url = "https://m.weibo.cn/api/container/getIndex"

        # 构建containerid参数
        containerid = f"100103type=1&q={quote(keyword)}"

        params = {
            "containerid": containerid,
            "page_type": "searchall",
            "page": str(page)
        }

        # 构建搜索接口的请求头
        search_headers = {
            "sec-ch-ua-platform": "\"Windows\"",
            "X-XSRF-TOKEN": self.xsrf_token,
            "Referer": f"https://m.weibo.cn/search?containerid={quote(containerid)}",
            "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "MWeibo-Pwa": "1",
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "cookie": self._build_search_cookie(containerid)
        }

        try:
            logger.info(f"[WeiboSearchSpider.search_weibo] 搜索关键词: {keyword}, 页码: {page}")
            response = requests.get(url, headers=search_headers, params=params, timeout=10)

            if response.status_code == 200:
                data = response.json()

                # 解析响应数据，获取mid列表和地理位置信息
                result_list = []
                cards = data.get("data", {}).get("cards", [])

                for card in cards:
                    card_group = card.get("card_group", [])
                    for card_item in card_group:
                        mblog = card_item.get("mblog", {})
                        if mblog:
                            mid = mblog.get("mid")
                            if mid:
                                result_list.append({
                                    "mid": mid,
                                    "province": mblog.get("status_province", ""),
                                    "area": mblog.get("status_country", "")
                                })

                logger.info(f"[WeiboSearchSpider.search_weibo] 在第 {page} 页找到 {len(result_list)} 个微博")
                return result_list
            else:
                logger.error(f"[WeiboSearchSpider.search_weibo] 搜索请求失败，状态码: {response.status_code}")
                return []

        except Exception as e:
            logger.error(f"[WeiboSearchSpider.search_weibo] 搜索异常: {e}")
            return []

    def get_note_info_details(self, note_id, province="", area=""):
        """
        根据帖子ID获取详情
        Args:
            note_id: 微博ID
            province: 省份信息（从搜索接口获取）
            area: 地区信息（从搜索接口获取）
        """
        url = f"https://m.weibo.cn/detail/{note_id}"
        logger.info(f"[WeiboSearchSpider.get_note_info_details] 获取笔记详情: {url}")

        # 构建详情页请求头
        detail_headers = {
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
            "cache-control": "no-cache",
            "pragma": "no-cache",
            "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "same-origin",
            "sec-fetch-user": "?1",
            "upgrade-insecure-requests": "1",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
            "cookie": self._build_detail_cookie(note_id),
            "referer": f"https://m.weibo.cn/search?containerid=100103type%3D1%26q%3D{quote('测试')}"  # 使用搜索页作为referer
        }

        try:
            response = requests.get(url, headers=detail_headers, timeout=15)
            logger.info(f"[WeiboSearchSpider.get_note_info_details] 响应状态码: {response.status_code}")

            # 检查是否是验证页面
            if "����ͨ��֤" in response.text or "retcode=6102" in response.text:
                logger.warning(f"[WeiboSearchSpider.get_note_info_details] 遇到验证页面，尝试处理重定向")

                # 从响应中提取重定向URL
                redirect_url = self.extract_redirect_url(response.text)
                if redirect_url:
                    logger.info(f"[WeiboSearchSpider.get_note_info_details] 提取到重定向URL: {redirect_url}")
                    response = requests.get(redirect_url, headers=detail_headers, timeout=15)
                    logger.info(f"[WeiboSearchSpider.get_note_info_details] 重定向后响应状态码: {response.status_code}")

        except Exception as e:
            logger.error(f"[WeiboSearchSpider.get_note_info_details] 请求异常: {e}")
            response = None

        # 无论评论获取是否成功，都继续处理
        try:
            comments = self.get_note_comments(note_id)
        except Exception as e:
            logger.warning(f"[WeiboSearchSpider.get_note_info_details] 评论获取失败，但继续处理: {e}")
            comments = {"data": [], "max_id": -1, "fetch_mode": "error"}

        if response and response.status_code == 200:
            # 检查是否还是验证页面
            if "����ͨ��֤" in response.text or "retcode=6102" in response.text:
                logger.error(f"[WeiboSearchSpider.get_note_info_details] 仍然遇到验证页面，无法获取详情")
                return self._get_fallback_note_info(note_id, province, area, comments, url)

            try:
                response_text = response.text
                # 尝试多种可能的render_data模式
                match = re.search(r'var \$render_data = (\[.*?\])\[0\]', response_text, re.DOTALL)
                if not match:
                    # 尝试其他可能的模式
                    match = re.search(r'var \$render_data = (\[.*?\])', response_text, re.DOTALL)
                if not match:
                    match = re.search(r'var \$render_data = (\{.*?\})', response_text, re.DOTALL)

                if match:
                    render_data_json = match.group(1)
                    render_data_dict = json.loads(render_data_json)

                    # 处理不同的数据结构
                    if isinstance(render_data_dict, list):
                        note_detail = render_data_dict[0].get("status") if render_data_dict else {}
                    else:
                        note_detail = render_data_dict.get("status", {})

                    note_item = {
                        "mblog": note_detail
                    }
                    if comments:
                        note_item.update({"comments": comments})
                    else:
                        note_item.update({"comments": {}})
                    note_item.update({"link": url})

                    # 添加从搜索接口获取的地理位置信息
                    note_item["province"] = province
                    note_item["area"] = area

                    logger.info("[WeiboSearchSpider.get_note_info_details] 笔记详情获取成功")
                    return note_item
                else:
                    logger.warning("[WeiboSearchSpider.get_note_info_details] 未找到render_data，使用基础数据")
                    return self._get_fallback_note_info(note_id, province, area, comments, url)

            except Exception as e:
                logger.error(f"[WeiboSearchSpider.get_note_info_details] 解析笔记详情异常: {e}")
                return self._get_fallback_note_info(note_id, province, area, comments, url)
        else:
            logger.warning(f"[WeiboSearchSpider.get_note_info_details] 获取笔记详情失败")
            return self._get_fallback_note_info(note_id, province, area, comments, url)

    def extract_redirect_url(self, html_content):
        """从验证页面中提取重定向URL"""
        try:
            # 从meta标签提取
            meta_match = re.search(r'<meta http-equiv="refresh" content="0; url=([^"]+)"', html_content)
            if meta_match:
                return meta_match.group(1)

            # 从JavaScript提取
            js_match = re.search(r'location\.replace\("([^"]+)"\)', html_content)
            if js_match:
                return js_match.group(1)

            return None
        except Exception as e:
            logger.error(f"[WeiboSearchSpider.extract_redirect_url] 提取重定向URL失败: {e}")
            return None

    def _get_fallback_note_info(self, note_id, province, area, comments, link):
        """获取基础信息（失败时使用）"""
        return {
            "mblog": {
                "id": note_id,
                "text": "详情获取失败",
                "created_at": datetime.now().strftime("%a %b %d %H:%M:%S %z %Y"),
                "user": {
                    "screen_name": "未知用户",
                    "profile_image_url": "",
                    "followers_count": "0"
                },
                "reposts_count": 0,
                "comments_count": 0,
                "attitudes_count": 0
            },
            "comments": comments,
            "link": link,
            "province": province,
            "area": area
        }

    def get_note_comments(self, mid_id, max_id=-1):
        """获取评论"""
        api_prefix = "/comments/hotflow"
        url = "https://m.weibo.cn" + api_prefix

        logger.info(f"[WeiboSearchSpider.get_note_comments] 使用模式 '{self.comment_fetch_mode}' 获取评论")

        # 构建评论接口请求头
        comment_headers = {
            "accept": "application/json, text/plain, */*",
            "accept-language": "zh-CN,zh;q=0.9",
            "referer": f"https://m.weibo.cn/detail/{mid_id}",
            "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-origin",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
            "cookie": self._build_detail_cookie(mid_id)
        }

        try:
            if self.comment_fetch_mode == 'once':
                return self._fetch_comments_once(mid_id, url, comment_headers)
            elif self.comment_fetch_mode == 'top_n':
                return self._fetch_comments_top_n(mid_id, url, self.comment_top_n, comment_headers)
            elif self.comment_fetch_mode == 'all':
                return self._fetch_comments_all(mid_id, url, comment_headers)
            else:
                logger.error(f"[WeiboSearchSpider.get_note_comments] 未知的评论获取模式: {self.comment_fetch_mode}")
                return {"data": [], "max_id": -1, "fetch_mode": self.comment_fetch_mode}
        except Exception as e:
            logger.error(f"[WeiboSearchSpider.get_note_comments] 获取评论过程中发生异常: {e}")
            return {"data": [], "max_id": -1, "fetch_mode": "error"}

    def _fetch_comments_once(self, mid_id, url, headers):
        """模式1: 只获取一次评论（第一页）"""
        params = {
            "id": mid_id,
            "mid": mid_id,
            "max_id_type": 0,
        }

        request_url = f"{url}?{urlencode(params)}"
        logger.info(f"[WeiboSearchSpider._fetch_comments_once] 获取评论URL: {request_url}")

        response = requests.get(request_url, headers=headers, timeout=10)
        if response and response.status_code == 200:
            try:
                # 尝试解析JSON，如果失败则返回空评论
                response_data = response.json()
                data = response_data.get("data", {})
                comments = data.get("data", [])
                max_id = data.get("max_id", -1)

                logger.info(f"[WeiboSearchSpider._fetch_comments_once] 获取到 {len(comments)} 条评论")
                return {
                    "data": comments,
                    "max_id": max_id,
                    "fetch_mode": "once"
                }
            except json.JSONDecodeError as e:
                logger.warning(f"[WeiboSearchSpider._fetch_comments_once] 评论JSON解析失败，返回空评论: {e}")
                return {"data": [], "max_id": -1, "fetch_mode": "once"}
            except Exception as e:
                logger.error(f"[WeiboSearchSpider._fetch_comments_once] 解析评论异常: {e}")
                return {"data": [], "max_id": -1, "fetch_mode": "once"}
        else:
            logger.warning(
                f"[WeiboSearchSpider._fetch_comments_once] 获取评论失败，状态码: {getattr(response, 'status_code', '无响应')}")
            return {"data": [], "max_id": -1, "fetch_mode": "once"}

    def _fetch_comments_top_n(self, mid_id, url, top_n, headers):
        """模式2: 获取前n条评论"""
        all_comments = []
        current_max_id = -1
        page_count = 0
        max_pages = 20

        while len(all_comments) < top_n and page_count < max_pages:
            params = {
                "id": mid_id,
                "mid": mid_id,
                "max_id_type": 0,
            }

            if current_max_id > 0:
                params.update({"max_id": current_max_id})

            request_url = f"{url}?{urlencode(params)}"
            logger.info(f"[WeiboSearchSpider._fetch_comments_top_n] 获取评论URL: {request_url}")

            response = requests.get(request_url, headers=headers, timeout=10)
            if response and response.status_code == 200:
                try:
                    response_data = response.json()
                    data = response_data.get("data", {})
                    current_page_comments = data.get("data", [])

                    if current_page_comments:
                        remaining = top_n - len(all_comments)
                        if len(current_page_comments) <= remaining:
                            all_comments.extend(current_page_comments)
                        else:
                            all_comments.extend(current_page_comments[:remaining])

                        logger.info(
                            f"[WeiboSearchSpider._fetch_comments_top_n] 获取到 {len(current_page_comments)} 条评论，累计 {len(all_comments)} 条")

                    next_max_id = data.get("max_id")

                    if (next_max_id and next_max_id > 0 and
                            current_page_comments and len(all_comments) < top_n):
                        current_max_id = next_max_id
                        page_count += 1
                        time.sleep(1)
                    else:
                        break

                except json.JSONDecodeError as e:
                    logger.warning(f"[WeiboSearchSpider._fetch_comments_top_n] 评论JSON解析失败，停止获取: {e}")
                    break
                except Exception as e:
                    logger.error(f"[WeiboSearchSpider._fetch_comments_top_n] 解析评论异常: {e}")
                    break
            else:
                logger.warning(
                    f"[WeiboSearchSpider._fetch_comments_top_n] 获取评论失败，状态码: {getattr(response, 'status_code', '无响应')}")
                break

        logger.info(f"[WeiboSearchSpider._fetch_comments_top_n] 评论获取完成，共获取 {len(all_comments)} 条评论")
        return {
            "data": all_comments,
            "max_id": current_max_id,
            "fetch_mode": f"top_n_{top_n}",
            "target_count": top_n,
            "actual_count": len(all_comments)
        }

    def _fetch_comments_all(self, mid_id, url, headers):
        """模式3: 获取全部评论（有限制）"""
        all_comments = []
        current_max_id = -1
        page_count = 0
        max_pages = 50
        max_comments = 2000

        while page_count < max_pages and len(all_comments) < max_comments:
            params = {
                "id": mid_id,
                "mid": mid_id,
                "max_id_type": 0,
            }

            if current_max_id > 0:
                params.update({"max_id": current_max_id})

            request_url = f"{url}?{urlencode(params)}"
            logger.info(f"[WeiboSearchSpider._fetch_comments_all] 获取评论URL: {request_url}")

            response = requests.get(request_url, headers=headers, timeout=10)
            if response and response.status_code == 200:
                try:
                    response_data = response.json()
                    data = response_data.get("data", {})
                    current_page_comments = data.get("data", [])

                    if current_page_comments:
                        all_comments.extend(current_page_comments)
                        logger.info(
                            f"[WeiboSearchSpider._fetch_comments_all] 获取到 {len(current_page_comments)} 条评论，累计 {len(all_comments)} 条")

                    next_max_id = data.get("max_id")

                    if (next_max_id and next_max_id > 0 and
                            current_page_comments and len(all_comments) < max_comments):
                        current_max_id = next_max_id
                        page_count += 1
                        time.sleep(1)
                    else:
                        break

                except json.JSONDecodeError as e:
                    logger.warning(f"[WeiboSearchSpider._fetch_comments_all] 评论JSON解析失败，停止获取: {e}")
                    break
                except Exception as e:
                    logger.error(f"[WeiboSearchSpider._fetch_comments_all] 解析评论异常: {e}")
                    break
            else:
                logger.warning(
                    f"[WeiboSearchSpider._fetch_comments_all] 获取评论失败，状态码: {getattr(response, 'status_code', '无响应')}")
                break

        truncated = len(all_comments) >= max_comments
        if truncated:
            logger.warning(f"[WeiboSearchSpider._fetch_comments_all] 评论数量达到限制 {max_comments} 条，已截断")
            all_comments = all_comments[:max_comments]

        logger.info(f"[WeiboSearchSpider._fetch_comments_all] 评论获取完成，共获取 {len(all_comments)} 条评论")
        return {
            "data": all_comments,
            "max_id": current_max_id,
            "fetch_mode": "all",
            "truncated": truncated,
            "max_comments_limit": max_comments
        }

    def get_data_model(self, data, keyword):
        """构建数据模型"""
        if not data:
            logger.error("❌ 数据为空，跳过")
            return None

        mblog = data.get("mblog")
        if not mblog:
            logger.error("❌ mblog数据为空")
            return None

        user_info = mblog.get("user", {})
        note_id = mblog.get("id")
        content_text = mblog.get("text", "")
        clean_text = re.sub(r"<.*?>", "", content_text) if content_text else ""
        note_link = data.get("link", "")
        comments_data = data.get("comments", {})
        comments_list = comments_data.get("data", [])

        # 从搜索接口获取的地理位置信息
        province = data.get("province", "")
        area = data.get("area", "")

        # 粉丝数转换函数
        def fanscount(s):
            if not s:
                return 0
            try:
                if isinstance(s, str):
                    if s[-1] == "亿":
                        return int(float(s[:-1]) * 100000000)
                    elif s[-1] == "万":
                        return int(float(s[:-1]) * 10000)
                    else:
                        return int(s)
                else:
                    return int(s)
            except:
                return 0

        # 构建mark字段
        mark_data = {
            'sharecount': mblog.get("reposts_count", 0),
            'commentcount': mblog.get("comments_count", 0),
            'likecount': mblog.get("attitudes_count", 0),
            'favoritecount': mblog.get("favoritecount", 0),
            'fanscount': fanscount(user_info.get("followers_count", "0")),
            'comments_fetch_mode': comments_data.get("fetch_mode", "unknown"),
            'comments_actual_count': len(comments_list),
        }

        # 添加特定模式的额外信息
        if comments_data.get("truncated"):
            mark_data['comments_truncated'] = True
            mark_data['comments_max_limit'] = comments_data.get("max_comments_limit")
        if comments_data.get("target_count"):
            mark_data['comments_target_count'] = comments_data.get("target_count")

        save_content_item = {
            "thirdId": note_id,
            "websiteName": "微博",
            "channelName": "石油",
            "sourceType": "社交平台",
            "newsType": keyword,  # 使用关键词作为newsType
            "contentType": "other",
            "title": mblog.get("status_title", ""),
            "subTitle": "",
            "desc": "",
            "keywords": keyword,  # 关键词也放入keywords字段
            "content": clean_text,
            "publishedTime": format_datetime(
                mblog.get("created_at", datetime.now().strftime("%a %b %d %H:%M:%S %z %Y"))),
            "link": note_link,
            "avatar": user_info.get("profile_image_url", ""),
            "author": user_info.get("screen_name", "未知用户"),
            "province": province,  # 使用从搜索接口获取的省份信息
            "area": area,  # 使用从搜索接口获取的地区信息
            "mark": mark_data,
            "commentList": [
                {
                    "area": comment.get("source", "").replace("来自", ""),
                    "avatar": comment.get("user", {}).get("profile_image_url", ""),
                    "author": comment.get("user", {}).get("screen_name", ""),
                    "content": re.sub(r"<.*?>", "", comment.get("text", "")),
                    "mark": {
                        "sharecount": 0,
                        "commentcount": len(comment.get("comments", [])) if isinstance(comment.get("comments", []),
                                                                                       list) else 0,
                        "likecount": comment.get("like_count", 0),
                        "favoritecount": comment.get("favoritecount", 0),
                        "fanscount": fanscount(comment.get("user", {}).get("followers_count", "0"))
                    }
                } for comment in comments_list
            ]
        }

        logger.info(
            f"[WeiboSearchSpider.get_data_model] 生成数据模型 for content_id: {note_id}, 关键词: {keyword}, 评论数: {len(comments_list)}")
        return save_content_item

    def batch_save_to_database(self, data_list):
        """批量保存数据到数据库"""
        if not data_list:
            logger.info("[WeiboSearchSpider.batch_save_to_database] 数据列表为空，跳过保存")
            return True

        try:
            if self.conn is None or self.conn.closed:
                logger.error("[WeiboSearchSpider.batch_save_to_database] 数据库连接无效")
                return False

            cursor = self.conn.cursor()
            logger.info(f"[WeiboSearchSpider.batch_save_to_database] 开始准备插入 {len(data_list)} 条数据")

            insert_sql = f"""
            INSERT INTO {self.schema}.{self.table_name} (
                thirdId, websiteName, channelName, sourceType, newsType, contentType,
                title, subTitle, "desc", keywords, content, publishedTime, link,
                avatar, author, province, area, mark, commentList
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (thirdId) 
            DO UPDATE SET
                title = EXCLUDED.title,
                subTitle = EXCLUDED.subTitle,
                "desc" = EXCLUDED."desc",
                keywords = EXCLUDED.keywords,
                content = EXCLUDED.content,
                publishedTime = EXCLUDED.publishedTime,
                link = EXCLUDED.link,
                avatar = EXCLUDED.avatar,
                author = EXCLUDED.author,
                province = EXCLUDED.province,
                area = EXCLUDED.area,
                mark = EXCLUDED.mark,
                commentList = EXCLUDED.commentList
            """

            values = []
            for i, data in enumerate(data_list):
                values.append((
                    data.get('thirdId'),
                    data.get('websiteName'),
                    data.get('channelName'),
                    data.get('sourceType'),
                    data.get('newsType'),
                    data.get('contentType'),
                    data.get('title'),
                    data.get('subTitle'),
                    data.get('desc'),
                    data.get('keywords'),
                    data.get('content'),
                    data.get('publishedTime'),
                    data.get('link'),
                    data.get('avatar'),
                    data.get('author'),
                    data.get('province'),
                    data.get('area'),
                    Json(data.get('mark', {})),
                    Json(data.get('commentList', []))
                ))
                if i < 3:
                    logger.info(
                        f"[WeiboSearchSpider.batch_save_to_database] 准备插入第{i + 1}条数据: {data.get('thirdId')}")

            logger.info("[WeiboSearchSpider.batch_save_to_database] 开始执行批量插入")
            cursor.executemany(insert_sql, values)
            logger.info("[WeiboSearchSpider.batch_save_to_database] 批量插入执行完成，开始提交事务")
            self.conn.commit()
            cursor.close()
            logger.info("[WeiboSearchSpider.batch_save_to_database] 事务提交完成")

            logger.info(
                f"[WeiboSearchSpider.batch_save_to_database] Successfully batch saved {len(data_list)} records to database")
            return True

        except Exception as e:
            logger.error(f"[WeiboSearchSpider.batch_save_to_database] Batch save to database error: {e}")
            import traceback
            logger.error(f"[WeiboSearchSpider.batch_save_to_database] 详细错误信息: {traceback.format_exc()}")

            if self.conn:
                self.conn.rollback()
                logger.info("[WeiboSearchSpider.batch_save_to_database] 事务已回滚")
            return False

    def add_to_buffer(self, data):
        """添加数据到缓存"""
        should_flush = False

        with self.buffer_lock:
            self.data_buffer.append(data)
            logger.info(
                f"[WeiboSearchSpider.add_to_buffer] Added content {data.get('thirdId')} to buffer, buffer size: {len(self.data_buffer)}")

            if len(self.data_buffer) >= self.batch_size:
                should_flush = True

        if should_flush:
            self.flush_buffer()

    def flush_buffer(self):
        """将缓存中的数据写入数据库"""
        with self.buffer_lock:
            if not self.data_buffer:
                logger.info("[WeiboSearchSpider.flush_buffer] Buffer is empty, nothing to flush")
                return

            buffer_size = len(self.data_buffer)
            logger.info(f"[WeiboSearchSpider.flush_buffer] Starting to flush {buffer_size} records to database")

            try:
                data_to_save = self.data_buffer.copy()
                self.data_buffer.clear()
            except Exception as e:
                logger.error(f"[WeiboSearchSpider.flush_buffer] Error during buffer operations: {e}")
                return

        try:
            logger.info(f"[WeiboSearchSpider.flush_buffer] 准备保存的数据条数: {len(data_to_save)}")

            if self.conn is None or self.conn.closed:
                logger.error("[WeiboSearchSpider.flush_buffer] 数据库连接已关闭或无效，重新初始化")
                self.init_database()
                if self.conn is None:
                    logger.error("[WeiboSearchSpider.flush_buffer] 数据库连接初始化失败，无法保存数据")
                    return

            success = self.batch_save_to_database(data_to_save)

            if success:
                logger.info(f"[WeiboSearchSpider.flush_buffer] Successfully flushed {buffer_size} records")
            else:
                logger.error(f"[WeiboSearchSpider.flush_buffer] Failed to flush {buffer_size} records")

        except Exception as e:
            logger.error(f"[WeiboSearchSpider.flush_buffer] Error during database operations: {e}")
            import traceback
            logger.error(f"[WeiboSearchSpider.flush_buffer] 详细错误信息: {traceback.format_exc()}")


def main():
    logger.info(f"[main] 开始微博搜索爬虫程序")

    spider = WeiboSearchSpider()

    try:
        for keyword in spider.keywords:
            keyword = keyword.strip()
            if not keyword:
                continue

            logger.info(f"\n{'=' * 60}")
            logger.info(f"[main] 处理关键词: {keyword}")
            logger.info(f"{'=' * 60}")

            # 遍历每一页
            for page in range(1, spider.max_pages + 1):
                logger.info(f"[main] 搜索关键词 '{keyword}' 第 {page} 页")

                # 搜索获取mid列表（包含地理位置信息）
                weibo_list = spider.search_weibo(keyword, page)

                if not weibo_list:
                    logger.info(f"[main] 第 {page} 页没有找到数据，可能已到最后一页")
                    break

                # 处理每个微博
                new_mid_count = 0
                for weibo in weibo_list:
                    mid = weibo["mid"]
                    province = weibo["province"]
                    area = weibo["area"]

                    # 跳过已存在的mid
                    if mid in spider.existing_mids:
                        logger.info(f"[main] 跳过已存在的mid: {mid}")
                        continue

                    logger.info(f"[main] 处理新mid: {mid}")
                    new_mid_count += 1

                    # 获取笔记详情，传入地理位置信息
                    note_details = spider.get_note_info_details(mid, province, area)
                    if note_details:
                        data = spider.get_data_model(note_details, keyword)
                        if data:
                            spider.add_to_buffer(data)
                            # 添加到已存在集合，避免重复处理
                            spider.existing_mids.add(mid)
                    else:
                        logger.warning(f"[main] 无法获取mid {mid} 的详情，跳过")

                    # 添加随机延迟（1.5-10.5秒）
                    delay = random.uniform(1.5, 10.5)
                    logger.info(f"[main] 等待 {delay:.2f} 秒后继续")
                    time.sleep(delay)

                logger.info(f"[main] 第 {page} 页处理完成，新增 {new_mid_count} 条记录")

                # 页间延迟
                time.sleep(random.randint(1, 10))

            logger.info(f"[main] 关键词 '{keyword}' 处理完成")

        # 最终刷新确保所有数据都写入
        spider.flush_buffer()

    except Exception as e:
        logger.error(f"[main] 程序运行异常: {e}")
        import traceback
        logger.error(f"[main] 详细错误信息: {traceback.format_exc()}")

    finally:
        # 关闭数据库连接
        if spider.conn:
            spider.conn.close()
            logger.info("[main] 数据库连接已关闭")

    logger.info("[main] 微博搜索爬虫程序执行完成")


if __name__ == "__main__":
    main()