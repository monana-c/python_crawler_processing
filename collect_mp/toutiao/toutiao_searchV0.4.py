# -*- coding: utf-8 -*-
# @Time    : 2025/11/14 13:52
# @Author  : monana_cui
# @File    : toutiao_search0.6.py
# @Software: PyCharm
import random
import threading

import requests
import urllib.parse
import re
import json
import time
import os
import hashlib
import configparser
from concurrent.futures import ThreadPoolExecutor, as_completed
import psycopg2
from psycopg2.extras import Json, execute_values
from datetime import datetime

# 导入util中的日志配置
from app.util.util import init_loging_config, logger

# 读取配置文件
config = configparser.ConfigParser()
config.read('config.ini', encoding='utf-8')

# 初始化日志
logger = init_loging_config('config.ini')

# 从配置文件中获取参数
KEYWORDS = [k.strip() for k in config.get('crawl', 'keywords', fallback='石油').split(',')]
MAX_PAGE_NUM = config.getint('crawl', 'page_num', fallback=10)
MAX_WORKERS = config.getint('crawl', 'max_workers', fallback=3)
SKIP_FINISHED_KEYWORDS = config.getboolean('crawl', 'skip_finished_keywords', fallback=True)
REQUEST_INTERVAL = config.getint('crawl', 'request_interval', fallback=2)
BATCH_SIZE = config.getint('crawl', 'batch_size', fallback=10)  # 批量插入大小

# 数据库配置
DB_CONFIG = {
    'host': config.get('database', 'host'),
    'port': config.getint('database', 'port'),
    'user': config.get('database', 'user'),
    'password': config.get('database', 'password'),
    'database': config.get('database', 'database'),
    'schema': config.get('database', 'schema', fallback='ods'),
    'table_name': config.get('database', 'table_name')
}

# 爬取状态文件
CRAWL_STATUS_FILE = 'crawl_status.json'

# 数据缓存列表
data_buffer = []
buffer_lock = threading.Lock()

# 已处理文章集合（用于避免重复处理）
processed_articles = set()
processed_lock = threading.Lock()

# 将cookie字符串转换为字典
def parse_cookie_string(cookie_string):
    """将cookie字符串解析为字典"""
    cookies = {}
    for item in cookie_string.split(';'):
        item = item.strip()
        if '=' in item:
            key, value = item.split('=', 1)
            cookies[key] = value
    return cookies


# 从cookie文件中读取cookie字符串并解析
def load_cookies_from_file(cookie_file_path):
    """从文件加载cookie字符串"""
    try:
        with open(cookie_file_path, 'r', encoding='utf-8') as f:
            cookie_string = f.read().strip()
        return cookie_string
    except Exception as e:
        logger.error(f"读取cookie文件失败: {e}")
        return ""


# 从配置文件中读取cookie文件路径
COOKIE_FILE = config.get('cookies', 'cookie_file')
COOKIE_STRING = load_cookies_from_file(COOKIE_FILE)
if not COOKIE_STRING:
    logger.error("无法加载cookie，请检查cookie文件路径")
    exit(1)

cookies = parse_cookie_string(COOKIE_STRING)

# 从 curl 命令中提取的URL和请求头
base_url = "https://so.toutiao.com/search"
article_base_url = "https://www.toutiao.com/article/"
comments_url = "https://www.toutiao.com/article/v4/tab_comments/"
fans_url = "https://www.toutiao.com/api/pc/user/fans_stat"

headers = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Connection": "keep-alive",
    "Referer": "https://so.toutiao.com/search",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "Accept": "application/json, text/plain, */*",
    "Priority": "u=1, i"
}


