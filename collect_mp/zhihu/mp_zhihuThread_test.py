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
import concurrent.futures
import threading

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

        # 线程锁，用于保护共享资源
        self.lock = threading.Lock()

        # 数据库配置（保留但不使用）
        self.db_config = {
            "host": "192.168.19.204",
            "port": 5432,
            "user": "postgres",
            "password": "Chogu@1234",
            "database": "clusterdb"
        }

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

    def process_content_item(self, content_item, keyword):
        """
        处理单个内容项，用于多线程
        Args:
            content_item: 内容项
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

            # 打印到控制台
            with self.lock:
                print(f"\n=== 内容处理结果 ===")
                print(f"内容ID: {content_id}")
                print(f"内容类型: {content_type}")
                print(f"关键词: {keyword}")
                print(f"标题: {data['content_title'][:50]}..." if len(
                    data['content_title']) > 50 else f"标题: {data['content_title']}")
                print(f"作者: {data['author_name']}")
                print(f"点赞数: {data['like_count']}")
                print(f"评论数: {data['comment_count']}")
                print(f"粉丝数: {data['author_fanscount']}")
                print(f"评论列表长度: {len(data['comment_list'])}")
                print(f"状态: 成功")
                print("=" * 50)

            return {"status": "success", "data": data, "content_id": content_id}

        except Exception as e:
            with self.lock:
                print(f"\n=== 内容处理结果 ===")
                print(f"内容ID: {content_id if 'content_id' in locals() else 'Unknown'}")
                print(f"关键词: {keyword}")
                print(f"状态: 失败")
                print(f"错误: {e}")
                print("=" * 50)
            return {"status": "error", "error": str(e),
                    "content_id": content_id if 'content_id' in locals() else 'Unknown'}

    def search_with_threads(self, keywords: list, start_page, CRAWLER_MAX_NOTES_COUNT, max_workers=10):
        """多线程搜索和处理内容"""
        logger.info("[ZhihuCrawler.search_with_threads] Begin multi-threaded search zhihu keywords")
        zhihu_limit_count = 20  # zhihu limit page fixed value

        for keyword in keywords:
            logger.info(f"[ZhihuCrawler.search_with_threads] Current search keyword: {keyword}")
            page = 1
            while (page - start_page + 1) * zhihu_limit_count <= CRAWLER_MAX_NOTES_COUNT:
                if page < start_page:
                    logger.info(f"[ZhihuCrawler.search_with_threads] Skip page {page}")
                    page += 1
                    continue

                try:
                    logger.info(f"[ZhihuCrawler.search_with_threads] search zhihu keyword: {keyword}, page: {page}")
                    content_list = self.get_note_by_keyword(
                        keyword=keyword,
                        page=page,
                    )
                    logger.info(f"[ZhihuCrawler.search_with_threads] Search contents counts:{len(content_list)}")

                    if not content_list:
                        logger.info("No more content!")
                        break

                    page += 1

                    # 使用线程池处理内容
                    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                        # 提交所有任务
                        futures = [
                            executor.submit(self.process_content_item, content_item, keyword)
                            for content_item in content_list
                        ]

                        # 等待所有任务完成
                        results = []
                        for future in concurrent.futures.as_completed(futures):
                            try:
                                result = future.result()
                                results.append(result)
                            except Exception as e:
                                logger.error(f"[ZhihuCrawler.search_with_threads] Thread error: {e}")
                                results.append({"status": "error", "error": str(e)})

                        # 统计结果
                        success_count = sum(1 for r in results if r.get("status") == "success")
                        error_count = sum(1 for r in results if r.get("status") == "error")

                        with self.lock:

                            logger.info(f"\n=== 批量处理统计 ===")
                            logger.info(f"关键词: {keyword}")
                            logger.info(f"页面: {page - 1}")
                            logger.info(f"成功: {success_count}")
                            logger.info(f"失败: {error_count}")
                            logger.info(f"总计: {len(results)}")
                            logger.info("=" * 50)

                            print(f"\n=== 批量处理统计 ===")
                            print(f"关键词: {keyword}")
                            print(f"页面: {page - 1}")
                            print(f"成功: {success_count}")
                            print(f"失败: {error_count}")
                            print(f"总计: {len(results)}")
                            print("=" * 50)

                    time.sleep(random.randint(2, 7))

                except Exception as e:
                    logger.error(f"[ZhihuCrawler.search_with_threads] Search content error:{e}")
                    continue

    def start_pressure_test(self, keywords, start_page=1, CRAWLER_MAX_NOTES_COUNT=10000, max_workers=10):
        """压力测试入口"""
        logger.info("[ZhihuCrawler.start_pressure_test] Begin pressure test with multi-threading")
        if self.pong():
            logger.info("[ZhihuCrawler.start_pressure_test] Zhihu跳转到搜索页面获取搜索页面的Cookies，该过程需要5秒左右")
            self.session.post(
                f"{self.index_url}/search?q=python&search_source=Guess&utm_content=search_hot&type=content",
                headers=self.headers, data=self.payload)
            time.sleep(5)
            self.update_cookies()
            logger.info("[ZhihuCrawler.start_pressure_test] Zhihu已获取搜索页面的Cookies.successfully")
        else:
            logger.error(
                f"[ZhihuCrawler.start_pressure_test] 获取搜索页面Cookies， failed,Reason:当前cookies可能失效，请手动更新。 程序退出运行。")
            exit(1)

        print("=== 开始压力测试 ===")
        print(f"线程数: {max_workers}")
        print(f"关键词数量: {len(keywords)}")
        print("=" * 30)

        self.search_with_threads(keywords, start_page, CRAWLER_MAX_NOTES_COUNT, max_workers)


def main():
    keywords = ['中国石化', '中石化', '中国石油', '中石油', '中化石油', '中国中化', '中化', '中国海油', '中海油',
                '山东石化', '东明石化', '京博石化', '宝塔石化', '中东石化', '闽海石化', '金城石化', '鲁明石化',
                '中福石化', '大桥石化', '北方石油', '壳牌', '道达尔', '加德士', '延长石油', '中国航油', '浙江石化',
                '中油BP', '昆仑润滑油', '长城润滑油', '中航油', '山东地炼', '埃克森美孚', '金盾石化', '和顺石油',
                '众诚连锁']

    p = ZhihuCrawler()

    # 压力测试：使用10个线程同时处理
    p.start_pressure_test(keywords, max_workers=10)


if __name__ == '__main__':
    main()