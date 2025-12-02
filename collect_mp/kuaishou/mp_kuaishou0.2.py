import requests
import json
import time
import os
import sys
from datetime import datetime
from typing import Dict, List, Any
import psycopg2
from psycopg2.extras import execute_batch
import configparser

# 导入util.py中的日志功能
from app.util.util import logger


class KuaishouScraper:
    def __init__(self):
        self.session = requests.Session()
        self.base_url = "https://www.kuaishou.com/graphql"
        self.profile_url = "https://www.kuaishou.com/rest/v/profile/user"
        self.headers = {
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
            'Connection': 'keep-alive',
            'Origin': 'https://www.kuaishou.com',
            'Referer': 'https://www.kuaishou.com/search/video?searchKey=%E5%8A%A0%E6%B2%B9%E7%AB%99',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-origin',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0',
            'accept': '*/*',
            'content-type': 'application/json',
            'sec-ch-ua': '"Chromium";v="142", "Microsoft Edge";v="142", "Not_A Brand";v="99"',
            'sec-ch-ua-mobile': '?0',
            'sec-ch-ua-platform': '"Windows"'
        }

        # 从提供的curl中提取的cookies
        self.cookies = {
            'kpf': 'PC_WEB',
            'clientid': '3',
            'did': 'web_501f964d39996179ff28aa1f1780e262',
            'kwpsecproductname': 'kuaishou-vision',
            'userId': '4893925033',
            'kuaishou.server.webday7_st': 'ChprdWFpc2hvdS5zZXJ2ZXIud2ViZGF5Ny5zdBKwAT_ZOwXaXTAkbSkpDIgLpoV7tdejFUhz4cw4bYiygAQhPCRZUeThidXAkR3C0dbh86tb21IudQ3kiuJ2AAmScL7YY0Em-DgXru91NKEZTZ-AVnaoaeRlgoJnlF4LzjYlgMtNKL4spToS_VdI6qO_4f6Ojlf_gacvbQzI65xTlzPDYB8Ln6VAoGXz1x-v_N1LZgNxzZtpIfSyZVQkMS-cZOWppmqNXg5GDc41J9vklzJyGhJ10BduOOOXMuKN32bZJhNmUoEiIKjZCL6FdxYOQXe8mwzYFiPxzT1hRvHykQWSreu-oYLIKAUwAQ',
            'kuaishou.server.webday7_ph': '016a1f94df0a705d2a5f4b0786ef1974decb',
            'kwssectoken': 'QUVrUWY7YaqpP4xt0DZTMff+X2CR7H+sL9BaRnFZ1SyapQF1cj+bxdhDLtjSvp8UQ4t+dDJKV4CaP+hWUCVzrA==',
            'kwscode': '6c4811e87dd340a792d10922c506f53cad66eac1f00da2c2deb40f094ed6c0c9',
            'kwfv1': 'PnGU+9+Y8008S+nH0U+0mjPf8fP08f+98f+nLlwnrIP9+Sw/ZFGfzY+eGlGf+f+e4SGfbYP0QfGnLFwBLU80mYGAYfwncFwnQjP0DMGn+fPerU+ecUw/LE+/pfwnQj+fpY+nQjPBLAPnrE+9bj+f8f+9+fG9rA+npSwe+0+eYSG0D=',
            'kpn': 'KUAISHOU_VISION'
        }

        # 读取配置
        self.config = self.read_config()
        self.keywords = self.get_keywords_from_config()
        self.channel_name = self.config.get('search', 'channel_name', fallback='默认频道')
        self.max_pcursor = self.config.getint('search', 'max_pcursor', fallback=5)
        self.batch_size = self.config.getint('database', 'batch_size', fallback=20)

        # 数据库配置
        self.db_config = {
            'host': self.config.get('database', 'host'),
            'port': self.config.getint('database', 'port'),
            'user': self.config.get('database', 'user'),
            'password': self.config.get('database', 'password'),
            'database': self.config.get('database', 'database'),
            'schema': self.config.get('database', 'schema', fallback='ods'),
            'table_name': self.config.get('database', 'table_name', fallback='kuaishou_video_search')
        }

        # 用户信息缓存，避免重复请求
        self.user_profile_cache = {}

        # 加载GraphQL查询
        self.search_query = self.load_query_from_file('reqData/search_query.graphql')
        self.comment_query = self.load_query_from_file('reqData/comment_list.graphql')

    def get_keywords_from_config(self):
        """从配置文件中获取关键词列表"""
        keywords_str = self.config.get('search', 'keyword', fallback='加油站')
        # 支持逗号、分号、换行符分隔的关键词
        keywords = []
        for sep in [',', ';', '\n']:
            if sep in keywords_str:
                keywords = [k.strip() for k in keywords_str.split(sep) if k.strip()]
                break

        # 如果没有分隔符，则使用单个关键词
        if not keywords:
            keywords = [keywords_str.strip()]

        logger.info(f"加载关键词列表: {keywords}")
        return keywords

    def read_config(self):
        """读取配置文件"""
        config = configparser.ConfigParser()
        config_file = 'config.ini'

        if os.path.exists(config_file):
            config.read(config_file, encoding='utf-8')
            logger.info(f"成功读取配置文件: {config_file}")
        else:
            logger.warning(f"配置文件 {config_file} 不存在，使用默认配置")
            # 设置默认配置
            config['database'] = {
                'host': '192.168.19.204',
                'port': '5432',
                'user': 'postgres',
                'password': 'Chogu@1234',
                'database': 'clusterdb',
                'schema': 'ods',
                'table_name': 'kuaishou_video_search',
                'batch_size': '20'
            }
            config['search'] = {
                'keyword': '加油站',
                'channel_name': '默认频道',
                'max_pcursor': '5'
            }

        return config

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
            logger.error(f"数据库连接失败: {e}")
            return None

    def check_photo_exists(self, photo_id, keyword):
        """检查photo_id和关键词组合是否已存在"""
        conn = self.get_db_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cursor:
                table_name = f"{self.db_config['schema']}.{self.db_config['table_name']}"
                cursor.execute(
                    f"SELECT 1 FROM {table_name} WHERE photo_id = %s AND keyword = %s",
                    (photo_id, keyword)
                )
                exists = cursor.fetchone() is not None
                return exists
        except Exception as e:
            logger.error(f"检查photo_id是否存在时出错: {e}")
            return False
        finally:
            conn.close()

    def insert_videos_batch(self, videos_data):
        """批量插入视频数据"""
        if not videos_data:
            return

        conn = self.get_db_connection()
        if not conn:
            return

        try:
            with conn.cursor() as cursor:
                table_name = f"{self.db_config['schema']}.{self.db_config['table_name']}"

                # 插入SQL
                insert_sql = f"""
                INSERT INTO {table_name} (
                    author_name, author_info, llsid, caption, duration, 
                    photo_id, like_count, view_count, video_id, photo_url, 
                    public_time, tags, comment_list, keyword, website_name, 
                    source_type, channel_name
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                ) ON CONFLICT (photo_id, keyword) DO NOTHING
                """

                # 准备数据
                data_to_insert = []
                for video in videos_data:
                    data_to_insert.append((
                        video.get('author_name'),
                        json.dumps(video.get('author_info', {}), ensure_ascii=False),
                        video.get('llsid'),
                        video.get('caption'),
                        video.get('duration'),
                        video.get('photo_id'),
                        video.get('like_count'),
                        video.get('view_count'),
                        video.get('video_id'),
                        video.get('photo_url'),
                        video.get('public_time'),
                        json.dumps(video.get('tags', []), ensure_ascii=False),
                        json.dumps(video.get('comment_list', []), ensure_ascii=False),
                        video.get('keyword'),
                        video.get('website_name'),
                        video.get('source_type'),
                        video.get('channel_name')
                    ))

                # 批量执行
                execute_batch(cursor, insert_sql, data_to_insert)
                conn.commit()

                logger.info(f"成功插入 {len(data_to_insert)} 条视频数据")

        except Exception as e:
            logger.error(f"批量插入视频数据时出错: {e}")
            conn.rollback()
        finally:
            conn.close()

    def get_user_profile(self, user_id):
        """获取用户详细信息"""
        # 检查缓存
        if user_id in self.user_profile_cache:
            return self.user_profile_cache[user_id]

        try:
            # 构建请求数据
            payload = {"user_id": user_id}

            # 添加kww头
            current_headers = self.headers.copy()
            current_headers['kww'] = self.cookies.get('kwfv1', '')

            response = self.session.post(
                self.profile_url,
                headers=current_headers,
                cookies=self.cookies,
                json=payload,
                timeout=30
            )

            if response.status_code == 200:
                data = response.json()

                # 提取用户信息
                user_profile = {}
                if 'userProfile' in data and 'profile' in data['userProfile']:
                    profile = data['userProfile']['profile']
                    user_profile = {
                        "user_profile_bg_url": self.safe_str(profile.get('user_profile_bg_url')),
                        "user_text": self.safe_str(profile.get('user_text')),
                        "userDefineId": self.safe_str(data['userProfile'].get('userDefineId')),
                        "fan": data['userProfile'].get('ownerCount', {}).get('fan'),
                        "like": data['userProfile'].get('ownerCount', {}).get('like'),
                        "follow": data['userProfile'].get('ownerCount', {}).get('follow'),
                        "photo_public": data['userProfile'].get('ownerCount', {}).get('photo_public')
                    }

                # 缓存结果
                self.user_profile_cache[user_id] = user_profile
                logger.info(f"成功获取用户 {user_id} 的详细信息")
                return user_profile
            else:
                logger.warning(f"获取用户信息失败，状态码: {response.status_code}")
                return {}

        except Exception as e:
            logger.error(f"获取用户信息时出错: {e}")
            return {}

    def safe_str(self, s):
        """安全处理字符串，避免编码问题"""
        if s is None:
            return ""
        try:
            return str(s).encode('utf-8', errors='replace').decode('utf-8')
        except:
            return str(s)

    def timestamp_to_datetime(self, timestamp):
        """将时间戳转换为年月日小时分钟的格式"""
        if not timestamp:
            return ""
        try:
            # 假设时间戳是毫秒级
            if timestamp > 1e10:  # 如果是毫秒级时间戳
                timestamp = timestamp / 1000
            dt = datetime.fromtimestamp(timestamp)
            return dt.strftime("%Y-%m-%d %H:%M")
        except:
            return str(timestamp)

    def load_query_from_file(self, filename: str) -> str:
        """从文件加载GraphQL查询"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            logger.error(f"错误: 找不到文件 {filename}")
            return ""
        except Exception as e:
            logger.error(f"读取文件 {filename} 时出错: {e}")
            return ""

    def make_request(self, operation_name: str, variables: Dict, query: str) -> Dict:
        """发送GraphQL请求"""
        try:
            # 添加kww头（从curl中提取）
            current_headers = self.headers.copy()
            current_headers['kww'] = self.cookies.get('kwfv1', '')

            payload = {
                "operationName": operation_name,
                "variables": variables,
                "query": query
            }

            response = self.session.post(
                self.base_url,
                headers=current_headers,
                cookies=self.cookies,
                json=payload,
                timeout=30
            )

            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"请求失败，状态码: {response.status_code}")
                return {}

        except Exception as e:
            logger.error(f"请求出错: {e}")
            return {}

    def search_videos_by_keyword(self, keyword):
        """根据关键词搜索视频并获取数据"""
        search_session_id = None
        all_videos = []

        for pcursor_num in range(self.max_pcursor + 1):
            pcursor = "" if pcursor_num == 0 else str(pcursor_num)

            logger.info(f"正在获取关键词 '{keyword}' pcursor={pcursor} 的数据...")

            # 构建请求数据
            variables = {
                "keyword": keyword,
                "pcursor": pcursor,
                "page": "search"
            }

            if search_session_id:
                variables["searchSessionId"] = search_session_id

            data = self.make_request("visionSearchPhoto", variables, self.search_query)

            if data:
                # 提取所需数据
                extracted_data = self.extract_video_data(data, pcursor, keyword)

                # 过滤掉已存在的视频
                new_videos = []
                for video in extracted_data:
                    photo_id = video.get('photo_id')
                    if photo_id and not self.check_photo_exists(photo_id, keyword):
                        new_videos.append(video)
                    else:
                        logger.info(f"视频 {photo_id} 已存在，跳过")

                all_videos.extend(new_videos)

                # 提取searchSessionId用于下一次请求
                if 'data' in data and 'visionSearchPhoto' in data['data']:
                    search_session_id = data['data']['visionSearchPhoto'].get('searchSessionId')

                # 批量插入数据
                if len(all_videos) >= self.batch_size:
                    self.insert_videos_batch(all_videos[:self.batch_size])
                    all_videos = all_videos[self.batch_size:]

            else:
                logger.error(f"获取关键词 '{keyword}' pcursor={pcursor} 的数据失败")
                break

            # 添加延迟避免请求过快
            time.sleep(1)

        # 插入剩余数据
        if all_videos:
            self.insert_videos_batch(all_videos)

        return all_videos

    def search_all_keywords(self):
        """搜索所有关键词"""
        all_videos = []
        for keyword in self.keywords:
            logger.info(f"=== 开始搜索关键词: {keyword} ===")
            videos = self.search_videos_by_keyword(keyword)
            all_videos.extend(videos)
            logger.info(f"关键词 '{keyword}' 搜索完成，获取 {len(videos)} 个视频")

            # 添加延迟避免请求过快
            time.sleep(2)

        return all_videos

    def extract_video_data(self, data: Dict, pcursor: str, keyword: str) -> List[Dict]:
        """从响应数据中提取视频字段"""
        extracted = []

        try:
            if 'data' in data and 'visionSearchPhoto' in data['data']:
                feeds = data['data']['visionSearchPhoto'].get('feeds', [])

                for i, feed in enumerate(feeds):
                    try:
                        author = feed.get('author', {})
                        photo = feed.get('photo', {})
                        manifest = photo.get('manifest', {})
                        tags = feed.get('tags', [])

                        # 提取标签名称
                        tag_names = []
                        if tags:  # 确保tags不是None
                            for tag in tags:
                                tag_name = tag.get('name')
                                if tag_name:
                                    tag_names.append(self.safe_str(tag_name))

                        # 提取视频ID
                        video_id = manifest.get("videoId")

                        # 转换时间戳格式
                        timestamp = photo.get('timestamp')
                        formatted_timestamp = self.timestamp_to_datetime(timestamp)

                        # 获取用户详细信息
                        author_id = author.get('id')
                        user_profile = {}
                        if author_id:
                            user_profile = self.get_user_profile(author_id)
                            # 添加延迟避免请求过快
                            time.sleep(0.5)

                        # 构建完整的作者信息
                        author_info = {
                            "author_id": self.safe_str(author_id),
                            "user_profile_bg_url": user_profile.get('user_profile_bg_url'),
                            "user_text": user_profile.get('user_text'),
                            "userDefineId": user_profile.get('userDefineId'),
                            "fan": user_profile.get('fan'),
                            "like": user_profile.get('like'),
                            "follow": user_profile.get('follow'),
                            "photo_public": user_profile.get('photo_public')
                        }

                        # 使用安全处理函数处理所有字符串字段
                        item_data = {
                            "pcursor": pcursor,
                            "feed_index": i,
                            "author_name": self.safe_str(author.get('name')),
                            "author_info": author_info,
                            "llsid": self.safe_str(feed.get('llsid')),
                            "caption": self.safe_str(photo.get('caption')),
                            "duration": photo.get('duration'),
                            "photo_id": self.safe_str(photo.get('id')),
                            "like_count": photo.get('likeCount'),
                            "view_count": photo.get('viewCount'),
                            "video_id": video_id,
                            "photo_url": self.safe_str(photo.get('photoUrl')),
                            "public_time": formatted_timestamp,
                            "tags": tag_names,
                            "comment_list": [],  # 初始化评论列表为空
                            "keyword": keyword,
                            "website_name": "快手",
                            "source_type": "视频平台",
                            "channel_name": self.channel_name
                        }

                        extracted.append(item_data)
                        logger.info(f"提取到视频: {photo.get('id')} - {author.get('name')}")

                    except Exception as e:
                        logger.error(f"处理第 {i} 个视频时出错: {e}")
                        continue

        except Exception as e:
            logger.error(f"视频数据提取出错: {e}")

        return extracted

    def get_comments(self, photo_id: str, max_pages: int = 5):
        """获取帖子的评论"""
        all_comments = []
        pcursor = ""
        page_count = 0

        while page_count < max_pages and pcursor is not None:
            logger.info(f"正在获取 {photo_id} 的评论第 {page_count + 1} 页...")

            variables = {
                "photoId": photo_id,
                "pcursor": pcursor
            }

            data = self.make_request("commentListQuery", variables, self.comment_query)

            if not data:
                logger.error(f"获取 {photo_id} 的评论失败")
                break

            # 提取评论数据
            comments_data = self.extract_comment_data(data, photo_id, page_count + 1)
            all_comments.extend(comments_data)

            # 获取下一页的pcursor
            if 'data' in data and 'visionCommentList' in data['data']:
                next_pcursor = data['data']['visionCommentList'].get('pcursorV2')
                if next_pcursor and next_pcursor != pcursor:
                    pcursor = next_pcursor
                else:
                    pcursor = None
            else:
                pcursor = None

            page_count += 1
            time.sleep(1)  # 添加延迟

        logger.info(f"为 {photo_id} 获取了 {len(all_comments)} 条评论")
        return all_comments

    def extract_comment_data(self, data: Dict, photo_id: str, page: int) -> List[Dict]:
        """从评论响应中提取评论字段"""
        extracted = []

        try:
            if 'data' in data and 'visionCommentList' in data['data']:
                comment_list = data['data']['visionCommentList']

                # 提取rootComments
                root_comments = comment_list.get('rootComments', [])
                for comment in root_comments:
                    # 转换评论时间戳
                    timestamp = comment.get('timestamp')
                    formatted_timestamp = self.timestamp_to_datetime(timestamp)

                    comment_data = {
                        "photo_id": self.safe_str(photo_id),
                        "page": page,
                        "comment_type": "root",
                        "comment_id": self.safe_str(comment.get('commentId')),
                        "author_id": self.safe_str(comment.get('authorId')),
                        "author_name": self.safe_str(comment.get('authorName')),
                        "content": self.safe_str(comment.get('content')),
                        "timestamp": timestamp,
                        "formatted_timestamp": formatted_timestamp,
                        "liked_count": comment.get('likedCount'),
                        "real_liked_count": comment.get('realLikedCount')
                    }
                    extracted.append(comment_data)

                # 提取rootCommentsV2
                root_comments_v2 = comment_list.get('rootCommentsV2', [])
                for comment in root_comments_v2:
                    # 转换评论时间戳
                    timestamp = comment.get('timestamp')
                    formatted_timestamp = self.timestamp_to_datetime(timestamp)

                    comment_data = {
                        "photo_id": self.safe_str(photo_id),
                        "page": page,
                        "comment_type": "root_v2",
                        "comment_id": self.safe_str(comment.get('commentId')),
                        "author_id": self.safe_str(comment.get('authorId')),
                        "author_name": self.safe_str(comment.get('authorName')),
                        "content": self.safe_str(comment.get('content')),
                        "timestamp": timestamp,
                        "formatted_timestamp": formatted_timestamp,
                        "liked_count": comment.get('likedCount'),
                        "real_liked_count": None  # V2中没有realLikedCount字段
                    }
                    extracted.append(comment_data)

        except Exception as e:
            logger.error(f"评论数据提取出错: {e}")

        return extracted

    def get_comments_for_videos(self, videos_data: List[Dict], max_comments_per_video: int = 5):
        """为所有视频获取评论，并更新数据库中的评论数据"""
        for i, video in enumerate(videos_data):
            photo_id = video.get('photo_id')
            keyword = video.get('keyword')
            if photo_id:
                logger.info(f"正在处理第 {i + 1}/{len(videos_data)} 个视频的评论: {photo_id}")

                # 检查photo_id是否已存在且已有评论
                if self.check_photo_exists(photo_id, keyword):
                    logger.info(f"视频 {photo_id} 已存在，跳过评论获取")
                    continue

                comments = self.get_comments(photo_id, max_comments_per_video)
                # 将评论添加到视频数据中
                video["comment_list"] = comments

                # 更新数据库中的评论数据
                self.update_video_comments(photo_id, keyword, comments)

                # 添加延迟避免请求过快
                time.sleep(2)

    def update_video_comments(self, photo_id, keyword, comments):
        """更新数据库中视频的评论数据"""
        conn = self.get_db_connection()
        if not conn:
            return

        try:
            with conn.cursor() as cursor:
                table_name = f"{self.db_config['schema']}.{self.db_config['table_name']}"
                update_sql = f"UPDATE {table_name} SET comment_list = %s WHERE photo_id = %s AND keyword = %s"

                cursor.execute(update_sql, (json.dumps(comments, ensure_ascii=False), photo_id, keyword))
                conn.commit()

                logger.info(f"成功更新视频 {photo_id} 的评论数据")

        except Exception as e:
            logger.error(f"更新视频评论数据时出错: {e}")
            conn.rollback()
        finally:
            conn.close()


def main():
    scraper = KuaishouScraper()

    # 1. 搜索所有关键词的视频
    logger.info("=== 开始搜索所有关键词的视频 ===")
    videos_data = scraper.search_all_keywords()

    # 打印视频统计信息
    logger.info(f"总计获取了 {len(videos_data)} 个视频数据")

    # 按关键词和作者分组统计
    keyword_stats = {}
    for item in videos_data:
        keyword = item['keyword']
        author_name = item['author_name']

        if keyword not in keyword_stats:
            keyword_stats[keyword] = {}

        if author_name not in keyword_stats[keyword]:
            keyword_stats[keyword][author_name] = 0
        keyword_stats[keyword][author_name] += 1

    logger.info("各关键词下作者发布视频数量统计:")
    for keyword, authors in keyword_stats.items():
        logger.info(f"关键词 '{keyword}':")
        for author, count in sorted(authors.items(), key=lambda x: x[1], reverse=True):
            logger.info(f"  {author}: {count} 个视频")

    # 2. 获取评论
    logger.info("=== 开始获取评论 ===")
    scraper.get_comments_for_videos(videos_data, max_comments_per_video=5)

    # 3. 保存所有数据到一个JSON文件（可选）
    try:
        with open("all_videos_with_comments.json", 'w', encoding='utf-8') as f:
            json.dump(videos_data, f, ensure_ascii=False, indent=2)
        logger.info("所有数据已保存到 all_videos_with_comments.json")
    except Exception as e:
        logger.error(f"保存所有数据时出错: {e}")

    # 4. 打印最终统计信息
    total_comments = sum(len(video.get("comment_list", [])) for video in videos_data)
    videos_with_comments = sum(1 for video in videos_data if video.get("comment_list"))

    logger.info("最终统计:")
    logger.info(f"视频总数: {len(videos_data)}")
    logger.info(f"有评论的视频数: {videos_with_comments}")
    logger.info(f"评论总数: {total_comments}")

    # 打印每个视频的评论数量
    logger.info("各视频评论数量:")
    for video in videos_data[:10]:  # 只显示前10个
        photo_id = video.get('photo_id')
        comment_count = len(video.get("comment_list", []))
        author_name = video.get('author_name')
        keyword = video.get('keyword')
        logger.info(f"{photo_id} - {author_name} ({keyword}): {comment_count} 条评论")


if __name__ == "__main__":
    main()