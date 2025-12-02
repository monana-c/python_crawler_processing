# -*- coding:utf-8 -*-
# cython: language_level=3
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
from urllib.parse import parse_qs, unquote, urlencode
import psycopg2
from psycopg2.extras import Json
import configparser
import threading
import logging
import os
import csv
# 创建logger
logger = logging.getLogger("WeiboCrawler")

'''
此版本为爬取指定用户的最新文章及评论
'''

def init_logging():
    """初始化日志配置"""
    # 创建log目录
    if not os.path.exists('log'):
        os.makedirs('log')

    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(name)s %(levelname)s (%(filename)s:%(lineno)d) - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler('log/weibo_crawler.log', encoding='utf-8', mode='a')
        ]
    )
    return logging.getLogger("WeiboCrawler")


logger = init_logging()


def format_datetime(date_string):
    # eg:'Fri Dec 20 17:00:23 +0800 2024' -> '2024-12-20 17:00:23'
    try:
        # 定义日期时间格式
        ori_date_format = "%a %b %d %H:%M:%S %z %Y"
        tag_date_format = "%Y-%m-%d %H:%M:%S"
        # 使用 strptime 解析为 datetime 对象
        parsed_datetime = datetime.strptime(date_string, ori_date_format)
        formatted_string = parsed_datetime.strftime(tag_date_format)
    except ValueError as e:
        print(e)
        formatted_string = date_string
    return formatted_string


