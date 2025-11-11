# -*- coding: utf-8 -*-

import sys
import os
from typing import Dict, List, Optional, Union, Any
import execjs
import pickle
import requests
import json
import random
from urllib.parse import urlencode, parse_qs, urlparse
import time
from bs4 import BeautifulSoup
from datetime import datetime
from requests.utils import cookiejar_from_dict, dict_from_cookiejar
import psycopg2
from psycopg2.extras import Json
from psycopg2 import pool
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import configparser

curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
rootPath = os.path.split(rootPath)[0]
sys.path.insert(0, os.path.split(rootPath)[0])
from app.util.util import logger
from tenacity import retry, stop_after_attempt, wait_fixed

'''
    本版本添加“跳过已爬取关键词”功能，加了多线程爬取，连续空页跳过机制并记录关键词完成状态到json文件中
    数据缓存在列表后批量插入功能，另外所有配置信息都在config.ini中更改
'''


ZHIHU_SGIN_JS = None


def sign(url: str, cookies: str) -> Dict:
    """
    zhihu sign algorithm
    Args:
        url: request url with query string
        cookies: request cookies with d_c0 key

    Returns:

    """
    global ZHIHU_SGIN_JS
    if not ZHIHU_SGIN_JS:
        # 从配置文件中读取js文件路径
        config = configparser.ConfigParser()
        config.read('config.ini', encoding='utf-8')
        js_file = config.get('crawler', 'js_file', fallback='libs/zhihu.js')

        with open(js_file, mode="r", encoding="utf-8") as f:
            ZHIHU_SGIN_JS = execjs.compile(f.read())

    return ZHIHU_SGIN_JS.call("get_sign", url, cookies)


def convert_cookies(cookies):
    if not cookies:
        return ""
    cookies_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
    return cookies_str


