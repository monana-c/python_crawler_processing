import requests
import json
import time
import os
import sys
from datetime import datetime
from typing import Dict, List, Any


class KuaishouScraper:
    def __init__(self):
        # # 在Windows上设置控制台编码为UTF-8
        # if sys.platform.startswith('win'):
        #     try:
        #         # 尝试设置控制台编码为UTF-8
        #         os.system('chcp 65001 > nul')
        #         sys.stdout.reconfigure(encoding='utf-8')
        #     except:
        #         pass

        self.session = requests.Session()
        self.base_url = "https://www.kuaishou.com/graphql"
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

        # 加载GraphQL查询
        self.search_query = self.load_query_from_file('reqData/search_query.graphql')
        self.comment_query = self.load_query_from_file('reqData/comment_list.graphql')

    def safe_str(self, s):
        """安全处理字符串，避免编码问题"""
        if s is None:
            return ""
        try:
            # 尝试编码为UTF-8，如果失败则使用替代字符
            return str(s).encode('utf-8', errors='replace').decode('utf-8')
        except:
            return str(s)

    def safe_print(self, *args, **kwargs):
        """安全的打印函数"""
        try:
            # 将参数转换为安全的字符串
            safe_args = []
            for arg in args:
                if isinstance(arg, str):
                    safe_args.append(self.safe_str(arg))
                else:
                    safe_args.append(arg)

            # 在Windows上使用GBK编码打印
            if sys.platform.startswith('win'):
                try:
                    # 尝试使用GBK编码
                    gbk_args = []
                    for arg in safe_args:
                        if isinstance(arg, str):
                            # 将UTF-8字符串转换为GBK
                            arg = arg.encode('utf-8').decode('gbk', errors='replace')
                        gbk_args.append(arg)
                    print(*gbk_args, **kwargs)
                except:
                    # 如果GBK编码失败，使用原始参数
                    print(*safe_args, **kwargs)
            else:
                # 非Windows系统直接打印
                print(*safe_args, **kwargs)
        except Exception as e:
            # 如果打印失败，尝试使用最基本的打印
            try:
                print("打印内容包含无法处理的字符")
            except:
                pass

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
            self.safe_print(f"错误: 找不到文件 {filename}")
            return ""
        except Exception as e:
            self.safe_print(f"读取文件 {filename} 时出错: {e}")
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
                self.safe_print(f"请求失败，状态码: {response.status_code}")
                return {}

        except Exception as e:
            self.safe_print(f"请求出错: {e}")
            return {}

    def search_videos(self, keyword: str = "加油站", max_pcursor: int = 5):
        """搜索视频并获取数据"""
        search_session_id = None
        all_videos = []

        for pcursor_num in range(max_pcursor + 1):
            pcursor = "" if pcursor_num == 0 else str(pcursor_num)

            self.safe_print(f"正在获取 pcursor={pcursor} 的数据...")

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
                extracted_data = self.extract_video_data(data, pcursor)
                all_videos.extend(extracted_data)

                # 提取searchSessionId用于下一次请求
                if 'data' in data and 'visionSearchPhoto' in data['data']:
                    search_session_id = data['data']['visionSearchPhoto'].get('searchSessionId')

            else:
                self.safe_print(f"获取 pcursor={pcursor} 的数据失败")
                break

            # 添加延迟避免请求过快
            time.sleep(1)

        return all_videos

    def extract_video_data(self, data: Dict, pcursor: str) -> List[Dict]:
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
                        # if manifest and 'adaptationSet' in manifest:
                        #     adaptation_set = manifest['adaptationSet']
                        #     if adaptation_set and len(adaptation_set) > 0:
                        #         representation = adaptation_set[0].get('representation', [])
                        #         if representation and len(representation) > 0:
                        #             video_id = representation[0].get('id')

                        # 转换时间戳格式
                        timestamp = photo.get('timestamp')
                        formatted_timestamp = self.timestamp_to_datetime(timestamp)

                        # 使用安全处理函数处理所有字符串字段
                        item_data = {
                            "pcursor": pcursor,
                            "feed_index": i,
                            "author_name": self.safe_str(author.get('name')),
                            "author_info":{
                                "author_id": self.safe_str(author.get('id')),
                            },
                            "llsid": self.safe_str(feed.get('llsid')),
                            "caption": self.safe_str(photo.get('caption')),
                            "duration": photo.get('duration'),
                            "photo_id": self.safe_str(photo.get('id')),
                            "like_count": photo.get('likeCount'),
                            "view_count": photo.get('viewCount'),
                            "video_id": video_id,
                            "photo_url": self.safe_str(photo.get('photoUrl')),
                            # "timestamp": timestamp,
                            "public_time": formatted_timestamp,
                            "tags": tag_names,
                            "comment_list": []  # 初始化评论列表为空
                        }

                        extracted.append(item_data)
                        self.safe_print(f"  提取到视频: {photo.get('id')} - {author.get('name')}")

                    except Exception as e:
                        self.safe_print(f"  处理第 {i} 个视频时出错: {e}")
                        continue

        except Exception as e:
            self.safe_print(f"视频数据提取出错: {e}")

        return extracted

    def get_comments(self, photo_id: str, max_pages: int = 5):
        """获取帖子的评论"""
        all_comments = []
        pcursor = ""
        page_count = 0

        while page_count < max_pages and pcursor is not None:
            self.safe_print(f"正在获取 {photo_id} 的评论第 {page_count + 1} 页...")

            variables = {
                "photoId": photo_id,
                "pcursor": pcursor
            }

            data = self.make_request("commentListQuery", variables, self.comment_query)

            if not data:
                self.safe_print(f"获取 {photo_id} 的评论失败")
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

        self.safe_print(f"  为 {photo_id} 获取了 {len(all_comments)} 条评论")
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
            self.safe_print(f"评论数据提取出错: {e}")

        return extracted

    def get_comments_for_videos(self, videos_data: List[Dict], max_comments_per_video: int = 5):
        """为所有视频获取评论，并将评论添加到视频数据中"""
        for i, video in enumerate(videos_data):
            photo_id = video.get('photo_id')
            if photo_id:
                self.safe_print(f"正在处理第 {i + 1}/{len(videos_data)} 个视频的评论: {photo_id}")
                comments = self.get_comments(photo_id, max_comments_per_video)
                # 将评论添加到视频数据中
                video["comment_list"] = comments

                # 添加延迟避免请求过快
                time.sleep(2)