class WeiboSpider():
    def __init__(self):
        # 读取配置文件
        self.config = configparser.ConfigParser()
        self.config.read('config.ini', encoding='utf-8')

        self.url = ''
        self._host = "https://m.weibo.cn"

        # 从配置文件获取cookie
        self.cookie_str = self.config.get('weibo', 'cookie_str')

        # 评论获取配置
        self.comment_fetch_mode = self.config.get('weibo', 'comment_fetch_mode', fallback='once')
        self.comment_top_n = self.config.getint('weibo', 'comment_top_n', fallback=50)

        # 用户CSV文件路径
        self.user_csv_file = self.config.get('weibo', 'user_csv_file', fallback='config/users.csv')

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

        # 从CSV文件加载用户配置
        self.users_dict = self.load_users_from_csv()

        # 缓存配置
        self.data_buffer = []
        self.batch_size = 20  # 每20条插入一次
        self.buffer_lock = threading.Lock()

        self.headers = {
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "accept-language": "zh-CN,zh;q=0.9",
            "cache-control": "max-age=0",
            "priority": "u=0, i",
            "referer": "https://m.weibo.cn/",
            "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "\"Windows\"",
            "sec-fetch-dest": "document",
            "sec-fetch-mode": "navigate",
            "sec-fetch-site": "same-origin",
            "sec-fetch-user": "?1",
            "upgrade-insecure-requests": "1",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
            "cookie": self.cookie_str
        }

        # 初始化数据库连接
        self.init_database()

        logger.info(f"[WeiboSpider.__init__] 评论获取模式: {self.comment_fetch_mode}, TopN: {self.comment_top_n}")
        logger.info(f"[WeiboSpider.__init__] 从CSV文件加载了 {len(self.users_dict)} 个用户")

    def load_users_from_csv(self):
        """
        从CSV文件加载用户配置
        Returns:
            dict: 用户字典，格式同原来的users_dict
        """
        users_dict = {}

        # 检查CSV文件是否存在
        if not os.path.exists(self.user_csv_file):
            logger.error(f"[WeiboSpider.load_users_from_csv] 用户CSV文件不存在: {self.user_csv_file}")
            return users_dict

        try:
            with open(self.user_csv_file, 'r', encoding='utf-8') as csvfile:
                reader = csv.DictReader(csvfile)

                for row in reader:
                    # 检查必要的字段
                    if 'id' not in row or not row['id']:
                        logger.warning(f"[WeiboSpider.load_users_from_csv] 跳过缺少ID的行: {row}")
                        continue

                    user_id = row['id'].strip()
                    user_desc = row.get('desc', user_id).strip()
                    user_index = row.get('index', f"index_{len(users_dict)}").strip()

                    # 构建用户字典
                    users_dict[user_index] = {
                        "id": user_id,
                        "desc": user_desc
                    }

                    logger.info(f"[WeiboSpider.load_users_from_csv] 加载用户: {user_index} -> {user_desc} ({user_id})")

            logger.info(f"[WeiboSpider.load_users_from_csv] 成功从 {self.user_csv_file} 加载 {len(users_dict)} 个用户")

        except Exception as e:
            logger.error(f"[WeiboSpider.load_users_from_csv] 加载用户CSV文件失败: {e}")

        return users_dict

    def init_database(self):
        """初始化数据库连接"""
        try:
            self.conn = psycopg2.connect(**self.db_config)
            logger.info("[WeiboSpider.init_database] Database connection initialized successfully")
        except Exception as e:
            logger.error(f"[WeiboSpider.init_database] Error initializing database connection: {e}")
            self.conn = None

    def batch_save_to_database(self, data_list):
        """
        批量保存数据到数据库
        Args:
            data_list: 要保存的数据列表
        Returns:
            bool: 保存成功返回True，失败返回False
        """
        if not data_list:
            logger.info("[WeiboSpider.batch_save_to_database] 数据列表为空，跳过保存")
            return True

        try:
            # 检查数据库连接
            if self.conn is None or self.conn.closed:
                logger.error("[WeiboSpider.batch_save_to_database] 数据库连接无效")
                return False

            cursor = self.conn.cursor()
            logger.info(f"[WeiboSpider.batch_save_to_database] 开始准备插入 {len(data_list)} 条数据")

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

            # 准备批量插入的数据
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
                if i < 3:  # 只打印前3条数据的ID用于调试
                    logger.info(f"[WeiboSpider.batch_save_to_database] 准备插入第{i + 1}条数据: {data.get('thirdId')}")

            # 使用executemany进行批量插入
            logger.info("[WeiboSpider.batch_save_to_database] 开始执行批量插入")
            cursor.executemany(insert_sql, values)
            logger.info("[WeiboSpider.batch_save_to_database] 批量插入执行完成，开始提交事务")
            self.conn.commit()
            cursor.close()
            logger.info("[WeiboSpider.batch_save_to_database] 事务提交完成")

            logger.info(
                f"[WeiboSpider.batch_save_to_database] Successfully batch saved {len(data_list)} records to database")
            return True

        except Exception as e:
            logger.error(f"[WeiboSpider.batch_save_to_database] Batch save to database error: {e}")
            # 打印详细的错误信息
            import traceback
            logger.error(f"[WeiboSpider.batch_save_to_database] 详细错误信息: {traceback.format_exc()}")

            if self.conn:
                self.conn.rollback()
                logger.info("[WeiboSpider.batch_save_to_database] 事务已回滚")
            return False

    def add_to_buffer(self, data):
        """
        添加数据到缓存，如果缓存达到阈值则自动刷新
        Args:
            data: 要缓存的数据
        """
        should_flush = False

        with self.buffer_lock:
            self.data_buffer.append(data)
            logger.info(
                f"[WeiboSpider.add_to_buffer] Added content {data.get('thirdId')} to buffer, buffer size: {len(self.data_buffer)}")

            # 检查是否需要刷新缓存，但不在这里调用flush_buffer
            if len(self.data_buffer) >= self.batch_size:
                should_flush = True

        # 在锁外调用flush_buffer，避免死锁
        if should_flush:
            self.flush_buffer()

    def flush_buffer(self):
        """将缓存中的数据写入数据库"""
        with self.buffer_lock:
            if not self.data_buffer:
                logger.info("[WeiboSpider.flush_buffer] Buffer is empty, nothing to flush")
                return

            buffer_size = len(self.data_buffer)
            logger.info(f"[WeiboSpider.flush_buffer] Starting to flush {buffer_size} records to database")

            try:
                # 复制当前缓冲区的数据
                data_to_save = self.data_buffer.copy()

                # 清空缓冲区，即使后续保存失败，我们也不希望重复保存相同数据
                self.data_buffer.clear()

            except Exception as e:
                logger.error(f"[WeiboSpider.flush_buffer] Error during buffer operations: {e}")
                return

        # 在锁外执行数据库操作，避免长时间持有锁
        try:
            logger.info(f"[WeiboSpider.flush_buffer] 准备保存的数据条数: {len(data_to_save)}")

            # 检查数据库连接状态
            if self.conn is None or self.conn.closed:
                logger.error("[WeiboSpider.flush_buffer] 数据库连接已关闭或无效，重新初始化")
                self.init_database()
                if self.conn is None:
                    logger.error("[WeiboSpider.flush_buffer] 数据库连接初始化失败，无法保存数据")
                    return

            success = self.batch_save_to_database(data_to_save)

            if success:
                logger.info(f"[WeiboSpider.flush_buffer] Successfully flushed {buffer_size} records")
            else:
                logger.error(f"[WeiboSpider.flush_buffer] Failed to flush {buffer_size} records")
                # 如果保存失败，可以考虑将数据重新放回缓冲区，但这里我们选择记录错误并继续

        except Exception as e:
            logger.error(f"[WeiboSpider.flush_buffer] Error during database operations: {e}")
            import traceback
            logger.error(f"[WeiboSpider.flush_buffer] 详细错误信息: {traceback.format_exc()}")

    def request(self, url):
        self.url = url
        try:
            logger.info(f"[WeiboSpider.request] 发送请求: {url}")
            response = requests.request("GET", self.url, headers=self.headers, timeout=10)
            logger.info(f"[WeiboSpider.request] 响应状态码: {response.status_code}")
            response.encoding = 'utf-8'
            return response
        except Exception as e:
            logger.error(f"[WeiboSpider.request] 请求异常: {e}")
            return None

    def get_creator_container_info(self, creator_id):
        """
        根据用户ID获取用户详情 - 使用手动设置的cookie
        Args:
        creator_id:
        Returns:
        """
        url = self._host + '/u/' + creator_id
        logger.info(f"[WeiboSpider.get_creator_container_info] 开始获取用户容器信息: {url}")

        # 手动设置的M_WEIBOCN_PARAMS值，需要从浏览器获取
        # 格式示例: "fid=1005052656274875&lfid=1005052656274875"
        manual_m_weibocn_params = "YOUR_MANUAL_M_WEIBOCN_PARAMS_HERE"  # 请替换为实际的M_WEIBOCN_PARAMS值

        if manual_m_weibocn_params and manual_m_weibocn_params != "YOUR_MANUAL_M_WEIBOCN_PARAMS_HERE":
            try:
                m_weibocn_params_dict = parse_qs(unquote(manual_m_weibocn_params))
                logger.info(f"[WeiboSpider.get_creator_container_info] 解析后的参数: {m_weibocn_params_dict}")

                result = {
                    "fid_container_id": m_weibocn_params_dict.get("fid", [""])[0],
                    "lfid_container_id": m_weibocn_params_dict.get("lfid", [""])[0]
                }
                logger.info(f"[WeiboSpider.get_creator_container_info] 成功获取容器信息: {result}")
                return result
            except Exception as e:
                logger.error(f"[WeiboSpider.get_creator_container_info] 解析手动设置的M_WEIBOCN_PARAMS异常: {e}")
                return {}
        else:
            logger.info("[WeiboSpider.get_creator_container_info] 未设置手动M_WEIBOCN_PARAMS，使用默认值")
            # 如果未设置手动cookie，尝试使用默认构造方式
            return {
                "fid_container_id": f"107603{creator_id}",
                "lfid_container_id": f"107603{creator_id}"
            }

    def get_creator_info_by_id(self, creator_id):
        logger.info(f"[WeiboSpider.get_creator_info_by_id] 开始获取用户信息: {creator_id}")
        api_prefix = "/api/container/getIndex"
        url = self._host + api_prefix
        container_info = self.get_creator_container_info(creator_id)
        logger.info(f"[WeiboSpider.get_creator_info_by_id] 容器信息: {container_info}")

        # 修复：检查container_info是否有效
        if container_info and container_info.get("fid_container_id"):
            params = {
                "jumpfrom": "weibocom",
                "type": "uid",
                "value": creator_id,
                "containerid": container_info["fid_container_id"],
            }
            url = (f"{url}?{urlencode(params)}")
            logger.info(f"[WeiboSpider.get_creator_info_by_id] API请求URL: {url}")

            response = self.request(url)
            if response and response.status_code == 200:
                try:
                    response_data = response.json()
                    data = response_data.get("data", {})
                    creator_info = data.get("userInfo", {})

                    if data.get("tabsInfo"):
                        tabs = data.get("tabsInfo", {}).get("tabs", [])
                        for tab in tabs:
                            if tab.get("tabKey") == "weibo":
                                container_info["lfid_container_id"] = tab.get("containerid")
                                break

                    creator_info.update(container_info)
                    logger.info(f"[WeiboSpider.get_creator_info_by_id] 用户信息获取成功")
                    return creator_info
                except Exception as e:
                    logger.error(f"[WeiboSpider.get_creator_info_by_id] 解析用户信息异常: {e}")
                    return {}
            else:
                logger.error(
                    f"[WeiboSpider.get_creator_info_by_id] API请求失败，状态码: {getattr(response, 'status_code', '无响应')}")
                return {}
        else:
            logger.error(f"[WeiboSpider.get_creator_info_by_id] 容器信息无效")
            return {}

    def get_notes_by_creator(self, creator_id, container_id, since_id='0'):
        """
        获取博主的笔记
        Args:
            creator_id: 博主ID
            container_id: 容器ID
            since_id: 上一页最后一条笔记的ID,0 拿最新页
        Returns:
        """
        api_prefix = "/api/container/getIndex"
        url = self._host + api_prefix
        params = {
            "jumpfrom": "weibocom",
            "type": "uid",
            "value": creator_id,
            "containerid": container_id,
            "since_id": since_id
        }
        url = (f"{url}?{urlencode(params)}")
        logger.info(f"[WeiboSpider.get_notes_by_creator] 获取笔记列表URL: {url}")

        response = self.request(url)
        if response and response.status_code == 200:
            try:
                response_data = response.json()
                data = response_data.get("data", {})
                notes = data.get("cards", [])
                notes = [note for note in notes if note.get("card_type") == 9]
                logger.info(f"[WeiboSpider.get_notes_by_creator] 获取到 {len(notes)} 条笔记")
                return notes
            except Exception as e:
                logger.error(f"[WeiboSpider.get_notes_by_creator] 解析笔记列表异常: {e}")
                return []
        else:
            logger.error(
                f"[WeiboSpider.get_notes_by_creator] 获取笔记列表失败，状态码: {getattr(response, 'status_code', '无响应')}")
            return []

    def get_note_info_details(self, note_id):
        """
        根据帖子ID获取详情
        :param note_id:
        :return:
        """
        url = f"https://m.weibo.cn/detail/{note_id}"
        logger.info(f"[WeiboSpider.get_note_info_details] 获取笔记详情: {url}")

        response = self.request(url)
        comments = self.get_note_comments(note_id)

        if response and response.status_code == 200:
            try:
                response_text = response.text
                match = re.search(r'var \$render_data = (\[.*?\])\[0\]', response_text, re.DOTALL)
                if match:
                    render_data_json = match.group(1)
                    render_data_dict = json.loads(render_data_json)
                    note_detail = render_data_dict[0].get("status")
                    note_item = {
                        "mblog": note_detail
                    }
                    if comments:
                        note_item.update({"comments": comments})
                    else:
                        note_item.update({"comments": {}})
                    note_item.update({"link": url})
                    logger.info("[WeiboSpider.get_note_info_details] 笔记详情获取成功")
                    return note_item
                else:
                    logger.error("[WeiboSpider.get_note_info_details] 未找到render_data")
                    return {}
            except Exception as e:
                logger.error(f"[WeiboSpider.get_note_info_details] 解析笔记详情异常: {e}")
                return {}
        else:
            logger.error(
                f"[WeiboSpider.get_note_info_details] 获取笔记详情失败，状态码: {getattr(response, 'status_code', '无响应')}")
            return {}

    def get_note_comments(self, mid_id, max_id=-1):
        """get notes comments with configurable modes
        :param mid_id: 微博ID
        :param max_id: 分页参数ID，-1表示第一次请求
        :return: 包含评论数据的字典
        """
        api_prefix = "/comments/hotflow"
        url = self._host + api_prefix

        all_comments = []  # 存储所有评论
        current_max_id = max_id

        logger.info(f"[WeiboSpider.get_note_comments] 使用模式 '{self.comment_fetch_mode}' 获取评论")

        if self.comment_fetch_mode == 'once':
            # 模式1: 只获取一次
            return self._fetch_comments_once(mid_id, url)

        elif self.comment_fetch_mode == 'top_n':
            # 模式2: 获取前n条评论
            return self._fetch_comments_top_n(mid_id, url, self.comment_top_n)

        elif self.comment_fetch_mode == 'all':
            # 模式3: 获取全部评论
            return self._fetch_comments_all(mid_id, url)

        else:
            logger.error(f"[WeiboSpider.get_note_comments] 未知的评论获取模式: {self.comment_fetch_mode}")
            return {"data": [], "max_id": -1, "fetch_mode": self.comment_fetch_mode}

    def _fetch_comments_once(self, mid_id, url):
        """模式1: 只获取一次评论（第一页）"""
        params = {
            "id": mid_id,
            "mid": mid_id,
            "max_id_type": 0,
        }

        request_url = f"{url}?{urlencode(params)}"
        logger.info(f"[WeiboSpider._fetch_comments_once] 获取评论URL: {request_url}")

        response = self.request(request_url)
        if response and response.status_code == 200:
            try:
                response_data = response.json()
                data = response_data.get("data", {})
                comments = data.get("data", [])
                max_id = data.get("max_id", -1)

                logger.info(f"[WeiboSpider._fetch_comments_once] 获取到 {len(comments)} 条评论")
                return {
                    "data": comments,
                    "max_id": max_id,
                    "fetch_mode": "once"
                }
            except Exception as e:
                logger.error(f"[WeiboSpider._fetch_comments_once] 解析评论异常: {e}")
                return {"data": [], "max_id": -1, "fetch_mode": "once"}
        else:
            logger.error(f"[WeiboSpider._fetch_comments_once] 获取评论失败")
            return {"data": [], "max_id": -1, "fetch_mode": "once"}

    def _fetch_comments_top_n(self, mid_id, url, top_n):
        """模式2: 获取前n条评论"""
        all_comments = []
        current_max_id = -1
        page_count = 0
        max_pages = 20  # 最大页数限制，避免无限循环

        while len(all_comments) < top_n and page_count < max_pages:
            params = {
                "id": mid_id,
                "mid": mid_id,
                "max_id_type": 0,
            }

            if current_max_id > 0:
                params.update({"max_id": current_max_id})

            request_url = f"{url}?{urlencode(params)}"
            logger.info(f"[WeiboSpider._fetch_comments_top_n] 获取评论URL: {request_url}")

            response = self.request(request_url)
            if response and response.status_code == 200:
                try:
                    response_data = response.json()
                    data = response_data.get("data", {})
                    current_page_comments = data.get("data", [])

                    if current_page_comments:
                        # 计算还需要多少条评论
                        remaining = top_n - len(all_comments)
                        if len(current_page_comments) <= remaining:
                            all_comments.extend(current_page_comments)
                        else:
                            all_comments.extend(current_page_comments[:remaining])

                        logger.info(
                            f"[WeiboSpider._fetch_comments_top_n] 获取到 {len(current_page_comments)} 条评论，累计 {len(all_comments)} 条")

                    # 获取下一页的max_id
                    next_max_id = data.get("max_id")

                    # 检查是否还有更多数据且未达到目标数量
                    if (next_max_id and next_max_id > 0 and
                            current_page_comments and len(all_comments) < top_n):
                        current_max_id = next_max_id
                        page_count += 1
                        time.sleep(1)  # 添加延迟避免请求过快
                    else:
                        break

                except Exception as e:
                    logger.error(f"[WeiboSpider._fetch_comments_top_n] 解析评论异常: {e}")
                    break
            else:
                logger.error(f"[WeiboSpider._fetch_comments_top_n] 获取评论失败")
                break

        logger.info(f"[WeiboSpider._fetch_comments_top_n] 评论获取完成，共获取 {len(all_comments)} 条评论")
        return {
            "data": all_comments,
            "max_id": current_max_id,
            "fetch_mode": f"top_n_{top_n}",
            "target_count": top_n,
            "actual_count": len(all_comments)
        }

    def _fetch_comments_all(self, mid_id, url):
        """模式3: 获取全部评论（有限制）"""
        all_comments = []
        current_max_id = -1
        page_count = 0
        max_pages = 50  # 最大页数限制
        max_comments = 2000  # 最大评论数限制

        while page_count < max_pages and len(all_comments) < max_comments:
            params = {
                "id": mid_id,
                "mid": mid_id,
                "max_id_type": 0,
            }

            if current_max_id > 0:
                params.update({"max_id": current_max_id})

            request_url = f"{url}?{urlencode(params)}"
            logger.info(f"[WeiboSpider._fetch_comments_all] 获取评论URL: {request_url}")

            response = self.request(request_url)
            if response and response.status_code == 200:
                try:
                    response_data = response.json()
                    data = response_data.get("data", {})
                    current_page_comments = data.get("data", [])

                    if current_page_comments:
                        all_comments.extend(current_page_comments)
                        logger.info(
                            f"[WeiboSpider._fetch_comments_all] 获取到 {len(current_page_comments)} 条评论，累计 {len(all_comments)} 条")

                    # 获取下一页的max_id
                    next_max_id = data.get("max_id")

                    # 检查是否还有更多数据
                    if (next_max_id and next_max_id > 0 and
                            current_page_comments and len(all_comments) < max_comments):
                        current_max_id = next_max_id
                        page_count += 1
                        time.sleep(1)  # 添加延迟避免请求过快
                    else:
                        break

                except Exception as e:
                    logger.error(f"[WeiboSpider._fetch_comments_all] 解析评论异常: {e}")
                    break
            else:
                logger.error(f"[WeiboSpider._fetch_comments_all] 获取评论失败")
                break

        # 如果达到限制，记录警告
        truncated = len(all_comments) >= max_comments
        if truncated:
            logger.warning(f"[WeiboSpider._fetch_comments_all] 评论数量达到限制 {max_comments} 条，已截断")
            all_comments = all_comments[:max_comments]

        logger.info(f"[WeiboSpider._fetch_comments_all] 评论获取完成，共获取 {len(all_comments)} 条评论")
        return {
            "data": all_comments,
            "max_id": current_max_id,
            "fetch_mode": "all",
            "truncated": truncated,
            "max_comments_limit": max_comments
        }

    def get_data_model(self, data):
        """
        Update weibo note
        Args:
            note_item:
        Returns:
        """
        if not data:
            logger.error("❌ 数据为空，跳过")
            return None

        mblog = data.get("mblog")
        if not mblog:
            logger.error("❌ mblog数据为空")
            return None

        user_info = mblog.get("user")
        note_id = mblog.get("id")
        content_text = mblog.get("text")
        clean_text = re.sub(r"<.*?>", "", content_text)
        note_link = data.get("link")
        comments_data = data.get("comments", {})
        comments_list = comments_data.get("data", [])

        # 粉丝数转换函数
        def fanscount(s):
            if not s:
                return 0
            try:
                if s[-1] == "亿":
                    return int(float(s[:-1]) * 100000000)
                elif s[-1] == "万":
                    return int(float(s[:-1]) * 10000)
                else:
                    return int(s)
            except:
                return 0

        # 构建mark字段，包含评论获取相关信息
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
            # 微博信息
            "thirdId": note_id,
            "websiteName": "微博",
            "channelName": "其他",
            "sourceType": "社交平台",
            "newsType": "新闻",
            "contentType": "other",
            "title": mblog.get("status_title"),
            "subTitle": "",
            "desc": "",
            "keywords": "",
            "content": clean_text,
            "publishedTime": format_datetime(mblog.get("created_at")),
            "link": note_link,
            "avatar": user_info.get("profile_image_url", ""),
            "author": user_info.get("screen_name", ""),
            "province": "",
            "area": "",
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
            f"[WeiboSpider.get_data_model] 生成数据模型 for content_id: {note_id}, 评论获取模式: {comments_data.get('fetch_mode', 'unknown')}, 评论数: {len(comments_list)}")
        return save_content_item

        # 粉丝数转换函数
        def fanscount(s):
            if not s:
                return 0
            try:
                if s[-1] == "亿":
                    return int(float(s[:-1]) * 100000000)
                elif s[-1] == "万":
                    return int(float(s[:-1]) * 10000)
                else:
                    return int(s)
            except:
                return 0

        save_content_item = {
            # 微博信息
            "thirdId": note_id,
            "websiteName": "微博",
            "channelName": "其他",
            "sourceType": "社交平台",
            "newsType": "新闻",
            "contentType": "other",
            "title": mblog.get("status_title"),
            "subTitle": "",
            "desc": "",
            "keywords": "",
            "content": clean_text,
            "publishedTime": format_datetime(mblog.get("created_at")),
            "link": note_link,
            "avatar": user_info.get("profile_image_url", ""),
            "author": user_info.get("screen_name", ""),
            "province": "",
            "area": "",
            "mark": {
                'sharecount': mblog.get("reposts_count", 0),
                'commentcount': mblog.get("comments_count", 0),
                'likecount': mblog.get("attitudes_count", 0),
                'favoritecount': mblog.get("favoritecount", 0),
                'fanscount': fanscount(user_info.get("followers_count", "0")),
            },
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
                } for comment in comments
            ]
        }

        logger.info(f"[WeiboSpider.get_data_model] 生成数据模型 for content_id: {note_id}")
        return save_content_item


