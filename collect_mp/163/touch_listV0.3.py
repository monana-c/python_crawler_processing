# -*- coding: utf-8 -*-
import requests
import json
import re
import time
import logging
import os
import hashlib
import random
import configparser
import psycopg2
from psycopg2.extras import Json, execute_batch
from bs4 import BeautifulSoup
from urllib.parse import urlparse, parse_qs

'''
新闻首页  https://m.163.com/touch/news  homeArticleList
新闻国内 https://m.163.com/touch/news/sub/domestic  domesticArticleList
财经首页 https://m.163.com/touch/money  homeArticleList
汽车首页 https://m.163.com/touch/auto    homeArticleList
汽车观察 https://m.163.com/touch/auto/sub/autoobservation  autoobservationArticleList
网易号首页 https://m.163.com/touch/dy  homeArticleList
网易号每日推荐 https://m.163.com/touch/dy/sub/dailyrec   dailyrecArticleList
旅游 https://m.163.com/touch/travel  homeArticleList
以上页面首页加载的新闻以及推荐 https://m.163.com/recommend?ver=c 接口请求的新闻 /touch/nc/api/user/recommend/GuessLike
'''


# 创建必要的目录
log_dir = "log"
os.makedirs(log_dir, exist_ok=True)

# 设置日志
log_file = 'log/163_scraper.log'
logging.basicConfig(
    filename=log_file,
    filemode='a',
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    level=logging.INFO
)

logger = logging.getLogger("163_scraper")

# 读取配置文件
config = configparser.ConfigParser()
config.read('config.ini', encoding='utf-8')

# 数据库配置
db_config = {
    'host': config.get('database', 'host'),
    'port': config.get('database', 'port'),
    'user': config.get('database', 'user'),
    'password': config.get('database', 'password'),
    'database': config.get('database', 'database'),
    'options': f"-c search_path={config.get('database', 'schema')}"
}

# 推荐接口配置
base_url = "https://m.163.com"
salt = "g8ra7f9500097u7t"

# 获取配置参数
recommend_max_i = config.getint('recommend', 'max_i', fallback=50)
comment_mode = config.get('comments', 'mode', fallback='partial')  # partial 或 all
batch_size = config.getint('database', 'batch_size', fallback=20)

# 新闻列表页 headers
list_headers = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "zh-CN,zh;q=0.9",
    "cache-control": "max-age=0",
    "priority": "u=0, i",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "same-origin",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
}

# 文章详情页 headers
detail_headers = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "zh-CN,zh;q=0.9",
    "cache-control": "max-age=0",
    "priority": "u=0, i",
    "sec-ch-ua": '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "same-origin",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
}

# 视频页 headers
video_headers = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "zh-CN,zh;q=0.9",
    "cache-control": "max-age=0",
    "priority": "u=0, i",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
}

# 评论接口 headers
comment_headers = {
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Connection": "keep-alive",
    "Referer": "https://m.163.com/",
    "Sec-Fetch-Dest": "script",
    "Sec-Fetch-Mode": "no-cors",
    "Sec-Fetch-Site": "same-site",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\""
}

# 推荐接口 headers
recommend_headers = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9",
    "priority": "u=1, i",
    "referer": "https://m.163.com/recommend?ver=c",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
}

# cookies
cookies = {
    "P_INFO": "13752493025|1762829540|0|mail163|00&99|null&null&null#tij&null#10#0#0|&0||13752493025",
    "_ntes_origin_from": "",
    "_ntes_nuid": "bcf67e62ecbbebf31cc620c1ab0b41b7",
    "_antanalysis_s_id": "1763444145521",
    "Hm_lvt_1e8bfbf2a9c357adc57abdfb1fddd6f8": "1763361957",
    "Hm_lvt_8f69fdce40de46794ce9cc3670490ac7": "1763361957",
    "Hm_lvt_4cf3650aa28992f107a4046d7097d666": "1763362240",
    "Hm_lpvt_d03e445d43905c4b0a1004502275d93c": "1763444318",
    "Hm_lpvt_4cf3650aa28992f107a4046d7097d666": "1763445931",
    "Hm_lpvt_8f69fdce40de46794ce9cc3670490ac7": "1763446345",
    "Hm_lpvt_1e8bfbf2a9c357adc57abdfb1fddd6f8": "1763452705",
    "Hm_lpvt_80e4acbac28178f85c9da26879bb2070": "1763452705",
    "Hm_lpvt_c90426000c3f454ef4c16be54e22ae34": "1763452705",
    "Hm_lpvt_ee16af73ee73a16e2cf07eba7a4f152b": "1763452705"
}

