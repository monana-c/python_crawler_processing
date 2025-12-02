# -*- coding: utf-8 -*-
# @Time    : 2025/11/26 16:43
# @Author  : monana_cui
# @File    : mp_douyin_v2.5.py
# @Software: PyCharm
# -*- coding: utf-8 -*-
import sys
import os
from typing import Dict, List, Optional, Union, AnyStr, Any, Tuple
import pickle
import configparser
import execjs
import requests
import json
import re
import random
from urllib.parse import urlencode, quote
import time
from bs4 import BeautifulSoup
from datetime import datetime
import psycopg2
from psycopg2.extras import Json
from requests import RequestException
from requests.utils import cookiejar_from_dict, dict_from_cookiejar
from scipy.stats import randint

curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
rootPath = os.path.split(rootPath)[0]
sys.path.insert(0, os.path.split(rootPath)[0])
from app.util.util import Kafka
from app.util.util import logger
from tenacity import retry, stop_after_attempt, wait_fixed
from playwright.sync_api import BrowserContext, Page, sync_playwright, Cookie, BrowserType
from help_get import convert_cookies, get_msToken, get_webid, ABogus, BrowserFingerprintGenerator
from fake_useragent import UserAgent

ua = UserAgent()

'''
搜索关键词列表，获取关键词搜索下帖子的详情、作者详情、评论详情、帖子数据
'''

