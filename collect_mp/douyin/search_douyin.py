# -*- coding: utf-8 -*-
from typing import Dict, List, Optional, Union, AnyStr, Any,Tuple
import requests
import json
import random
from urllib.parse import urlencode,quote
from requests.utils import cookiejar_from_dict,dict_from_cookiejar
from tenacity import retry, stop_after_attempt, wait_fixed
from playwright.sync_api import BrowserContext, Page, sync_playwright,Cookie,BrowserType
from app.util.douyin_util import convert_cookies,get_msToken,get_webid,ABogus,BrowserFingerprintGenerator
from app.util.douyin_cookies import cookies
from fake_useragent import UserAgent
from app.util.proxy import proxy_list
import logging
import datetime

logger = logging.getLogger(__name__)

proxy = random.choice(proxy_list)

ua = UserAgent()

#/aweme/v1/web/live/search/'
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
    def launch_browser(self):
           self.cookie_str, self.cookie_dict = convert_cookies(
                    cookies
                )
           self.headers = {
               #"User-Agent": self.playwright_page.evaluate("() => navigator.userAgent"),
               "User-Agent": ua.random,
               "Cookie": self.cookie_str,
               "Host": "www.douyin.com",
               "Origin": "https://www.douyin.com/",
               "Referer": "https://www.douyin.com/",
               "Content-Type": "application/json;charset=UTF-8"
           }

    def __process_req_params(
            self, params: Optional[Dict] = None, headers: Optional[Dict] = None
    ):

        if not params:
            return
        headers = headers or self.headers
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
            "webid": get_webid(),
            "msToken": get_msToken()
        }
        params.update(common_params)
        query_string = urlencode(params)
        chrome_fp = BrowserFingerprintGenerator.generate_fingerprint("Chrome")
        abogus = ABogus(user_agent=headers["User-Agent"], fp=chrome_fp)
        abogus=abogus.generate_abogus(params=query_string, request = "GET")[1]
        params.update({'a_bogus':abogus})

    def get(self, uri: str, params: Optional[Dict] = None, headers: Optional[Dict] = None):
        """
        GET请求
        """
        self.__process_req_params(params, headers)
        headers = headers or self.headers
        return self.request(method="GET", url=f"{self._host}{uri}", params=params, headers=headers,proxies=proxy)

    def post(self, uri: str, data: dict, headers: Optional[Dict] = None):
        self.__process_req_params(data, headers)
        headers = headers or self.headers
        return self.request(method="POST", url=f"{self._host}{uri}", data=data, headers=headers,proxies=proxy)

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
    def request(self, method, url, **kwargs):
        cookiejar = cookiejar_from_dict(self.cookie_dict)
        self.session.cookies=cookiejar
        response = self.session.request(method, url, **kwargs)
        response.encoding = 'utf-8'
        try:
            if response.text == "" or response.text == "blocked":
                logger.error(f"request params incrr, response.text: {response.text}")
                return
            return response.json()
        except json.decoder.JSONDecodeError as e:
            logger.error(e)
            return

    def search_livecast_by_keyword(
            self,
            keyword: str,
            offset: int = 0,
            search_channel: str = "aweme_general",#(综合:aweme_general|视频:aweme_video_web|用户:aweme_user_web|直播:aweme_live)
            sort_type: int = 0, #(0-综合，1-最多点赞，2-最新发布)
            publish_time: int = 0, #(0-不限，1-1天,7-一周,180-半年)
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
            'search_source': 'switch_tab',
            'query_correct_type': '1',
            'is_filter_search': '0',
            'from_group_id': '7378810571505847586',
            'offset': offset,
            'count': '10',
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
        referer_url = f"https://www.douyin.com/user/MS4wLjABAAAAgMBUo78XiI-PlTVizeuvjyeW8NBEoESLS0TRDw_rWSUMzbcY0nreowkCEcc2-0eo/search/{keyword}?type=live"
        headers = self.headers.copy()
        headers["Referer"] = quote(referer_url, safe=':/')
        res = self.get("/aweme/v1/web/live/search/", query_params, headers=headers)
        items = []
        if res and res['data'] != []:
           response = {
                'state': res['status_code'],
                'has_more': res['has_more'],
                'cursor': res['cursor'],
                'offset': offset,
                'data': []
            }
           for item in res['data']:
               data = {}
               data.update(
                   {
                       'room_id':item['lives']['aweme_id'],
                       'websiteName': "抖音",
                       'author_id':item['lives']['author']['short_id'],
                       'author':item['lives']['author']['nickname'],
                       'avatar_thumb':item['lives']['author']['avatar_thumb']['url_list'][0],
                       'room_cover':item['lives']['author']['room_cover']['url_list'][0],
                       'live_url':"https://live.douyin.com/" + str(json.loads(item['lives']['rawdata'])['owner']['web_rid']),
                       'live_title':json.loads(item['lives']['rawdata'])['title'],
                       'video_feed_tag':json.loads(item['lives']['rawdata'])['video_feed_tag'],
                       'like_count':json.loads(item['lives']['rawdata']).get('like_count', 0),
                       'total_user':json.loads(item['lives']['rawdata'])['stats']['total_user'],
                       'create_time':datetime.datetime.strftime(datetime.datetime.fromtimestamp(json.loads(item['lives']['rawdata'])['create_time']),"%Y-%m-%d %H:%M:%S")
                   }
                   )
               items.append(data)
           response.update({'data':items})
        elif res and res['data'] == []:
            response = {
                'state': res['status_code'],
                'has_more': res['has_more'],
                'cursor': res['cursor'],
                'offset': offset,
                'data': []
            }
        else:
            response = None
        return response

def dy_live_search(keyword,offset):
    k = DouyinCrawler()
    k.launch_browser()
    return k.search_livecast_by_keyword(keyword,offset)

print (dy_live_search("中国石化",0))