# 定义URL字典
url_dict = {
    "新闻首页": "https://m.163.com/touch/news",
    "财经首页": "https://m.163.com/touch/money",
    "汽车首页": "https://m.163.com/touch/auto",
    "网易号首页": "https://m.163.com/touch/dy",
    "旅游首页": "https://m.163.com/touch/travel",
    "新闻国内": "https://m.163.com/touch/news/sub/domestic",
    "汽车观察": "https://m.163.com/touch/auto/sub/autoobservation",
    "网易号每日推荐": "https://m.163.com/touch/dy/sub/dailyrec"
}

# 特殊页面对应的article list键名
special_article_lists = {
    "新闻国内": "domesticArticleList",
    "汽车观察": "autoobservationArticleList",
    "网易号每日推荐": "dailyrecArticleList"
}


def get_db_connection():
    """
    获取数据库连接
    """
    try:
        conn = psycopg2.connect(**db_config)
        return conn
    except Exception as e:
        logger.error(f"数据库连接失败: {e}")
        # print(f"❌ 数据库连接失败: {e}")
        return None


def check_existing_docids(docids):
    """
    检查哪些docid已经存在于数据库中
    """
    if not docids:
        return set()

    conn = get_db_connection()
    if not conn:
        return set()

    try:
        cursor = conn.cursor()
        table_name = config.get('database', 'table_name')

        # 使用ANY查询多个docid
        placeholders = ','.join(['%s'] * len(docids))
        query = f"SELECT docid FROM {table_name} WHERE docid IN ({placeholders})"

        cursor.execute(query, docids)
        existing_docids = {row[0] for row in cursor.fetchall()}

        cursor.close()
        conn.close()

        logger.info(f"✅ 检查到 {len(existing_docids)} 个已存在的docid")
        return existing_docids

    except Exception as e:
        logger.error(f"检查已存在docid失败: {e}")
        # print(f"❌ 检查已存在docid失败: {e}")
        if conn:
            conn.close()
        return set()


def batch_insert_articles(articles_data):
    """
    批量插入文章数据到数据库
    """
    if not articles_data:
        return True

    conn = get_db_connection()
    if not conn:
        logger.error("❌ 无法连接数据库，批量插入失败")
        return False

    try:
        cursor = conn.cursor()
        table_name = config.get('database', 'table_name')

        # 准备插入数据
        insert_sql = f"""
        INSERT INTO {table_name} 
        (title, digest, source, ptime, url, content_type, comment_count, docid, 
         source_section, content, comments, comment_docid, topic_id, limit_count)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (docid) DO UPDATE SET
            title = EXCLUDED.title,
            digest = EXCLUDED.digest,
            source = EXCLUDED.source,
            ptime = EXCLUDED.ptime,
            url = EXCLUDED.url,
            content_type = EXCLUDED.content_type,
            comment_count = EXCLUDED.comment_count,
            source_section = EXCLUDED.source_section,
            content = EXCLUDED.content,
            comments = EXCLUDED.comments,
            comment_docid = EXCLUDED.comment_docid,
            topic_id = EXCLUDED.topic_id,
            limit_count = EXCLUDED.limit_count,
            crawl_time = CURRENT_TIMESTAMP
        """

        # 准备批量数据
        batch_data = []
        for article in articles_data:
            batch_data.append((
                article.get('title', ''),
                article.get('digest', '无'),
                article.get('source', ''),
                article.get('ptime', ''),
                article.get('url', ''),
                article.get('contentType', '文章'),
                article.get('commentCount', 0),
                article.get('docid', ''),
                article.get('source_section', '未知来源'),
                article.get('content', ''),
                Json(article.get('comments', [])),
                article.get('comment_docid', article.get('docid', '')),
                article.get('topic_id', ''),
                article.get('limit_count', 0)
            ))

        # 使用execute_batch进行批量插入
        execute_batch(cursor, insert_sql, batch_data)

        conn.commit()
        cursor.close()
        conn.close()

        logger.info(f"✅ 成功批量插入 {len(articles_data)} 篇文章到数据库")
        # print(f"✅ 成功批量插入 {len(articles_data)} 篇文章到数据库")
        return True

    except Exception as e:
        logger.error(f"❌ 批量插入文章失败: {str(e)}")
        # print(f"❌ 批量插入文章失败: {str(e)}")
        if conn:
            conn.close()
        return False