class DouyinCrawler:
    playwright_page: Page
    browser_context: BrowserContext
    cookie_dict: Dict
    cookie_str: AnyStr
    headers: Any

    def __init__(self):
        self.index_url = "https://www.douyin.com"
        self._host = "https://www.douyin.com"
        self.session = requests.Session()
        # 固定verifyFp和fp参数
        self.verifyFp = "verify_mho5jaya_CgZlp7Uj_4VkM_4wfy_88KX_E9rGRWY7x5av"
        self.fp = "verify_mho5jaya_CgZlp7Uj_4VkM_4wfy_88KX_E9rGRWY7x5av"

        # 读取配置文件
        self.config = configparser.ConfigParser()
        self.config.read('config.ini', encoding='gbk')

        # 数据库配置
        self.db_config = {
            'host': self.config.get('database', 'host'),
            'port': self.config.get('database', 'port'),
            'user': self.config.get('database', 'user'),
            'password': self.config.get('database', 'password'),
            'database': self.config.get('database', 'database'),
            'schema': self.config.get('database', 'schema'),
            'table_name': self.config.get('database', 'table_name')
        }
        self.batch_size = self.config.getint('database', 'batch_size')
        self.channel_name = self.config.get('douyin', 'channelName', fallback='抖音搜索')
        self.keywords = [k.strip() for k in self.config.get('douyin', 'keywords').split(',')]
        self.max_search_offset = self.config.getint('douyin', 'max_search_offset', fallback=50)

        # 数据缓存
        self.data_buffer = []
        self.processed_aweme_ids = set()

    def check_cookie_file(self):
        return os.path.exists('dy_cookies.pkl')

    def load_cookies(self, path):
        with open(path, 'rb') as file:
            storage = pickle.load(file)
            logger.info(
                f"[DouYinCrawler.load_storage] Storage state loaded from {path}"
            )
        return storage

    def launch_browser(self):
        logger.info(
            "[DouYinCrawler.launch_browser] Begin create browser context ..."
        )
        if self.check_cookie_file():
            self.cookie_str, self.cookie_dict = convert_cookies(
                self.load_cookies("dy_cookies.pkl")
            )
            self.headers = {
                "User-Agent": ua.random,
                "Cookie": self.cookie_str,
                "Host": "www.douyin.com",
                "Origin": "https://www.douyin.com/",
                "Referer": "https://www.douyin.com/",
                "Content-Type": "application/json;charset=UTF-8"
            }
            logger.info(
                "[DouyinCrawler.launch_browser] create browser context complete."
            )
        else:
            logger.error(f"[DouyinCrawler.check_cookie] dy_session.pkl not found! ")
            exit(1)

    def pong(self) -> bool:
        logger.info("[DouyinCrawler.pong] Begin to pong Douyin...")
        loginurl = "https://creator.douyin.com/web/api/media/user/info/"
        headers = {'User-Agent': ua.random, 'Referer': "https://creator.douyin.com/"}
        try:
            self.session.cookies = cookiejar_from_dict(self.cookie_dict)
        except Exception:
            pass
        response = self.session.get(loginurl, headers=headers)
        if response.json()['status_code'] == 0:
            return True
        else:
            return False

    def get_a_bogus_from_js(self, url: str, params: str, user_agent: str):
        """
        通过js获取 a_bogus 参数
        """
        try:
            libs_path = "D:\python_crawler_processing\collect_mp\douyin\libs"
            douyin_sign_obj = execjs.compile(open(os.path.join(libs_path, 'douyin.js'), encoding='utf-8-sig').read())
            sign_js_name = "sign_datail"
            if "/reply" in url:
                sign_js_name = "sign_reply"
            return douyin_sign_obj.call(sign_js_name, params, user_agent)
        except Exception as e:
            logger.error(f"[DouYinCrawler.get_a_bogus_from_js] Failed to generate a_bogus from JS: {e}")
            # 如果JS生成失败，返回一个默认值
            return "Q7sRgeWJDNQnKdKtYCjUeGrlfy9MNTuyhMiOSipUePLHcqMc/mNdPxGsGoq/4D2XjWBhke17knzMbddcTGtwZenpqmkDuuhSI0QCnh8LgHhIYBkgvqRhemGELk-P8/TOO55liQi1WzUqZ6OvpqCNA1PyCCenBCR0TqrydrWUHxg-64JYII5HeB2B"

    def __process_req_params(
            self,
            params: Optional[Dict] = None,
            headers: Optional[Dict] = None,
            uri: str = "",
            method: str = "GET"
    ):
        if not params:
            params = {}
        headers = headers or self.headers

        # 从cookie中获取uifid
        uifid = self.cookie_dict.get('UIFID', '')

        # 基础通用参数
        common_params = {
            "device_platform": "webapp",
            "aid": "6383",
            "channel": "channel_pc_web",
            "cookie_enabled": "true",
            "browser_language": "zh-CN",
            "browser_platform": "Win32",
            "browser_name": "Edge",
            "browser_version": "142.0.0.0",
            "browser_online": "true",
            "engine_name": "Blink",
            "engine_version": "142.0.0.0",
            "os_name": "Windows",
            "os_version": "10",
            "cpu_core_num": "20",
            "device_memory": "8",
            "platform": "PC",
            "screen_width": "1920",
            "screen_height": "1080",
            "effective_type": "4g",
            "round_trip_time": "100",
            "webid": get_webid(),
            "msToken": get_msToken(),
            "uifid": uifid,
            "pc_libra_divert": "Windows",
            "support_h265": "1",
            "support_dash": "1",
            "downlink": "10",
        }

        # 根据不同接口设置特定参数
        if "/aweme/detail/" in uri:
            # 视频详情接口特定参数
            common_params.update({
                "version_code": "190500",
                "version_name": "19.5.0",
                "update_version_code": "170400",
                "pc_client_type": "1",
                "request_source": "600",
                "origin_type": "video_page"
            })
        elif "/comment/list/" in uri:
            # 评论列表接口特定参数
            common_params.update({
                "version_code": "170400",
                "version_name": "17.4.0",
                "update_version_code": "170400",
                "pc_client_type": "1",
                "whale_cut_token": "",
                "cut_version": "1",
                "rcFT": "",
                "item_type": "0"
            })
        elif "/aweme/post/" in uri:
            # 用户帖子接口特定参数
            common_params.update({
                "version_code": "290100",
                "version_name": "29.1.0",
                "update_version_code": "170400",
                "pc_client_type": "1",
                "locate_query": "false",
                "show_live_replay_strategy": "1",
                "need_time_list": "1",
                "time_list_query": "0",
                "publish_video_strategy_type": "2",
                "from_user_page": "1"
            })
        elif "/general/search/stream/" in uri:
            # 搜索流接口特定参数
            common_params.update({
                "version_code": "190600",
                "version_name": "19.6.0",
                "update_version_code": "0",
                "pc_client_type": "1",
                "disable_rs": "0",
                "enable_history": "1",
                "is_filter_search": "0",
                "list_type": "multi",
                "need_filter_settings": "1",
                "query_correct_type": "1",
                "search_source": "normal_search"
            })
        elif "/general/search/single/" in uri:
            # 搜索单页接口特定参数
            common_params.update({
                "version_code": "190600",
                "version_name": "19.6.0",
                "update_version_code": "170400",
                "pc_client_type": "1",
                "disable_rs": "0",
                "enable_history": "1",
                "is_filter_search": "0",
                "list_type": "multi",
                "need_filter_settings": "0",
                "query_correct_type": "1",
                "search_source": "normal_search"
            })
        else:
            # 默认参数
            common_params.update({
                "version_code": "190600",
                "version_name": "19.6.0",
                "update_version_code": "170400",
                "pc_client_type": "1"
            })

        # 更新参数
        params.update(common_params)

        # 为需要verifyFp和fp的接口添加这些参数
        if any(x in uri for x in ["/aweme/detail/", "/comment/list/", "/aweme/post/"]):
            params.update({
                "verifyFp": self.verifyFp,
                "fp": self.fp
            })

        # 生成a_bogus参数 - 只有搜索流和搜索单页接口不需要a_bogus
        if "/general/search/stream/" not in uri and "/general/search/single/" not in uri:
            try:
                # query_string = urlencode(params)
                # full_url = f"{self._host}{uri}"
                # abogus = self.get_a_bogus_from_js(full_url, query_string, headers["User-Agent"])
                # params.update({'a_bogus': abogus})
                # params['a_bogus'] = "Dy4jDtWJYdQfOdMb8cjveccls9j/rs8yOFT/WH9PeOKdcwFPdYN/PcSbnxz/sqO77mpskqVHmnzlYxncztUhZHnpKmpvu8wWHUV5nX0o/qqfaziDDHbmeu4Fqwsx0YTieQVXi14fMU7o6jVAwqQD/Q-9CKoK5RWBFZx6k2ubP9B6Z06AD3n-PpbpNXkeUIAt"
                query_string = urlencode(params)
                chrome_fp = BrowserFingerprintGenerator.generate_fingerprint("Chrome")
                abogus = ABogus(user_agent=headers["User-Agent"], fp=chrome_fp)
                abogus = abogus.generate_abogus(params=query_string, request="GET")[1]
                params.update({'a_bogus': abogus})

            except Exception as e:
                logger.error(f"[DouYinCrawler.__process_req_params] Failed to generate a_bogus: {e}")
                # 使用默认a_bogus作为fallback
                params[
                    'a_bogus'] = "Q7sRgeWJDNQnKdKtYCjUeGrlfy9MNTuyhMiOSipUePLHcqMc/mNdPxGsGoq/4D2XjWBhke17knzMbddcTGtwZenpqmkDuuhSI0QCnh8LgHhIYBkgvqRhemGELk-P8/TOO55liQi1WzUqZ6OvpqCNA1PyCCenBCR0TqrydrWUHxg-64JYII5HeB2B"

    def get(self, uri: str, params: Optional[Dict] = None, headers: Optional[Dict] = None):
        """
        GET请求
        """
        self.__process_req_params(params, headers, uri, "GET")
        headers = headers or self.headers
        return self.request(method="GET", url=f"{self._host}{uri}", params=params, headers=headers)

    def post(self, uri: str, data: dict, headers: Optional[Dict] = None):
        self.__process_req_params(data, headers, uri, "POST")
        headers = headers or self.headers
        return self.request(method="POST", url=f"{self._host}{uri}", data=data, headers=headers)

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
    def request(self, method, url, **kwargs):
        cookiejar = cookiejar_from_dict(self.cookie_dict)
        self.session.cookies = cookiejar
        response = self.session.request(method, url, **kwargs)
        response.encoding = 'utf-8'
        try:
            if response.text == "" or response.text == "blocked":
                logger.error(f"request params incrr, response.text: {response}")
                raise Exception("account blocked")
            return response.json()
        except json.decoder.JSONDecodeError as e:
            raise Exception(f"{e}, {response.text}")

    def __parse_search_id_from_stream(self, stream_response):
        """
        从stream接口响应中解析search_id和aweme_id列表
        """
        try:
            aweme_ids = set()
            log_id = None

            if isinstance(stream_response, str):
                # 解析log_id
                log_id_pattern = r'"log_id"\s*:\s*"([^"]+)"'
                log_id_matches = re.findall(log_id_pattern, stream_response)
                if log_id_matches:
                    log_id = log_id_matches[0]
                    logger.info(f"[DouYinCrawler.__parse_search_id_from_stream] Found log_id: {log_id}")

                # 解析aweme_id
                aweme_id_pattern = r'"aweme_id":\s*"([^"]*)"'
                aweme_id_matches = re.findall(aweme_id_pattern, stream_response)
                if aweme_id_matches:
                    aweme_ids.update(aweme_id_matches)
                    logger.info(
                        f"[DouYinCrawler.__parse_search_id_from_stream] Found {len(aweme_ids)} aweme_ids from stream")

            return log_id, list(aweme_ids)

        except Exception as e:
            logger.error(f"[DouYinCrawler.__parse_search_id_from_stream] Failed to parse search_id: {e}")
            timestamp = str(int(time.time() * 1000))
            random_bytes = os.urandom(10)
            random_hex = random_bytes.hex().upper()
            return timestamp + random_hex, []

    def search_info_by_keyword(
            self,
            keyword: str,
            offset: int = 0,
            search_channel: str = "aweme_general",
            sort_type: int = 2,
            publish_time: int = 1,
            search_id: str = ""
    ):
        """
        DouYin Web Search API - 修改版本
        先调用stream接口获取search_id和aweme_id列表，再调用single接口
        """
        # 首先调用stream接口获取search_id和aweme_id列表
        stream_params = {
            'device_platform': 'webapp',
            'aid': '6383',
            'channel': 'channel_pc_web',
            'browser_language': 'zh-CN',
            'browser_name': 'Edge',
            'browser_online': 'true',
            'browser_platform': 'Win32',
            'browser_version': '142.0.0.0',
            'cookie_enabled': 'true',
            'count': '10',
            'cpu_core_num': '20',
            'device_memory': '8',
            'disable_rs': '0',
            'downlink': '10',
            'effective_type': '4g',
            'enable_history': '1',
            'engine_name': 'Blink',
            'engine_version': '142.0.0.0',
            'from_group_id': '',
            'is_filter_search': '0',
            'keyword': keyword,
            'list_type': 'multi',
            'need_filter_settings': '1',
            'offset': '0',
            'os_name': 'Windows',
            'os_version': '10',
            'pc_client_type': '1',
            'pc_libra_divert': 'Windows',
            'pc_search_top_1_params': json.dumps({"enable_ai_search_top_1": 1}),
            'platform': 'PC',
            'query_correct_type': '1',
            'round_trip_time': '250',
            'screen_height': '1080',
            'screen_width': '1920',
            'search_channel': search_channel,
            'search_source': 'normal_search',
            'support_dash': '1',
            'support_h265': '1',
            'update_version_code': '0',
            'version_code': '190600',
            'version_name': '19.6.0',
            'webid': get_webid(),
            'uifid': self.cookie_dict.get('UIFID', ''),
        }

        referer_url = f"https://www.douyin.com/search/{quote(keyword)}?type=general"
        headers = self.headers.copy()
        headers["Referer"] = referer_url

        stream_aweme_ids = []
        # 调用stream接口
        try:
            cookiejar = cookiejar_from_dict(self.cookie_dict)
            self.session.cookies = cookiejar

            stream_url = f"{self._host}/aweme/v1/web/general/search/stream/"
            response = self.session.get(stream_url, params=stream_params, headers=headers)
            response.encoding = 'utf-8'

            stream_response_text = response.text
            search_id, stream_aweme_ids = self.__parse_search_id_from_stream(stream_response_text)
            logger.info(f"[DouYinCrawler.search_info_by_keyword] Got search_id from stream: {search_id}")
            logger.info(f"[DouYinCrawler.search_info_by_keyword] Got {len(stream_aweme_ids)} aweme_ids from stream")

        except Exception as e:
            logger.error(f"[DouYinCrawler.search_info_by_keyword] Failed to get search_id from stream: {e}")
            if not search_id:
                timestamp = str(int(time.time() * 1000))
                random_bytes = os.urandom(10)
                random_hex = random_bytes.hex().upper()
                search_id = timestamp + random_hex

        # 构建single接口参数
        query_params = {
            'device_platform': 'webapp',
            'aid': '6383',
            'channel': 'channel_pc_web',
            'search_channel': search_channel,
            'enable_history': '1',
            'keyword': keyword,
            'search_source': 'normal_search',
            'query_correct_type': '1',
            'is_filter_search': '0',
            'from_group_id': '',
            'disable_rs': '0',
            'offset': str(offset),
            'count': '10',
            'need_filter_settings': '0',
            'list_type': 'multi',
            'pc_search_top_1_params': json.dumps({"enable_ai_search_top_1": 1}),
            'search_id': search_id,
            'update_version_code': '170400',
            'pc_client_type': '1',
            'pc_libra_divert': 'Windows',
            'support_h265': '1',
            'support_dash': '1',
            'cpu_core_num': '20',
            'version_code': '190600',
            'version_name': '19.6.0',
            'cookie_enabled': 'true',
            'screen_width': '1920',
            'screen_height': '1080',
            'browser_language': 'zh-CN',
            'browser_platform': 'Win32',
            'browser_name': 'Edge',
            'browser_version': '142.0.0.0',
            'browser_online': 'true',
            'engine_name': 'Blink',
            'engine_version': '142.0.0.0',
            'os_name': 'Windows',
            'os_version': '10',
            'device_memory': '8',
            'platform': 'PC',
            'downlink': '10',
            'effective_type': '4g',
            'round_trip_time': '250',
            'webid': stream_params.get('webid', get_webid()),
            'uifid': stream_params.get('uifid', self.cookie_dict.get('UIFID', '')),
        }

        if sort_type != 0 or publish_time != 0:
            query_params["filter_selected"] = json.dumps({
                "sort_type": str(sort_type),
                "publish_time": str(publish_time)
            })
            query_params["is_filter_search"] = 1
            query_params["search_source"] = "tab_search"

        # 调用single接口
        single_response = self.get("/aweme/v1/web/general/search/single/", query_params, headers=headers)

        # 从single接口响应中提取aweme_id和aweme_type
        single_items = []
        if "data" in single_response:
            for item in single_response["data"]:
                if "aweme_info" in item:
                    aweme_info = item["aweme_info"]
                    aweme_id = aweme_info.get("aweme_id")
                    aweme_type = aweme_info.get("aweme_type")

                    if aweme_id:
                        single_items.append({
                            "aweme_id": aweme_id,
                            "aweme_type": aweme_type,
                            "aweme_info": aweme_info
                        })

        logger.info(f"[DouYinCrawler.search_info_by_keyword] Got {len(single_items)} items from single")

        return single_items

    def get_note_info_from_user_posts(self, sec_user_id: str, target_aweme_id: str) -> Dict:
        """
        从用户帖子中获取指定笔记的详细信息
        """
        try:
            # 获取用户帖子列表
            posts_response = self.get_user_aweme_posts(sec_user_id)
            if not posts_response or "aweme_list" not in posts_response:
                return {}

            # 在帖子列表中查找目标aweme_id
            for post in posts_response.get("aweme_list", []):
                if post.get("aweme_id") == target_aweme_id:
                    # 找到匹配的笔记，提取所需信息
                    author_info = post.get("author", {})
                    statistics = post.get("statistics", {})
                    text_extra = post.get("text_extra", [])
                    images = post.get("images", [])

                    # 提取标签
                    hashtags = []
                    for extra in text_extra:
                        if "hashtag_name" in extra:
                            hashtags.append(extra["hashtag_name"])

                    # 提取图片URL列表
                    image_urls = []
                    if images:
                        for img in images:
                            url_list = img.get("url_list", [])
                            if url_list:
                                image_urls.extend(url_list)

                    return {
                        "aweme_id": target_aweme_id,
                        "aweme_type": "article",
                        "author_nickname": author_info.get("nickname"),
                        "author_sec_uid": author_info.get("sec_uid"),
                        "author_enterprise_verify_reason": author_info.get("enterprise_verify_reason"),
                        "caption": post.get("desc"),
                        "create_time": datetime.fromtimestamp(post.get("create_time", 0)).strftime("%Y-%m-%d %H:%M:%S"),
                        "comment_count": statistics.get("comment_count"),
                        "digg_count": statistics.get("digg_count"),
                        "share_count": statistics.get("share_count"),
                        "collect_count": statistics.get("collect_count"),
                        "hashtags": hashtags,
                        "image_urls": image_urls
                    }

            return {}

        except Exception as e:
            logger.error(f"[DouYinCrawler.get_note_info_from_user_posts] Error getting note info: {e}")
            return {}

    def get_aweme_full_info(self, search_item: Dict) -> Dict:
        """
        获取视频完整信息，包括详情和评论
        """
        try:
            aweme_id = search_item.get("aweme_id")
            aweme_type = search_item.get("aweme_type")
            aweme_info = search_item.get("aweme_info", {})

            # 检查是否已存在数据库中
            if self.is_aweme_exists(aweme_id):
                logger.info(
                    f"[DouYinCrawler.get_aweme_full_info] aweme_id {aweme_id} already exists in database, skipping")
                return {}

            full_info = {}

            # 根据aweme_type处理不同类型的内容
            if aweme_type == 0:  # 视频类型
                # 获取视频详情
                detail_data = self.get_aweme_detail(aweme_id)
                if not detail_data:
                    logger.error(f"[DouYinCrawler.get_aweme_full_info] Failed to get detail for aweme_id: {aweme_id}")
                    return {}

                # 提取视频详细信息
                full_info = self.extract_aweme_detail_info(detail_data)

            elif aweme_type == 68:  # 笔记类型
                # 从搜索结果的aweme_info中获取作者sec_uid
                author_info = aweme_info.get("author", {})
                sec_user_id = author_info.get("sec_uid")

                if sec_user_id:
                    # 通过用户帖子接口获取笔记详细信息
                    note_info = self.get_note_info_from_user_posts(sec_user_id, aweme_id)
                    if note_info:
                        full_info = note_info
                    else:
                        # 如果无法从用户帖子获取，尝试使用搜索接口中的信息
                        full_info = self.extract_note_info_from_search(aweme_info)
                else:
                    # 如果没有sec_uid，使用搜索接口中的信息
                    full_info = self.extract_note_info_from_search(aweme_info)
            else:
                logger.warning(
                    f"[DouYinCrawler.get_aweme_full_info] Unknown aweme_type: {aweme_type} for aweme_id: {aweme_id}")
                return {}

            # 获取评论
            comments = self.get_comments(aweme_id=aweme_id, CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=30)
            processed_comments = self.batch_update_dy_aweme_comments(aweme_id, comments) if comments else []

            full_info['comments'] = processed_comments
            full_info['aweme_id'] = aweme_id

            # 保存为JSON文件
            self.save_aweme_data_to_json(full_info, aweme_id)

            return full_info

        except Exception as e:
            logger.error(f"[DouYinCrawler.get_aweme_full_info] Error processing aweme_id {aweme_id}: {e}")
            return {}

    def extract_note_info_from_search(self, aweme_info: Dict) -> Dict:
        """
        从搜索接口的笔记信息中提取字段
        """
        try:
            author_info = aweme_info.get("author", {})
            statistics = aweme_info.get("statistics", {})
            text_extra = aweme_info.get("text_extra", [])
            images = aweme_info.get("images", [])

            # 提取标签
            hashtags = []
            for extra in text_extra:
                if "hashtag_name" in extra:
                    hashtags.append(extra["hashtag_name"])

            # 提取图片URL列表
            image_urls = []
            if images:
                for img in images:
                    url_list = img.get("url_list", [])
                    if url_list:
                        image_urls.extend(url_list)

            return {
                "aweme_type": "article",
                "author_nickname": author_info.get("nickname"),
                "author_sec_uid": author_info.get("sec_uid"),
                "author_enterprise_verify_reason": author_info.get("enterprise_verify_reason"),
                "caption": aweme_info.get("desc"),
                "create_time": datetime.fromtimestamp(aweme_info.get("create_time", 0)).strftime("%Y-%m-%d %H:%M:%S"),
                "comment_count": statistics.get("comment_count"),
                "digg_count": statistics.get("digg_count"),
                "share_count": statistics.get("share_count"),
                "collect_count": statistics.get("collect_count"),
                "hashtags": hashtags,
                "image_urls": image_urls
            }

        except Exception as e:
            logger.error(f"[DouYinCrawler.extract_note_info_from_search] Error extracting note info: {e}")
            return {}


    def extract_aweme_detail_info(self, aweme_detail: Dict) -> Dict:
        """
        从视频详情中提取所有需要的字段
        """
        try:
            author_info = aweme_detail.get("author", {})
            statistics = aweme_detail.get("statistics", {})
            video_info = aweme_detail.get("video", {})
            danmaku_info = aweme_detail.get("danmaku_control", {})
            text_extra = aweme_detail.get("text_extra", [])
            if aweme_detail.get("aweme_type") == 0:
                aweme_type = "video"
            else:
                aweme_type = "note"

            # 处理视频码率信息
            bit_rate_info = {}
            if video_info.get("bit_rate") and len(video_info["bit_rate"]) > 0:
                first_bit_rate = video_info["bit_rate"][0]
                bit_rate_info = {
                    "bit_rate": first_bit_rate.get("bit_rate"),
                    "fps": first_bit_rate.get("FPS"),
                    "play_addr": first_bit_rate.get("play_addr", {}),
                    "video_height": first_bit_rate.get("play_addr", {}).get("height"),
                    "video_width": first_bit_rate.get("play_addr", {}).get("width")
                }

                # 获取视频下载链接
                play_addr = first_bit_rate.get("play_addr", {})
                url_list = play_addr.get("url_list", [])
                # video_url = url_list[1] if len(url_list) > 1 else (url_list[0] if len(url_list) > 0 else "")
                video_url = ""
                if url_list:
                    # 优先选择非水印链接，通常第一个是水印版本
                    video_url = url_list[-1] if len(url_list) > 1 else url_list[0]

            # 提取标签
            hashtags = []
            for extra in text_extra:
                if "hashtag_name" in extra:
                    hashtags.append(extra["hashtag_name"])

            full_info = {
                "aweme_type": aweme_type if aweme_type == "video" else "article",
                # 作者信息
                "author_sec_uid": author_info.get("sec_uid"),
                "author_nickname": author_info.get("nickname"),
                "author_enterprise_verify_reason": author_info.get("enterprise_verify_reason"),
                "author_unique_id": author_info.get("unique_id"),
                "author_follower_count": author_info.get("follower_count"),
                "author_total_favorited": author_info.get("total_favorited"),
                "author_signature": author_info.get("signature"),

                # 视频信息
                "caption": aweme_detail.get("caption"),
                "create_time": datetime.fromtimestamp(aweme_detail.get("create_time", 0)).strftime("%Y-%m-%d %H:%M:%S"),
                "duration": aweme_detail.get("duration"),

                # 统计数据
                "danmaku_count": danmaku_info.get("danmaku_cnt"),
                "collect_count": statistics.get("collect_count"),
                "comment_count": statistics.get("comment_count"),
                "digg_count": statistics.get("digg_count"),
                "share_count": statistics.get("share_count"),

                # 标签信息
                "hashtags": hashtags,

                # 视频技术信息
                "video_bit_rate": bit_rate_info.get("bit_rate"),
                "video_fps": bit_rate_info.get("fps"),
                "video_url": video_url,
                "video_height": bit_rate_info.get("video_height"),
                "video_width": bit_rate_info.get("video_width")
            }

            return full_info

        except Exception as e:
            logger.error(f"[DouYinCrawler.extract_aweme_detail_info] Error extracting detail info: {e}")
            return {}

    def search(self) -> None:
        """
        修改搜索方法，收集所有aweme_id并获取完整信息
        """
        logger.info("[DouYinCrawler.search] Begin search douyin keywords")

        for keyword in self.keywords:
            logger.info(f"[DouYinCrawler.search] Current keyword: {keyword}")
            all_search_items = []

            try:
                # 获取所有搜索项 - 分页获取
                for offset in range(0, self.max_search_offset * 10, 10):
                    logger.info(f"[DouYinCrawler.search] Fetching offset: {offset}")

                    search_items = self.search_info_by_keyword(
                        keyword=keyword,
                        offset=offset,
                        publish_time=1
                    )

                    if not search_items:
                        logger.info(f"[DouYinCrawler.search] No more items found at offset {offset}")
                        break

                    all_search_items.extend(search_items)

                    # 添加延迟避免被封
                    time.sleep(random.uniform(3.5, 5.2))

                logger.info(
                    f"[DouYinCrawler.search] Total {len(all_search_items)} search items for keyword: {keyword}")

                # 对每个搜索项获取完整信息
                for i, search_item in enumerate(all_search_items):
                    aweme_id = search_item.get("aweme_id")
                    logger.info(f"[DouYinCrawler.search] Processing item {i + 1}/{len(all_search_items)}: {aweme_id}")

                    try:
                        # 获取完整信息
                        full_info = self.get_aweme_full_info(search_item)
                        if full_info:
                            # 转换为数据库格式
                            db_data = self.convert_to_db_format(full_info,keyword)
                            self.data_buffer.append(db_data)

                            # 检查是否达到批量插入数量
                            if len(self.data_buffer) >= self.batch_size:
                                self.batch_insert_to_db()
                                self.data_buffer = []  # 清空缓冲区

                        # 添加延迟避免被封
                        time.sleep(random.uniform(2.5, 6.3))

                    except Exception as e:
                        logger.error(f"[DouYinCrawler.search] Error processing aweme_id {aweme_id}: {e}")
                        continue

                # 插入剩余数据
                if self.data_buffer:
                    self.batch_insert_to_db()
                    self.data_buffer = []

                logger.info(f"[DouYinCrawler.search] Completed processing keyword: {keyword}")

            except RequestException as e:
                logger.error(f"[DouYinCrawler.search] search douyin keyword: {keyword} failed! {e}")
                continue

    def convert_to_db_format(self, aweme_data: Dict,keyword:str="" ) -> Dict:
        """
        将视频数据转换为数据库格式
        """
        content_info = {}
        if aweme_data.get("aweme_type") == "video":
            content_info = {
                "duration": aweme_data.get("duration"),
                "bit_rate": aweme_data.get("video_bit_rate"),
                "video_fps": aweme_data.get("video_fps"),
                "video_url": aweme_data.get("video_url"),
                "video_height": aweme_data.get("video_height"),
                "video_width": aweme_data.get("video_width")
            }
        else:  # article
            content_info = {
                "image_urls": aweme_data.get("image_urls", [])
            }
        return {
            "thirdId": aweme_data.get("aweme_id"),
            "websiteName": "抖音",
            "channelName": self.channel_name,
            "sourceType": "视频平台",
            "newsType": "社交",
            "contentType": aweme_data.get("aweme_type"),
            "author": aweme_data.get("author_nickname"),
            "keywords": keyword,
            "author_info": {
                "sec_uid": aweme_data.get("author_sec_uid"),
                "enterprise_verify_reason": aweme_data.get("author_enterprise_verify_reason"),
                "unique_id": aweme_data.get("author_unique_id"),
                "follower_count": aweme_data.get("author_follower_count"),
                "total_favorited": aweme_data.get("author_total_favorited"),
                "signature": aweme_data.get("author_signature")
            },
            "title": aweme_data.get("caption"),
            "publishedTime": aweme_data.get("create_time"),
            "content_info": content_info,
            "mark": {
                "danmaku_count": aweme_data.get("danmaku_count"),
                "collect_count": aweme_data.get("collect_count"),
                "comment_count": aweme_data.get("comment_count"),
                "digg_count": aweme_data.get("digg_count"),
                "share_count": aweme_data.get("share_count")
            },
            "content_tags": aweme_data.get("hashtags", []),
            "comment_lists": aweme_data.get("comments", [])
        }

    def save_aweme_data_to_json(self, aweme_data: Dict, aweme_id: str):
        """
        将单个视频数据保存到JSON文件
        """
        try:
            # 创建保存目录
            os.makedirs("douyin_data", exist_ok=True)

            # 生成文件名
            filename = f"douyin_data/{aweme_id}.json"

            # 保存数据
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(aweme_data, f, ensure_ascii=False, indent=2)

            logger.info(f"[DouYinCrawler.save_aweme_data_to_json] Data saved to {filename}")

        except Exception as e:
            logger.error(f"[DouYinCrawler.save_aweme_data_to_json] Failed to save data: {e}")

    def get_db_connection(self):
        """获取数据库连接"""
        try:
            conn = psycopg2.connect(
                host=self.db_config['host'],
                port=self.db_config['port'],
                user=self.db_config['user'],
                password=self.db_config['password'],
                database=self.db_config['database']
            )
            return conn
        except Exception as e:
            logger.error(f"[DouYinCrawler.get_db_connection] Failed to connect to database: {e}")
            return None

    def is_aweme_exists(self, aweme_id: str) -> bool:
        """检查aweme_id是否已存在数据库中"""
        try:
            conn = self.get_db_connection()
            if not conn:
                return False

            with conn.cursor() as cursor:
                query = f"""
                SELECT COUNT(*) FROM {self.db_config['schema']}.{self.db_config['table_name']} 
                WHERE "thirdId" = %s
                """
                cursor.execute(query, (aweme_id,))
                count = cursor.fetchone()[0]
                return count > 0
        except Exception as e:
            logger.error(f"[DouYinCrawler.is_aweme_exists] Error checking aweme_id existence: {e}")
            return False
        finally:
            if conn:
                conn.close()

    def batch_insert_to_db(self):
        """批量插入数据到数据库"""
        if not self.data_buffer:
            return

        try:
            conn = self.get_db_connection()
            if not conn:
                logger.error("[DouYinCrawler.batch_insert_to_db] Failed to get database connection")
                return

            with conn.cursor() as cursor:
                # 构建插入SQL
                insert_sql = f"""
                INSERT INTO {self.db_config['schema']}.{self.db_config['table_name']} 
                ("thirdId", "websiteName", "channelName", "sourceType", "newsType", "contentType", 
                 "author", "keyword","author_info", "title", "publishedTime", "content_info", "mark", 
                 "content_tags", "comment_lists")
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT ("thirdId") DO NOTHING
                """

                # 准备批量数据
                batch_data = []
                for data in self.data_buffer:
                    batch_data.append((
                        data["thirdId"],
                        data["websiteName"],
                        data["channelName"],
                        data["sourceType"],
                        data["newsType"],
                        data["contentType"],
                        data["author"],
                        data["keywords"],
                        Json(data["author_info"]),
                        data["title"],
                        data["publishedTime"],
                        Json(data["content_info"]),
                        Json(data["mark"]),
                        data["content_tags"],
                        Json(data["comment_lists"])
                    ))

                # 执行批量插入
                cursor.executemany(insert_sql, batch_data)
                conn.commit()

                logger.info(f"[DouYinCrawler.batch_insert_to_db] Successfully inserted {len(batch_data)} records")

        except Exception as e:
            logger.error(f"[DouYinCrawler.batch_insert_to_db] Failed to insert data: {e}")
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()


    def get_creators_notes(self, CREATOR_ID_LIST: list, CRAWLER_MAX_NOTES_COUNT=20):
        """
        Get the information and videos of the specified creator
        """
        logger.info("[DouYinCrawler.get_creators_notes] Begin get douyin creator notes ")
        for user_id in CREATOR_ID_LIST:
            logger.info(
                f"[DouYinCrawler.get_creators_notes] search Douyin user_id: {user_id}"
            )
            all_notes_list = self.get_all_user_aweme_posts(sec_user_id=user_id,
                                                           CRAWLER_MAX_NOTES_COUNT=CRAWLER_MAX_NOTES_COUNT)
            datas = self.data_model(all_notes_list, "专栏")
            if datas:
                self.data_store(datas)

    def get_user_info(self, sec_user_id: str):
        uri = "/aweme/v1/web/user/profile/other/"
        params = {
            "sec_user_id": sec_user_id,
            "publish_video_strategy_type": 2,
            "personal_center_strategy": 1,
        }
        return self.get(uri, params)

    def get_user_aweme_posts(self, sec_user_id: str, max_cursor: str = "") -> Dict:
        uri = "/aweme/v1/web/aweme/post/"
        params = {
            "sec_user_id": sec_user_id,
            "count": 20,
            "max_cursor": max_cursor,
            "locate_query": "false",
            "publish_video_strategy_type": 2,
            'verifyFp': 'verify_lx901cuk_K7kaK4dK_bn2E_4dgk_BxAA_E0XS1VtUi130',
            'fp': 'verify_lx901cuk_K7kaK4dK_bn2E_4dgk_BxAA_E0XS1VtUi130'
        }
        return self.get(uri, params)

    def get_aweme_detail(self, aweme_id: str) -> Any:
        """Get note detail"""
        try:
            return self.get_video_by_id(aweme_id)
        except requests.RequestException as ex:
            logger.error(f"[DouYinCrawler.get_aweme_detail] Get aweme detail error: {ex}")
            return None
        except KeyError as ex:
            logger.error(
                f"[DouYinCrawler.get_aweme_detail] have not fund note detail aweme_id:{aweme_id}, err: {ex}")
            return None

    def get_all_user_aweme_posts(self, sec_user_id: str, CRAWLER_MAX_NOTES_COUNT=20):
        posts_has_more = 1
        max_cursor = ""
        result = []
        while posts_has_more == 1 and len(result) < CRAWLER_MAX_NOTES_COUNT:
            aweme_post_res = self.get_user_aweme_posts(sec_user_id, max_cursor)
            posts_has_more = aweme_post_res.get("has_more", 0)
            max_cursor = aweme_post_res.get("max_cursor")
            aweme_list = aweme_post_res.get("aweme_list") if aweme_post_res.get("aweme_list") else []
            logger.info(
                f"[DOUYINClient.get_all_user_aweme_posts] got sec_user_id:{sec_user_id} video len : {len(aweme_list)}")
            time.sleep(random.uniform(2.5, 5.3))
            if aweme_list:
                aweme_list = self.fetch_creator_notes_detail(aweme_list)
            result.extend(aweme_list)
        return result

    def fetch_creator_notes_detail(self, aweme_list: List[Dict]):
        """
        Concurrently obtain the specified post list and save the data
        """
        note_details = []
        for post_item in aweme_list:
            res = self.get_aweme_detail(post_item.get("aweme_id"))
            if res:
                aweme_item = self.update_douyin_aweme(res)
            else:
                aweme_item = None
            if aweme_item is not None:
                aweme_id = aweme_item.get("aweme_id")
                comments = self.get_comments(aweme_id=aweme_id, CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=30)
                comments = self.batch_update_dy_aweme_comments(aweme_id, comments)
                aweme_item.update({'comments': comments})
                note_details.append(aweme_item)
            time.sleep(random.uniform(2.5, 6.3))
        return note_details

    def get_video_by_id(self, aweme_id: str) -> Any:
        """
        DouYin Video Detail API
        :param aweme_id:
        :return:
        """
        params = {
            "aweme_id": aweme_id,
            "request_source": 600,
            "origin_type": "video_page"
        }
        headers = self.headers.copy()
        del headers["Origin"]

        # 确保调用 __process_req_params 来处理参数
        self.__process_req_params(params, headers, "/aweme/v1/web/aweme/detail/", "GET")

        # 使用处理后的参数进行请求
        return self.request(
            method="GET",
            url=f"{self._host}/aweme/v1/web/aweme/detail/",
            params=params,
            headers=headers
        ).get("aweme_detail", {})

    def update_douyin_aweme(self, aweme_item: Dict):
        aweme_id = aweme_item.get("aweme_id")
        user_info = aweme_item.get("author", {})
        interact_info = aweme_item.get("statistics", {})
        video_info = aweme_item.get("video", {})
        video_uri = video_info.get('play_addr').get('uri')
        if "https" not in video_uri:
            video_uri = "https://www.douyin.com/aweme/v1/play/?" + video_uri
        if aweme_item.get("aweme_type") == 0:
            aweme_type = "video"
        else:
            aweme_type = "note"
        save_content_item = {
            "aweme_id": aweme_id,
            "aweme_type": aweme_type if aweme_type == "video" else "article",
            "title": aweme_item.get("desc", ""),
            "desc": aweme_item.get("desc", ""),
            "create_time": datetime.fromtimestamp(aweme_item.get("create_time")).strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": user_info.get("uid"),
            "sec_uid": user_info.get("sec_uid"),
            "short_user_id": user_info.get("short_id"),
            "user_unique_id": user_info.get("unique_id"),
            "user_signature": user_info.get("signature"),
            "nickname": user_info.get("nickname"),
            "avatar": user_info.get("avatar_thumb", {}).get("url_list", [""])[0],
            "liked_count": str(interact_info.get("digg_count")),
            "collected_count": str(interact_info.get("collect_count")),
            "comment_count": str(interact_info.get("comment_count")),
            "share_count": str(interact_info.get("share_count")),
            "ip_location": aweme_item.get("ip_label", ""),
            "aweme_url": f"https://www.douyin.com/{aweme_type}/{aweme_id}",
            "videoUrl": video_uri
        }
        logger.info(
            f"[DouYinCrawler.update_douyin_aweme] douyin aweme id:{aweme_id}, title:{save_content_item.get('title')}")
        return save_content_item

    def get_aweme_comments(self, aweme_id: str, cursor: int = 0, count: int = 20):
        """get note comments
        """
        uri = "/aweme/v1/web/comment/list/"
        params = {
            "aweme_id": aweme_id,
            "cursor": cursor,
            "count": count,
            "item_type": 0,
            "whale_cut_token": "",
            "cut_version": "1",
            "rcFT": ""
        }
        return self.get(uri, params)

    def get_aweme_all_comments(
            self,
            aweme_id: str,
            crawl_interval: float = 2.5,
            max_count: int = 10,
    ):
        """
        获取帖子的所有评论，包括子评论
        :param aweme_id: 帖子ID
        :param crawl_interval: 抓取间隔
        :param max_count: 一次帖子爬取的最大评论数量
        :return: 评论列表
        """
        result = []
        comments_has_more = 1
        comments_cursor = 0
        while comments_has_more and len(result) < max_count:
            comments_res = self.get_aweme_comments(aweme_id, comments_cursor)
            comments_has_more = comments_res.get("has_more", 0)
            comments_cursor = comments_res.get("cursor", 0)
            comments = comments_res.get("comments", [])
            if not comments:
                continue
            if len(result) + len(comments) > max_count:
                comments = comments[:max_count - len(result)]
            result.extend(comments)
            time.sleep(crawl_interval)
        return result

    def get_comments(self, aweme_id: str, CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=20):
        try:
            # 将视频ID传递给 get_aweme_all_comments 方法
            res = self.get_aweme_all_comments(
                aweme_id=aweme_id,
                crawl_interval=random.randint(1, 5),
                max_count=CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES
            )
            logger.info(
                f"[DouYinCrawler.get_comments] aweme_id: {aweme_id} comments have all been obtained and filtered ...")
            return res
        except requests.RequestException as e:
            logger.error(f"[DouYinCrawler.get_comments] aweme_id: {aweme_id} get comments failed, error: {e}")
            return None

    def update_dy_aweme_comment(self, aweme_id: str, comment_item: Dict):
        """更新评论信息，添加企业认证字段"""
        comment_aweme_id = comment_item.get("aweme_id")
        if aweme_id != comment_aweme_id:
            logger.error(
                f"[DouYinCrawler.update_dy_aweme_comment] comment_aweme_id: {comment_aweme_id} != aweme_id: {aweme_id}")
            return
        user_info = comment_item.get("user", {})
        comment_id = comment_item.get("cid")
        parent_comment_id = comment_item.get("reply_id", "0")
        avatar_info = user_info.get("avatar_medium", {}) or user_info.get("avatar_300x300", {}) or user_info.get(
            "avatar_168x168", {}) or user_info.get("avatar_thumb", {}) or {}
        save_comment_item = {
            "comment_id": comment_id,
            "create_time": comment_item.get("create_time"),
            "ip_location": comment_item.get("ip_label", ""),
            "aweme_id": aweme_id,
            "content": comment_item.get("text"),
            "user_id": user_info.get("uid"),
            "sec_uid": user_info.get("sec_uid"),
            "short_user_id": user_info.get("short_id"),
            "user_unique_id": user_info.get("unique_id"),
            "user_signature": user_info.get("signature"),
            "nickname": user_info.get("nickname"),
            "avatar": avatar_info.get("url_list", [""])[0],
            "sub_comment_count": str(comment_item.get("reply_comment_total", 0)),
            "like_count": comment_item.get("digg_count") if comment_item.get("digg_count") else 0,
            "parent_comment_id": parent_comment_id,
            # 新增企业认证字段
            "enterprise_verify_reason": user_info.get("enterprise_verify_reason", "")
        }
        logger.info(
            f"[DouYinCrawler.update_dy_aweme_comment] douyin aweme comment: {comment_id}, content: {save_comment_item.get('content')}")
        return save_comment_item

    def batch_update_dy_aweme_comments(self, aweme_id: str, comments: List[Dict]):
        all_comments = []
        if not comments:
            return
        for comment_item in comments:
            comment = self.update_dy_aweme_comment(aweme_id, comment_item)
            if comment:
                all_comments.append(comment)
        return all_comments

    def start(self, **args):
        self.launch_browser()
        logger.info(
            "[DouYinCrawler.start] Begin create Douyin API client ..."
        )
        if self.pong():
            if args.get("crawle_type") == "search":
                self.search()
            elif args.get("crawle_type") == "creators":
                CREATOR_ID_LIST = args.get("CREATOR_ID_LIST")
                CRAWLER_MAX_NOTES_COUNT = args.get("CRAWLER_MAX_NOTES_COUNT")
                self.get_creators_notes(CREATOR_ID_LIST=CREATOR_ID_LIST,
                                        CRAWLER_MAX_NOTES_COUNT=CRAWLER_MAX_NOTES_COUNT)
            else:
                pass
        else:
            logger.info(
                "[DouYinCrawler.start] create Douyin API client failed,maybe cookies is expired or connected refuse,exit now."
            )
            exit(1)


# 测试代码
if __name__ == "__main__":
    k = DouyinCrawler()
    k.launch_browser()
    # print(k.pong())
    k.search()  # 测试搜索
    # k.get_video_by_id("7564960660661911717")
    # k.get_aweme_all_comments(aweme_id="7564960660661911717")