# -*- coding: utf-8 -*-
import sys
import os
from typing import Dict, List, Optional, Union, AnyStr, Any,Tuple
import pickle
import requests
import json
import re
import random
from urllib.parse import urlencode,quote
import time
from bs4 import BeautifulSoup
from datetime import datetime

from requests import RequestException
from requests.utils import cookiejar_from_dict,dict_from_cookiejar
curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
rootPath = os.path.split(rootPath)[0]
sys.path.insert(0, os.path.split(rootPath)[0])
from app.util.util import Kafka
from app.util.util import logger
from tenacity import retry, stop_after_attempt, wait_fixed
from playwright.sync_api import BrowserContext, Page, sync_playwright,Cookie,BrowserType
from help_get import get_web_id,convert_cookies,get_a_bogus,get_msToken,get_webid
from fake_useragent import UserAgent
ua = UserAgent()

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
    def check_cookie_file(self):
        return os.path.exists('dy_session.pkl')

    def load_storage(self,path):
        with open(path, 'rb') as file:

            storage = pickle.load(file)
            logger.info(
                f"[DouYinCrawler.load_storage] Storage state loaded from {path}"
            )
        return storage

    def launch_browser(self,playwright):
        logger.info(
            "[DouYinCrawler.launch_browser] Begin create browser context ..."
        )
        if self.check_cookie_file():
           browser = playwright.chromium.launch(headless=True, chromium_sandbox=False,args=['--disable-gpu'])
           self.browser_context = browser.new_context(storage_state=self.load_storage('dy_session.pkl'))
           self.browser_context.add_init_script(path="libs/stealth.min.js")
           self.playwright_page = self.browser_context.new_page()
           self.playwright_page.goto(self.index_url)
           self.playwright_page.wait_for_load_state("domcontentloaded")
           self.cookie_str, self.cookie_dict = convert_cookies(
                    self.browser_context.cookies()
                )
           self.headers = {
               "User-Agent": self.playwright_page.evaluate("() => navigator.userAgent"),
               #"User-Agent": ua.random,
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

    def pong(self, browser_context: BrowserContext) -> bool:
        local_storage = self.playwright_page.evaluate("() => window.localStorage")
        if local_storage.get("HasUserLogin", "") == "1":
            return True

        _, cookie_dict = convert_cookies(browser_context.cookies())
        return cookie_dict.get("LOGIN_STATUS") == "1"

    def __process_req_params(
            self, uri: str, params: Optional[Dict] = None, headers: Optional[Dict] = None,
            request_method="GET"
    ):

        if not params:
            return
        headers = headers or self.headers
        local_storage: Dict = self.playwright_page.evaluate("() => window.localStorage")  # type: ignore
        common_params = {
            "device_platform": "webapp",
            "aid": "6383",
            "channel": "channel_pc_web",
            "version_code": "190600",
            "version_name": "19.6.0",
            "update_version_code": "170400",
            "pc_client_type": "1",
            "cookie_enabled": "true",
            "browser_language": "zh-CN",
            "browser_platform": "MacIntel",
            "browser_name": "Chrome",
            "browser_version": "125.0.0.0",
            "browser_online": "true",
            "engine_name": "Blink",
            "os_name": "Mac OS",
            "os_version": "10.15.7",
            "cpu_core_num": "8",
            "device_memory": "8",
            "engine_version": "109.0",
            "platform": "PC",
            "screen_width": "2560",
            "screen_height": "1440",
            'effective_type': '4g',
            "round_trip_time": "50",
            #"webid": get_web_id(),
            "webid": get_webid(),
            #"msToken": local_storage.get("xmst"),
            "msToken": get_msToken(),
        }
        params.update(common_params)
        query_string = urlencode(params)

        # 20240927 a-bogus更新（JS版本）
        post_data = {}
        if request_method == "GET":
            post_data = params
        a_bogus = get_a_bogus(uri, query_string, post_data, headers["User-Agent"], self.playwright_page)
        #params["a_bogus"] = a_bogus
        params.update({'a_bogus':a_bogus})

    def get(self, uri: str, params: Optional[Dict] = None, headers: Optional[Dict] = None):
        """
        GET请求
        """
        self.__process_req_params(uri, params, headers)
        headers = headers or self.headers
        return self.request(method="GET", url=f"{self._host}{uri}", params=params, headers=headers)

    def post(self, uri: str, data: dict, headers: Optional[Dict] = None):
        self.__process_req_params(uri, data, headers)
        headers = headers or self.headers
        return self.request(method="POST", url=f"{self._host}{uri}", data=data, headers=headers)

    def request(self, method, url, **kwargs):
        cookiejar = cookiejar_from_dict(self.cookie_dict)
        self.session.cookies=cookiejar
        response = self.session.request(method, url, **kwargs)
        response.encoding = 'utf-8'
        #print (response.text)
        try:
            if response.text == "" or response.text == "blocked":
                logger.error(f"request params incrr, response.text: {response.text}")
                raise Exception("account blocked")
            return response.json()
        except json.decoder.JSONDecodeError as e:
            raise Exception(f"{e}, {response.text}")

    def search_info_by_keyword(
            self,
            keyword: str,
            offset: int = 0,
            search_channel: str = "aweme_live",#(综合:aweme_general|视频:aweme_video_web|用户:aweme_user_web|直播:aweme_live)
            sort_type: int = 2, #(0-综合，1-最多点赞，2-最新发布)
            publish_time: int = 1, #(0-不限，1-1天,7-一周,180-半年)
            search_id: str = ""
    ):
        """
        DouYin Web Search API
        :param keyword:
        :param offset:
        :param search_channel:
        :param sort_type:
        :param publish_time: ·
        :param search_id: ·
        :return:
        """
        query_params = {
            'search_channel': search_channel,
            'enable_history': '1',
            'keyword': keyword,
            'search_source': 'tab_search',
            'query_correct_type': '1',
            'is_filter_search': '0',
            'from_group_id': '7378810571505847586',
            'offset': offset,
            'count': '15',
            'need_filter_settings': '1',
            'list_type': 'multi',
            'search_id': search_id,
        }
        if sort_type != 0 or publish_time != 0:
            query_params["filter_selected"] = json.dumps({
                "sort_type": str(sort_type),
                "publish_time": str(publish_time)
            })
            query_params["is_filter_search"] = 1
            query_params["search_source"] = "tab_search"
        referer_url = f"https://www.douyin.com/search/{keyword}?aid=f594bbd9-a0e2-4651-9319-ebe3cb6298c1&type=general"
        headers = self.headers.copy()
        headers["Referer"] = quote(referer_url, safe=':/')
        return self.get("/aweme/v1/web/general/search/single/", query_params, headers=headers)

    def search(self,KEYWORDS:list,START_PAGE:int = 1,CRAWLER_MAX_NOTES_COUNT:int = 10,) -> None:
        logger.info("[DouYinCrawler.search] Begin search douyin keywords")
        dy_limit_count = 10  # douyin limit page fixed value
        if CRAWLER_MAX_NOTES_COUNT < dy_limit_count:
           CRAWLER_MAX_NOTES_COUNT = dy_limit_count
        start_page = START_PAGE  # start page number
        for keyword in KEYWORDS:
            logger.info(f"[DouYinCrawler.search] Current keyword: {keyword}")
            aweme_list: List[str] = []
            page = 0
            dy_search_id = ""
            while (page - start_page + 1) * dy_limit_count <= CRAWLER_MAX_NOTES_COUNT:
                if page < start_page:
                    logger.info(f"[DouYinCrawler.search] Skip {page}")
                    page += 1
                    continue
                try:
                    logger.info(f"[DouYinCrawler.search] search douyin keyword: {keyword}, page: {page}")
                    posts_res = self.search_info_by_keyword(keyword=keyword,
                                                                            offset=page * dy_limit_count - dy_limit_count,
                                                                            publish_time=1,
                                                                            search_id=dy_search_id
                                                                            )
                   # print (posts_res)
                except RequestException as e:
                    logger.error(f"[DouYinCrawler.search] search douyin keyword: {keyword} failed! {e}")
                    break
                page += 1
                if "data" not in posts_res:
                    logger.error(
                        f"[DouYinCrawler.search] search douyin keyword: {keyword} failed，账号也许被风控了。")
                    break
                dy_search_id = posts_res.get("extra", {}).get("logid", "")
                for post_item in posts_res.get("data"):
                    try:
                        aweme_info: Dict = post_item.get("aweme_info") or \
                                           post_item.get("aweme_mix_info", {}).get("mix_items")[0]
                    except TypeError:
                        continue
                    aweme_list.append(aweme_info.get("aweme_id", ""))
                    d = self.update_douyin_aweme(aweme_item=aweme_info)
                    #print (d)
            logger.info(f"[DouYinCrawler.search] keyword:{keyword}, aweme_list:总条数,{len(aweme_list)},{','.join(aweme_list[0:3])}...")

    def get_creators_and_videos(self,CREATOR_ID_LIST:list) -> None:
        """
        Get the information and videos of the specified creator
        """
        logger.info("[DouYinCrawler.get_creators_and_videos] Begin get douyin creators")
        for user_id in CREATOR_ID_LIST:
            creator_info: Dict = self.get_user_info(user_id)
            if creator_info:
                self.save_creator(user_id, creator=creator_info)

            # Get all video information of the creator
            all_video_list = self.get_all_user_aweme_posts(
                sec_user_id=user_id
            )

            video_ids = [video_item.get("aweme_id") for video_item in all_video_list]
            #self.batch_get_note_comments(video_ids)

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
            "count": 18,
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

    def get_all_user_aweme_posts(self, sec_user_id: str):
        posts_has_more = 1
        max_cursor = ""
        result = []
        while posts_has_more == 1:
            aweme_post_res = self.get_user_aweme_posts(sec_user_id, max_cursor)
            posts_has_more = aweme_post_res.get("has_more", 0)
            max_cursor = aweme_post_res.get("max_cursor")
            aweme_list = aweme_post_res.get("aweme_list") if aweme_post_res.get("aweme_list") else []
            logger.info(
                f"[DOUYINClient.get_all_user_aweme_posts] got sec_user_id:{sec_user_id} video len : {len(aweme_list)}")
            if aweme_list:
               aweme_list = self.fetch_creator_video_detail(aweme_list)
            result.extend(aweme_list)
        return result

    def fetch_creator_video_detail(self, video_list: List[Dict]):
        """
        Concurrently obtain the specified post list and save the data
        """
        note_details = []
        for post_item in video_list:
            res = self.get_aweme_detail(post_item.get("aweme_id"))
            aweme_item = self.update_douyin_aweme(res)
            if aweme_item is not None:
               note_details.append(aweme_item)
        return note_details


    def get_video_by_id(self, aweme_id: str) -> Any:
        """
        接口盒子DouYin Video/note Detail API
        :param aweme_id:
        :return:
        """
        host = "https://cn.apihz.cn/api/fun/douyin.php"
        params = {
            "id":"10003189",
            "key":"61656493c36cd87d2adc1be63e99ffbe",
            "url":f"https://www.douyin.com/note/{aweme_id}"
        }
        headers = {
            'User-Agent': ua.random,
            'Accept': '*/*',
            'Host': 'cn.apihz.cn',
            'Connection': 'keep-alive'
        }
        return requests.request("POST", host, headers=headers, data=params).json()

    def update_douyin_aweme(self,aweme_item: Dict):
        aweme_id = aweme_item.get("aweme_id")
        user_info = aweme_item.get("author", {})
        interact_info = aweme_item.get("statistics", {})
        video_info = aweme_item.get("video", {})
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
            "aweme_url": f"https://www.douyin.com/{aweme_type}/{aweme_id}"
        }
        logger.info(
            f"[DouYinCrawler.update_douyin_aweme] douyin aweme id:{aweme_id}, title:{save_content_item.get('title')}")
        return save_content_item

    def get_aweme_comments(self, aweme_id: str, cursor: int = 0):
        """get note comments

        """
        uri = "/aweme/v1/web/comment/list/"
        params = {
            "aweme_id": aweme_id,
            "cursor": cursor,
            "count": 20,
            "item_type": 0
        }
        return self.get(uri, params)

with sync_playwright() as p:
    k = DouyinCrawler()
    k.launch_browser(p)
    k.search(["大王来巡山"])
    #print(k.get_aweme_detail('7480443493039476008'))
    #print(k.get_user_aweme_posts(sec_user_id='MS4wLjABAAAATJPY7LAlaa5X-c8uNdWkvz0jUGgpw4eeXIwu_8BhvqE',max_cursor=""))
    print (k.get_aweme_comments(aweme_id="7480748459457367330",cursor=0))