def main():
    logger.info(f"[main] 开始微博爬虫程序")

    p = WeiboSpider()

    for key, user_info in p.users_dict.items():
        user_id = user_info["id"]
        user_desc = user_info["desc"]
        logger.info(f"\n{'=' * 50}")
        logger.info(f"[main] 处理用户: {user_id} ({user_desc})")
        logger.info(f"{'=' * 50}")

        user_info_data = p.get_creator_info_by_id(user_id)
        time.sleep(3)

        if user_info_data:
            logger.info(f"[main] 用户 {user_id} 信息获取成功")
            try:
                notes = p.get_notes_by_creator(user_id, user_info_data["lfid_container_id"], '0')
                time.sleep(3)

                for note in notes:
                    note_id = note.get("mblog", {}).get("id")
                    if note_id:
                        logger.info(f"[main] 处理笔记: {note_id}")
                        note_details = p.get_note_info_details(note_id)
                        data = p.get_data_model(note_details)
                        if data:
                            # 添加到缓存
                            p.add_to_buffer(data)
                        time.sleep(3)

            except Exception as e:
                logger.error(f"[main] 处理用户 {user_id} 时发生错误: {e}")
        else:
            logger.error(f"[main] 用户 {user_id} 信息获取失败，跳过")

        logger.info(f"[main] 等待3秒...")
        time.sleep(3)

    # 最终刷新确保所有数据都写入
    p.flush_buffer()

    # 关闭数据库连接
    if p.conn:
        p.conn.close()
        logger.info("[main] 数据库连接已关闭")


if __name__ == "__main__":
    main()