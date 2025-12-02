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
from scipy.stats import randint

curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
rootPath = os.path.split(rootPath)[0]
sys.path.insert(0, os.path.split(rootPath)[0])
from app.util.util import Kafka
from app.util.util import logger
from tenacity import retry, stop_after_attempt, wait_fixed
from playwright.sync_api import BrowserContext, Page, sync_playwright,Cookie,BrowserType
from help_get import convert_cookies,get_msToken,get_webid,ABogus,BrowserFingerprintGenerator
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
        return os.path.exists('dy_cookies.pkl')

    def load_cookies(self,path):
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
               #"User-Agent": self.playwright_page.evaluate("() => navigator.userAgent"),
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
        return self.request(method="GET", url=f"{self._host}{uri}", params=params, headers=headers)

    def post(self, uri: str, data: dict, headers: Optional[Dict] = None):
        self.__process_req_params(data, headers)
        headers = headers or self.headers
        return self.request(method="POST", url=f"{self._host}{uri}", data=data, headers=headers)

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
    def request(self, method, url, **kwargs):
        cookiejar = cookiejar_from_dict(self.cookie_dict)
        self.session.cookies=cookiejar
        response = self.session.request(method, url, **kwargs)
        response.encoding = 'utf-8'
        try:
            if response.text == "" or response.text == "blocked":
                logger.error(f"request params incrr, response.text: {response}")
                raise Exception("account blocked")
            return response.json()
        except json.decoder.JSONDecodeError as e:
            raise Exception(f"{e}, {response.text}")

    def search_info_by_keyword(
            self,
            keyword: str,
            offset: int = 0,
            search_channel: str = "aweme_general",#(综合:aweme_general|视频:aweme_video_web|用户:aweme_user_web|直播:aweme_live)
            sort_type: int = 2, #(0-综合，1-最多点赞，2-最新发布)
            publish_time: int = 1, #(0-不限，1-1天,7-一周,180-半年)
            # search_id: str = ""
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
            'search_source': 'tab_search',#switch_tab
            'query_correct_type': '1',
            'is_filter_search': '0',
            'from_group_id': '7378810571505847586',
            'offset': offset,
            'count': '15',
            'need_filter_settings': '1',
            'list_type': 'multi',
            # 'search_id': search_id,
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

    def search(self,KEYWORDS:list,START_PAGE:int = 1,CRAWLER_MAX_NOTES_COUNT:int = 15) -> None:
        logger.info("[DouYinCrawler.search] Begin search douyin keywords")
        dy_limit_count = 10  # douyin limit page fixed value
        if CRAWLER_MAX_NOTES_COUNT < dy_limit_count:
           CRAWLER_MAX_NOTES_COUNT = dy_limit_count
        start_page = START_PAGE  # start page number
        for keyword in KEYWORDS:
            notes = []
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
                                                                            # search_id=dy_search_id
                                                                            )
                    time.sleep(random.randint(1,5))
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
                    data = self.update_douyin_aweme(aweme_item=aweme_info)
                    aweme_id = data.get("aweme_id")
                    comments = self.get_comments(aweme_id=aweme_id,CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=30)
                    comments = self.batch_update_dy_aweme_comments(aweme_id,comments)
                    data.update({'comments': comments})
                    notes.append(data)
                    if len (notes) ==10:
                       datas = self.data_model(notes,"搜索")
                       if datas:
                          self.data_store(datas)
                          notes = []
            if len(notes) > 0:
                datas = self.data_model(notes,"搜索")
                if datas:
                    self.data_store(datas)
            logger.info(f"[DouYinCrawler.search] keyword:{keyword}, aweme_list:总条数,{len(aweme_list)},{','.join(aweme_list[0:3])}...")

    def get_creators_notes(self,CREATOR_ID_LIST:list,CRAWLER_MAX_NOTES_COUNT=20):
        """
        Get the information and videos of the specified creator
        """
        logger.info("[DouYinCrawler.get_creators_notes] Begin get douyin creator notes ")
        for user_id in CREATOR_ID_LIST:
            logger.info(
                f"[DouYinCrawler.get_creators_notes] search Douyin user_id: {user_id}"
            )
            all_notes_list = self.get_all_user_aweme_posts(sec_user_id=user_id,CRAWLER_MAX_NOTES_COUNT=CRAWLER_MAX_NOTES_COUNT)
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

    def get_all_user_aweme_posts(self, sec_user_id: str,CRAWLER_MAX_NOTES_COUNT=20):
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
            time.sleep(random.randint(1,5))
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
            time.sleep(random.randint(1,5))
        return note_details
    def get_video_by_id(self, aweme_id: str) -> Any:
        """
        DouYin Video Detail API
        :param aweme_id:
        :return:
        """
        params = {
            "aweme_id": aweme_id
        }
        headers = self.headers.copy()
        del headers["Origin"]
        res = self.get("/aweme/v1/web/aweme/detail/", params, headers)
        return res.get("aweme_detail", {})

    def update_douyin_aweme(self,aweme_item: Dict):
        aweme_id = aweme_item.get("aweme_id")
        user_info = aweme_item.get("author", {})
        interact_info = aweme_item.get("statistics", {})
        video_info = aweme_item.get("video", {})
        video_uri = video_info.get('play_addr').get('uri')
        if "https" not in video_uri:
            video_uri = "https://www.douyin.com/aweme/v1/play/?"+video_uri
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

    def get_aweme_all_comments(
            self,
            aweme_id: str,
            crawl_interval: float = 1.0,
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

    def get_comments(self, aweme_id: str,CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=20):
        try:
            # 将关键词列表传递给 get_aweme_all_comments 方法
            res = self.get_aweme_all_comments(
            aweme_id=aweme_id,
            crawl_interval=random.randint(1,5),
            max_count=CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES
            )
            logger.info(
                f"[DouYinCrawler.get_comments] aweme_id: {aweme_id} comments have all been obtained and filtered ...")
            return res
        except requests.RequestException as e:
            logger.error(f"[DouYinCrawler.get_comments] aweme_id: {aweme_id} get comments failed, error: {e}")
            return None

    def update_dy_aweme_comment(self,aweme_id: str, comment_item: Dict):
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
            "parent_comment_id": parent_comment_id
        }
        logger.info(
            f"[DouYinCrawler.update_dy_aweme_comment] douyin aweme comment: {comment_id}, content: {save_comment_item.get('content')}")
        return save_comment_item

    def batch_update_dy_aweme_comments(self,aweme_id: str, comments: List[Dict]):
        all_comments = []
        if not comments:
            return
        for comment_item in comments:
            comment = self.update_dy_aweme_comment(aweme_id, comment_item)
            if comment:
                all_comments.append(comment)
        return all_comments

    def data_model(self,datas,crawler_type):
        if isinstance(datas, list):
            model_schema = ['thirdId', 'websiteName', 'channelName', 'sourceType', 'newsType', 'contentType', 'link',
                          'province', 'area',
                          'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content',
                          'mark',
                          'commentList']
            model_schema = {i: '' for i in model_schema}
            mark_schema = {'sharecount': 0, 'commentcount': 0, 'likecount': 0, 'favoritecount': 0,
                          'fanscount': 0}
            comment_schema = {"area":"",
                           "avatar": "",
                           "author": "",
                           "content": "",
                           "mark":{"sharecount": 0,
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
                    tmp_mark_schema.update({
                           'sharecount': int(data.get('share_count', '0')),
                           'commentcount': int(data.get('comment_count', '0')),
                           'likecount': int(data.get('liked_count', '0')),
                           'favoritecount': int(data.get('collected_count', '0')),
                           'fanscount': 0
                           })
                    tmp_model_schema.update({
                           'thirdId': data.get('aweme_id'),
                           'websiteName': "抖音",
                           'channelName': crawler_type, #####
                           'sourceType': "社交平台",
                           'newsType': "社交",
                           'contentType': data.get('aweme_type'),
                           'link': data.get('aweme_url',''),
                           'avatar':data.get('avatar',''),
                           'author':data.get('nickname',''),
                           'title': data.get('title',''),
                           'publishedTime': data.get('create_time',''),
                           #'publishedTime':datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                           'content': data.get('desc',''),
                           'videoUrl': data.get('videoUrl',''),
                           'imgUrls':data.get('image_list',''),
                           'mark': tmp_mark_schema,
                           'commentList': [{
                           "area": i.get('ip_location',''),
                           "avatar": i.get('avatar',''),
                           "author": i.get('nickname',''),
                           "content": i['content'],
                           "mark": {"sharecount": 0,
                                    "commentcount": int(i.get('sub_comment_count', '0')),
                                    "likecount": int(i.get('like_count', '0')),
                                    "favoritecount": 0,
                                    "fanscount": 0
                                    }
                           } for i in data['comments']] if data.get('comments') else []
                           })
                    results.append(tmp_model_schema)
                except Exception as e:
                    logger.error(f"[DouYinCrawler.data_model] data formated faild,message:{e},{data}")
                    pass
            return results
        else:
            logger.error(f"[DouYinCrawler.data_model] datas can not  formated ,errr: a {type(datas)} is not needed. ")
            return
    def data_store(self,datas):
        config = {
            "sourceCode": "douyin",
            "workName": "douyin_work",
            "ip": "192.168.19.201",
            "taskJob": "mp_douyin_v2",
            "collectTime": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        if isinstance(datas,list) and len(datas)>0:
           msg_schema = {'config': config, 'news': datas}
           msg = str(json.dumps(msg_schema, ensure_ascii=False))
           k = Kafka(['192.168.19.112:9092', '192.168.19.113:9092', '192.168.19.114:9092'], 'search_news')
           logger.info(f"[DouYinCrawler.data_store] sendMsg to kafka,complete.")
           k.send_message(msg)

    def start(self,**args):
        self.launch_browser()
        logger.info(
            "[DouYinCrawler.start] Begin create Douyin API client ..."
        )
        if self.pong():
            if args.get("crawle_type") == "search":
                keywords = args.get('keywords')
                start_page = args.get("start_page")
                CRAWLER_MAX_NOTES_COUNT = args.get("CRAWLER_MAX_NOTES_COUNT")
                self.search(keywords,start_page,CRAWLER_MAX_NOTES_COUNT)
            elif args.get("crawle_type") == "creators":
                CREATOR_ID_LIST = args.get("CREATOR_ID_LIST")
                CRAWLER_MAX_NOTES_COUNT = args.get("CRAWLER_MAX_NOTES_COUNT")
                self.get_creators_notes(CREATOR_ID_LIST=CREATOR_ID_LIST,CRAWLER_MAX_NOTES_COUNT=CRAWLER_MAX_NOTES_COUNT)
            else:
                pass
        else:
            logger.info(
                "[DouYinCrawler.start] create Douyin API client failed,maybe cookies is expired or connected refuse,exit now."
            )
            exit(1)


# k = DouyinCrawler()
#k.launch_browser()
# #s1 = ["河南 中石化 ","河南 中国石化 ","河南 中石油 ","河南 中国石油 "]
# #s1 = ["中石化 ","中国石化 "]
# s2 = ["油品质量问题","计量问题","服务问题","经验规范问题","油品安全、环境问题","便利店问题","设施问题"]
# #ss = [a+b for a in s1 for b in s2]
# s2 = ["小鹿妈妈"]
# #print (ss)
# k.start(keywords=s2,crawle_type="search",start_page=1,CRAWLER_MAX_NOTES_COUNT=100) #search
# #k.start(CREATOR_ID_LIST=["MS4wLjABAAAAYUDVULoDbaA8RchgWjwIIBVBccJQ0Xn5n0mzJfMIlQ8"],crawle_type="creators",CRAWLER_MAX_NOTES_COUNT=20) #Creator，userid在http中可以看到


k = DouyinCrawler()
k.launch_browser()
print(k.pong())
print (k.cookie_str)
# k.search(["美妆"])
# print(k.get_aweme_detail('7484497760004197689'))
print(k.get_user_aweme_posts(sec_user_id='MS4wLjABAAAAg6hOVkoditeAYkvYhlZiNUQQK-LyAPjmot3rLBTBMDUGc7EevcXPoVDNbQD88dw4',max_cursor="").get("has_more"))
# print(k.get_all_user_aweme_posts(sec_user_id='MS4wLjABAAAATJPY7LAlaa5X-c8uNdWkvz0jUGgpw4eeXIwu_8BhvqE'))
# print (k.get_aweme_comments(aweme_id="7480748459457367330",cursor=0))
# print(k.get_creators_notes(['MS4wLjABAAAAYUDVULoDbaA8RchgWjwIIBVBccJQ0Xn5n0mzJfMIlQ8'],CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=20))





