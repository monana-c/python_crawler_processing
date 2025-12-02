# -*- coding: utf-8 -*-
# @Time    : 2025/11/19 17:24
# @Author  : monana_cui
# @File    : API_getnews.py
# @Software: PyCharm
# -*- coding: utf-8 -*-
import requests
import json
import re
import time
import logging
import os
import configparser
import psycopg2
from psycopg2.extras import Json, execute_batch
from bs4 import BeautifulSoup
from urllib.parse import urlparse, parse_qs

# 创建必要的目录
log_dir = "log"
os.makedirs(log_dir, exist_ok=True)

# 设置日志
log_file = 'log/163_api_scraper.log'
logging.basicConfig(
    filename=log_file,
    filemode='a',
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    level=logging.INFO
)

logger = logging.getLogger("163_api_scraper")

# 读取配置文件
config = configparser.ConfigParser()
config.read('config_api.ini', encoding='utf-8')

# 数据库配置
db_config = {
    'host': config.get('database', 'host'),
    'port': config.get('database', 'port'),
    'user': config.get('database', 'user'),
    'password': config.get('database', 'password'),
    'database': config.get('database', 'database'),
    'options': f"-c search_path={config.get('database', 'schema')}"
}

# 获取配置参数
max_limit = config.getint('api', 'max_limit', fallback=100)
batch_size = config.getint('database', 'batch_size', fallback=20)
comment_mode = config.get('comments', 'mode', fallback='partial')  # partial 或 all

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

# 列表页 headers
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


def get_db_connection():
    """
    获取数据库连接
    """
    try:
        conn = psycopg2.connect(**db_config)
        return conn
    except Exception as e:
        logger.error(f"数据库连接失败: {e}")
        print(f" 数据库连接失败: {e}")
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

        logger.info(f" 检查到 {len(existing_docids)} 个已存在的docid")
        return existing_docids

    except Exception as e:
        logger.error(f"检查已存在docid失败: {e}")
        print(f" 检查已存在docid失败: {e}")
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
        logger.error(" 无法连接数据库，批量插入失败")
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

        logger.info(f"成功批量插入 {len(articles_data)} 篇文章到数据库")
        print(f" 成功批量插入 {len(articles_data)} 篇文章到数据库")
        return True

    except Exception as e:
        logger.error(f" 批量插入文章失败: {str(e)}")
        print(f" 批量插入文章失败: {str(e)}")
        if conn:
            conn.close()
        return False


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
                logger.info(f" 成功获取文章 {docid} 的内容")
            else:
                logger.warning(f" 文章 {docid} 没有找到任何 `<article>` 标签")
                article_content = "未找到文章内容"
        else:
            logger.warning(f" 文章 {docid} 未找到 `<main>` 标签")
            article_content = "未找到文章内容"

        return article_content

    except Exception as e:
        logger.error(f" 获取文章 {docid} 内容失败: {str(e)}")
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
                logger.info(f" 从评论链接提取到新的docid: {comment_docid}")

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
                        logger.info(f" 成功提取视频 {docid} 的 contentUrl: {content_url}")
                        break

                except json.JSONDecodeError:
                    logger.warning(f" 视频 {docid} 的 JSON 解码失败")
                    continue
        else:
            logger.warning(f" 视频 {docid} 未找到 <script type='application/ld+json'> 标签")

        return content_url, comment_docid

    except Exception as e:
        logger.error(f" 获取视频 {docid} 内容失败: {str(e)}")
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
            logger.error(f" 获取评论失败 (offset={offset}): {str(e)}")
            if comment_mode == 'all':
                empty_count += 1
                if empty_count >= 3:
                    break
            continue

    logger.info(f" 成功获取文章 {docid} 的 {len(all_comments)} 条评论 (模式: {comment_mode})")
    return all_comments


def get_article_list_by_topic(topic_id, limit, source_section):
    """
    根据topicId和limit获取文章列表
    """
    url = f"https://m.163.com/touch/reconstruct/article/list/{topic_id}/{limit}-8.html"

    try:
        response = requests.get(url, headers=list_headers, cookies=cookies, timeout=10)
        response.raise_for_status()

        # 处理JSONP格式的响应
        content = response.text

        # 去除JSONP函数包装：artiList(...)
        if content.startswith('artiList(') and content.endswith(')'):
            json_str = content[9:-1]  # 去掉 'artiList(' 和末尾的 ')'
        else:
            json_str = content

        # 解析JSON数据
        data = json.loads(json_str)

        # 获取指定topicId的文章列表
        articles = data.get(topic_id, [])

        article_list = []
        for article in articles:
            # 处理中文字符编码问题
            title = article.get('title', '')
            digest = article.get('digest', '无')
            source = article.get('source', '')

            # 如果是字节串，解码为字符串
            if isinstance(title, bytes):
                title = title.decode('utf-8')
            if isinstance(digest, bytes):
                digest = digest.decode('utf-8')
            if isinstance(source, bytes):
                source = source.decode('utf-8')

            article_info = {
                'docid': article.get('docid', ''),
                'source': source,
                'title': title,
                'commentCount': article.get('commentCount', 0),
                'url': article.get('url', ''),
                'digest': digest,
                'ptime': article.get('ptime', ''),
                'contentType': article.get('skipType', '文章'),
                'source_section': source_section,
                'topic_id': topic_id,
                'limit_count': limit
            }
            article_list.append(article_info)

        logger.info(f"从 {url} 获取到 {len(article_list)} 篇文章")
        print(f" 从 {source_section} (limit={limit}) 获取到 {len(article_list)} 篇文章")

        return article_list

    except Exception as e:
        logger.error(f"获取文章列表失败 ({url}): {str(e)}")
        print(f" 获取文章列表失败 ({source_section}, limit={limit}): {str(e)}")
        return []