def generate_rnd():
    """
    生成与JavaScript代码中相同的__rnd值
    返回格式: 0到100,000,000之间的随机整数
    """
    return round(1e8 * random.random())


def generate_x_nr_sign(path_with_query, salt="g8ra7f9500097u7t", ts=None):
    """
    生成 X-NR-SIGN 签名
    """
    if ts is None:
        ts = int(time.time() * 1000)  # 毫秒级时间戳

    # 提取查询参数部分
    if "?" in path_with_query:
        query_string = path_with_query.split("?")[1]
    else:
        query_string = path_with_query

    # 拼接字符串
    sign_string = query_string + salt + str(ts)

    # 使用MD5生成签名
    signature = hashlib.md5(sign_string.encode('utf-8')).hexdigest()

    return signature


def generate_headers(path_with_query, salt="g8ra7f9500097u7t", ts=None):
    """
    生成完整的请求头
    """
    if ts is None:
        ts = int(time.time() * 1000)

    sign = generate_x_nr_sign(path_with_query, salt, ts)

    headers = {
        "X-NR-TS": str(ts),
        "X-NR-SIGN": sign
    }

    return headers


def get_recommend_news_list():
    """
    获取推荐新闻列表
    """
    news_list = []

    # 动态生成API路径，第二个数字从0到max_i，每次递增10
    api_paths = []
    for i in range(0, recommend_max_i + 1, 10):
        # 第四个数字是三角数：n*(n+1)/2 * 10，其中 n = i/10
        n = i // 10
        fourth_num = n * (n + 1) // 2 * 10
        api_path = f"/touch/nc/api/user/recommend/GuessLike/1-{i}-10-{fourth_num}.do"
        api_paths.append(api_path)

    # print(f"生成的API路径 (max_i={recommend_max_i}):")
    for path in api_paths:
        logger.info(f"  {path}")

    for api_path in api_paths:
        try:
            # 生成随机参数
            rnd_value = generate_rnd()

            # 构建路径和查询参数（不包含域名）
            path_with_query = f"{api_path}?__rnd={rnd_value}"

            # 生成签名头信息
            ts = int(time.time() * 1000)
            signature_headers = generate_headers(path_with_query, salt, ts)

            # 完整的请求头
            headers = recommend_headers.copy()
            headers.update({
                "x-nr-sign": signature_headers["X-NR-SIGN"],
                "x-nr-ts": signature_headers["X-NR-TS"]
            })

            # 完整的请求URL
            full_url = base_url + path_with_query

            # print(f"请求推荐接口: {api_path}")

            # 发送请求
            response = requests.get(full_url, headers=headers, cookies=cookies, timeout=10)
            response.raise_for_status()

            data = response.json()

            # 解析新闻数据
            if 'list' in data:
                for article in data['list']:
                    news_item = {
                        'title': article.get('title', ''),
                        'digest': article.get('digest', '无'),
                        'source': article.get('source', ''),
                        'ptime': article.get('ptime', ''),
                        'url': article.get('link', ''),
                        'contentType': article.get('type', '文章'),
                        'commentCount': article.get('tcount', 0),
                        'docid': article.get('docid', ''),
                        'source_section': '推荐接口'
                    }
                    news_list.append(news_item)

                logger.info(f"✅ 从 {api_path} 获取到 {len(data['list'])} 条新闻")
                # print(f"✅ 从 {api_path} 获取到 {len(data['list'])} 条新闻")
            else:
                logger.warning(f"❌ {api_path} 返回数据中没有list字段")

            # 添加延迟避免请求过于频繁
            time.sleep(1)

        except Exception as e:
            logger.error(f"❌ 获取推荐新闻失败 ({api_path}): {str(e)}")
            # print(f"❌ 获取推荐新闻失败 ({api_path}): {str(e)}")
            continue

    logger.info(f"✅ 总共从推荐接口获取到 {len(news_list)} 条新闻")
    # print(f"✅ 总共从推荐接口获取到 {len(news_list)} 条新闻")

    return news_list