class ZhihuCrawler:
    def __init__(self, config_file='config.ini'):
        # 读取配置文件
        self.config = configparser.ConfigParser()
        self.config.read(config_file, encoding='utf-8')

        self.timeout = 10
        self.index_url = "https://www.zhihu.com"
        self.user_agent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
        self.headers = {
            "Host": "www.zhihu.com",
            "Referer": "https://www.zhihu.com/",
            'User-Agent': self.user_agent,
        }
        self.payload = {}
        self.session = requests.session()

        # 爬取状态配置
        self.skip_completed_keywords = self.config.getboolean('crawler', 'skip_completed_keywords', fallback=True)
        self.crawl_status_file = "zhihu_crawl_status.json"
        self.crawl_status = self.load_crawl_status()

        # 数据库配置
        self.db_config = {
            "host": self.config.get('database', 'host'),
            "port": self.config.getint('database', 'port'),
            "user": self.config.get('database', 'user'),
            "password": self.config.get('database', 'password'),
            "database": self.config.get('database', 'database')
        }
        self.schema = self.config.get('database', 'schema', fallback='ods')
        self.table_name = self.config.get('database', 'table_name', fallback='zhihu_socialmedia_gas')

        # 缓存配置
        self.data_buffer = []
        self.batch_size = self.config.getint('crawler', 'batch_size', fallback=100)
        self.buffer_lock = threading.Lock()

        # 线程池配置
        self.thread_pool_size = self.config.getint('crawler', 'thread_pool_size', fallback=10)

        # 初始化数据库连接池
        self.init_connection_pool()

        # 创建数据表
        # self.create_table()

        # 检查cookie文件
        cookie_file = self.config.get('crawler', 'cookie_file', fallback='cookies.pkl')
        if self.check_cookie_file(cookie_file):
            cookies = self.load_cookies(cookie_file)
            cookiejar = cookiejar_from_dict(cookies)
            self.session.cookies = cookiejar
            self.session.post(self.index_url, headers=self.headers, data=self.payload)
            self.cookie_dict = dict_from_cookiejar(self.session.cookies)
            self.cookie_str = convert_cookies(self.cookie_dict)
        else:
            logger.error(f"[ZhihuCrawler.cookies] {cookie_file} not found! ")
            exit(1)

    def load_crawl_status(self):
        """加载爬取状态"""
        if os.path.exists(self.crawl_status_file):
            try:
                with open(self.crawl_status_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"[ZhihuCrawler.load_crawl_status] Error loading crawl status: {e}")
        return {}

    def save_crawl_status(self):
        """保存爬取状态"""
        try:
            with open(self.crawl_status_file, 'w', encoding='utf-8') as f:
                json.dump(self.crawl_status, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"[ZhihuCrawler.save_crawl_status] Error saving crawl status: {e}")

    def update_keyword_status(self, keyword, current_page, completed=False):
        """更新关键词爬取状态"""
        if keyword not in self.crawl_status:
            self.crawl_status[keyword] = {}

        self.crawl_status[keyword]['current_page'] = current_page
        self.crawl_status[keyword]['completed'] = completed
        self.crawl_status[keyword]['last_updated'] = datetime.now().isoformat()

        self.save_crawl_status()

    def init_connection_pool(self):
        """初始化数据库连接池"""
        try:
            self.connection_pool = psycopg2.pool.SimpleConnectionPool(
                1, 20,  # 最小1个连接，最大20个连接
                host=self.db_config["host"],
                port=self.db_config["port"],
                user=self.db_config["user"],
                password=self.db_config["password"],
                database=self.db_config["database"]
            )
            logger.info("[ZhihuCrawler.init_connection_pool] Database connection pool initialized successfully")
        except Exception as e:
            logger.error(f"[ZhihuCrawler.init_connection_pool] Error initializing connection pool: {e}")
            # 回退到普通连接
            self.connection_pool = None

    def get_connection(self):
        """从连接池获取连接"""
        if self.connection_pool:
            return self.connection_pool.getconn()
        else:
            return psycopg2.connect(**self.db_config)

    def return_connection(self, conn):
        """将连接返回连接池"""
        if self.connection_pool:
            self.connection_pool.putconn(conn)

    # def create_table(self):
    #     """
    #     创建数据表
    #     """
    #     try:
    #         conn = self.get_connection()
    #         cursor = conn.cursor()
    #
    #         create_table_sql = f"""
    #         CREATE TABLE IF NOT EXISTS {self.schema}.{self.table_name} (
    #             id SERIAL PRIMARY KEY,
    #             content_type VARCHAR(50),
    #             content_id VARCHAR(100) NOT NULL,
    #             content_title TEXT,
    #             content_excerpt TEXT,
    #             question_id VARCHAR(100),
    #             content TEXT,
    #             author_id VARCHAR(100),
    #             author_name VARCHAR(200),
    #             author_fanscount INTEGER DEFAULT 0,
    #             comment_count INTEGER DEFAULT 0,
    #             like_count INTEGER DEFAULT 0,
    #             content_create TIMESTAMP,
    #             content_update TIMESTAMP,
    #             content_visits INTEGER DEFAULT 0,
    #             comment_list JSONB,
    #             collection_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #             keyword VARCHAR(200),
    #             created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    #             UNIQUE(content_id, keyword)
    #         );
    #
    #         -- 创建索引以提高查询性能
    #         CREATE INDEX IF NOT EXISTS idx_zhihu_content_id ON {self.schema}.{self.table_name}(content_id);
    #         CREATE INDEX IF NOT EXISTS idx_zhihu_keyword ON {self.schema}.{self.table_name}(keyword);
    #         CREATE INDEX IF NOT EXISTS idx_zhihu_content_type ON {self.schema}.{self.table_name}(content_type);
    #         CREATE INDEX IF NOT EXISTS idx_zhihu_author_id ON {self.schema}.{self.table_name}(author_id);
    #         CREATE INDEX IF NOT EXISTS idx_zhihu_collection_time ON {self.schema}.{self.table_name}(collection_time);
    #         """
    #
    #         cursor.execute(create_table_sql)
    #         conn.commit()
    #         cursor.close()
    #         self.return_connection(conn)
    #         logger.info("[ZhihuCrawler.create_table] Table created or already exists")
    #
    #     except Exception as e:
    #         logger.error(f"[ZhihuCrawler.create_table] Create table error: {e}")

    def batch_check_content_exists(self, content_ids: List[str], keyword: str) -> Dict[str, bool]:
        """
        批量检查content_id是否已存在于数据库中
        Args:
            content_ids: 内容ID列表
            keyword: 关键词

        Returns:
            字典，key为content_id，value为是否存在
        """
        if not content_ids:
            return {}

        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            # 构建IN查询，使用元组避免SQL注入
            placeholders = ','.join(['%s'] * len(content_ids))
            query_sql = f"""
            SELECT content_id FROM {self.schema}.{self.table_name} 
            WHERE content_id IN ({placeholders}) AND keyword = %s
            """

            cursor.execute(query_sql, content_ids + [keyword])
            existing_ids = {row[0] for row in cursor.fetchall()}

            cursor.close()
            self.return_connection(conn)

            # 构建结果字典
            result = {content_id: content_id in existing_ids for content_id in content_ids}
            logger.info(
                f"[ZhihuCrawler.batch_check_content_exists] Checked {len(content_ids)} content_ids, {len(existing_ids)} already exist")
            return result

        except Exception as e:
            logger.error(f"[ZhihuCrawler.batch_check_content_exists] Batch check content exists error: {e}")
            # 如果批量检查失败，回退到逐个检查
            result = {}
            for content_id in content_ids:
                result[content_id] = self.check_content_exists(content_id, keyword)
            return result

    def check_content_exists(self, content_id: str, keyword: str) -> bool:
        """
        检查单个content_id是否已存在于数据库中
        Args:
            content_id: 内容ID
            keyword: 关键词

        Returns:
            bool: 如果存在返回True，否则返回False
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            query_sql = f"""
            SELECT 1 FROM {self.schema}.{self.table_name} 
            WHERE content_id = %s AND keyword = %s 
            LIMIT 1
            """

            cursor.execute(query_sql, (content_id, keyword))
            exists = cursor.fetchone() is not None

            cursor.close()
            self.return_connection(conn)

            return exists

        except Exception as e:
            logger.error(f"[ZhihuCrawler.check_content_exists] Check content exists error: {e}")
            return False

    def _pre_headers(self, url: str) -> Dict:
        """
        请求头参数签名
        Args:
            url:  请求的URL需要包含请求的参数
        Returns:

        """
        self.headers = {
            'accept': '*/*',
            'accept-language': 'zh-CN,zh;q=0.9',
            'cookie': self.cookie_str,
            'priority': 'u=1, i',
            'referer': 'https://www.zhihu.com/search?q=python&time_interval=a_year&type=content',
            'user-agent': self.user_agent,
            'x-api-version': '3.0.91',
            'x-app-za': 'OS=Web',
            'x-requested-with': 'fetch',
            'x-zse-93': '101_3_3.0',
        }
        d_c0 = self.cookie_dict.get("d_c0")
        if not d_c0:
            raise Exception("d_c0 not found in cookies")
        sign_res = sign(url, self.headers["cookie"])
        headers = self.headers.copy()
        headers['x-zst-81'] = sign_res["x-zst-81"]
        headers['x-zse-96'] = sign_res["x-zse-96"]
        return headers

    def get(self, uri: str, params=None, **kwargs):
        """
        GET请求，对请求头签名
        Args:
            uri: 请求路由
            params: 请求参数

        Returns:

        """
        final_uri = uri
        if isinstance(params, dict):
            final_uri += '?' + urlencode(params)
        headers = self._pre_headers(final_uri)
        return self.request(method="GET", url=self.index_url + final_uri, headers=headers, **kwargs)

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
    def request(self, method, url, **kwargs):
        """
        封装request的公共请求方法，对请求响应做一些处理
        Args:
            method: 请求方法
            url: 请求的URL
            **kwargs: 其他请求参数，例如请求头、请求体等

        Returns:

        """
        # return response.text
        return_response = kwargs.pop('response', None)
        response = requests.request(
            method, url, timeout=self.timeout,
            **kwargs
        )

        if response.status_code != 200:
            logger.error(f"[ZhihuCrawler.request] Requset Url: {url}, Request error: {response.text}")
            if response.status_code == 403:
                raise requests.exceptions.RequestException(response.text)
            elif response.status_code == 404:  # 如果一个content没有评论也是404
                return {}
            elif response.status_code == 414:  # URI Too Long
                logger.error(f"[ZhihuCrawler.request] URI Too Long, skipping this request")
                return {}

            raise requests.exceptions.RequestException(response.text)

        if return_response:
            return response.text
        try:
            data: Dict = response.json()
            if data.get("error"):
                logger.error(f"[ZhihuCrawler.request] Request error: {data}")
                raise requests.exceptions.RequestException(data.get("error", {}).get("message"))
            return data
        except requests.exceptions.JSONDecodeError:
            logger.error(f"[ZhihuCrawler.request] Request error: {response.text}")
            raise requests.exceptions.RequestException(response.text)

    def pong(self):
        """
                用于检查登录态是否失效了
                Returns:

                """
        logger.info("[ZhihuCrawler.pong] Begin to pong zhihu...")
        ping_flag = False
        try:
            res = self.get_current_user_info()
            if res.get("uid") and res.get("name"):
                ping_flag = True
                logger.info("[ZhihuCrawler.pong] Ping zhihu successfully")
            else:
                logger.error(f"[ZhihuCrawler.pong] Ping zhihu failed, response data: {res}")
        except Exception as e:
            logger.error(f"[ZhihuCrawler.pong] Ping zhihu failed: {e}, and try to login again...")
            ping_flag = False
        return ping_flag

    def update_cookies(self):
        """
        API客户端提供的更新cookies方法，一般情况下登录成功后后会调用此方法
        Args:
            self.session: 浏览器上下文对象

        Returns:

        """
        self.cookie_dict = dict_from_cookiejar(self.session.cookies)
        self.cookie_str = convert_cookies(self.cookie_dict)
        self.headers["cookie"] = self.cookie_str

    def get_note_by_keyword(
            self, keyword: str,
            page: int = 1,
            page_size: int = 20,
            sort: str = "created_time",
            note_type: str = "",
            search_time: str = ""
    ):
        """
        根据关键词搜索
        Args:
            keyword: 关键词
            page: 第几页
            page_size: 分页size
            sort: 排序
            note_type: 搜索结果类型
            search_time: 搜索多久时间的结果

        Returns:

        """
        uri = "/api/v4/search_v3"
        params = {
            "gk_version": "gz-gaokao",
            "t": "general",
            "q": keyword,
            "correction": 1,
            "offset": (page - 1) * page_size,
            "limit": page_size,
            "filter_fields": "",
            "lc_idx": (page - 1) * page_size,
            "show_all_topics": 0,
            "search_source": "Filter",
            "time_interval": search_time,
            "sort": sort,
            "vertical": note_type,
        }
        search_res = self.get(uri, params)
        # logger.info(f"[ZhiHuClient.get_note_by_keyword] Search result: {search_res}")
        if not search_res:
            return []
        search_result = search_res.get("data", [])
        search_result = [s_item for s_item in search_result if s_item.get("type") in ['search_result', 'zvideo']]
        return search_result

    def get_root_comments_v5(self, content_id: str, content_type: str, limit: int = 20, offset: str = "") -> Dict:
        """
        获取内容的一级评论 (使用V5接口)
        Args:
            content_id: 内容ID
            content_type: 内容类型(answer, article, zvideo)
            offset:
            limit:

        Returns:

        """
        uri = f"/api/v4/comment_v5/{content_type}s/{content_id}/root_comment"
        params = {
            "order_by": "score",
            "limit": limit
        }
        # 只有当offset不为空时才添加offset参数
        if offset and offset != "":
            params["offset"] = offset

        return self.get(uri, params)

    def get_child_comments_v5(self, comment_id: str, limit: int = 20, offset: str = "") -> Dict:
        """
        获取子评论 (使用V5接口)
        Args:
            comment_id: 评论ID
            limit:
            offset:

        Returns:

        """
        uri = f"/api/v4/comment_v5/comment/{comment_id}/child_comment"
        params = {
            "limit": limit
        }
        # 只有当offset不为空时才添加offset参数
        if offset and offset != "":
            params["offset"] = offset

        return self.get(uri, params)

    def extract_offset_from_url(self, url: str) -> str:
        """
        从URL中提取offset参数
        Args:
            url: 包含offset参数的URL

        Returns:
            offset参数值
        """
        if not url:
            return ""

        try:
            parsed_url = urlparse(url)
            query_params = parse_qs(parsed_url.query)
            offset_list = query_params.get('offset', [])
            if offset_list:
                return offset_list[0]
        except Exception as e:
            logger.error(f"[ZhihuCrawler.extract_offset_from_url] Error extracting offset from URL: {e}")

        return ""

    def get_all_comments(self, content_id: str, content_type: str) -> List[Dict]:
        """
        获取所有评论（包括子评论）
        Args:
            content_id: 内容ID
            content_type: 内容类型

        Returns:
            评论列表
        """
        comments_list = []
        offset = ""
        limit = 20

        # 获取根评论
        while True:
            try:
                root_comments = self.get_root_comments_v5(content_id, content_type, limit, offset)
                if not root_comments or 'data' not in root_comments:
                    break

                for comment in root_comments['data']:
                    comment_data = {
                        "id": comment.get("id"),
                        "content": comment.get("content", ""),
                        "comment_tag": comment.get("comment_tag", []),
                        "author": {
                            "avatar_url": comment.get("author", {}).get("avatar_url", ""),
                            "name": comment.get("author", {}).get("name", "")
                        },
                        "like_count": comment.get("like_count", 0),
                        "dislike_count": comment.get("dislike_count", 0),
                        "child_comment_count": comment.get("child_comment_count", 0),
                        "child_comments": []
                    }

                    # 如果有子评论，获取子评论
                    if comment_data["child_comment_count"] > 0:
                        child_offset = ""
                        while True:
                            try:
                                child_comments = self.get_child_comments_v5(comment["id"], limit, child_offset)
                                if not child_comments or 'data' not in child_comments:
                                    break

                                for child_comment in child_comments['data']:
                                    child_comment_data = {
                                        "id": child_comment.get("id"),
                                        "content": child_comment.get("content", ""),
                                        "comment_tag": child_comment.get("comment_tag", []),
                                        "author": {
                                            "avatar_url": child_comment.get("author", {}).get("avatar_url", ""),
                                            "name": child_comment.get("author", {}).get("name", "")
                                        },
                                        "like_count": child_comment.get("like_count", 0),
                                        "dislike_count": child_comment.get("dislike_count", 0),
                                        "child_comment_count": child_comment.get("child_comment_count", 0)
                                    }
                                    comment_data["child_comments"].append(child_comment_data)

                                # 检查是否有更多子评论
                                if child_comments.get('paging', {}).get('is_end', True):
                                    break

                                # 从next URL中提取offset参数
                                next_url = child_comments.get('paging', {}).get('next', "")
                                child_offset = self.extract_offset_from_url(next_url)

                                time.sleep(random.randint(1, 3))  # 防止请求过快
                            except Exception as e:
                                logger.error(f"[ZhihuCrawler.get_all_comments] Error getting child comments: {e}")
                                break

                    comments_list.append(comment_data)

                # 检查是否有更多根评论
                if root_comments.get('paging', {}).get('is_end', True):
                    break

                # 从next URL中提取offset参数
                next_url = root_comments.get('paging', {}).get('next', "")
                offset = self.extract_offset_from_url(next_url)

                time.sleep(random.randint(1, 3))  # 防止请求过快
            except Exception as e:
                logger.error(f"[ZhihuCrawler.get_all_comments] Error getting root comments: {e}")
                break

        return comments_list

    def get_current_user_info(self):
        """
                获取当前登录用户信息
                Returns:

                """
        params = {
            "include": "email,is_active,is_bind_phone"
        }
        return self.get("/api/v4/me", params)

    def check_cookie_file(self, cookie_file):
        return os.path.exists(cookie_file)

    def load_cookies(self, cookie_file):
        with open(cookie_file, 'rb') as file:
            loaded_cookies = pickle.load(file)
            print(loaded_cookies)
            cookies = []
            for cookie in loaded_cookies:
                if 'expiry' in cookie:
                    del cookie['expiry']
                cookies.append(cookie)
        cookies = {cookie['name']: cookie['value'] for cookie in cookies}
        return cookies

    def batch_save_to_database(self, data_list):
        """
        批量保存数据到数据库
        Args:
            data_list: 要保存的数据列表

        Returns:
            bool: 保存成功返回True，失败返回False
        """
        if not data_list:
            return True

        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            insert_sql = f"""
            INSERT INTO {self.schema}.{self.table_name} (
                content_type, content_id, content_title, content_excerpt, question_id,
                content, author_id, author_name, author_fanscount, comment_count,
                like_count, content_create, content_update, content_visits, 
                comment_list, collection_time, keyword
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (content_id, keyword) 
            DO UPDATE SET
                content_title = EXCLUDED.content_title,
                content_excerpt = EXCLUDED.content_excerpt,
                content = EXCLUDED.content,
                author_fanscount = EXCLUDED.author_fanscount,
                comment_count = EXCLUDED.comment_count,
                like_count = EXCLUDED.like_count,
                content_update = EXCLUDED.content_update,
                content_visits = EXCLUDED.content_visits,
                comment_list = EXCLUDED.comment_list,
                collection_time = EXCLUDED.collection_time
            """

            # 准备批量插入的数据
            values = []
            for data in data_list:
                values.append((
                    data.get('content_type'),
                    data.get('content_id'),
                    data.get('content_title'),
                    data.get('content_excerpt'),
                    data.get('question_id'),
                    data.get('content'),
                    data.get('author_id'),
                    data.get('author_name'),
                    data.get('author_fanscount'),
                    data.get('comment_count'),
                    data.get('like_count'),
                    data.get('content_create'),
                    data.get('content_update'),
                    data.get('content_visits'),
                    Json(data.get('comment_list', [])),
                    data.get('collection_time'),
                    data.get('keyword')
                ))

            # 使用executemany进行批量插入
            cursor.executemany(insert_sql, values)
            conn.commit()
            cursor.close()
            self.return_connection(conn)

            logger.info(
                f"[ZhihuCrawler.batch_save_to_database] Successfully batch saved {len(data_list)} records to database")
            return True

        except Exception as e:
            logger.error(f"[ZhihuCrawler.batch_save_to_database] Batch save to database error: {e}")
            # 批量插入失败，尝试逐条插入
            success_count = 0
            for data in data_list:
                if self.save_to_database(data):
                    success_count += 1
            logger.info(
                f"[ZhihuCrawler.batch_save_to_database] Fallback: saved {success_count}/{len(data_list)} records individually")
            return success_count > 0

    def save_to_database(self, data):
        """
        将数据保存到PostgreSQL数据库
        Args:
            data: 要保存的数据字典

        Returns:
            bool: 保存成功返回True，失败返回False
        """
        try:
            conn = self.get_connection()
            cursor = conn.cursor()

            insert_sql = f"""
            INSERT INTO {self.schema}.{self.table_name} (
                content_type, content_id, content_title, content_excerpt, question_id,
                content, author_id, author_name, author_fanscount, comment_count,
                like_count, content_create, content_update, content_visits, 
                comment_list, collection_time, keyword
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (content_id, keyword) 
            DO UPDATE SET
                content_title = EXCLUDED.content_title,
                content_excerpt = EXCLUDED.content_excerpt,
                content = EXCLUDED.content,
                author_fanscount = EXCLUDED.author_fanscount,
                comment_count = EXCLUDED.comment_count,
                like_count = EXCLUDED.like_count,
                content_update = EXCLUDED.content_update,
                content_visits = EXCLUDED.content_visits,
                comment_list = EXCLUDED.comment_list,
                collection_time = EXCLUDED.collection_time
            """

            cursor.execute(insert_sql, (
                data.get('content_type'),
                data.get('content_id'),
                data.get('content_title'),
                data.get('content_excerpt'),
                data.get('question_id'),
                data.get('content'),
                data.get('author_id'),
                data.get('author_name'),
                data.get('author_fanscount'),
                data.get('comment_count'),
                data.get('like_count'),
                data.get('content_create'),
                data.get('content_update'),
                data.get('content_visits'),
                Json(data.get('comment_list', [])),
                data.get('collection_time'),
                data.get('keyword')
            ))

            conn.commit()
            cursor.close()
            self.return_connection(conn)
            logger.info(
                f"[ZhihuCrawler.save_to_database] Successfully saved content {data.get('content_id')} to database")
            return True

        except Exception as e:
            logger.error(f"[ZhihuCrawler.save_to_database] Save to database error: {e}")
            return False

    def add_to_buffer(self, data):
        """
        添加数据到缓存，如果缓存达到阈值则自动刷新
        Args:
            data: 要缓存的数据
        """
        with self.buffer_lock:
            self.data_buffer.append(data)
            if len(self.data_buffer) >= self.batch_size:
                self.flush_buffer()

    def flush_buffer(self):
        """将缓存中的数据写入数据库"""
        with self.buffer_lock:
            if self.data_buffer:
                logger.info(f"[ZhihuCrawler.flush_buffer] Flushing {len(self.data_buffer)} records to database")
                self.batch_save_to_database(self.data_buffer)
                self.data_buffer.clear()

    def process_content_item(self, content_item, keyword):
        """
        处理单个内容项
        Args:
            content_item: 内容项数据
            keyword: 关键词

        Returns:
            处理结果
        """
        try:
            # 提取基础信息
            if content_item.get("type") == "search_result":
                obj = content_item['object']
                content_type = obj.get('type')
                content_id = obj.get('id')
            else:  # zvideo
                obj = content_item
                content_type = obj.get('type')
                content_id = obj.get('id')

            # 构建数据字典
            data = {
                'keyword': keyword,
                'content_type': content_type,
                'content_id': content_id,
                'content_title': obj.get('title', ''),
                'content_excerpt': obj.get('excerpt', ''),
                'question_id': obj.get('question', {}).get('id') if obj.get('question') else None,
                'content': obj.get('content', ''),
                'author_id': obj.get('author', {}).get('id', ''),
                'author_name': obj.get('author', {}).get('name', ''),
                'author_fanscount': obj.get('author', {}).get('follower_count', 0),
                'comment_count': obj.get('comment_count', 0),
                'like_count': obj.get('voteup_count', 0),
                'content_create': datetime.fromtimestamp(obj.get('created_time', 0)) if obj.get(
                    'created_time') else None,
                'content_update': datetime.fromtimestamp(obj.get('updated_time', 0)) if obj.get(
                    'updated_time') else None,
                'content_visits': obj.get('visits_count', 0),
                'collection_time': datetime.now()
            }

            # 获取评论
            logger.info(f"[ZhihuCrawler.process_content_item] Getting comments for content_id:{content_id}")
            if content_type != "question":
                comments = self.get_all_comments(content_id, content_type)
                data['comment_list'] = comments
            else:
                data['comment_list'] = []

            # 添加到缓存
            self.add_to_buffer(data)
            logger.info(
                f"[ZhihuCrawler.process_content_item] Added content_id:{content_id} to buffer, current buffer size: {len(self.data_buffer)}")

            return {"success": True, "content_id": content_id}

        except Exception as e:
            logger.error(f"[ZhihuCrawler.process_content_item] Process content error:{e}")
            return {"success": False, "content_id": content_id, "error": str(e)}

    def search(self, keywords: list, start_page, CRAWLER_MAX_NOTES_COUNT) -> List[Any]:
        """Search for notes and retrieve their comment information."""
        logger.info("[ZhihuCrawler.search] Begin search zhihu keywords")
        zhihu_limit_count = 20  # zhihu limit page fixed value

        try:
            for keyword in keywords:
                # 检查是否跳过已完成的关键词
                if self.skip_completed_keywords and keyword in self.crawl_status:
                    status = self.crawl_status[keyword]
                    if status.get('completed', False):
                        logger.info(f"[ZhihuCrawler.search] Keyword '{keyword}' already completed, skipping")
                        continue
                    elif status.get('current_page', 0) > 0:
                        logger.info(
                            f"[ZhihuCrawler.search] Keyword '{keyword}' already processed to page {status['current_page']}, continuing from there")
                        start_page = max(start_page, status['current_page'] + 1)

                logger.info(f"[ZhihuCrawler.search] Current search keyword: {keyword}")
                page = start_page
                empty_page_count = 0  # 连续空页计数器
                max_empty_pages = self.config.getint('crawler', 'max_empty_pages', fallback=10)  # 最大连续空页数

                while (page - start_page + 1) * zhihu_limit_count <= CRAWLER_MAX_NOTES_COUNT:
                    try:
                        logger.info(f"[ZhihuCrawler.search] search zhihu keyword: {keyword}, page: {page}")
                        content_list = self.get_note_by_keyword(
                            keyword=keyword,
                            page=page,
                        )
                        logger.info(f"[ZhihuCrawler.search] Search contents counts:{len(content_list)}")

                        # 检查是否为空页或404
                        if not content_list:
                            empty_page_count += 1
                            logger.info(
                                f"[ZhihuCrawler.search] Empty page {page} for keyword '{keyword}', empty page count: {empty_page_count}")

                            # 更新状态
                            self.update_keyword_status(keyword, page, completed=False)

                            # 如果连续10页为空，认为该关键词已爬取完毕
                            if empty_page_count >= max_empty_pages:
                                logger.info(
                                    f"[ZhihuCrawler.search] Reached {max_empty_pages} consecutive empty pages for keyword '{keyword}', marking as completed")
                                self.update_keyword_status(keyword, page, completed=True)
                                break

                            page += 1
                            time.sleep(random.randint(2, 7))  # 空页也暂停
                            continue
                        else:
                            empty_page_count = 0  # 重置计数器

                        page += 1

                        # 批量检查内容是否存在
                        content_ids = []
                        for content_item in content_list:
                            if content_item.get("type") == "search_result":
                                content_id = content_item['object'].get('id')
                            else:  # zvideo
                                content_id = content_item.get('id')
                            if content_id:
                                content_ids.append(content_id)

                        # 批量检查存在性
                        existing_content_map = self.batch_check_content_exists(content_ids, keyword)

                        # 过滤掉已存在的内容
                        filtered_content_list = []
                        for content_item in content_list:
                            if content_item.get("type") == "search_result":
                                content_id = content_item['object'].get('id')
                            else:  # zvideo
                                content_id = content_item.get('id')

                            if content_id and not existing_content_map.get(content_id, False):
                                filtered_content_list.append(content_item)
                            else:
                                logger.info(
                                    f"[ZhihuCrawler.search] Content {content_id} with keyword {keyword} already exists, skip processing.")

                        logger.info(
                            f"[ZhihuCrawler.search] After filtering, {len(filtered_content_list)} content items to process")

                        # 使用线程池并发处理内容
                        with ThreadPoolExecutor(max_workers=self.thread_pool_size) as executor:
                            # 提交所有任务
                            future_to_content = {
                                executor.submit(self.process_content_item, content_item, keyword): content_item
                                for content_item in filtered_content_list
                            }

                            # 等待所有任务完成
                            for future in as_completed(future_to_content):
                                content_item = future_to_content[future]
                                try:
                                    result = future.result()
                                    if result["success"]:
                                        logger.info(
                                            f"[ZhihuCrawler.search] Successfully processed content_id: {result['content_id']}")
                                    else:
                                        logger.error(
                                            f"[ZhihuCrawler.search] Failed to process content_id: {result['content_id']}, error: {result.get('error')}")
                                except Exception as e:
                                    logger.error(f"[ZhihuCrawler.search] Thread execution error: {e}")

                        # 更新爬取状态
                        self.update_keyword_status(keyword, page - 1, completed=False)

                        # 每批请求后暂停
                        sleep_time = random.randint(2, 7)
                        logger.info(f"[ZhihuCrawler.search] Sleeping for {sleep_time} seconds before next batch")
                        time.sleep(sleep_time)

                    except Exception as e:
                        logger.error(f"[ZhihuCrawler.search] Search content error:{e}")
                        # 如果是404错误，增加空页计数
                        if "404" in str(e):
                            empty_page_count += 1
                            logger.info(
                                f"[ZhihuCrawler.search] 404 error on page {page}, empty page count: {empty_page_count}")

                            if empty_page_count >= max_empty_pages:
                                logger.info(
                                    f"[ZhihuCrawler.search] Reached {max_empty_pages} consecutive errors for keyword '{keyword}', marking as completed")
                                self.update_keyword_status(keyword, page, completed=True)
                                break
                        continue

                # 每个关键词处理完成后刷新缓存
                self.flush_buffer()
                logger.info(
                    f"[ZhihuCrawler.search] Completed processing keyword: {keyword}, processed up to page: {page - 1}")

        finally:
            # 最终刷新确保所有数据都写入
            self.flush_buffer()

    def start(self, keywords, start_page=None, CRAWLER_MAX_NOTES_COUNT=None):
        # 从配置文件中获取参数，如果未提供的话
        if start_page is None:
            start_page = self.config.getint('crawler', 'start_page', fallback=1)
        if CRAWLER_MAX_NOTES_COUNT is None:
            CRAWLER_MAX_NOTES_COUNT = self.config.getint('crawler', 'max_notes_count', fallback=10000)

        logger.info("[ZhihuCrawler.create_zhihu_client] Begin create zhihu API client ...")
        if self.pong():
            logger.info("[ZhihuCrawler.start] Zhihu跳转到搜索页面获取搜索页面的Cookies，该过程需要5秒左右")
            self.session.post(
                f"{self.index_url}/search?q=python&search_source=Guess&utm_content=search_hot&type=content",
                headers=self.headers, data=self.payload)
            time.sleep(5)
            self.update_cookies()
            logger.info("[ZhihuCrawler.start] Zhihu已获取搜索页面的Cookies.successfully")
        else:
            logger.error(
                f"[ZhihuCrawler.start] 获取搜索页面Cookies， failed,Reason:当前cookies可能失效，请手动更新。 程序退出运行。")
            exit(1)
        self.search(keywords, start_page, CRAWLER_MAX_NOTES_COUNT)


def main():
    # 读取配置文件
    config = configparser.ConfigParser()
    config.read('config.ini', encoding='utf-8')

    # 从配置文件中获取关键词列表
    keywords_str = config.get('crawler', 'keywords', fallback='中国石化')
    keywords = [keyword.strip() for keyword in keywords_str.split(',')]

    try:
        # 可以选择是否跳过已完成的关键词，默认为True
        p = ZhihuCrawler()
        p.start(keywords)
    except Exception as e:
        logger.error(f"[main] Main process error: {e}")
    finally:
        # 确保程序退出前刷新所有缓存数据
        p.flush_buffer()
        # 关闭连接池
        if hasattr(p, 'connection_pool') and p.connection_pool:
            p.connection_pool.closeall()


if __name__ == '__main__':
    main()