def format_timestamp(timestamp_str):
    """将时间戳转换为格式化时间"""
    try:
        # 处理字符串类型的时间戳
        if isinstance(timestamp_str, str) and timestamp_str.isdigit():
            timestamp = int(timestamp_str)
        elif isinstance(timestamp_str, int):
            timestamp = timestamp_str
        else:
            return timestamp_str  # 如果无法转换，返回原值

        # 转换为datetime对象
        dt = datetime.fromtimestamp(timestamp)
        # 格式化为 "2025-09-15 12:58" 格式
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception as e:
        logger.warning(f"时间戳转换失败: {timestamp_str}, 错误: {e}")
        return timestamp_str  # 如果转换失败，返回原值


def load_crawl_status():
    """加载爬取状态"""
    if os.path.exists(CRAWL_STATUS_FILE):
        try:
            with open(CRAWL_STATUS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"加载爬取状态文件失败: {e}")

    # 如果文件不存在或加载失败，返回默认状态
    return {
        "last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "keywords": {}
    }


def save_crawl_status(status):
    """保存爬取状态"""
    try:
        status["last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(CRAWL_STATUS_FILE, 'w', encoding='utf-8') as f:
            json.dump(status, f, ensure_ascii=False, indent=2)
        logger.info("爬取状态已保存")
    except Exception as e:
        logger.error(f"保存爬取状态失败: {e}")


def get_db_connection():
    """获取数据库连接"""
    try:
        conn = psycopg2.connect(
            host=DB_CONFIG['host'],
            port=DB_CONFIG['port'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password'],
            database=DB_CONFIG['database']
        )
        return conn
    except Exception as e:
        logger.error(f"数据库连接失败: {e}")
        return None


def check_thirdid_exists(third_id):
    """检查thirdId是否已存在"""
    conn = get_db_connection()
    if not conn:
        return False

    try:
        with conn.cursor() as cursor:
            check_sql = f"""
            SELECT id FROM {DB_CONFIG['schema']}.{DB_CONFIG['table_name']} 
            WHERE thirdId = %s
            """
            cursor.execute(check_sql, (third_id,))
            return cursor.fetchone() is not None
    except Exception as e:
        logger.error(f"检查thirdId是否存在失败: {e}")
        return False
    finally:
        conn.close()


def update_article_comments(third_id, comments):
    """更新文章的评论列表"""
    conn = get_db_connection()
    if not conn:
        return False

    try:
        with conn.cursor() as cursor:
            update_sql = f"""
            UPDATE {DB_CONFIG['schema']}.{DB_CONFIG['table_name']} 
            SET commentList = %s, crawl_time = CURRENT_TIMESTAMP
            WHERE thirdId = %s
            """
            cursor.execute(update_sql, (Json(comments), third_id))
            conn.commit()
            logger.info(f"更新文章评论成功: {third_id}")
            return True
    except Exception as e:
        logger.error(f"更新文章评论失败: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def batch_insert_to_database(data_list):
    """批量插入数据到数据库"""
    if not data_list:
        return True

    # 去重处理：确保同一批次中没有重复的 thirdId
    unique_data = {}
    for data in data_list:
        third_id = data['thirdId']
        unique_data[third_id] = data  # 后面的记录会覆盖前面的

    if len(unique_data) < len(data_list):
        logger.warning(f"批量插入前进行了去重处理: {len(data_list)} -> {len(unique_data)} 条记录")

    data_list = list(unique_data.values())

    conn = get_db_connection()
    if not conn:
        logger.error("无法连接到数据库，跳过批量插入")
        return False

    try:
        with conn.cursor() as cursor:
            # 使用 ON CONFLICT 处理重复数据
            insert_sql = f"""
            INSERT INTO {DB_CONFIG['schema']}.{DB_CONFIG['table_name']} 
            (thirdId, websiteName, channelName, sourceType, contentType, title, keywords, 
             content, publishedTime, link, author_link, author, mark, commentList)
            VALUES %s
            ON CONFLICT (thirdId) DO UPDATE SET
                websiteName = EXCLUDED.websiteName,
                channelName = EXCLUDED.channelName,
                sourceType = EXCLUDED.sourceType,
                contentType = EXCLUDED.contentType,
                title = EXCLUDED.title,
                keywords = EXCLUDED.keywords,
                content = EXCLUDED.content,
                publishedTime = EXCLUDED.publishedTime,
                link = EXCLUDED.link,
                author_link = EXCLUDED.author_link,
                author = EXCLUDED.author,
                mark = EXCLUDED.mark,
                commentList = EXCLUDED.commentList,
                crawl_time = CURRENT_TIMESTAMP
            """

            # 准备数据
            values = []
            for data in data_list:
                values.append((
                    data['thirdId'],
                    data['websiteName'],
                    data['channelName'],
                    data['sourceType'],
                    data['contentType'],
                    data['title'],
                    data['keywords'],
                    data['content'],
                    data['publishedTime'],
                    data['link'],
                    data['author_link'],
                    data['author'],
                    Json(data['mark']),
                    Json(data['commentList'])
                ))

            # 执行批量插入
            execute_values(cursor, insert_sql, values)
            conn.commit()
            logger.info(f"批量插入成功，共 {len(data_list)} 条记录")
            return True

    except Exception as e:
        logger.error(f"批量插入数据到数据库失败: {e}")
        conn.rollback()
        return False
    finally:
        conn.close()


def flush_data_buffer():
    """将缓存中的数据批量插入数据库"""
    global data_buffer
    with buffer_lock:
        if data_buffer:
            logger.info(f"开始批量插入 {len(data_buffer)} 条数据")
            if batch_insert_to_database(data_buffer):
                logger.info(f"批量插入成功，共 {len(data_buffer)} 条记录")
                data_buffer = []
            else:
                logger.error("批量插入失败，数据保留在缓存中")


def add_to_buffer(output_data):
    """将数据添加到缓存，达到批量大小后自动插入"""
    global data_buffer

    with buffer_lock:
        # 检查缓存中是否已存在相同的 thirdId
        existing_ids = {data['thirdId'] for data in data_buffer}
        if output_data['thirdId'] in existing_ids:
            logger.warning(f"thirdId {output_data['thirdId']} 已在缓存中，跳过重复添加")
            return

        data_buffer.append(output_data)

        # 如果缓存达到批量大小，执行插入
        if len(data_buffer) >= BATCH_SIZE:
            # 复制数据并清空缓存
            temp_buffer = data_buffer.copy()
            data_buffer = []

    # 在锁外执行批量插入，避免阻塞其他线程
    if 'temp_buffer' in locals():
        logger.info(f"触发批量插入，共 {len(temp_buffer)} 条记录")
        if batch_insert_to_database(temp_buffer):
            logger.info(f"批量插入成功，共 {len(temp_buffer)} 条记录")
        else:
            logger.error("批量插入失败")

def mark_article_processed(third_id):
    """标记文章为已处理"""
    with processed_lock:
        processed_articles.add(third_id)

def is_article_processed(third_id):
    """检查文章是否已处理"""
    with processed_lock:
        return third_id in processed_articles


def get_as_cp_args():
    zz = {}
    now = round(time.time())
    e = hex(int(now)).upper()[2:]  # 将时间转换成十六进制

    logger.info(f"e: {e}")
    i = hashlib.md5(str(now).encode("utf8")).hexdigest().upper()

    logger.info(f"i: {i}")
    if len(e) != 8:
        zz = {'as': "479BB4B7254C150", 'cp': "7E0AC8874BB0985"}
        logger.info("e长度不为8，使用默认值")
        return zz
    n = i[:5]
    logger.info(f"n: {n}")
    a = i[-5:]
    logger.info(f"a: {a}")
    r = ""
    s = ""
    for i in range(5):
        s = s + n[i] + e[i]
    for j in range(5):
        r = r + e[j + 3] + a[j]
    zz = {
        'as': "A1" + s + e[-3:],
        'cp': e[0:3] + r + "E1"
    }
    logger.info("as和cp参数生成完成: %s", zz)
    return zz


def extract_and_clean_links(html_content):
    """使用 XPath 提取所有 href，清洗并提取对应数字"""
    try:
        from lxml import html
        tree = html.fromstring(html_content)
        hrefs = tree.xpath('//div[@class="result-content"]//div/div/div/div/div/div/a/@href')

        cleaned_third_ids = []
        for href in hrefs:
            url_match = re.search(r"url=([^&]+)", href)
            if url_match:
                url_cleaned = url_match.group(1)
                decoded_url = urllib.parse.unquote(url_cleaned)
                last_slash = decoded_url.rfind("/")
                third_id = decoded_url[:last_slash] if last_slash != -1 else decoded_url
                digits = re.sub(r"[^0-9]", "", third_id)
                cleaned_third_ids.append(digits)

        return cleaned_third_ids

    except Exception as e:
        logger.error(f"解析HTML或提取失败：{e}")
        return []


def extract_article_content(article_url, item_id, max_retries=3):
    """从文章页面提取指定XPath的文本内容，支持重试"""
    retry_count = 0

    while retry_count < max_retries:
        try:
            logger.info(f"[third_search] 请求文章页面: {article_url} (第 {retry_count + 1} 次尝试)")
            response = requests.get(article_url, headers=headers, cookies=cookies, timeout=30)
            logger.info(f"[third_search] 文章页面响应状态码: {response.status_code}")

            if response.status_code == 200:
                from lxml import html
                tree = html.fromstring(response.text)

                # 提取标题 - 尝试多种XPath
                title = "未找到标题"
                title_xpaths = [
                    '//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/h1',
                    '//h1[@class="article-title"]',
                    '//h1[contains(@class, "title")]',
                    '//h1'
                ]

                for xpath in title_xpaths:
                    title_elements = tree.xpath(xpath)
                    if title_elements:
                        title = title_elements[0].text_content().strip()
                        if title and title != "未找到标题":
                            break

                # 提取点赞数 - 尝试多种XPath
                like_count = "未找到点赞数"
                like_xpaths = [
                    '//*[@id="root"]/div[2]/div[1]/div/div[2]/div/div[1]',
                    '//div[contains(@class, "like")]',
                    '//span[contains(@class, "like")]',
                    '//button[contains(@class, "like")]'
                ]

                for xpath in like_xpaths:
                    like_elements = tree.xpath(xpath)
                    if like_elements:
                        like_text = like_elements[0].text_content().strip()
                        if like_text:
                            like_count = like_text
                            break

                # 提取发布日期 - 尝试多种XPath
                publishedtime = "未找到发布日期"
                time_xpaths = [
                    '//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[1]/span[1]',
                    '//span[contains(@class, "time")]',
                    '//div[contains(@class, "time")]',
                    '//time'
                ]

                for xpath in time_xpaths:
                    time_elements = tree.xpath(xpath)
                    if time_elements:
                        time_text = time_elements[0].text_content().strip()
                        if time_text:
                            publishedtime = time_text
                            break

                # 提取作者 - 尝试多种XPath
                author = "未找到作者"
                author_xpaths = [
                    '//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[1]/span[3]/a',
                    '//a[contains(@class, "author")]',
                    '//span[contains(@class, "author")]',
                    '//div[contains(@class, "author")]'
                ]

                for xpath in author_xpaths:
                    author_elements = tree.xpath(xpath)
                    if author_elements:
                        author_text = author_elements[0].text_content().strip()
                        if author_text:
                            author = author_text
                            break

                # 提取作者链接 - 尝试多种XPath
                author_link = "未找到作者链接"
                author_link_xpaths = [
                    '//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[1]/span[3]/a/@href',
                    '//a[contains(@class, "author")]/@href',
                    '//div[contains(@class, "author")]/a/@href'
                ]

                for xpath in author_link_xpaths:
                    author_link_elements = tree.xpath(xpath)
                    if author_link_elements:
                        author_link = author_link_elements[0]
                        break

                # 提取文章内容 - 尝试多种XPath
                article_text = "未找到文章内容"
                content_xpaths = [
                    '//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[2]/article[1]',
                    '//article',
                    '//div[contains(@class, "content")]',
                    '//div[contains(@class, "article-content")]'
                ]

                for xpath in content_xpaths:
                    article_elements = tree.xpath(xpath)
                    if article_elements:
                        content_text = article_elements[0].text_content().strip()
                        if content_text:
                            article_text = content_text
                            break

                logger.info(
                    f"[third_search] 提取到文章信息: 标题={title}, 点赞数={like_count}, 发布日期={publishedtime}, 作者={author}")

                return {
                    "title": title,
                    "like_count": like_count,
                    "publishedtime": publishedtime,
                    "author": author,
                    "author_link": author_link,
                    "content": article_text,
                    "item_id": item_id
                }
            else:
                logger.warning(
                    f"[third_search] 请求文章失败，状态码: {response.status_code}，第 {retry_count + 1} 次重试")
                retry_count += 1
                if retry_count < max_retries:
                    time.sleep(2)  # 重试前等待2秒
                continue

        except requests.RequestException as e:
            logger.warning(f"[third_search] 请求文章页面异常: {e}，第 {retry_count + 1} 次重试")
            retry_count += 1
            if retry_count < max_retries:
                time.sleep(2)  # 重试前等待2秒
            continue
        except Exception as e:
            logger.warning(f"[third_search] 解析文章内容异常: {e}，第 {retry_count + 1} 次重试")
            retry_count += 1
            if retry_count < max_retries:
                time.sleep(2)  # 重试前等待2秒
            continue

    # 所有重试都失败，返回默认值
    logger.error(f"[third_search] 文章内容提取失败，已达到最大重试次数: {article_url}")
    return {
        "title": "未找到标题",
        "like_count": "未找到点赞数",
        "publishedtime": "未找到发布日期",
        "author": "未找到作者",
        "author_link": "未找到作者链接",
        "content": "未找到文章内容",
        "item_id": item_id
    }


def get_comments(item_id):
    """获取文章评论，直到没有数据为止"""
    comments = []
    offset = 0
    max_attempts = 100  # 防止无限循环

    while offset < max_attempts * 20:
        params = {
            "aid": "24",
            "app_name": "toutiao_web",
            "offset": str(offset),
            "count": "20",
            "group_id": item_id,
            "item_id": item_id,
        }
        try:
            response = requests.get(comments_url, headers=headers, params=params, cookies=cookies)
            if response.status_code == 200:
                data = response.json()
                if "data" in data and data["data"]:
                    for comment_data in data["data"]:
                        if "comment" in comment_data:
                            # 转换时间戳格式
                            create_time = comment_data["comment"].get("create_time", "")
                            if create_time:
                                create_time = format_timestamp(create_time)

                            comment = {
                                "text": comment_data["comment"].get("text", ""),
                                "digg_count": comment_data["comment"].get("digg_count", 0),
                                "publish_loc_info": comment_data["comment"].get("publish_loc_info", ""),
                                "create_time": create_time,  # 使用转换后的时间
                                "user_name": comment_data["comment"].get("user_name", ""),
                                "user_id": comment_data["comment"].get("user_id", ""),
                            }
                            comments.append(comment)
                    # 还有数据，继续下一页
                    offset += 20
                else:
                    # 没有数据了，退出循环
                    logger.info(f"[third_search] 评论获取完成，共获取 {len(comments)} 条评论")
                    break
            else:
                logger.error(f"[third_search] 评论接口请求失败: {response.status_code}")
                break
        except Exception as e:
            logger.error(f"[third_search] 获取评论失败: {e}")
            break

    return comments


def get_fans_info(author_link):
    """获取作者粉丝信息"""
    if not author_link or author_link == "未找到作者链接":
        return {"error": "未找到作者链接"}

    # 提取token（作者链接最后一个"/"和倒数第二个"/"之间的字符串）
    token_parts = author_link.split("/")
    if len(token_parts) >= 3:
        token = token_parts[-2]
    else:
        return {"error": "无法提取token"}

    data = {
        "token": token
    }
    try:
        response = requests.post(fans_url, headers=headers, data=data, cookies=cookies)
        if response.status_code == 200:
            result = response.json()
            if "data" in result:
                return {
                    "digg_count": result["data"].get("digg_count", 0),
                    "fans": result["data"].get("fans", 0),
                    "following": result["data"].get("following", 0),
                }
            else:
                logger.warning(f"[third_search] 粉丝接口返回无数据: {author_link}")
                return {"error": "粉丝接口返回无数据"}
        else:
            logger.error(f"[third_search] 粉丝接口请求失败: {response.status_code}")
            return {"error": f"粉丝接口请求失败: {response.status_code}"}
    except Exception as e:
        logger.error(f"[third_search] 获取粉丝信息失败: {e}")
        return {"error": f"获取粉丝信息失败: {e}"}


def process_article(third_id, keyword):
    """处理单篇文章，获取评论和粉丝信息"""

    # 检查文章是否已处理（避免重复处理）
    if is_article_processed(third_id):
        logger.info(f"[third_search] 文章已处理，跳过: {third_id}")
        return

    article_url = f"{article_base_url}{third_id}/"
    item_id = third_id  # 假设 third_id 就是 item_id

    # 检查文章是否已存在
    article_exists = check_thirdid_exists(third_id)

    if article_exists:
        logger.info(f"[third_search] 文章已存在，只更新评论: {third_id}")
        # 只更新评论
        comments = get_comments(item_id)
        if update_article_comments(third_id, comments):
            logger.info(f"[third_search] 评论更新成功: {third_id}")
            mark_article_processed(third_id)  # 标记为已处理
        else:
            logger.error(f"[third_search] 评论更新失败: {third_id}")
        return

    # 获取文章内容（带重试机制）
    article_info = extract_article_content(article_url, item_id)

    # 检查标题和内容是否解析成功
    title = article_info.get("title", "未找到标题")
    content = article_info.get("content", "未找到文章内容")

    # 如果标题或内容解析失败，跳过此文章
    if title == "未找到标题" or content == "未找到文章内容":
        logger.warning(f"[third_search] 文章标题或内容解析失败，跳过此文章: {third_id}")
        logger.warning(f"[third_search] 标题: {title}, 内容长度: {len(content)}")
        mark_article_processed(third_id)  # 标记为已处理，避免重复尝试
        return

    # 获取评论
    logger.info(f"[third_search] 开始获取评论: {third_id}")
    comments = get_comments(item_id)
    logger.info(f"[third_search] 获取到 {len(comments)} 条评论: {third_id}")

    # 获取粉丝信息
    logger.info(f"[third_search] 开始获取粉丝信息: {third_id}")
    fans_info = {}
    if article_info.get("author_link") not in ["未找到作者链接", ""]:
        fans_info = get_fans_info(article_info["author_link"])
        if "error" in fans_info:
            logger.error(f"[third_search] 粉丝信息获取失败: {third_id}")
    else:
        logger.warning(f"[third_search] 无法获取粉丝信息，缺少作者链接: {third_id}")

    # 构造符合要求的 output_data
    output_data = {
        "thirdId": third_id,
        "websiteName": "头条",
        "channelName": "能源",
        "sourceType": "社交平台",
        "contentType": "other",
        "title": title,
        "keywords": [keyword],  # 改为数组格式
        "content": content,
        "publishedTime": article_info.get("publishedtime", "未找到发布日期"),
        "link": article_url,
        "author_link": f"https://www.toutiao.com{article_info['author_link']}" if article_info.get("author_link") and
                                                                                  article_info[
                                                                                      "author_link"] != "未找到作者链接" else "",
        "author": article_info.get("author", "未找到作者"),
        "mark": {
            "commentcount": len(comments),
            "like_count": article_info.get("like_count", "未找到点赞数"),
            "fans_info": {
                "digg_count": fans_info.get("digg_count", "0"),
                "fans": fans_info.get("fans", "0"),
                "following": fans_info.get("following", "0")
            }
        },
        "commentList": comments
    }

    # # 打印所有信息
    # print("\n=== 文章信息 ===")
    # print(f"标题: {output_data['title']}")
    # print(f"作者: {output_data['author']}")
    # print(f"链接: {output_data['link']}")
    # print(f"发布时间: {output_data['publishedTime']}")
    # print(f"点赞数: {output_data['mark']['like_count']}")
    #
    # print("\n=== 作者粉丝信息 ===")
    # print(f"点赞总量: {output_data['mark']['fans_info']['digg_count']}")
    # print(f"粉丝数: {output_data['mark']['fans_info']['fans']}")
    # print(f"关注人数: {output_data['mark']['fans_info']['following']}")
    #
    # print("\n=== 评论信息 ===")
    # for i, comment in enumerate(comments[:3], 1):  # 只打印前3条评论
    #     print(f"\n评论 {i}:")
    #     print(f"内容: {comment['text']}")
    #     print(f"点赞数: {comment['digg_count']}")
    #     print(f"时间: {comment['create_time']}")
    #     print(f"作者: {comment['user_name']} (ID: {comment['user_id']})")

    # 添加到缓存，批量插入
    add_to_buffer(output_data)
    mark_article_processed(third_id)  # 标记为已处理
    logger.info(f"[third_search] 数据已添加到缓存: {third_id}")

    # 同时保存到JSON文件作为备份
    output_dir = "output"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    with open(f"{output_dir}/article_{third_id}.json", "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=4)
    logger.info(f"[third_search] 数据已备份到 article_{third_id}.json")

def crawl_keyword(keyword, crawl_status):
    """爬取单个关键词"""
    logger.info(f"[third_search] 开始爬取关键词: {keyword}")
    print(f"\n======= 开始爬取关键词: {keyword} =======")

    # 初始化关键词状态
    if keyword not in crawl_status["keywords"]:
        crawl_status["keywords"][keyword] = {
            "finished": False,
            "current_page": 0,
            "total_articles": 0,
            "last_crawl_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    keyword_status = crawl_status["keywords"][keyword]

    # 检查是否跳过已完成的关键词
    if SKIP_FINISHED_KEYWORDS and keyword_status["finished"]:
        logger.info(f"[third_search] 跳过已完成的关键词: {keyword}")
        # print(f"跳过已完成的关键词: {keyword}")
        return

    start_page = keyword_status["current_page"] + 1
    empty_page_count = 0

    for page_num in range(start_page, MAX_PAGE_NUM + 1):
        logger.info(f"[third_search] 开始爬取第 {page_num} 页")
        # print(f"\n===== 开始爬取第 {page_num} 页 =====")

        # 生成时间戳部分
        timestamp = time.strftime("%Y%m%d%H%M%S")

        # 生成10字节随机数并转换为十六进制
        random_bytes = os.urandom(10)
        random_hex = random_bytes.hex().upper()  # 转换为大写十六进制

        # 组合成 search_id
        search_id = timestamp + random_hex
        logger.info(f"[third_search] 第 {page_num} 页 search_id: {search_id}")

        params = {
            "dvpf": "pc",
            "source": "pagination",
            "keyword": keyword,
            "pd": "information",
            "action_type": "pagination",
            "page_num": str(page_num),
            "search_id": search_id,
            "from": "news",
            "cur_tab_title": "news"
        }

        logger.info(f"[third_search] 请求 URL: {base_url}, 参数: {params}")
        # print(f"请求 URL: {base_url}")
        # print(f"请求参数: {params}")

        try:
            response = requests.get(base_url, headers=headers, cookies=cookies, params=params)
            logger.info(f"[third_search] 第 {page_num} 页响应状态码: {response.status_code}")
            # print(f"第 {page_num} 页响应状态码: {response.status_code}")

            if response.status_code == 200:
                logger.info(f"[third_search] 第 {page_num} 页请求成功")
                # print(f"===== 第 {page_num} 页请求成功 =====")

                # 提取页面中所有的 href 值
                hrefs = extract_and_clean_links(response.text)

                logger.info(f"[third_search] 第 {page_num} 页提取到的 third_ids: {hrefs}")
                # print(f"第 {page_num} 页提取到的 third_ids: {hrefs}")

                # 检查是否连续空页
                if not hrefs:
                    empty_page_count += 1
                    logger.warning(f"[third_search] 第 {page_num} 页没有找到文章，连续空页数: {empty_page_count}")
                    # print(f"第 {page_num} 页没有找到文章，连续空页数: {empty_page_count}")

                    # 如果连续3页没有数据，标记关键词为已完成
                    if empty_page_count >= 3:
                        keyword_status["finished"] = True
                        keyword_status["current_page"] = page_num
                        logger.info(f"[third_search] 关键词 {keyword} 已爬取完毕，连续 {empty_page_count} 页无数据")
                        # print(f"关键词 {keyword} 已爬取完毕，连续 {empty_page_count} 页无数据")
                        break
                else:
                    empty_page_count = 0  # 重置空页计数
                    keyword_status["total_articles"] += len(hrefs)

                # 处理每篇文章
                for third_id in hrefs:
                    # print(f"处理文章: {third_id}")

                    # 使用多线程处理每篇文章
                    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                        future = executor.submit(process_article, third_id, keyword)
                        future.result()  # 等待任务完成

                    # time.sleep(REQUEST_INTERVAL)  # 每篇文章间隔
                    delay = random.uniform(1.5, 10.5)
                    logger.info(f" 等待 {delay:.2f} 秒后继续")
                    time.sleep(delay)

                # 更新爬取状态
                keyword_status["current_page"] = page_num
                keyword_status["last_crawl_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                save_crawl_status(crawl_status)

            else:
                logger.error(f"[third_search] 第 {page_num} 页请求失败，状态码: {response.status_code}")
                # print(f"第 {page_num} 页请求失败，状态码: {response.status_code}")

        except requests.RequestException as e:
            logger.error(f"[third_search] 第 {page_num} 页请求错误: {e}")
            # print(f"第 {page_num} 页请求错误: {e}")

        # 页间间隔
        # time.sleep(REQUEST_INTERVAL)
        delay = random.uniform(1.5, 10.5)
        logger.info(f" 等待 {delay:.2f} 秒后继续")
        time.sleep(delay)

    logger.info(f"[third_search] 关键词 {keyword} 爬取完成")
    # print(f"关键词 {keyword} 爬取完成")


def main():
    try:
        # 加载爬取状态
        crawl_status = load_crawl_status()
        logger.info("爬取状态加载成功")

        # 遍历所有关键词
        for keyword in KEYWORDS:
            crawl_keyword(keyword, crawl_status)

        # 处理剩余缓存数据
        flush_data_buffer()

        logger.info("[third_search] 所有关键词爬取完成")
        # print("\n======= 所有关键词爬取完成 =======")

    except Exception as e:
        # 发生异常时也要处理缓存数据
        flush_data_buffer()
        logger.error(f"[third_search] 主程序异常: {e}")
        # print(f"主程序异常: {e}")


if __name__ == "__main__":
    main()