def main():
    scraper = KuaishouScraper()

    #####https://www.kuaishou.com/rest/v/profile/user

    # 1. 搜索视频
    scraper.safe_print("=== 开始搜索视频 ===")
    videos_data = scraper.search_videos(keyword="加油站", max_pcursor=5)

    # 打印视频统计信息
    scraper.safe_print(f"\n总计获取了 {len(videos_data)} 个视频数据")

    # 按作者分组统计
    authors = {}
    for item in videos_data:
        author_name = item['author_name']
        if author_name not in authors:
            authors[author_name] = 0
        authors[author_name] += 1

    scraper.safe_print("\n作者发布视频数量统计:")
    for author, count in sorted(authors.items(), key=lambda x: x[1], reverse=True):
        scraper.safe_print(f"  {author}: {count} 个视频")

    # 2. 获取评论
    scraper.safe_print("\n=== 开始获取评论 ===")
    scraper.get_comments_for_videos(videos_data, max_comments_per_video=5)

    # 3. 保存所有数据到一个JSON文件
    try:
        with open("all_videos_with_comments.json", 'w', encoding='utf-8') as f:
            json.dump(videos_data, f, ensure_ascii=False, indent=2)
        scraper.safe_print(f"\n所有数据已保存到 all_videos_with_comments.json")
    except Exception as e:
        scraper.safe_print(f"保存所有数据时出错: {e}")

    # 4. 打印最终统计信息
    total_comments = sum(len(video.get("comment_list", [])) for video in videos_data)
    videos_with_comments = sum(1 for video in videos_data if video.get("comment_list"))

    scraper.safe_print(f"\n最终统计:")
    scraper.safe_print(f"  视频总数: {len(videos_data)}")
    scraper.safe_print(f"  有评论的视频数: {videos_with_comments}")
    scraper.safe_print(f"  评论总数: {total_comments}")

    # 打印每个视频的评论数量
    scraper.safe_print(f"\n各视频评论数量:")
    for video in videos_data[:10]:  # 只显示前10个
        photo_id = video.get('photo_id')
        comment_count = len(video.get("comment_list", []))
        author_name = video.get('author_name')
        scraper.safe_print(f"  {photo_id} - {author_name}: {comment_count} 条评论")


if __name__ == "__main__":
    main()