def extract_json_from_script(script_content):
    """
    从script内容中提取完整的JSON数据
    """
    # 方法1: 使用正则表达式匹配从 window.__INITIAL_STATE__ = 到 ;(function() {var s; 之间的内容
    pattern = r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;\s*\(function\(\)\s*\{\s*var\s*s'
    match = re.search(pattern, script_content, re.DOTALL)

    if match:
        json_str = match.group(1)
        logger.info(f"✅ 成功提取JSON，长度: {len(json_str)} 字符")
        return json_str

    # 方法2: 如果上面的正则不匹配，尝试更宽松的匹配
    pattern2 = r'window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;'
    match2 = re.search(pattern2, script_content, re.DOTALL)

    if match2:
        json_str = match2.group(1)
        logger.info(f"✅ 使用备选方法提取JSON，长度: {len(json_str)} 字符")
        return json_str

    # 方法3: 如果前两种都不行，尝试手动提取
    start_marker = 'window.__INITIAL_STATE__='
    end_marker = ';(function() {var s'

    start_idx = script_content.find(start_marker)
    if start_idx != -1:
        start_idx += len(start_marker)
        end_idx = script_content.find(end_marker, start_idx)
        if end_idx != -1:
            json_str = script_content[start_idx:end_idx].strip()
            logger.info(f"✅ 使用手动方法提取JSON，长度: {len(json_str)} 字符")
            return json_str

    return None


def parse_news_data(initial_state_json, source_section):
    """
    解析新闻数据
    """
    news_list = []
    params_info = {}

    try:
        # 根据来源页面确定使用哪个article list键名
        article_list_key = special_article_lists.get(source_section, "homeArticleList")

        # 获取文章列表
        home_article_list = initial_state_json.get("store", {}).get(article_list_key, {}).get("data", {}).get("list",
                                                                                                              [])

        # 获取params信息
        params = initial_state_json.get("store", {}).get(article_list_key, {}).get("params", {})
        topicId = params.get("topicId", "")
        limit = params.get("limit", "")

        params_info = {
            "topicId": topicId,
            "limit": limit
        }

        for article in home_article_list:
            if article.get('title'):
                news_item = {
                    'title': article.get('title', ''),
                    'digest': article.get('digest', '无'),
                    'source': article.get('source', ''),
                    'ptime': article.get('ptime', ''),
                    'url': article.get('url', ''),
                    'contentType': article.get('skipType', '文章'),
                    'commentCount': article.get('commentCount', 0),
                    'docid': article.get('docid', ''),
                    'source_section': source_section,
                    'topic_id': topicId,
                    'limit_count': limit
                }
                news_list.append(news_item)

    except Exception as e:
        logger.error(f"解析新闻数据出错: {e}")

    return news_list, params_info


def get_article_content(docid):
    """
    获取文章详情内容
    """
    url = f"https://m.163.com/news/article/{docid}.html"

    try:
        response = requests.get(url, headers=detail_headers, cookies=cookies, timeout=10)
        response.raise_for_status()

        html = response.text
        soup = BeautifulSoup(html, 'html.parser')

        # 找到 `<main>` 标签
        main_tag = soup.find('main')
        article_content = ""

        if main_tag:
            # 查找 `<main>` 下的 `<article>` 标签
            article_elements = main_tag.find_all('article')

            if article_elements:
                for article in article_elements:
                    text_content = article.get_text(strip=True)
                    article_content += text_content + "\n"
                logger.info(f"✅ 成功获取文章 {docid} 的内容")
            else:
                logger.warning(f"❌ 文章 {docid} 没有找到任何 `<article>` 标签")
                article_content = "未找到文章内容"
        else:
            logger.warning(f"❌ 文章 {docid} 未找到 `<main>` 标签")
            article_content = "未找到文章内容"

        return article_content

    except Exception as e:
        logger.error(f"❌ 获取文章 {docid} 内容失败: {str(e)}")
        return f"获取文章内容失败: {str(e)}"


def get_video_content(docid):
    """
    获取视频内容 - 提取contentUrl和评论docid
    """
    url = f"https://m.163.com/dy/video/{docid}.html"

    try:
        response = requests.get(url, headers=video_headers, cookies=cookies, timeout=10)
        response.raise_for_status()

        html = response.text
        soup = BeautifulSoup(html, 'html.parser')

        # 查找所有 type="application/ld+json" 的 <script> 标签
        script_tags = soup.find_all('script', {'type': 'application/ld+json'})

        content_url = "未找到视频URL"
        comment_docid = docid  # 默认使用原docid

        # 获取评论链接中的docid
        comment_link = soup.find('a', class_='s-comment js-topNav-comment')
        if comment_link and comment_link.get('href'):
            href = comment_link['href']
            # 解析查询参数获取docid
            parsed_url = urlparse(href)
            query_params = parse_qs(parsed_url.query)
            if 'docid' in query_params:
                comment_docid = query_params['docid'][0]
                logger.info(f"✅ 从评论链接提取到新的docid: {comment_docid}")

        if script_tags:
            for script in script_tags:
                script_text = script.string.strip() if script.string else ""

                # 如果 script 空白或非 JSON，跳过
                if not script_text or not script_text.startswith("{"):
                    continue

                try:
                    # 解析 JSON 数据
                    json_data = json.loads(script_text)
                    content_url = json_data.get('contentUrl', '未找到视频URL')

                    if content_url != '未找到视频URL':
                        logger.info(f"✅ 成功提取视频 {docid} 的 contentUrl: {content_url}")
                        break

                except json.JSONDecodeError:
                    logger.warning(f"❌ 视频 {docid} 的 JSON 解码失败")
                    continue
        else:
            logger.warning(f"❌ 视频 {docid} 未找到 <script type='application/ld+json'> 标签")

        return content_url, comment_docid

    except Exception as e:
        logger.error(f"❌ 获取视频 {docid} 内容失败: {str(e)}")
        return f"获取视频内容失败: {str(e)}", docid


def get_article_comments(docid):
    """
    获取文章评论
    根据配置模式获取部分评论（前20条）或全部评论
    """
    all_comments = []

    if comment_mode == 'partial':
        # 部分模式：只获取前20条评论
        offsets = [0, 10]
    else:
        # 全部模式：持续获取直到连续3个offset没有评论
        offsets = []
        offset = 0
        empty_count = 0

        while empty_count < 3:  # 连续3次没有评论就停止
            offsets.append(offset)
            offset += 10

    for offset in offsets:
        try:
            timestamp = int(time.time() * 1000)
            url = f"https://comment.api.163.com/api/v1/products/a2869674571f77b5a0867c3d71db5856/threads/{docid}/comments/newList"

            params = {
                "offset": str(offset),
                "limit": "10",
                "headLimit": "3",
                "tailLimit": "2",
                "ibc": "newswap",
                "showLevelThreshold": "5",
                "callback": f"callback_{timestamp}"
            }

            response = requests.get(url, headers=comment_headers, cookies=cookies, params=params, timeout=10)
            response.raise_for_status()

            # 清洗 JSON 字符串（去掉 callback 前缀）
            cleaned_json = re.sub(r'^callback_[0-9]+\((.*)\)$', r'\1', response.text)

            if cleaned_json:
                data = json.loads(cleaned_json)
                comments = data.get("comments", {})

                # 检查是否有评论
                if not comments:
                    if comment_mode == 'all':
                        empty_count += 1
                        if empty_count >= 3:
                            break
                    continue
                else:
                    empty_count = 0  # 重置空计数

                # 提取评论信息
                for comment_id, comment in comments.items():
                    comment_info = {
                        "comment_id": comment_id,
                        "vote": comment.get("vote"),
                        "content": comment.get("content"),
                        "createTime": comment.get("createTime"),
                        "user": {
                            "location": comment.get("user", {}).get("location"),
                            "nickname": comment.get("user", {}).get("nickname"),
                            "userId": comment.get("user", {}).get("userId")
                        }
                    }
                    all_comments.append(comment_info)

            # 添加延迟避免请求过于频繁
            time.sleep(0.5)

        except Exception as e:
            logger.error(f"❌ 获取评论失败 (offset={offset}): {str(e)}")
            if comment_mode == 'all':
                empty_count += 1
                if empty_count >= 3:
                    break
            continue

    logger.info(f"✅ 成功获取文章 {docid} 的 {len(all_comments)} 条评论 (模式: {comment_mode})")
    return all_comments


def save_section_params(section_params):
    """
    保存所有section的topicId和limit到数据库
    """
    conn = get_db_connection()
    if not conn:
        logger.error("❌ 无法连接数据库，保存section参数失败")
        return False

    try:
        cursor = conn.cursor()
        table_name = config.get('database', 'table_name') + "_sections"

        # 创建section参数表
        create_table_sql = f"""
        CREATE TABLE IF NOT EXISTS {table_name} (
            id SERIAL PRIMARY KEY,
            section_name TEXT UNIQUE,
            url TEXT,
            topic_id TEXT,
            limit_count INTEGER,
            update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """

        cursor.execute(create_table_sql)

        # 插入或更新section参数
        for section_name, params in section_params.items():
            insert_sql = f"""
            INSERT INTO {table_name} (section_name, url, topic_id, limit_count)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (section_name) DO UPDATE SET
                url = EXCLUDED.url,
                topic_id = EXCLUDED.topic_id,
                limit_count = EXCLUDED.limit_count,
                update_time = CURRENT_TIMESTAMP
            """

            cursor.execute(insert_sql, (
                section_name,
                params.get("url", ""),
                params.get("topicId", ""),
                params.get("limit", "")
            ))

        conn.commit()
        cursor.close()
        conn.close()

        logger.info(f"✅ 成功保存section参数到数据库表 {table_name}")
        # print(f"✅ 成功保存section参数到数据库")
        return True

    except Exception as e:
        logger.error(f"❌ 保存section参数失败: {str(e)}")
        # print(f"❌ 保存section参数失败: {str(e)}")
        if conn:
            conn.close()
        return False


def get_section_news_list(url, source_section):
    """
    获取指定section的新闻列表
    """
    news_list = []
    params_info = {}

    try:
        response = requests.get(url, headers=list_headers, cookies=cookies, timeout=10)
        response.raise_for_status()

        # print(f"请求 {source_section}: {response.status_code}")
        # print(f"响应长度: {len(response.text)} 字符")

        # 使用 BeautifulSoup 查找 script 标签
        soup = BeautifulSoup(response.text, 'html.parser')

        # 查找 window.__INITIAL_STATE__ 的 script
        initial_state_script = soup.find('script', string=re.compile(r'window\.__INITIAL_STATE__'))

        if initial_state_script:
            script_content = initial_state_script.string

            # 提取完整的JSON数据
            initial_state_str = extract_json_from_script(script_content)

            if initial_state_str:
                # print(f"提取的JSON长度: {len(initial_state_str)} 字符")

                try:
                    initial_state_json = json.loads(initial_state_str)
                    # print(f"✅ {source_section} JSON 解析成功！")

                    # 提取新闻列表和参数信息
                    news_list, params_info = parse_news_data(initial_state_json, source_section)

                    # print(f"\n✅ {source_section} 提取成功: 共 {len(news_list)} 条新闻")
                    # print("=" * 60)

                    for i, article in enumerate(news_list, 1):
                        print(f"【{i}】{article['title']}")
                        print(f"   摘要：{article['digest']}")
                        print(f"   来源：{article['source']}")
                        print(f"   时间：{article['ptime']}")
                        print(f"   类型：{article['contentType']}")
                        print(f"   评论：{article['commentCount']}")
                        print(f"   链接：{article['url']}")
                        print(f"   来源页面：{article['source_section']}")
                        print("-" * 40)

                except json.JSONDecodeError as e:
                    logger.error(f"{source_section} JSON 解析出错: {e}")
                    # print(f"❌ {source_section} JSON 无法解析: {e}")
            else:
                logger.warning(f"{source_section} 未能提取到完整的JSON数据")
                # print(f"⚠️ {source_section} 未能提取到完整的JSON数据")
        else:
            logger.warning(f"{source_section} 未找到 __INITIAL_STATE__ 标签")
            # print(f"⚠️ {source_section} 未找到 `window.__INITIAL_STATE__` 标签")

    except requests.RequestException as e:
        logger.error(f"{source_section} 请求出错: {e}")
        # print(f"❌ {source_section} 请求出错: {e}")
    except Exception as e:
        logger.error(f"{source_section} 程序执行出错: {e}")
        # print(f"❌ {source_section} 程序执行出错: {e}")

    return news_list, params_info


def main():
    """
    主函数
    """
    logger.info("🚀 开始爬取网易新闻")
#     # print("🚀 开始爬取网易新闻...")

    # 存储所有section的参数信息
    all_section_params = {}

    # 存储所有新闻列表
    all_news_list = []

    # 遍历URL字典，获取每个section的新闻列表
    for section_name, url in url_dict.items():
        # print(f"=== 获取 {section_name} 新闻列表...===")
        section_news_list, params_info = get_section_news_list(url, section_name)

        # 记录该section的参数信息
        all_section_params[section_name] = {
            "url": url,
            "topicId": params_info.get("topicId", ""),
            "limit": params_info.get("limit", "")
        }

        # 添加到总新闻列表
        all_news_list.extend(section_news_list)

        # 添加延迟避免请求过于频繁
        time.sleep(2)

    # 获取推荐新闻列表
    # print("\n🔥 获取推荐新闻列表...")
    recommend_news_list = get_recommend_news_list()
    all_news_list.extend(recommend_news_list)

    # 保存section参数信息到数据库
    # save_section_params(all_section_params)

    # 合并新闻列表，根据docid去重
    seen_docids = set()
    unique_news_list = []

    for article in all_news_list:
        docid = article.get('docid')
        if docid and docid not in seen_docids:
            seen_docids.add(docid)
            unique_news_list.append(article)

    # print(f"\n📊 新闻统计:")
    # print(f"  各section新闻: {len(all_news_list) - len(recommend_news_list)} 条")
    # print(f"  推荐新闻: {len(recommend_news_list)} 条")
    # print(f"  去重后总计: {len(unique_news_list)} 条")
    # print(f"  评论模式: {comment_mode}")
    # print(f"  推荐接口max_i: {recommend_max_i}")

    if not unique_news_list:
        logger.error("❌ 没有获取到新闻列表，程序退出")
        # print("❌ 没有获取到新闻列表，程序退出")
        return

    # 检查已存在的docid，过滤掉已处理过的文章
    docids_to_check = [article['docid'] for article in unique_news_list if article.get('docid')]
    existing_docids = check_existing_docids(docids_to_check)

    # 过滤掉已存在的文章
    articles_to_process = [article for article in unique_news_list if article.get('docid') not in existing_docids]

    # print(f"\n📋 处理统计:")
    # print(f"  总文章数: {len(unique_news_list)}")
    # print(f"  已存在文章数: {len(existing_docids)}")
    # print(f"  待处理文章数: {len(articles_to_process)}")

    if not articles_to_process:
        logger.info("🎉 所有文章已存在数据库中，无需处理")
        # print("🎉 所有文章已存在数据库中，无需处理")
        return

    # print(f"\n📖 开始处理 {len(articles_to_process)} 篇文章...")

    # 批量处理文章
    batch_data = []

    for i, article in enumerate(articles_to_process, 1):
        docid = article.get('docid')
        if not docid:
            logger.warning(f"⚠️ 第 {i} 篇文章没有docid，跳过")
            # print(f"⚠️ 第 {i} 篇文章没有docid，跳过")
            continue

        # print(f"\n[{i}/{len(articles_to_process)}] 正在处理文章: {docid}")
        # print(f"标题: {article.get('title', '')}")
        # print(f"类型: {article.get('contentType', '文章')}")
        # print(f"来源页面: {article.get('source_section', '未知')}")

        # 根据内容类型获取不同的内容
        content_type = article.get('contentType', '文章')
        comment_docid = docid  # 默认使用原docid获取评论

        if content_type == 'video':
            content, comment_docid = get_video_content(docid)
            # print(f"视频URL: {content}")
            if comment_docid != docid:
                logger.info(f"评论使用docid: {comment_docid}")
        else:
            content = get_article_content(docid)
            # print(f"内容长度: {len(content)} 字符")

        # 获取评论（使用正确的docid）
        comments = get_article_comments(comment_docid)
        # print(f"获取到 {len(comments)} 条评论")

        # 准备数据用于批量插入
        article_data = article.copy()
        article_data['content'] = content
        article_data['comments'] = comments
        article_data['comment_docid'] = comment_docid

        batch_data.append(article_data)

        # 达到批量大小，执行批量插入
        if len(batch_data) >= batch_size:
            success = batch_insert_articles(batch_data)
            if success:
                batch_data = []  # 清空批次数据
            else:
                logger.error("❌ 批量插入失败，停止处理")
                # print("❌ 批量插入失败，停止处理")
                return

        # 添加延迟，避免请求过于频繁
        time.sleep(1)

    # 插入剩余的数据
    if batch_data:
        batch_insert_articles(batch_data)

    logger.info("🎉 所有文章处理完成")
    # print("\n🎉 所有文章处理完成！")
    # print(f"📊 数据已保存到数据库表: {config.get('database', 'table_name')}")


if __name__ == "__main__":
    main()