# -*- coding: utf-8 -*-
import sys
import os
from typing import Dict, List, Optional, Union, AnyStr, Any, Tuple
import pickle
import requests
import json
import re
import random
from urllib.parse import urlencode
import time
from bs4 import BeautifulSoup
from datetime import datetime
from datetime import timedelta
from requests.utils import cookiejar_from_dict, dict_from_cookiejar

curPath = os.path.abspath(os.path.dirname(__file__))
rootPath = os.path.split(curPath)[0]
rootPath = os.path.split(rootPath)[0]
sys.path.insert(0, os.path.split(rootPath)[0])
from app.util.util import Kafka
# from app.util.util import logger
from tenacity import retry, stop_after_attempt, wait_fixed
from playwright.sync_api import BrowserContext, Page, sync_playwright, Cookie
from help_xhs import sign, get_search_id, convert_cookies
import logging
import logging.config
from fake_useragent import UserAgent

ua = UserAgent()


def init_loging_config():
    level = logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(name)s %(levelname)s (%(filename)s:%(lineno)d) - %(message)s",
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    _logger = logging.getLogger("MediaCrawler")
    _logger.setLevel(level)
    return _logger


logger = init_loging_config()


class XhsCrawler:
    playwright_page: Page
    browser_context: BrowserContext
    cookie_dict: Dict
    cookie_str: AnyStr
    headers: Any

    def __init__(
            self
    ):
        self._host = "https://edith.xiaohongshu.com"
        self._domain = "https://www.xiaohongshu.com"
        self.IP_ERROR_STR = "网络连接异常，请检查网络设置或重启试试"
        self.IP_ERROR_CODE = 300012
        self.NOTE_ABNORMAL_STR = "笔记状态异常，请稍后查看"
        self.NOTE_ABNORMAL_CODE = -510001
        self.session: requests.Session = requests.session()

    def start(self, keywords: list, crawle_type="search", start_page=1, CRAWLER_MAX_NOTES_COUNT=200, SearchSortType=""):
        with sync_playwright() as p:
            self.launch_browser(p)
            logger.info(
                "[XhsCrawler.create_xhs_client] Begin create xiaohongshu API client ..."
            )
            if self.pong():
                if crawle_type == "search":
                    self.search(keywords, start_page, CRAWLER_MAX_NOTES_COUNT, SearchSortType)
                elif crawle_type == "creators":
                    self.get_creators_notes(keywords)
                else:
                    pass
            else:
                logger.info(
                    "[XhsCrawler.create_xhs_client] create xiaohongshu API client failed,maybe cookies is expired or connected refuse,exit now."
                )
                exit(1)

    def get_creators_notes(self, user_ids) -> None:
        """Get creator's notes and retrieve their comment information."""
        logger.info(
            "[XhsCrawler.get_creators_notes] Begin get xiaohongshu notes by creators"
        )
        note_details = []
        for user_id in user_ids:
            # Get all note information of the creator
            try:
                logger.info(
                    f"[XhsCrawler.get_creators_notes] search xhs user_id: {user_id}"
                )
                all_notes_list = self.get_all_notes_by_creator(
                    user_id=user_id
                )
                for note_item in all_notes_list:
                    # note_ids.append(note_item.get("note_id"))
                    # xsec_tokens.append(note_item.get("xsec_token"))
                    d = self.get_note_detail_async_task(
                        note_id=note_item.get("note_id"),
                        xsec_source=note_item.get("xsec_source", ""),
                        xsec_token=note_item.get("xsec_token")
                    )
                    d = self.update_xhs_note(d)
                    # 针对专区超过两天的不采
                    if datetime.fromtimestamp(d.get("time") / 1000).date() < datetime.now().date() - timedelta(days=2):
                        break
                    time.sleep(random.randint(1, 5))
                    m = self.get_note_all_comments(
                        note_id=note_item.get("note_id"),
                        xsec_token=note_item.get("xsec_token"),
                        max_count=10
                    )
                    m = self.batch_update_xhs_note_comments(note_item.get("note_id"), m)
                    if isinstance(m, list):
                        d.update({"comments": m})
                    note_details.append(d)
                    logger.info(
                        f"[XhsCrawler.get_creators_notes] Note details: {note_details}"
                    )
                    if len(note_details) > 0:
                        datas = self.data_model(note_details)
                        if datas:
                            self.data_store(datas)
                            note_details = []
            except Exception as e:
                logger.error(
                    f"[XhsCrawler.get_creators_notes] Get note detail error {e}"
                )
                pass
            time.sleep(random.randint(1, 5))
        datas = self.data_model(note_details)
        if datas:
            self.data_store(datas)
            # note_details = []

    def search(self, keywords: list, start_page=1, CRAWLER_MAX_NOTES_COUNT=200, SearchSortType="") -> None:
        """Search for notes and retrieve their comment information."""
        logger.info(
            "[XhsCrawler.search] Begin search xiaohongshu keywords"
        )
        xhs_limit_count = 20  # xhs limit page fixed value
        note_details = []
        for keyword in keywords:
            logger.info(
                f"[XhsCrawler.search] Current search keyword: {keyword}"
            )
            page = 1
            search_id = get_search_id()
            while (
                    page - start_page + 1
            ) * xhs_limit_count <= CRAWLER_MAX_NOTES_COUNT:
                if page < start_page:
                    logger.info(f"[XhsCrawler.search] Skip page {page}")
                    page += 1
                    continue

                try:
                    logger.info(
                        f"[XhsCrawler.search] search xhs keyword: {keyword}, page: {page}"
                    )
                    # note_ids: List[str] = []
                    # xsec_tokens: List[str] = []
                    notes_res = self.get_note_by_keyword(
                        keyword=keyword,
                        search_id=search_id,
                        page=page,
                        sort="popularity_descending" if SearchSortType != "" else "general"
                    )
                    logger.info(
                        f"[XhsCrawler.search] Search notes res:{notes_res}"
                    )
                    if not notes_res or not notes_res.get("has_more", False):
                        logger.info("No more content!")
                        break

                    for post_item in notes_res.get("items", []):
                        # print (post_item)
                        if post_item.get("model_type") not in ["rec_query", "hot_query"]:
                            d = self.get_note_detail_async_task(
                                note_id=post_item.get("id"),
                                xsec_source=post_item.get("xsec_source", ""),
                                xsec_token=post_item.get("xsec_token")
                            )
                            d = self.update_xhs_note(d)
                            time.sleep(random.randint(1, 5))
                            m = self.get_note_all_comments(
                                note_id=post_item.get("id"),
                                xsec_token=post_item.get("xsec_token"),
                                max_count=10
                            )
                            m = self.batch_update_xhs_note_comments(post_item.get("id"), m)
                            if isinstance(m, list):
                                d.update({"comments": m})
                            note_details.append(d)

                    '''
                    for note_detail in note_details:
                        if note_detail:
                            self.update_xhs_note(note_detail)
                            #self.get_notice_media(note_detail)
                            #note_ids.append(note_detail.get("note_id"))
                            #xsec_tokens.append(note_detail.get("xsec_token"))
                    '''
                    page += 1
                    logger.info(
                        f"[XhsCrawler.search] Note details: {note_details}"
                    )
                    datas = self.data_model(note_details)
                    if datas:
                        self.data_store(datas)
                        note_details = []
                    # self.batch_get_note_comments(note_ids, xsec_tokens)
                except Exception as e:
                    logger.error(
                        f"[XhsCrawler.search] Get note detail error {e}"
                    )
                    break

    def batch_update_xhs_note_comments(self, note_id: str, comments: List[Dict]):
        """
        批量更新小红书笔记评论
        Args:
            note_id:
            comments:

        Returns:

        """
        if not comments:
            return
        else:
            return [self.update_xhs_note_comment(note_id, comment_item) for comment_item in comments]

    def update_xhs_note_comment(self, note_id: str, comment_item: Dict):
        """
        更新小红书笔记评论
        Args:
            note_id:
            comment_item:

        Returns:

        """
        user_info = comment_item.get("user_info", {})
        comment_id = comment_item.get("id")
        comment_pictures = [item.get("url_default", "") for item in comment_item.get("pictures", [])]
        target_comment = comment_item.get("target_comment", {})
        local_db_item = {
            "comment_id": comment_id,
            "create_time": comment_item.get("create_time"),
            "ip_location": comment_item.get("ip_location"),
            "note_id": note_id,
            "content": comment_item.get("content"),
            "user_id": user_info.get("user_id"),
            "nickname": user_info.get("nickname"),
            "avatar": user_info.get("image"),
            "sub_comment_count": comment_item.get("sub_comment_count", 0),
            "pictures": ",".join(comment_pictures),
            "parent_comment_id": target_comment.get("id", 0),
            "last_modify_ts": int(time.time() * 1000),
            "like_count": comment_item.get("like_count", 0),
        }
        logger.info(f"[XhsCrawler.update_xhs_note_comment] xhs note comment:{local_db_item}")
        return local_db_item

    def get_note_all_comments(
            self,
            note_id: str,
            xsec_token: str,
            max_count: int = 10
    ) -> List[Dict]:
        """
        获取指定笔记下的所有一级评论，该方法会一直查找一个帖子下的所有评论信息
        Args:
            note_id: 笔记ID
            xsec_token: 验证token
            max_count: 一次笔记爬取的最大评论数量
        Returns:

        """
        result = []
        comments_has_more = True
        comments_cursor = ""
        logger.info(
            f"[XhsCrawler.get_note_all_comments] Begin get note comments, note_id: {note_id}"
        )
        while comments_has_more and len(result) < max_count:
            comments_res = self.get_note_comments(
                note_id=note_id, xsec_token=xsec_token, cursor=comments_cursor
            )
            comments_has_more = comments_res.get("has_more", False)
            comments_cursor = comments_res.get("cursor", "")
            if "comments" not in comments_res:
                logger.info(
                    f"[XhsCrawler.get_note_all_comments] No 'comments' key found in response: {comments_res}"
                )
                break
            comments = comments_res["comments"]
            if len(result) + len(comments) > max_count:
                comments = comments[: max_count - len(result)]
            result.extend(comments)
            time.sleep(random.randint(1, 5))
        return result

    def get_note_comments(
            self, note_id: str, xsec_token: str, cursor: str = ""
    ) -> Dict:
        """
        获取一级评论的API
        Args:
            note_id: 笔记ID
            xsec_token: 验证token
            cursor: 分页游标

        Returns:

        """
        uri = "/api/sns/web/v2/comment/page"
        params = {
            "note_id": note_id,
            "cursor": cursor,
            "top_comment_id": "",
            "image_formats": "jpg,webp,avif",
            "xsec_token": xsec_token,
        }
        try:
            return self.get(uri, params)
        except Exception as e:
            return {}

    def get_note_detail_async_task(
            self,
            note_id: str,
            xsec_source: str,
            xsec_token: str
    ) -> Optional[Dict]:
        """Get note detail

        Args:
            note_id:
            xsec_source:
            xsec_token:
            semaphore:

        Returns:
            Dict: note detail
        """
        note_detail_from_html, note_detail_from_api = None, None
        if xsec_source == "":
            xsec_source = "pc_search"
        try:
            # 尝试直接获取网页版笔记详情，携带cookie
            logger.info(
                f"[XhsCrawler.get_note_detail_async_task] Begin get note detail,note_id: {note_id}."
            )
            note_detail_from_html = self.get_note_by_id_from_html(note_id, xsec_source, xsec_token, enable_cookie=True)

            if not note_detail_from_html:
                # 如果网页版笔记详情获取失败，则尝试不使用cookie获取
                note_detail_from_html = self.get_note_by_id_from_html(note_id, xsec_source, xsec_token,
                                                                      enable_cookie=False)
                '''
                logger.error(
                    f"[XhsCrawler.get_note_detail_async_task] Get note detail error, note_id: {note_id}"
                )
                '''
            if not note_detail_from_html:
                # 如果网页版笔记详情获取失败，则尝试API获取
                note_detail_from_api: Optional[Dict] = self.get_note_by_id(note_id, xsec_source, xsec_token)

            note_detail = note_detail_from_html or note_detail_from_api
            if note_detail:
                note_detail.update(
                    {"xsec_token": xsec_token, "xsec_source": xsec_source}
                )
                return note_detail
        except Exception as ex:
            logger.error(
                f"[XhsCrawler.get_note_detail_async_task] Get note detail error,note_id: {note_id}, {ex}"
            )
            return None
        except KeyError as ex:
            logger.error(
                f"[XhsCrawler.get_note_detail_async_task] have not fund note detail, err: {ex}"
            )
            return None

    def update_xhs_note(self, note_item: Dict):
        """
        更新小红书笔记
        Args:
            note_item:

        Returns:

        """
        note_id = note_item.get("note_id")
        user_info = note_item.get("user", {})
        interact_info = note_item.get("interact_info", {})
        image_list: List[Dict] = note_item.get("image_list", [])
        tag_list: List[Dict] = note_item.get("tag_list", [])

        for img in image_list:
            if img.get('url_default') != '':
                img.update({'url': img.get('url_default')})

        video_url = ','.join(self.get_video_url_arr(note_item))

        local_db_item = {
            "note_id": note_item.get("note_id"),
            "type": note_item.get("type"),
            "title": note_item.get("title") or note_item.get("desc", "")[:255],
            "desc": note_item.get("desc", ""),
            "video_url": video_url,
            "time": note_item.get("time"),
            "last_update_time": note_item.get("last_update_time", 0),
            "user_id": user_info.get("user_id"),
            "nickname": user_info.get("nickname"),
            "avatar": user_info.get("avatar"),
            "liked_count": interact_info.get("liked_count"),
            "collected_count": interact_info.get("collected_count"),
            "comment_count": interact_info.get("comment_count"),
            "share_count": interact_info.get("share_count"),
            "ip_location": note_item.get("ip_location", ""),
            "image_list": ','.join([img.get('url', '') for img in image_list]),
            "tag_list": ','.join([tag.get('name', '') for tag in tag_list if tag.get('type') == 'topic']),
            "last_modify_ts": int(time.time() * 1000),
            "note_url": f"https://www.xiaohongshu.com/explore/{note_id}?xsec_token={note_item.get('xsec_token')}&xsec_source=pc_search"
        }
        logger.info(f"[XhsCrawler.update_xhs_note] xhs note: {local_db_item}")
        # await XhsStoreFactory.create_store().store_content(local_db_item)
        return local_db_item

    def get_video_url_arr(self, note_item: Dict) -> List:
        """
        获取视频url数组
        Args:
            note_item:

        Returns:

        """
        if note_item.get('type') != 'video':
            return []

        videoArr = []
        originVideoKey = note_item.get('video').get('consumer').get('origin_video_key')
        if originVideoKey == '':
            originVideoKey = note_item.get('video').get('consumer').get('originVideoKey')
        # 降级有水印
        if originVideoKey == '':
            videos = note_item.get('video').get('media').get('stream').get('h264')
            if type(videos).__name__ == 'list':
                videoArr = [v.get('master_url') for v in videos]
        else:
            videoArr = [f"http://sns-video-bd.xhscdn.com/{originVideoKey}"]

        return videoArr

    # @retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
    def get_note_by_id_from_html(
            self,
            note_id: str,
            xsec_source: str,
            xsec_token: str,
            enable_cookie: bool = False,
    ) -> Optional[Dict]:
        """
        通过解析网页版的笔记详情页HTML，获取笔记详情, 该接口可能会出现失败的情况，这里尝试重试3次
        copy from https://github.com/ReaJason/xhs/blob/eb1c5a0213f6fbb592f0a2897ee552847c69ea2d/xhs/core.py#L217-L259
        thanks for ReaJason
        Args:
            note_id:
            xsec_source:
            xsec_token:
            enable_cookie:

        Returns:

        """

        def camel_to_underscore(key):
            return re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()

        def transform_json_keys(json_data):
            data_dict = json.loads(json_data)
            dict_new = {}
            for key, value in data_dict.items():
                new_key = camel_to_underscore(key)
                if not value:
                    dict_new[new_key] = value
                elif isinstance(value, dict):
                    dict_new[new_key] = transform_json_keys(json.dumps(value))
                elif isinstance(value, list):
                    dict_new[new_key] = [
                        (
                            transform_json_keys(json.dumps(item))
                            if (item and isinstance(item, dict))
                            else item
                        )
                        for item in value
                    ]
                else:
                    dict_new[new_key] = value
            return dict_new

        url = (
                "https://www.xiaohongshu.com/explore/"
                + note_id
                + f"?xsec_token={xsec_token}&xsec_source={xsec_source}"
        )
        copy_headers = self.headers.copy()
        if not enable_cookie:
            del copy_headers["Cookie"]

        html = self.session.request(
            method="GET", url=url, headers=copy_headers
        )

        def get_note_dict(html):
            state = re.findall(r"window.__INITIAL_STATE__=({.*})</script>", html)[
                0
            ].replace("undefined", '""')

            if state != "{}":
                note_dict = transform_json_keys(state)
                return note_dict["note"]["note_detail_map"][note_id]["note"]
            return {}

        try:
            return get_note_dict(html)
        except:
            return None

    def get_note_by_id(
            self, note_id: str, xsec_source: str, xsec_token: str
    ) -> Dict:
        """
        获取笔记详情API
        Args:
            note_id:笔记ID
            xsec_source: 渠道来源
            xsec_token: 搜索关键字之后返回的比较列表中返回的token

        Returns:

        """
        if xsec_source == "":
            xsec_source = "pc_search"

        data = {
            "source_note_id": note_id,
            "image_formats": ["jpg", "webp", "avif"],
            "extra": {"need_body_topic": 1},
            "xsec_source": xsec_source,
            "xsec_token": xsec_token,
        }
        uri = "/api/sns/web/v1/feed"
        res = self.post(uri, data)
        if res and res.get("items"):
            res_dict: Dict = res["items"][0]["note_card"]
            return res_dict
        # 爬取频繁了可能会出现有的笔记能有结果有的没有
        logger.error(
            f"[XhsCrawler.get_note_by_id] get note id:{note_id} empty and res:{res}"
        )
        return dict()

    @retry(stop=stop_after_attempt(3), wait=wait_fixed(1))
    def request(self, method, url, **kwargs) -> Union[str, Any]:
        """
        封装httpx的公共请求方法，对请求响应做一些处理
        Args:
            method: 请求方法
            url: 请求的URL
            **kwargs: 其他请求参数，例如请求头、请求体等

        Returns:

        """
        # return_response = kwargs.pop("response", False)
        # response = requests.request(method, url, **kwargs)
        response = self.session.request(method, url, **kwargs)
        if not len(response.text):
            return response
        try:
            data: Dict = response.json()
        except json.decoder.JSONDecodeError:
            return response
        if response.status_code == 471 or response.status_code == 461:
            # someday someone maybe will bypass captcha
            verify_type = response.headers["Verifytype"]
            verify_uuid = response.headers["Verifyuuid"]
            raise Exception(
                f"出现验证码，请求失败，Verifytype: {verify_type}，Verifyuuid: {verify_uuid}, Response: {response}"
            )
        if data["success"]:
            return data.get("data", data.get("success", {}))
        elif data["code"] == self.IP_ERROR_CODE:
            raise requests.exceptions.RequestException(self.IP_ERROR_STR, response=response)
        else:
            raise requests.exceptions.RequestException(data.get("msg", None), response=response)

    def _pre_headers(self, url: str, data=None) -> Dict:
        """
        请求头参数签名
        Args:
            url:
            data:

        Returns:

        """
        encrypt_params = self.playwright_page.evaluate(
            "([url, data]) => window._webmsxyw(url,data)", [url, data]
        )
        local_storage = self.playwright_page.evaluate("() => window.localStorage")
        signs = sign(
            a1=self.cookie_dict.get("a1", ""),
            b1=local_storage.get("b1", ""),
            x_s=encrypt_params.get("X-s", ""),
            x_t=str(encrypt_params.get("X-t", "")),
        )

        headers = {
            "X-S": signs["x-s"],
            "X-T": signs["x-t"],
            "x-S-Common": signs["x-s-common"],
            "X-B3-Traceid": signs["x-b3-traceid"],
            "x-xray-traceid": "cd6413ac252c1d28dd9f02b4d792b50f"
        }
        self.headers.update(headers)
        return self.headers

    def get(self, uri: str, params=None, **kwargs) -> Dict:
        """
        GET请求，对请求头签名
        Args:
            uri: 请求路由
            params: 请求参数

        Returns:

        """
        final_uri = uri
        if isinstance(params, dict):
            final_uri = f"{uri}?" f"{urlencode(params)}"
        headers = self._pre_headers(final_uri)
        return self.request(
            method="GET", url=f"{self._host}{final_uri}", headers=headers, **kwargs
        )

    def post(self, uri: str, data: dict, **kwargs) -> Dict:
        """
        POST请求，对请求头签名
        Args:
            uri: 请求路由
            data: 请求体参数

        Returns:

        """
        headers = self._pre_headers(uri, data)
        json_str = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        return self.request(
            method="POST",
            url=f"{self._host}{uri}",
            data=json_str,
            headers=headers,
            **kwargs,
        )

    def get_notes_by_creator(
            self, creator: str, cursor: str, page_size: int = 30
    ) -> Dict:
        """
        获取博主的笔记
        Args:
            creator: 博主ID
            cursor: 上一页最后一条笔记的ID
            page_size: 分页数据长度

        Returns:

        """
        uri = "/api/sns/web/v1/user_posted"
        data = {
            "user_id": creator,
            "cursor": cursor,
            "num": page_size,
            "image_formats": "jpg,webp,avif",
        }
        return self.get(uri, data)

    def get_all_notes_by_creator(
            self,
            user_id: str,
            CRAWLER_MAX_NOTES_COUNT=30
    ) -> List[Dict]:
        """
        获取指定用户下的所有发过的帖子，该方法会一直查找一个用户下的所有帖子信息
        Args:
            user_id: 用户ID
            crawl_interval: 爬取一次的延迟单位（秒）
            callback: 一次分页爬取结束后的更新回调函数

        Returns:

        """
        result = []
        notes_has_more = True
        notes_cursor = ""
        while notes_has_more and len(result) <= CRAWLER_MAX_NOTES_COUNT:
            notes_res = self.get_notes_by_creator(user_id, notes_cursor)
            if not notes_res:
                logger.error(
                    f"[XhsCrawler.get_notes_by_creator] The current creator may have been banned by xhs, so they cannot access the data."
                )
                break

            notes_has_more = notes_res.get("has_more", False)
            notes_cursor = notes_res.get("cursor", "")
            if "notes" not in notes_res:
                logger.info(
                    f"[XhsCrawler.get_all_notes_by_creator] No 'notes' key found in response: {notes_res}"
                )
                break

            notes = notes_res["notes"]
            logger.info(
                f"[XhsCrawler.get_all_notes_by_creator] got user_id:{user_id} notes len : {len(notes)}"
            )
            time.sleep(random.randint(1, 5))
            result.extend(notes)
        return result

    def get_note_by_keyword(
            self,
            keyword: str,
            search_id: str = get_search_id(),
            page: int = 1,
            page_size: int = 20,
            sort: str = "general",
            note_type: int = 0,
    ) -> Dict:
        """
        根据关键词搜索笔记
        Args:
            keyword: 关键词参数
            page: 分页第几页
            page_size: 分页数据长度
            sort: 搜索结果排序指定
            note_type: 搜索的笔记类型

        Returns:

        """
        uri = "/api/sns/web/v1/search/notes"
        search_idstr = search_id.lower()
        data = {
            "keyword": keyword,
            "page": page,
            "page_size": page_size,
            "search_id": search_idstr,
            "sort": sort,
            "note_type": note_type,
            "ext_flags": [],
            "geo": "",
            "image_formats": [
                "jpg",
                "webp",
                "avif"
            ]
        }
        req = self.post(uri, data)
        return req

    def pong(self) -> bool:
        """
        用于检查登录态是否失效了
        Returns:

        """
        """get a note to check if login state is ok"""
        logger.info("[XhsCrawler.pong] Begin to pong xhs...")
        ping_flag = False
        try:
            note_card: Dict = self.get_note_by_keyword(keyword="打底衫推荐内搭")
            if note_card.get("items"):
                ping_flag = True
        except Exception as e:
            logger.error(
                f"[XhsCrawler.pong] Ping xhs failed: {e}, please Manual refresh cookies by exec xhs_cookies.py"
            )
            ping_flag = False
        return ping_flag

    def parse_netscape_cookies(self, cookie_file_path: str) -> List[Dict]:
        """
        解析Netscape格式的cookie文件
        Args:
            cookie_file_path: cookie文件路径

        Returns:
            List[Dict]: 解析后的cookie列表
        """
        cookies = []
        try:
            with open(cookie_file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            for line in lines:
                line = line.strip()
                # 跳过注释行和空行
                if line.startswith('#') or not line:
                    continue

                # 解析Netscape格式的cookie
                parts = line.split('\t')
                if len(parts) >= 7:
                    domain = parts[0]
                    flag = parts[1].lower() == 'true'
                    path = parts[2]
                    secure = parts[3].lower() == 'true'
                    expiration = float(parts[4]) if parts[4] else None
                    name = parts[5]
                    value = parts[6]

                    cookie_dict = {
                        'name': name,
                        'value': value,
                        'domain': domain,
                        'path': path,
                        'expires': expiration,
                        'httpOnly': False,  # Netscape格式不包含HttpOnly信息
                        'secure': secure
                    }
                    cookies.append(cookie_dict)

            logger.info(f"[XhsCrawler.parse_netscape_cookies] Parsed {len(cookies)} cookies from {cookie_file_path}")
            return cookies

        except Exception as e:
            logger.error(f"[XhsCrawler.parse_netscape_cookies] Error parsing cookie file: {e}")
            return []

    def parse_cookies_from_file(self, cookie_file_path: str) -> List[Dict]:
        """
        Args:
            cookie_file_path: cookie文件路径

        Returns:
            List[Dict]: 解析后的cookie列表
        """
        cookies = []
        try:
            with open(cookie_file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()

            # 如果文件是Netscape格式
            if content.startswith('# Netscape HTTP Cookie File'):
                return self.parse_netscape_cookies(cookie_file_path)

            # 如果文件是简单的cookie字符串格式 (name=value格式)
            elif '=' in content and not '\t' in content:
                return self.parse_cookie_string(content)

            # 如果是JSON格式
            elif content.startswith('{') or content.startswith('['):
                return self.parse_json_cookies(content)

            else:
                logger.warning(f"[XhsCrawler.parse_cookies_from_file] Unknown cookie file format")
                return []

        except Exception as e:
            logger.error(f"[XhsCrawler.parse_cookies_from_file] Error parsing cookie file: {e}")
            return []

    def parse_cookie_string(self, cookie_str: str) -> List[Dict]:
        """
        解析简单的cookie字符串格式 (name1=value1; name2=value2)
        Args:
            cookie_str: cookie字符串

        Returns:
            List[Dict]: 解析后的cookie列表
        """
        cookies = []
        try:
            cookie_pairs = cookie_str.split(';')
            for pair in cookie_pairs:
                pair = pair.strip()
                if '=' in pair:
                    name, value = pair.split('=', 1)
                    cookie_dict = {
                        'name': name.strip(),
                        'value': value.strip(),
                        'domain': '.xiaohongshu.com',
                        'path': '/',
                        'expires': None,
                        'httpOnly': False,
                        'secure': False
                    }
                    cookies.append(cookie_dict)

            logger.info(f"[XhsCrawler.parse_cookie_string] Parsed {len(cookies)} cookies from string")
            return cookies

        except Exception as e:
            logger.error(f"[XhsCrawler.parse_cookie_string] Error parsing cookie string: {e}")
            return []

    def parse_json_cookies(self, json_str: str) -> List[Dict]:
        """
        解析JSON格式的cookies
        Args:
            json_str: JSON字符串

        Returns:
            List[Dict]: 解析后的cookie列表
        """
        try:
            cookies_data = json.loads(json_str)
            cookies = []

            # 如果是字典格式
            if isinstance(cookies_data, dict):
                for name, value in cookies_data.items():
                    cookie_dict = {
                        'name': name,
                        'value': str(value),
                        'domain': '.xiaohongshu.com',
                        'path': '/',
                        'expires': None,
                        'httpOnly': False,
                        'secure': False
                    }
                    cookies.append(cookie_dict)

            # 如果是列表格式
            elif isinstance(cookies_data, list):
                for item in cookies_data:
                    if isinstance(item, dict) and 'name' in item and 'value' in item:
                        cookie_dict = {
                            'name': item['name'],
                            'value': item['value'],
                            'domain': item.get('domain', '.xiaohongshu.com'),
                            'path': item.get('path', '/'),
                            'expires': item.get('expires'),
                            'httpOnly': item.get('httpOnly', False),
                            'secure': item.get('secure', False)
                        }
                        cookies.append(cookie_dict)

            logger.info(f"[XhsCrawler.parse_json_cookies] Parsed {len(cookies)} cookies from JSON")
            return cookies

        except Exception as e:
            logger.error(f"[XhsCrawler.parse_json_cookies] Error parsing JSON cookies: {e}")
            return []

    def launch_browser(self, playwright):
        logger.info(
            "[XhsCrawler.launch_browser] Begin create browser context ..."
        )

        # 禁用无头模式，添加更多参数
        browser = playwright.chromium.launch(
            headless=False,  # 禁用无头模式
            chromium_sandbox=False,
            args=[
                '--disable-gpu',
                '--no-sandbox',
                '--disable-dev-shm-usage',
                '--disable-blink-features=AutomationControlled',
                '--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36'
            ]
        )

        self.browser_context = browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36'
        )

        self.browser_context.add_init_script(path="libs/stealth.min.js")
        self.playwright_page = self.browser_context.new_page()

        # 监听网络请求和响应
        def log_request(request):
            logger.info(f"→ {request.method} {request.url}")

        def log_response(response):
            if response.status >= 400:
                logger.error(f"← {response.status} {response.url}")
            else:
                logger.info(f"← {response.status} {response.url}")

        self.playwright_page.on("request", log_request)
        self.playwright_page.on("response", log_response)

        # 优先尝试读取cookies.txt文件
        if self.check_cookie_txt_file():
            logger.info("[XhsCrawler.launch_browser] Using cookies.txt file")
            cookies = self.parse_cookies_from_file('cookies.txt')

            if cookies:
                logger.info(f"[XhsCrawler.launch_browser] Found {len(cookies)} cookies to add")

                # 添加cookies到浏览器上下文
                self.browser_context.add_cookies(cookies)
                logger.info("[XhsCrawler.launch_browser] Cookies added to browser context")

                # 导航到页面以激活cookies
                logger.info("[XhsCrawler.launch_browser] Navigating to xiaohongshu.com...")
                try:
                    response = self.playwright_page.goto('https://www.xiaohongshu.com', wait_until='networkidle',
                                                         timeout=30000)
                    if response:
                        logger.info(f"[XhsCrawler.launch_browser] Page loaded with status: {response.status}")
                    else:
                        logger.warning("[XhsCrawler.launch_browser] No response received")
                except Exception as e:
                    logger.error(f"[XhsCrawler.launch_browser] Error navigating to page: {e}")

                self.playwright_page.wait_for_load_state("domcontentloaded")

                # 等待一会儿让页面完全加载
                self.playwright_page.wait_for_timeout(5000)

                # 检查页面标题或特定元素来判断是否登录成功
                page_title = self.playwright_page.title()
                logger.info(f"[XhsCrawler.launch_browser] Page title: {page_title}")

                # 尝试检查是否有登录相关的元素
                try:
                    # 检查是否有用户头像或登录按钮
                    user_avatar = self.playwright_page.query_selector('[data-testid="user-avatar"]')
                    login_button = self.playwright_page.query_selector('button:has-text("登录")')

                    if user_avatar:
                        logger.info("[XhsCrawler.launch_browser] User avatar found, likely logged in")
                    elif login_button:
                        logger.warning("[XhsCrawler.launch_browser] Login button found, likely NOT logged in")
                    else:
                        logger.info("[XhsCrawler.launch_browser] Could not determine login status from UI elements")
                except Exception as e:
                    logger.warning(f"[XhsCrawler.launch_browser] Could not check login status: {e}")

                # 获取当前cookies并转换为所需格式
                browser_cookies = self.browser_context.cookies()
                logger.info(f"[XhsCrawler.launch_browser] Retrieved {len(browser_cookies)} cookies from browser")

                self.cookie_str, self.cookie_dict = convert_cookies(browser_cookies)
                logger.info(f"[XhsCrawler.launch_browser] Converted cookies to string, length: {len(self.cookie_str)}")

                # 打印关键的cookie信息用于调试
                if 'a1' in self.cookie_dict:
                    logger.info(f"[XhsCrawler.launch_browser] Key cookie 'a1' found: {self.cookie_dict['a1'][:20]}...")
                else:
                    logger.warning("[XhsCrawler.launch_browser] Key cookie 'a1' NOT found!")

                if 'web_session' in self.cookie_dict:
                    logger.info(f"[XhsCrawler.launch_browser] Key cookie 'web_session' found")
                else:
                    logger.warning("[XhsCrawler.launch_browser] Key cookie 'web_session' NOT found!")
            else:
                logger.warning("[XhsCrawler.launch_browser] No cookies parsed from file")
        else:
            logger.warning("[XhsCrawler.launch_browser] cookies.txt file not found")

        # 如果cookies.txt不存在或解析失败，尝试使用pkl文件
        if not self.cookie_dict and self.check_cookie_file():
            logger.info("[XhsCrawler.launch_browser] Using xhs_session.pkl file as fallback")
            storage_state = self.load_storage('xhs_session.pkl')
            self.browser_context = browser.new_context(storage_state=storage_state)
            self.browser_context.add_init_script(path="libs/stealth.min.js")
            self.playwright_page = self.browser_context.new_page()

            # 导航到页面
            self.playwright_page.goto('https://www.xiaohongshu.com')
            self.playwright_page.wait_for_load_state("domcontentloaded")

            # 获取cookies
            browser_cookies = self.browser_context.cookies()
            self.cookie_str, self.cookie_dict = convert_cookies(browser_cookies)

        elif not self.cookie_dict:
            logger.error(
                "[XhsCrawler.launch_browser] No cookie file found or cookies are invalid! Please provide either cookies.txt or xhs_session.pkl"
            )
            # 不立即退出，让用户有机会手动登录
            logger.info("[XhsCrawler.launch_browser] Please manually login in the browser window...")
            self.playwright_page.wait_for_timeout(60000)  # 等待60秒让用户手动登录

            # 手动登录后重新获取cookies
            browser_cookies = self.browser_context.cookies()
            self.cookie_str, self.cookie_dict = convert_cookies(browser_cookies)

            if self.cookie_dict:
                logger.info("[XhsCrawler.launch_browser] Manual login successful, cookies retrieved")
            else:
                logger.error("[XhsCrawler.launch_browser] Manual login failed, exiting...")
                exit(1)

        # 设置请求头
        self.headers = {
            "Cookie": self.cookie_str,
            "Origin": "https://www.xiaohongshu.com",
            "Referer": "https://www.xiaohongshu.com",
            "Content-Type": "application/json;charset=UTF-8",
            "sec-ch-ua": "\"Chromium\";v=\"142\", \"Microsoft Edge\";v=\"142\", \"Not_A Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0",
        }

        logger.info("[XhsCrawler.launch_browser] Browser context creation complete.")

    def check_cookie_file(self):
        return os.path.exists('xhs_session.pkl')

    def check_cookie_txt_file(self):
        return os.path.exists('cookies.txt')

    def load_storage(self, path):
        with open(path, 'rb') as file:
            storage = pickle.load(file)
            logger.info(
                f"[XhsCrawler.load_storage] Storage state loaded from {path}"
            )
        return storage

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
                    tmp_mark_schema.update({
                        'sharecount': int(data.get('share_count', '0')),
                        'commentcount': int(data.get('comment_count', '0')),
                        'likecount': int(data.get('liked_count', '0')),
                        'favoritecount': int(data.get('collected_count', '0')),
                        'fanscount': 0
                    })
                    tmp_model_schema.update({
                        'thirdId': data.get('note_id'),
                        'websiteName': "小红书",
                        'channelName': "专区",
                        'sourceType': "社交平台",
                        'newsType': "社交",
                        'contentType': "article" if data.get('type') == 'normal' else "video",
                        'link': data.get('note_url', ''),
                        'avatar': data.get('avatar', ''),
                        'author': data.get('nickname', ''),
                        'title': data.get('title', ''),
                        'publishedTime': datetime.fromtimestamp(data['time'] / 1000).strftime('%Y-%m-%d %H:%M:%S'),
                        # 'publishedTime':datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                        'content': data.get('desc', ''),
                        'videoUrl': data.get('video_url', ''),
                        'imgUrls': data.get('image_list', ''),
                        'mark': tmp_mark_schema,
                        'commentList': [{
                            "area": "",
                            "avatar": i.get('avatar', ''),
                            "author": i.get('nickname', ''),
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
                    logger.error(f"[XhsCrawler.data_model] data formated faild,message:{e},{data}")
                    pass
            return results
        else:
            logger.error(f"[XhsCrawler.data_model] datas can not  formated ,errr: a {type(datas)} is not needed. ")
            return

    def data_store(self, datas):
        config = {
            "sourceCode": "xiaohs",
            "workName": "xiaohs_work",
            "ip": "192.168.19.201",
            "taskJob": "mp_xiaohs",
            "collectTime": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        if isinstance(datas, list) and len(datas) > 0:
            msg_schema = {'config': config, 'news': datas}
            msg = str(json.dumps(msg_schema, ensure_ascii=False))
            k = Kafka(['192.168.19.112:9092', '192.168.19.113:9092', '192.168.19.114:9092'], 'raw_news')
            logger.info(f"[ZhihuCrawler.data_store] sendMsg to kafka,complete.")
            k.send_message(msg)


def main():
    '''
    keywords = ['中国石化', '中石化', '中国石油', '中石油', '中化石油', '中国中化', '中化', '中国海油', '中海油',
                '山东石化', '东明石化', '京博石化', '宝塔石化', '中东石化', '闽海石化', '金城石化', '鲁明石化',
                '中福石化', '大桥石化', '北方石油', '壳牌', '道达尔', '加德士', '延长石油', '中国航油', '浙江石化',
                '中油BP', '昆仑润滑油', '长城润滑油', '中航油', '山东地炼', '埃克森美孚', '金盾石化', '和顺石油',
                '众诚连锁']
    keywords =['中国石化']
    '''
    keywords = ["打底衫推荐内搭"]
    # keywords = ['6019f737000000000101c334']

    p = XhsCrawler()
    # for keyword in keywords:
    # p.start([keyword],SearchSortType="popularity_descending")
    p.start(keywords, crawle_type="search")


main()

# 1.使用playwright 操作web登陆获得cookies和 local storage
# 2.写search 和 start模块

# p = XhsCrawler()