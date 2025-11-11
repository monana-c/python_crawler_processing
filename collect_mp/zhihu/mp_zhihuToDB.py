# -*- coding: utf-8 -*-
import sys
import os
from typing import Dict, List, Optional, Union, Any
import execjs
import pickle
import requests
import json
import random
from urllib.parse import urlencode
import time
from bs4 import BeautifulSoup
from datetime import datetime
from requests.utils import cookiejar_from_dict, dict_from_cookiejar
import psycopg2
from psycopg2.extras import execute_batch

curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
rootPath = os.path.split(rootPath)[0]
sys.path.insert(0, os.path.split(rootPath)[0])
from app.util.util import logger
from tenacity import retry, stop_after_attempt, wait_fixed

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
        with open("libs/zhihu.js", mode="r", encoding="utf-8") as f:
            ZHIHU_SGIN_JS = execjs.compile(f.read())

    return ZHIHU_SGIN_JS.call("get_sign", url, cookies)


def convert_cookies(cookies):
    if not cookies:
        return ""
    cookies_str = "; ".join([f"{k}={v}" for k, v in cookies.items()])
    return cookies_str


class ZhihuCrawler:
    def __init__(self):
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

        # 数据库配置
        self.db_config = {
            "host": "192.168.19.204",
            "port": 5432,
            "user": "postgres",
            "password": "Chogu@1234",
            "database": "clusterdb"
        }

        # 初始化数据库连接
        self.init_database()

        if self.check_cookie_file():
            cookies = self.load_cookies()
            cookiejar = cookiejar_from_dict(cookies)
            self.session.cookies = cookiejar
            self.session.post(self.index_url, headers=self.headers, data=self.payload)
            self.cookie_dict = dict_from_cookiejar(self.session.cookies)
            self.cookie_str = convert_cookies(self.cookie_dict)
        else:
            logger.error(f"[ZhihuCrawler.cookies] cookies.pkl not found! ")
            exit(1)

    def init_database(self):
        """初始化数据库连接和表结构"""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            self.cursor = self.conn.cursor()

            # 创建表（如果不存在）- 使用 ods 层的表
            create_table_sql = """
            CREATE TABLE IF NOT EXISTS ods.zhihu_socialmedia_gas (
                id SERIAL PRIMARY KEY,
                third_id VARCHAR(500),
                website_name VARCHAR(100),
                channel_name VARCHAR(100),
                source_type VARCHAR(100),
                news_type VARCHAR(100),
                content_type VARCHAR(100),
                link TEXT,
                province VARCHAR(100),
                area VARCHAR(100),
                avatar TEXT,
                author VARCHAR(200),
                title TEXT,
                sub_title TEXT,
                description TEXT,
                published_time TIMESTAMP,
                keywords TEXT,
                content TEXT,
                mark JSONB,
                comment_list JSONB,
                collect_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
            self.cursor.execute(create_table_sql)
            self.conn.commit()
            logger.info("[ZhihuCrawler] 数据库表 ods.zhihu_socialmedia_gas 初始化成功")

        except Exception as e:
            logger.error(f"[ZhihuCrawler] 数据库连接失败: {e}")
            raise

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
        API客户端提供的更新cookies方法，一般情况下登录成功后会调用此方法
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

    def get_root_comments(self, content_id: str, content_type: str, offset: str = "", limit: int = 20,
                          order_by: str = "score") -> Dict:
        """
        获取内容的一级评论
        Args:
            content_id: 内容ID
            content_type: 内容类型(answer, article, zvideo)
            offset:
            limit:
            order_by:

        Returns:

        """
        uri = f"/api/v4/comment_v5/{content_type}s/{content_id}/root_comments"
        params = {
            "order": order_by,
            "offset": offset,
            "limit": limit
        }
        return self.get(uri, params)

    def get_current_user_info(self):
        """
                获取当前登录用户信息
                Returns:

                """
        params = {
            "include": "email,is_active,is_bind_phone"
        }
        return self.get("/api/v4/me", params)

    def check_cookie_file(self):
        return os.path.exists('libs/cookies.pkl')

    def load_cookies(self):
        with open('libs/cookies.pkl', 'rb') as file:
            loaded_cookies = pickle.load(file)
            print(loaded_cookies)
            cookies = []
            for cookie in loaded_cookies:
                if 'expiry' in cookie:
                    del cookie['expiry']
                cookies.append(cookie)
        cookies = {cookie['name']: cookie['value'] for cookie in cookies}
        return cookies

    def search(self, keywords: list, start_page, CRAWLER_MAX_NOTES_COUNT) -> List[Any]:
        """Search for notes and retrieve their comment information."""
        logger.info("[ZhihuCrawler.search] Begin search zhihu keywords")
        zhihu_limit_count = 20  # zhihu limit page fixed value
        # start_page = START_PAGE
        res = []
        for keyword in keywords:
            logger.info(f"[ZhihuCrawler.search] Current search keyword: {keyword}")
            page = 1
            while (page - start_page + 1) * zhihu_limit_count <= CRAWLER_MAX_NOTES_COUNT:
                if page < start_page:
                    logger.info(f"[ZhihuCrawler.search] Skip page {page}")
                    page += 1
                    continue

                try:
                    logger.info(f"[ZhihuCrawler.search] search zhihu keyword: {keyword}, page: {page}")
                    content_list = self.get_note_by_keyword(
                        keyword=keyword,
                        page=page,
                    )
                    logger.info(f"[ZhihuCrawler.search] Search contents counts:{len(content_list)}")

                    if not content_list:
                        logger.info("No more content!")
                        break

                    page += 1
                    # for content in content_list: 存储策略
                    #    await zhihu_store.update_zhihu_content(content)
                    for content_item in content_list:
                        if content_item.get("type") == "search_result":
                            content_id = content_item['object'].get('id')
                            content_type = content_item['object'].get('type')
                        else:
                            content_id = content_item.get("id")
                            content_type = content_item.get("type")
                        logger.info(f"[ZhihuCrawler.get_root_comments] Search comments for content_id:{content_id}")
                        if content_item['object'].get('type') != "question":
                            comments = self.get_root_comments(content_id, content_type, "", 20)
                            if comments:
                                content_item.update({'comments': comments})
                            res.append(content_item)
                        logger.info(
                            f"[ZhihuCrawler.get_root_comments] Search comments for content_id:{content_id},complete.")
                        time.sleep(random.randint(2, 5))
                    logger.info(f"[ZhihuCrawler.data_model] datas stored begin...")
                    datas = self.data_model(res)
                    if datas:
                        self.data_store(datas)
                        res = []
                    time.sleep(random.randint(2, 7))
                except Exception as e:
                    logger.error(f"[ZhihuCrawler.search] Search content error:{e}")
                    pass

    def start(self, keywords, start_page=1, CRAWLER_MAX_NOTES_COUNT=10000):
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

    def data_store(self, datas):
        """存储数据到 PostgreSQL 数据库的 ods 层"""
        if not datas or not isinstance(datas, list):
            logger.info("[ZhihuCrawler.data_store] 无数据需要存储")
            return

        try:
            insert_sql = """
            INSERT INTO ods.zhihu_socialmedia_gas (
                third_id, website_name, channel_name, source_type, news_type, content_type,
                link, province, area, avatar, author, title, sub_title, description,
                published_time, keywords, content, mark, comment_list, collect_time
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            """

            records = []
            for data in datas:
                record = (
                    data.get('thirdId', ''),
                    data.get('websiteName', ''),
                    data.get('channelName', ''),
                    data.get('sourceType', ''),
                    data.get('newsType', ''),
                    data.get('contentType', ''),
                    data.get('link', ''),
                    data.get('province', ''),
                    data.get('area', ''),
                    data.get('avatar', ''),
                    data.get('author', ''),
                    data.get('title', ''),
                    data.get('subTitle', ''),
                    data.get('desc', ''),
                    data.get('publishedTime', ''),
                    data.get('keywords', ''),
                    data.get('content', ''),
                    json.dumps(data.get('mark', {}), ensure_ascii=False),
                    json.dumps(data.get('commentList', []), ensure_ascii=False),
                    datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                )
                records.append(record)

            # 批量插入
            execute_batch(self.cursor, insert_sql, records)
            self.conn.commit()

            logger.info(f"[ZhihuCrawler.data_store] 成功存储 {len(datas)} 条数据到数据库 ods.zhihu_socialmedia_gas 表")

        except Exception as e:
            logger.error(f"[ZhihuCrawler.data_store] 数据库存储失败: {e}")
            self.conn.rollback()

    def data_model(self, datas):
        if isinstance(datas, list):
            model_schema = ['thirdId', 'websiteName', 'channelName', 'sourceType', 'newsType', 'contentType', 'link',
                            'province', 'area',
                            'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content',
                            'mark',
                            'commentList']
            model_schema = {i: '' for i in model_schema}
            mark_schema = {'sharecount': 0, 'commentcount': 0, 'likecount': 0, 'favoritecount': 0,
                           'fanscount': 0}
            comment_schema = {"area": "",
                              "avatar": "",
                              "author": "",
                              "content": "",
                              "mark": {"sharecount": 0,
                                       "commentcount": 0,
                                       "likecount": 0,
                                       "favoritecount": 0,
                                       "fanscount": 0
                                       }
                              }
            results = []
            for data in datas:
                tmp_mark_schema = mark_schema.copy()
                tmp_comment_schema = comment_schema.copy()
                tmp_model_schema = model_schema.copy()
                try:
                    if data['type'] == "search_result" and data['object']['type'] == "answer":
                        tmp_mark_schema.update({
                            'sharecount': 0,
                            'commentcount': data['object'].get('comment_count', 0),
                            'likecount': data['object'].get('voteup_count', 0),
                            'favoritecount': data['object'].get('favorites_count', 0),
                            'fanscount': data['object']['author'].get('follower_count', 0)
                        })
                        tmp_model_schema.update({
                            'thirdId': data['object']['id'] + '_' + data['object']['question']['id'],
                            'websiteName': "知乎",
                            'channelName': "其他",
                            'sourceType': "社交平台",
                            'newsType': "社交",
                            'contentType': "article",
                            'link': f"https://www.zhihu.com/question/" + data['object']['question']['id'] + "/answer/" +
                                    data['object']['id'],
                            'avatar': data['object']['author'].get('avatar_url', ""),
                            'author': data['object']['author'].get('name', ""),
                            'title': data['object']['title'],
                            'publishedTime': datetime.fromtimestamp(data['object']['created_time']).strftime(
                                '%Y-%m-%d %H:%M:%S'),
                            # 'content': BeautifulSoup(data['object']['content'], 'lxml').get_text() ,
                            'content': data['object']['content'],
                            'mark': tmp_mark_schema,
                            'commentList': [{
                                "area": i.get('address_text', ""),
                                "avatar": i['author']['member'].get('avatar_url'),
                                "author": i['author']['member'].get('name'),
                                "content": i['content'],
                                "mark": {"sharecount": 0,
                                         "commentcount": i.get('child_comment_count', 0),
                                         "likecount": i.get('vote_count', 0),
                                         "favoritecount": 0,
                                         "fanscount": 0
                                         }
                            } for i in data['comments']['data']] if data.get('comments') and data['comments'].get(
                                'common_counts', 0) > 0 else []
                        })
                    if data['type'] == "search_result" and data['object']['type'] == "article":
                        tmp_mark_schema.update({
                            'sharecount': 0,
                            'commentcount': data['object'].get('comment_count', 0),
                            'likecount': data['object'].get('voteup_count', 0),
                            'favoritecount': 0,
                            'fanscount': data['object']['author'].get('follower_count', 0)
                        })
                        tmp_model_schema.update({
                            'thirdId': data['object']['id'],
                            'websiteName': "知乎",
                            'channelName': "其他",
                            'sourceType': "社交平台",
                            'newsType': "社交",
                            'contentType': "article",
                            'link': f"https://zhuanlan.zhihu.com/p/" + data["object"]["id"],
                            'avatar': data['object']['author'].get('avatar_url'),
                            'author': data['object']['author'].get('name'),
                            'title': data['object']['title'],
                            'publishedTime': datetime.fromtimestamp(data['object']['created_time']).strftime(
                                '%Y-%m-%d %H:%M:%S'),
                            'content': data['object']['content'],
                            'mark': tmp_mark_schema,
                            'commentList': [{
                                "area": i.get('address_text', ""),
                                "avatar": i['author']['member'].get('avatar_url'),
                                "author": i['author']['member'].get('name'),
                                "content": i['content'],
                                "mark": {"sharecount": 0,
                                         "commentcount": i.get('child_comment_count', 0),
                                         "likecount": i.get('vote_count', 0),
                                         "favoritecount": 0,
                                         "fanscount": 0
                                         }
                            } for i in data['comments']['data']] if data.get('comments') else []
                        })
                    if data['type'] == "zvideo":
                        tmp_mark_schema.update({
                            'sharecount': 0,
                            'commentcount': data['object'].get('comment_count', 0),
                            'likecount': 0,
                            'favoritecount': 0,
                            'fanscount': 0
                        })
                        tmp_model_schema.update({
                            'thirdId': data['object']['zvideo_id'],
                            'websiteName': "知乎",
                            'channelName': "其他",
                            'sourceType': "社交平台",
                            'newsType': "社交",
                            'contentType': "video",
                            'link': data["object"]["video_url"],
                            'avatar': data['object']['author'].get('avatar_url'),
                            'author': data['object']['author'].get('name'),
                            'title': data['object']['title'],
                            'publishedTime': datetime.fromtimestamp(data['object']['created_at']).strftime(
                                '%Y-%m-%d %H:%M:%S'),
                            'content': "",
                            'mark': tmp_mark_schema,
                            'commentList': [{
                                "area": i.get('address_text', ""),
                                "avatar": i['author']['member'].get('avatar_url'),
                                "author": i['author']['member'].get('name'),
                                "content": i['content'],
                                "mark": {"sharecount": 0,
                                         "commentcount": i.get('child_comment_count', 0),
                                         "likecount": i.get('vote_count', 0),
                                         "favoritecount": 0,
                                         "fanscount": 0
                                         }
                            } for i in data['comments']['data']] if data.get('comments') else []
                        })
                    results.append(tmp_model_schema)
                except Exception as e:
                    logger.error(f"[ZhihuCrawler.data_model] data formated faild,message:{e},{data}")
                    pass
            return results
        else:
            logger.error(f"[ZhihuCrawler.data_model] datas can not  formated ,errr: a {type(datas)} is not needed. ")
            return []

    def __del__(self):
        """析构函数，关闭数据库连接"""
        try:
            if hasattr(self, 'cursor'):
                self.cursor.close()
            if hasattr(self, 'conn'):
                self.conn.close()
        except Exception as e:
            logger.error(f"[ZhihuCrawler] 关闭数据库连接失败: {e}")


def main():
    keywords = ['中国石化', '中石化', '中国石油', '中石油', '中化石油', '中国中化', '中化', '中国海油', '中海油',
                '山东石化', '东明石化', '京博石化', '宝塔石化', '中东石化', '闽海石化', '金城石化', '鲁明石化',
                '中福石化', '大桥石化', '北方石油', '壳牌', '道达尔', '加德士', '延长石油', '中国航油', '浙江石化',
                '中油BP', '昆仑润滑油', '长城润滑油', '中航油', '山东地炼', '埃克森美孚', '金盾石化', '和顺石油',
                '众诚连锁']
    p = ZhihuCrawler()
    for keyword in keywords:
        p.start([keyword])


if __name__ == "__main__":
    main()