def load_section_config():
    """
    加载section配置
    """
    try:
        with open('source_sectionID.json', 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        return config_data
    except Exception as e:
        logger.error(f" 加载section配置失败: {str(e)}")
        print(f" 加载section配置失败: {str(e)}")
        return {}


def main():
    """
    主函数
    """
    logger.info(" 开始通过API爬取网易新闻")
    print(" 开始通过API爬取网易新闻...")

    # 加载section配置
    section_config = load_section_config()
    if not section_config:
        logger.error(" 无法加载section配置，程序退出")
        print(" 无法加载section配置，程序退出")
        return

    # 存储所有文章列表
    all_articles = []

    # 遍历每个section
    for section_name, config in section_config.items():
        topic_id = config.get('topicId', '')
        initial_limit = config.get('limit', 0)

        if not topic_id:
            logger.warning(f"️ {section_name} 没有topicId，跳过")
            print(f"️ {section_name} 没有topicId，跳过")
            continue

        print(f"\n 处理 {section_name} (topicId: {topic_id})")

        # 从初始limit开始，以8递增，直到max_limit
        current_limit = initial_limit
        while current_limit <= max_limit:
            print(f"  获取 limit={current_limit} 的文章...")

            # 获取文章列表
            articles = get_article_list_by_topic(topic_id, current_limit, section_name)
            all_articles.extend(articles)

            # 递增limit
            current_limit += 8

            # 添加延迟避免请求过于频繁
            time.sleep(1)

    if not all_articles:
        logger.error(" 没有获取到任何文章，程序退出")
        print(" 没有获取到任何文章，程序退出")
        return

    # 根据docid去重
    seen_docids = set()
    unique_articles = []

    for article in all_articles:
        docid = article.get('docid')
        if docid and docid not in seen_docids:
            seen_docids.add(docid)
            unique_articles.append(article)

    print(f"\n 文章统计:")
    print(f"  获取的文章总数: {len(all_articles)}")
    print(f"  去重后文章数: {len(unique_articles)}")
    print(f"  评论模式: {comment_mode}")
    print(f"  最大limit: {max_limit}")

    # 检查已存在的docid，过滤掉已处理过的文章
    docids_to_check = [article['docid'] for article in unique_articles if article.get('docid')]
    existing_docids = check_existing_docids(docids_to_check)

    # 过滤掉已存在的文章
    articles_to_process = [article for article in unique_articles if article.get('docid') not in existing_docids]

    print(f"\n 处理统计:")
    print(f"  总文章数: {len(unique_articles)}")
    print(f"  已存在文章数: {len(existing_docids)}")
    print(f"  待处理文章数: {len(articles_to_process)}")

    if not articles_to_process:
        logger.info(" 所有文章已存在数据库中，无需处理")
        print(" 所有文章已存在数据库中，无需处理")
        return

    print(f"\n 开始处理 {len(articles_to_process)} 篇文章...")

    # 批量处理文章
    batch_data = []

    for i, article in enumerate(articles_to_process, 1):
        docid = article.get('docid')
        if not docid:
            logger.warning(f"️ 第 {i} 篇文章没有docid，跳过")
            print(f"️ 第 {i} 篇文章没有docid，跳过")
            continue

        print(f"\n[{i}/{len(articles_to_process)}] 正在处理文章: {docid}")
        print(f"标题: {article.get('title', '')}")
        print(f"类型: {article.get('contentType', '文章')}")
        print(f"来源页面: {article.get('source_section', '未知')}")

        # 根据内容类型获取不同的内容
        content_type = article.get('contentType', '文章')
        comment_docid = docid  # 默认使用原docid获取评论

        if content_type == 'video':
            content, comment_docid = get_video_content(docid)
            print(f"视频URL: {content}")
            if comment_docid != docid:
                print(f"评论使用docid: {comment_docid}")
        else:
            content = get_article_content(docid)
            print(f"内容长度: {len(content)} 字符")

        # 获取评论（使用正确的docid）
        comments = get_article_comments(comment_docid)
        print(f"获取到 {len(comments)} 条评论")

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
                logger.error(" 批量插入失败，停止处理")
                print(" 批量插入失败，停止处理")
                return

        # 添加延迟，避免请求过于频繁
        time.sleep(1)

    # 插入剩余的数据
    if batch_data:
        batch_insert_articles(batch_data)

    logger.info(" 所有文章处理完成")
    print("\n 所有文章处理完成！")
    print(f" 数据已保存到数据库表: {config.get('database', 'table_name')}")


if __name__ == "__main__":
    main()