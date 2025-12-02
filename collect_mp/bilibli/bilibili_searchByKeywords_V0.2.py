# -*- coding: utf-8 -*-
# @Time    : 2025/11/24 12:18
# @Author  : monana_cui
# @File    : searchapi_videoinfo0.3.py
# @Software: PyCharm
from functools import reduce
from hashlib import md5
import urllib.parse
import time
import requests
import json
import re
from datetime import datetime
import configparser
import psycopg2
from psycopg2.extras import execute_values
import logging
import logging.config
import sys
import os

'''
V0.2   最终版
w_rid、wts解密可用,搜索关键词下的视频、视频链接、标签、视频数据量、评论内容及数据量
'''


class BilibiliVideoSearch:
    def __init__(self, config_file='config.ini'):
        # 初始化日志
        self.logger = self.init_logging(config_file)

        self.config = configparser.ConfigParser()

        # 尝试多种编码读取配置文件
        encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']
        read_success = False

        for encoding in encodings:
            try:
                with open(config_file, 'r', encoding=encoding) as f:
                    self.config.read_file(f)
                read_success = True
                self.logger.info(f"成功使用 {encoding} 编码读取配置文件")
                break
            except UnicodeDecodeError:
                continue
            except FileNotFoundError:
                self.logger.error(f"配置文件 {config_file} 不存在")
                break

        # 数据库配置
        db_config = self.config['database']
        self.db_params = {
            'host': db_config.get('host'),
            'port': db_config.getint('port'),
            'user': db_config.get('user'),
            'password': db_config.get('password'),
            'database': db_config.get('database'),
            'options': f"-c search_path={db_config.get('schema', 'ods')}"
        }
        self.table_name = db_config.get('table_name', 'bilibili_video_search')
        self.batch_size = db_config.getint('batch_size', 20)

        # 搜索配置
        search_config = self.config['search']
        self.keywords = [k.strip() for k in search_config.get('keyword', '').split(',') if k.strip()]
        self.page_num = search_config.getint('page_num', 1)
        self.channelname = search_config.get('channelname', '')
        self.websitename = "哔哩哔哩"
        self.sourcetype = "视频平台"

        # 请求配置
        self.headers = {
            'accept': '*/*',
            'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
            'origin': 'https://search.bilibili.com',
            'priority': 'u=1, i',
            'referer': 'https://search.bilibili.com/all',
            'sec-ch-ua': '"Chromium";v="142", "Microsoft Edge";v="142", "Not_A Brand";v="99"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"',
            'sec-fetch-dest': 'empty',
            'sec-fetch-mode': 'cors',
            'sec-fetch-site': 'same-site',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0'
        }

        self.comment_headers = {
            "accept": "*/*",
            "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
            "origin": "https://www.bilibili.com",
            "priority": "u=1, i",
            "referer": "https://www.bilibili.com",
            "sec-ch-ua": '"Chromium";v="142", "Microsoft Edge";v="142", "Not_A Brand";v="99"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
            "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0"
        }

        # 设置cookies
        self.cookies = {
            'enable_web_push': 'DISABLE',
            'rpdid': '|(k|~lluumRJ0J\'u~J|ml~Rk)',
            'buvid_fp': 'a22acd07567177ce6984b9e995a4a6fb',
            'hit-dyn-v2': '1',
            'LIVE_BUVID': 'AUTO8417337283036310',
            'PVID': '13',
            'enable_feed_channel': 'ENABLE',
            'header_theme_version': 'OPEN',
            'theme-tip-show': 'SHOWED',
            'theme-avatar-tip-show': 'SHOWED',
            'theme-switch-show': 'SHOWED',
            'blackside_state': '0',
            'CURRENT_BLACKGAP': '0',
            'buvid3': 'AA9A3BA1-6FD8-E40B-206F-B9FEFACEB43438700infoc',
            'b_nut': '1760750138',
            '_uuid': 'B71FB8C1-32F2-F2E4-D836-AFF6F76C86DD38666infoc',
            'buvid4': 'C50A7A3C-D781-5A6D-E806-12004BC4FBDB48909-023100412-uk4/G28K78xv+bI7/gWAxYB6sF6i+GYwaBZs14tPQvgNy3Ufg/U71Q%3D%3D',
            'DedeUserID': '396929467',
            'DedeUserID__ckMd5': '9bde414cda3ce6a8',
            'CURRENT_QUALITY': '112',
            'home_feed_column': '5',
            'bili_ticket': 'eyJhbGciOiJIUzI1NiIsImtpZCI6InMwMyIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NjM9NTQ0NzUsImlhdCI6MTc2MzY5NTIxNSwicGx0IjotMX0.oI1vJJQnNAFfhGRam9DUMmBqfye176_FJphMWuYD2Dw',
            'bili_ticket_expires': '1763954415',
            'SESSDATA': 'd826c774%2C1779247276%2Cc6f68%2Ab2CjBUies9b3jV0e-37W4tW0s9MT4VsKbQWjLMbte5oDmSprZ1-ZzxgRCpFde4-JTZkqsSVm1uSmF4SE5wdnRpbGdVdkpmVVhaeTNVUFRuaVI4eW5QcGZKTGlFS0lQdktDNEE2WFRqbnhvQklBSFZfSUJ5c2ZLNWVlRGRXVGtwQXY0NGY3Q29aWFl3IIEC',
            'bili_jct': 'b08c28c275a68e4ebcce415bff9d5256',
            'CURRENT_FNVAL': '2000',
            'b_lsid': '434A1068F_19AB3558CCA',
            'browser_resolution': '1912-954',
            'bp_t_offset_396929467': '1138625568523157504',
            'sid': '8iecuz8r'
        }

        # 评论cookies
        comment_cookies_str = "CURRENT_QUALITY=112;b_lsid=F3222497_19AB4665666;theme-tip-show=SHOWED;enable_feed_channel=ENABLE;home_feed_column=5;LIVE_BUVID=AUTO8417337283036310;buvid4=C50A7A3C-D781-5A6D-E806-12004BC4FBDB48909-023100412-uk4/G28K78xv+bI7/gWAxYB6sF6i+GYwaBZs14tPQvgNy3Ufg/U71Q%3D%3D;CURRENT_FNVAL=2000;header_theme_version=OPEN;buvid3=AA9A3BA1-6FD8-E40B-206F-B9FEFACEB43438700infoc;sid=57ubeb4u;SESSDATA=73ecb026%2C1779506604%2C5432e%2Ab2CjDPFLySJaFrc85dIQO2mCmMHBGjWozOwvBYVFTo9lRRTFQamiM-V-y0yzPCbo4zOmgSVnVWeWlHa3FGWGdhbDZhX2hyUVJSaE1McUZoaXdpeVJwS1ZTMlRWbUlTa015TjctcjRRbGJtRzJEcHNTVEdMM1FNWURyZkhHd3JtSnZGcVhlWmZCLXBBIIEC;theme-avatar-tip-show=SHOWED;b_nut=1760750138;_uuid=B71FB8C1-32F2-F2E4-D836-AFF6F76C86DD38666infoc;bili_jct=72cdb875a7b7bf8c2a23c01352025d09;bili_ticket=eyJhbGciOiJIUzI1NiIsImtpZCI6InMwMyIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NjQyMTE4NTksImlhdCI6MTc2Mzk1MjU5OSwicGx0IjotMX0.F2LxNoGxJrfpkq4v4zqR2YCkzoTxFEGyvCm-9Fy7hm4;bili_ticket_expires=1764211799;blackside_state=0;bmg_af_switch=1;bmg_src_def_domain=i1.hdslb.com;bp_t_offset_396929467=1138673182530600960;browser_resolution=1912-954;buvid_fp=a22acd07567177ce6984b9e995a4a6fb;CURRENT_BLACKGAP=0;DedeUserID=396929467;DedeUserID__ckMd5=9bde414cda3ce6a8;enable_web_push=DISABLE;hit-dyn-v2=1;PVID=13;rpdid=|(k|~lluumRJ0J'u~J|ml~Rk);theme-switch-show=SHOWED"
        self.comment_cookies = self.parse_cookie_string(comment_cookies_str)

        # 缓存已处理的aid，避免重复处理
        self.processed_aids = set()
        self.existing_aids = set()

        # 混肴键表
        self.mixinKeyEncTab = [
            46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
            33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
            61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
            36, 20, 34, 44, 52
        ]

        # 初始化时加载已存在的aid
        self.load_existing_aids()

    def init_logging(self, config_file):
        """初始化日志配置"""
        # 创建log目录（如果不存在）
        log_dir = "log"
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)

        log_filepath = os.path.join(log_dir, 'bilibili_video_search.log')

        # 配置日志格式
        log_format = "%(asctime)s %(name)s %(levelname)s (%(filename)s:%(lineno)d) - %(message)s"
        date_format = '%Y-%m-%d %H:%M:%S'

        # 配置日志处理器
        handlers = {
            'console': {
                'class': 'logging.StreamHandler',
                'level': 'INFO',
                'formatter': 'standard',
                'stream': 'ext://sys.stdout'
            },
            'file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'level': 'INFO',
                'formatter': 'standard',
                'filename': log_filepath,
                'maxBytes': 10485760,  # 10MB
                'backupCount': 5,
                'encoding': 'utf8'
            }
        }

        # 配置日志格式器
        formatters = {
            'standard': {
                'format': log_format,
                'datefmt': date_format
            }
        }

        # 配置日志器
        loggers = {
            '': {  # root logger
                'handlers': ['console', 'file'],
                'level': 'INFO',
                'propagate': False
            },
            'BilibiliCrawler': {
                'handlers': ['console', 'file'],
                'level': 'INFO',
                'propagate': False
            }
        }

        # 配置日志字典
        logging_config = {
            'version': 1,
            'disable_existing_loggers': False,
            'formatters': formatters,
            'handlers': handlers,
            'loggers': loggers
        }

        # 应用日志配置
        logging.config.dictConfig(logging_config)

        # 获取logger实例
        logger = logging.getLogger("BilibiliCrawler")
        logger.info(f"日志文件已创建: {log_filepath}")

        return logger

    # 其余方法保持不变...
    def getMixinKey(self, orig: str):
        '对 imgKey 和 subKey 进行字符顺序打乱编码'
        return reduce(lambda s, i: s + orig[i], self.mixinKeyEncTab, '')[:32]

    def encWbi(self, params: dict, img_key: str, sub_key: str):
        '为请求参数进行 wbi 签名'
        mixin_key = self.getMixinKey(img_key + sub_key)
        curr_time = round(time.time())
        params['wts'] = curr_time  # 添加 wts 字段
        params = dict(sorted(params.items()))  # 按照 key 重排参数
        # 过滤 value 中的 "!'\'()*" 字符
        params = {
            k: ''.join(filter(lambda chr: chr not in "!'\'()*", str(v)))
            for k, v
            in params.items()
        }
        query = urllib.parse.urlencode(params)  # 序列化参数
        wbi_sign = md5((query + mixin_key).encode()).hexdigest()  # 计算 w_rid
        params['w_rid'] = wbi_sign
        return params

    def getWbiKeys(self) -> tuple[str, str]:
        '获取最新的 img_key 和 sub_key'
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3',
            'Referer': 'https://www.bilibili.com/'
        }
        resp = requests.get('https://api.bilibili.com/x/web-interface/nav', headers=headers)
        resp.raise_for_status()
        json_content = resp.json()
        img_url: str = json_content['data']['wbi_img']['img_url']
        sub_url: str = json_content['data']['wbi_img']['sub_url']
        img_key = img_url.rsplit('/', 1)[1].split('.')[0]
        sub_key = sub_url.rsplit('/', 1)[1].split('.')[0]
        return img_key, sub_key

    def get_video_source(self, bvid):
        """获取视频源信息（音视频链接、分辨率、码率）"""
        try:
            # 获取视频基本信息（包含cid）
            api_url = "https://api.bilibili.com/x/web-interface/view"
            params = {'bvid': bvid}

            response = requests.get(api_url, params=params, headers=self.headers, cookies=self.cookies, timeout=20)
            response.raise_for_status()
            data = response.json()

            if data.get('code') != 0:
                self.logger.error(f"API请求失败 (bvid: {bvid}): {data.get('message')}")
                return None

            cid = data['data']['cid']

            # 获取播放信息
            play_api_url = "https://api.bilibili.com/x/player/playurl"
            play_params = {'bvid': bvid, 'cid': cid, 'fnval': 4048}
            play_response = requests.get(play_api_url, params=play_params, headers=self.headers, cookies=self.cookies,
                                         timeout=20)
            play_response.raise_for_status()
            play_data = play_response.json()

            if play_data.get('code') != 0:
                self.logger.error(f"播放信息API请求失败 (bvid: {bvid}): {play_data.get('message')}")
                return None

            dash = play_data.get('data', {}).get('dash', {})
            video_streams = dash.get('video', [])
            audio_streams = dash.get('audio', [])

            # 选择最高码率的视频流
            if video_streams:
                best_video = max(video_streams, key=lambda x: x.get('bandwidth', 0))
                video_url = best_video.get('baseUrl', '')
                video_width = best_video.get('width', 0)
                video_height = best_video.get('height', 0)
                video_bandwidth = best_video.get('bandwidth', 0)
            else:
                video_url, video_width, video_height, video_bandwidth = '', 0, 0, 0

            # 选择最高码率的音频流
            if audio_streams:
                best_audio = max(audio_streams, key=lambda x: x.get('bandwidth', 0))
                audio_url = best_audio.get('baseUrl', '')
                audio_bandwidth = best_audio.get('bandwidth', 0)
            else:
                audio_url, audio_bandwidth = '', 0

            return {
                "bandwidth": video_bandwidth,
                "videoUrl": video_url,
                "audioUrl": audio_url,
                "width": video_width,
                "height": video_height
            }

        except Exception as e:
            self.logger.error(f"获取视频源失败 (bvid: {bvid}): {e}")
            return None

    def timestamp_to_datetime(self, timestamp):
        """将时间戳转换为年月日小时分钟的格式"""
        try:
            # 假设时间戳是秒级
            dt = datetime.fromtimestamp(timestamp)
            return dt.strftime("%Y-%m-%d %H:%M")
        except (ValueError, TypeError, OSError):
            return ""

    def parse_cookie_string(self, cookie_str):
        """将cookie字符串转换为字典"""
        cookies = {}
        for item in cookie_str.split(';'):
            if '=' in item:
                key, value = item.strip().split('=', 1)
                cookies[key] = value
        return cookies

    def get_comments(self, aid, max_requests=3):
        """获取视频评论"""
        comments = []
        next_offset = ""
        first_offset = ""  # 保存第一次请求后的offset值

        for request_count in range(max_requests):
            try:
                img_key, sub_key = self.getWbiKeys()
                # 构造评论请求参数
                if request_count == 0:
                    # 第一次请求，使用空字符串
                    pagination_str = '{"offset":""}'
                else:
                    # 后续请求，使用第一次请求后获取的offset值
                    pagination_str = f'{{"offset":"{first_offset}"}}'

                comment_params = {
                    'oid': aid,
                    'type': '1',
                    'mode': '3',
                    'pagination_str': pagination_str,
                    'plat': '1',
                    'web_location': '1315875',
                    'seek_rpid': ''
                }

                # 生成签名参数
                signed_comment_params = self.encWbi(params=comment_params, img_key=img_key, sub_key=sub_key)

                # 发送评论请求
                comment_url = "https://api.bilibili.com/x/v2/reply/wbi/main"
                comment_response = requests.get(comment_url, params=signed_comment_params, headers=self.comment_headers,
                                                timeout=20)
                comment_response.raise_for_status()
                comment_data = comment_response.json()

                if comment_data.get('code') != 0:
                    self.logger.error(
                        f"评论API请求失败 (aid: {aid}, 请求次数: {request_count + 1}): {comment_data.get('message')}")
                    break

                # 如果是第一次请求，保存offset值供后续请求使用
                if request_count == 0:
                    first_offset = comment_data.get('data', {}).get('cursor', {}).get('pagination_reply', {}).get(
                        'next_offset', '')
                    self.logger.info(f"第一次请求获取到的offset: {first_offset}")

                # 提取评论数据
                replies = comment_data.get('data', {}).get('replies', [])
                self.logger.info(f"第 {request_count + 1} 次评论请求，获取到 {len(replies)} 条评论")

                for reply in replies:
                    comment_item = {
                        "comment_id": reply.get('rpid', ''),
                        "like_counts": reply.get('like', 0),
                        "repl_counts": reply.get('rcount', 0),
                        "pub_time": self.timestamp_to_datetime(reply.get('ctime', 0)),
                        "content": reply.get('content', {}).get('message', ''),
                        "author_info": {
                            "authorid": reply.get('member', {}).get('mid', ''),
                            "author_name": reply.get('member', {}).get('uname', ''),
                            "author_sex": reply.get('member', {}).get('sex', ''),
                            # "author_ip": reply.get('reply_control', {}).get('location', '')
                        }
                    }
                    comments.append(comment_item)

                # 添加短暂延迟，避免请求过快
                time.sleep(0.5)

            except Exception as e:
                self.logger.error(f"获取评论失败 (aid: {aid}, 请求次数: {request_count + 1}): {e}")
                break

        return comments

    def load_existing_aids(self):
        """从数据库加载已存在的aid"""
        try:
            conn = psycopg2.connect(**self.db_params)
            cursor = conn.cursor()
            cursor.execute(f"SELECT aid FROM {self.table_name}")
            existing_aids = [row[0] for row in cursor.fetchall()]
            self.existing_aids = set(existing_aids)
            self.logger.info(f"从数据库加载了 {len(self.existing_aids)} 个已存在的aid")
            # 如果数量不多，可以打印前几个作为示例
            self.logger.info(f"已存在的aid示例: {list(self.existing_aids)[:5]}")
        except Exception as e:
            self.logger.error(f"加载已存在aid失败: {e}")
            self.existing_aids = set()
        finally:
            if 'conn' in locals() and conn:
                cursor.close()
                conn.close()

    def insert_batch_to_db(self, data_batch):
        """批量插入数据到数据库"""
        if not data_batch:
            return

        # 过滤掉已经存在的aid
        new_data_batch = [item for item in data_batch if item.get('aid') not in self.existing_aids]

        if not new_data_batch:
            self.logger.info("所有数据已存在，跳过插入")
            return

        insert_sql = f"""
        INSERT INTO {self.table_name} (
            keyword, websitename, channelname, sourcetype, content_type, 
            aid, bvid, author, author_id, content_title, content_url, 
            description, pub_time, content_tag, play_counts, comment_count, 
            favorites, like_count, danmaku, duration, bandwidth, video_url, 
            audio_url, width, height, comment_list
        ) VALUES %s
        ON CONFLICT (aid) DO NOTHING
        """

        # 准备数据
        values = []
        for item in new_data_batch:
            values.append((
                item.get('keyword', ''),
                item.get('websitename', '哔哩哔哩'),
                item.get('channelname', ''),
                item.get('sourcetype', '视频平台'),
                item.get('content_type', ''),
                item.get('aid', ''),
                item.get('bvid', ''),
                item.get('author', ''),
                item.get('author_id', ''),
                item.get('content_title', ''),
                item.get('content_url', ''),
                item.get('description', ''),
                item.get('pub_time'),
                item.get('content_tag', ''),
                item.get('play_counts', 0),
                item.get('comment_count', 0),
                item.get('favorites', 0),
                item.get('like_count', 0),
                item.get('danmaku', 0),
                item.get('duration', ''),
                item.get('bandwidth', 0),
                item.get('video_url', ''),
                item.get('audio_url', ''),
                item.get('width', 0),
                item.get('height', 0),
                json.dumps(item.get('comment_list', []), ensure_ascii=False) if item.get('comment_list') else None
            ))

        try:
            conn = psycopg2.connect(**self.db_params)
            cursor = conn.cursor()
            execute_values(cursor, insert_sql, values)
            conn.commit()

            # 更新已存在的aid集合
            inserted_aids = [item.get('aid') for item in new_data_batch]
            self.existing_aids.update(inserted_aids)

            self.logger.info(f"成功插入 {len(new_data_batch)} 条数据到数据库")
        except Exception as e:
            self.logger.error(f"插入数据库失败: {e}")
            if 'conn' in locals() and conn:
                conn.rollback()
        finally:
            if 'conn' in locals() and conn:
                cursor.close()
                conn.close()

    def search_videos(self, keyword, page):
        """搜索视频"""
        try:
            # 获取最新的密钥
            img_key, sub_key = self.getWbiKeys()

            # 构造请求参数
            params = {
                'category_id': '',
                'search_type': 'video',
                'ad_resource': '5654',
                '__refresh__': 'true',
                '_extra': '',
                'context': '',
                'page': str(page),
                'page_size': '42',
                'pubtime_begin_s': '0',
                'pubtime_end_s': '0',
                'from_source': '',
                'from_spmid': '333.337',
                'platform': 'pc',
                'highlight': '1',
                'single_column': '0',
                'keyword': keyword,
                'qv_id': '3066Qy537kkar1Vxb8RKc5qwkdUz84Jh',
                'source_tag': '3',
                'gaia_vtoken': '',
                'dynamic_offset': str((page - 1) * 42),
                'web_roll_page': '1',
                'web_location': '1430654'
            }

            # 生成签名参数
            signed_params = self.encWbi(params=params, img_key=img_key, sub_key=sub_key)

            # 构造完整的URL
            base_url = 'https://api.bilibili.com/x/web-interface/wbi/search/type'
            query_string = urllib.parse.urlencode(signed_params)
            full_url = f'{base_url}?{query_string}'

            self.logger.info(f"搜索关键词: {keyword}, 页码: {page}")
            self.logger.debug(f"生成的URL: {full_url}")

            # 发送搜索请求
            response = requests.get(full_url, headers=self.headers, cookies=self.cookies)
            response.raise_for_status()

            self.logger.info(f"搜索请求成功，状态码: {response.status_code}")
            data = response.json()

            # 检查API响应是否成功
            if data.get('code') != 0:
                self.logger.error(f"API请求失败: {data.get('message')}")
                return []

            results = data.get('data', {}).get('result', [])
            self.logger.info(f"获取到 {len(results)} 个结果")

            return results

        except requests.exceptions.RequestException as e:
            self.logger.error(f"请求失败: {e}")
            return []
        except Exception as e:
            self.logger.error(f"搜索过程中发生错误: {e}")
            return []

    def process_results(self, results, keyword):
        """处理搜索结果"""
        processed_results = []

        for i, item in enumerate(results):
            # 提取基本信息
            aid = item.get('aid', '')
            bvid = item.get('bvid', '')

            # 检查是否已经处理过或已存在
            if str(aid) in self.processed_aids or aid in self.existing_aids:
                self.logger.info(f"跳过已处理的视频 (aid: {aid})")
                continue

            self.logger.info(f"处理第 {i + 1} 个结果 (aid: {aid})...")

            # 提取其他基本信息
            content_type = item.get('type', '')
            author = item.get('author', '')
            mid = item.get('mid', '')
            title = item.get('title', '')
            arcurl = item.get('arcurl', '')
            description = item.get('description', '')
            pubdate = item.get('pubdate', 0)
            tag = item.get('tag', '')
            duration = item.get('duration', '')
            play = item.get('play', 0)
            review = item.get('review', 0)
            favorites = item.get('favorites', 0)
            like = item.get('like', 0)
            danmaku = item.get('danmaku', 0)

            # 转换发布时间格式
            pub_time_str = self.timestamp_to_datetime(pubdate)

            # 获取视频源信息 - 只有在视频不存在于数据库中时才获取
            content_info = {}
            if str(aid) not in self.existing_aids:
                self.logger.info(f"获取视频源信息 (bvid: {bvid})...")
                content_info = self.get_video_source(bvid)
            else:
                self.logger.info(f"跳过获取视频源信息 (aid: {aid} 已存在)")

            # 获取评论数据 - 只有在视频不存在于数据库中时才获取
            comment_list = []
            if str(aid) not in self.existing_aids:
                self.logger.info(f"获取评论数据 (aid: {aid})...")
                comment_list = self.get_comments(aid)
                self.logger.info(f"获取到 {len(comment_list)} 条评论")
            else:
                self.logger.info(f"跳过获取评论数据 (aid: {aid} 已存在)")

            # 构建结果字典
            result_item = {
                "keyword": keyword,
                "websitename": self.websitename,
                "channelname": self.channelname,
                "sourcetype": self.sourcetype,
                "content_type": content_type,
                "aid": aid,
                "bvid": bvid,
                "author": author,
                "author_id": mid,
                "content_title": title,
                "content_url": arcurl,
                "description": description,
                "pub_time": pub_time_str,
                "content_tag": tag,
                "play_counts": play,
                "comment_count": review,
                "favorites": favorites,
                "like_count": like,
                "danmaku": danmaku,
                "duration": duration,
                "bandwidth": content_info.get('bandwidth', 0) if content_info else 0,
                "video_url": content_info.get('videoUrl', '') if content_info else '',
                "audio_url": content_info.get('audioUrl', '') if content_info else '',
                "width": content_info.get('width', 0) if content_info else 0,
                "height": content_info.get('height', 0) if content_info else 0,
                "comment_list": comment_list
            }

            processed_results.append(result_item)
            self.processed_aids.add(aid)  # 添加到已处理集合

            # 添加延迟，避免请求过快
            time.sleep(1)

        return processed_results

    def run(self):
        """主运行函数"""

        all_results = []

        for keyword in self.keywords:
            self.logger.info(f"开始搜索关键词: {keyword}")

            for page in range(1, self.page_num + 1):
                self.logger.info(f"处理第 {page} 页...")

                # 搜索视频
                results = self.search_videos(keyword, page)
                if not results:
                    self.logger.warning(f"第 {page} 页没有获取到结果，跳过")
                    continue

                # 处理结果
                processed_results = self.process_results(results, keyword)

                # 分批插入数据库
                for i in range(0, len(processed_results), self.batch_size):
                    batch = processed_results[i:i + self.batch_size]
                    self.insert_batch_to_db(batch)
                    self.logger.info(f"已插入批次 {i // self.batch_size + 1}")

                all_results.extend(processed_results)

                # 页间延迟
                time.sleep(2)

        self.logger.info(f"全部处理完成！总共处理了 {len(all_results)} 个视频")
        return all_results


def main():
    """主函数"""
    try:
        search = BilibiliVideoSearch()
        search.run()
    except Exception as e:
        logging.getLogger("BilibiliCrawler").error(f"程序运行失败: {e}")
        raise


if __name__ == '__main__':
    main()