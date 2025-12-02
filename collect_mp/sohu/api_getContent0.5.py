# -*- coding: utf-8 -*-
# @Time    : 2025/11/21 16:51
# @Author  : monana_cui
# @File    : api_getContent0.5.py
# @Software: PyCharm
# -*- coding: utf-8 -*-
# @Time    : 2025/11/21 13:31
# @Author  : monana_cui
# @File    : api_getContent0.4.py
# @Software: PyCharm

# -*- coding: utf-8 -*-
import requests
import json
import time
import random
import sys
import os
import re
import configparser
import logging
from logging.handlers import RotatingFileHandler
from lxml import html
import json5  # 用于解析JavaScript对象
import psycopg2
from psycopg2.extras import execute_batch

''' 
新闻首页 
https://m.sohu.com/news?pcm=202.401_0_0.0.0&scm=thor.401_14-201000.0.0.0&spm=smwp.home.nav-ch.1.1763365040834R1RSXyZ_1467
新闻时政
https://m.sohu.com/xchannel/tag?key=%E6%96%B0%E9%97%BB-%E6%97%B6%E6%94%BF&scm=10001.581_14-201000.0.0.0&spm=smwp.channel_263.block1_177_Sjbckf_1_nav.2.1763365048359KcgNZ27_1090
新闻财经
https://m.sohu.com/xchannel/tag?key=%E6%96%B0%E9%97%BB-%E8%B4%A2%E7%BB%8F&scm=10001.581_14-201000.0.0.0&spm=smwp.channel_204.block1_177_Sjbckf_1_nav.4.1763365096218HZ3iGXf_1523
综合头条 
https://m.sohu.com/xchannel/TURBd01EQXhOakkz?spm=smwp.home.nav-important.1.1763365294262Esy9tlH_1467
以上四个版块爬取

'''

class SafeStreamHandler(logging.StreamHandler):
    """安全的流处理器，处理编码问题"""

    def emit(self, record):
        try:
            msg = self.format(record)
            # 尝试使用UTF-8编码，如果失败则使用GBK并替换无法编码的字符
            try:
                self.stream.write(msg + self.terminator)
            except UnicodeEncodeError:
                # 替换无法编码的字符
                safe_msg = msg.encode('gbk', errors='replace').decode('gbk')
                self.stream.write(safe_msg + self.terminator)
            self.flush()
        except Exception:
            self.handleError(record)


def setup_logging():
    """设置日志配置"""
    # 创建logs目录
    if not os.path.exists('logs'):
        os.makedirs('logs')

    # 配置日志格式
    log_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # 获取根日志记录器
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # 清除已有的处理器
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)

    # 使用安全的控制台处理器
    console_handler = SafeStreamHandler(sys.stdout)
    console_handler.setFormatter(log_formatter)
    logger.addHandler(console_handler)

    # 文件处理器 - 滚动日志文件（使用UTF-8编码）
    file_handler = RotatingFileHandler(
        'logs/sohu_news.log',
        maxBytes=10 * 1024 * 1024,  # 10MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setFormatter(log_formatter)
    logger.addHandler(file_handler)

    return logger


def safe_log_info(message):
    """安全地记录信息，处理特殊字符"""
    try:
        logger.info(message)
    except UnicodeEncodeError:
        # 如果日志记录失败，尝试使用安全的编码
        safe_message = message.encode('utf-8', errors='replace').decode('utf-8')
        logger.info(safe_message)


def load_config():
    """加载配置文件"""
    config = configparser.ConfigParser()
    if not os.path.exists('config.ini'):
        # 创建默认配置文件
        config['database'] = {
            'host': '192.168.19.204',
            'port': '5432',
            'user': 'postgres',
            'password': 'Chogu@1234',
            'database': 'clusterdb',
            'schema': 'ods',
            'table_name': 'souhu_news',
            'batch_size': '20'
        }
        config['request'] = {
            'pages': '6'
        }
        with open('config.ini', 'w', encoding='utf-8') as f:
            config.write(f)
        safe_log_info("已创建默认配置文件 config.ini")

    config.read('config.ini', encoding='utf-8')
    return config


def get_db_connection(config):
    """获取数据库连接"""
    try:
        conn = psycopg2.connect(
            host=config['database']['host'],
            port=config['database']['port'],
            user=config['database']['user'],
            password=config['database']['password'],
            database=config['database']['database']
        )
        return conn
    except Exception as e:
        safe_log_info(f"数据库连接失败: {e}")
        return None


def get_existing_ids(conn, schema, table_name):
    """获取数据库中已存在的thirdid"""
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"SELECT thirdid FROM {schema}.{table_name}")
            existing_ids = {row[0] for row in cursor.fetchall()}
            return existing_ids
    except Exception as e:
        safe_log_info(f"获取已存在ID失败: {e}")
        return set()


class DataBatchManager:
    """数据批次管理器"""

    def __init__(self, conn, config):
        self.conn = conn
        self.schema = config['database']['schema']
        self.table_name = config['database']['table_name']
        self.batch_size = int(config['database']['batch_size'])
        self.data_batch = []
        self.processed_count = 0
        self.skipped_count = 0

    def add_data(self, item):
        """添加数据到批次"""
        # 检查ID是否为空，如果为空则跳过
        if not item.get('id'):
            self.skipped_count += 1
            safe_log_info(f"跳过ID为空的文章: {item.get('title', '无标题')[:50]}...")
            return False

        self.data_batch.append(item)

        # 如果达到批次大小，插入数据并清空批次
        if len(self.data_batch) >= self.batch_size:
            self.flush()

        return True

    def flush(self):
        """将当前批次的数据插入数据库"""
        if not self.data_batch:
            return

        try:
            safe_log_info(f"开始插入批次数据，共 {len(self.data_batch)} 条...")
            insert_news_batch(self.conn, self.data_batch, self.schema, self.table_name)
            self.processed_count += len(self.data_batch)
            safe_log_info(f"批次数据插入完成，已清空缓存")

            # 清空批次数据
            self.data_batch = []

        except Exception as e:
            safe_log_info(f"批次数据插入失败: {e}")

    def finalize(self):
        """处理剩余的数据"""
        if self.data_batch:
            safe_log_info(f"处理最后一批数据，共 {len(self.data_batch)} 条...")
            self.flush()

        safe_log_info(f"数据处理完成: 成功处理 {self.processed_count} 条，跳过 {self.skipped_count} 条")


def insert_news_batch(conn, data_batch, schema, table_name):
    """批量插入新闻数据到数据库"""
    if not data_batch:
        safe_log_info("没有数据需要插入")
        return

    try:
        with conn.cursor() as cursor:
            # 准备数据，排除不需要的字段并映射字段名
            insert_data = []
            for item in data_batch:
                # 再次检查ID是否为空（安全措施）
                if not item.get('id'):
                    continue

                insert_item = {}
                for key, value in item.items():
                    if key not in ['page', 'item_index', 'index', 'status', 'page_type']:
                        # 将id字段映射为thirdid
                        if key == 'id':
                            insert_item['thirdid'] = value
                        # 处理comment_list字段，将字典转换为JSON字符串
                        elif key == 'comment_list' and isinstance(value, (list, dict)):
                            insert_item[key] = json.dumps(value, ensure_ascii=False)
                        else:
                            insert_item[key] = value

                # 添加source_section字段
                page_type = item.get('page_type', 'home')
                source_section_map = {
                    'home': '新闻首页',
                    'politics': '新闻时政',
                    'finance': '财经',
                    'headline': '头条'
                }
                insert_item['source_section'] = source_section_map.get(page_type, '新闻首页')

                insert_data.append(insert_item)

            if not insert_data:
                safe_log_info("经过过滤后没有有效数据需要插入")
                return

            columns = list(insert_data[0].keys())
            placeholders = [f"%({col})s" for col in columns]

            sql = f"""
            INSERT INTO {schema}.{table_name} ({', '.join(columns)})
            VALUES ({', '.join(placeholders)})
            ON CONFLICT (thirdid) DO NOTHING
            """

            safe_log_info(f"执行SQL插入 {len(insert_data)} 条数据")
            safe_log_info(
                f"插入数据示例 - ID: {insert_data[0].get('thirdid', '无ID')}, 来源: {insert_data[0].get('source_section', '未知')}, 类型: {insert_data[0].get('content_type', '未知')}")

            execute_batch(cursor, sql, insert_data)
            conn.commit()
            safe_log_info(f"成功插入 {len(insert_data)} 条数据到数据库")

    except Exception as e:
        conn.rollback()
        safe_log_info(f"批量插入数据失败: {e}")
        # 记录详细错误信息
        import traceback
        safe_log_info(f"详细错误: {traceback.format_exc()}")


def generate_random_string(length=3):
    """生成随机字符串，模拟JavaScript中的v函数"""
    chars = "ABCDEFGHJKMNPQRSTWXYZabcdefhijkmnprstwxyz2345678"
    return ''.join(random.choice(chars) for _ in range(length))


def generate_page_id():
    """生成pageId，格式: 时间戳_p_随机字符串"""
    timestamp = int(time.time() * 1000)
    p = "1763361550411odi"  # 这里保持与原请求相同的p值
    random_str = generate_random_string(3)
    return f"{timestamp}_{p}_{random_str}"


def generate_pv_id():
    """生成pvId，格式: 时间戳_随机字符串"""
    timestamp = int(time.time() * 1000)
    random_str = generate_random_string(7)
    return f"{timestamp}_{random_str}"


def generate_request_id(page_type):
    """生成requestId"""
    timestamp = int(time.time() * 1000)
    random_str = generate_random_string(7)

    # 根据页面类型设置不同的requestId后缀
    request_id_suffix = {
        'home': '_1090',
        'politics': '_1523',
        'finance': '_1525',
        'headline': '_1627'
    }

    return f"{timestamp}{random_str}{request_id_suffix.get(page_type, '_1090')}"


def extract_item_info(item, index, page_type):
    """从列表项中提取所需信息"""
    info = {
        "index": index,
        "id": item.get("id", ""),
        "title": item.get("title", ""),
        "brief": item.get("brief", ""),
        "url": item.get("url", ""),
        "page_type": page_type  # 添加页面类型标识
    }

    # 提取extraInfoList中的信息
    extra_info_list = item.get("extraInfoList", [])
    if extra_info_list and len(extra_info_list) > 0:
        info["extraInfo_text"] = extra_info_list[0].get("text", "")
        info["extraInfo_url"] = extra_info_list[0].get("url", "")
    else:
        info["extraInfo_text"] = ""
        info["extraInfo_url"] = ""

    return info


def log_item_info(item_info, page_type):
    """记录项目信息到日志"""
    page_type_name = {
        'home': '新闻首页',
        'politics': '新闻时政',
        'finance': '财经',
        'headline': '头条'
    }

    safe_log_info(f"{page_type_name.get(page_type, '未知')} - 项目 {item_info['index'] + 1}:")
    safe_log_info(f"  ID: {item_info['id']}")
    safe_log_info(f"  标题: {item_info['title']}")

    # 对简介进行安全处理
    brief = item_info['brief']
    if brief:
        # 截断过长的简介
        if len(brief) > 200:
            brief = brief[:200] + "..."
    safe_log_info(f"  简介: {brief}")

    safe_log_info(f"  链接: {item_info['url']}")
    safe_log_info(f"  额外信息文本: {item_info['extraInfo_text']}")
    safe_log_info(f"  额外信息链接: {item_info['extraInfo_url']}")
    safe_log_info("-" * 80)


def make_request(page_number, page_type, all_data, config):
    """获取新闻列表数据"""
    url = "https://odin.sohu.com/odin/api/blockdata"

    headers = {
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Connection': 'keep-alive',
        'Content-Type': 'application/json;charset=UTF-8',
        'Origin': 'https://m.sohu.com',
        'Referer': 'https://m.sohu.com/news?pcm=202.401_0_0.0.0&scm=thor.401_14-201000.0.0.0&spm=smwp.home.nav-ch.1.1763365040834R1RSXyZ_1467',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-site',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36',
        'sec-ch-ua': '"Chromium";v="142", "Google Chrome";v="142", "Not_A Brand";v="99"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"'
    }

    cookies = {
        'SUV': '1763361550411odinlRGy',
        'gidinf': 'x099980109ee1b9eff3d0e871000f94dd8304328c631',
        'hideAddDesktop': 'true',
        'jv': 'f849f80208958f2e9b904e0a63689bd3-3laoUO5Y1763361805589',
        'umab_user_id': '13fbdea7a740e000',
        'IPLOC': 'CN1200',
        'umab_access_token': 'BearerES+eyJ0eXAiOiJKV1QiLCJhbGciOiJFUzI1NiJ9.eyJpc3MiOiJjb20uc29odS51bWFiIiwic3ViIjoiMTNmYmRlYTdhNzQwZTAwMCIsAmF1dGgiOiIxM2ZiZGVhN2E3NDBlMDAwLDEzZmJkZWE3YTc4MGUwMDAsMTk5MDMwOTc4NjE0NjkzMDY4OEBzb2h1LmNvbSxzbXBjLDEwLGYsZixmLHByb2QsMTk4MzQ1MDI0OTUsZixmIiwiZXhwIjoxNzY4NTQ3NzE1fQ.a-XRjKeTUTVnD9vodV4b4tajJdWQ64ddL4Injk9HUD7ZFtHq9rDXqtck3GG3gzev4Od70Z8C_DoJMDuICf_GDw',
        'umab_refresh_token': 'BearerES+eyJ0eXAiOiJKV1QiLCJhbGciOiJFUzI1NiJ9.eyJpc3MiOiJjb20uc29odS51bWFiIiwic3ViIjoiMTNmYmRlYTdhNzQwZTAwMCIsImF1dGgiOiIxM2ZiZGVhN2E3NDBlMDAwLDEzZmJkZWE3YTc4MGUwMDAscmVmcmVzaF90b2tlbixmLDE5ODM0NTAyNDk1IiwiZXhwIjoxNzk0ODk5NzE1fQ.zUi6yC-VzOcPJzmzyvJ0B4RwkvhkFp_lDLLHx55usBDzOrwMG5Hc2PokQ0Co8fb55qrzXB22IGFS0DmIuqxmgg',
        'clt': '1763600206',
        'cld': '20251120085646',
        'reqtype': 'pc',
        '_dfp': 'f/MwomOHPkK9ur6S2mEWYElQvuUIjsjM3FuQkZGGp7E=',
        'vt_smwp_content': '3',
        't': '1763600846230'
    }

    # 页面类型配置
    page_configs = {
        'home': {
            'productId': '1090',
            'secureScore': '50',
            'adTags': '20000114',
            'content_productId': '1646',
            'productType': '13',
            'innerTag': 'channel',
            'spm': 'smwp.channel_263.block2_185_5ZEeMr_1_fd',
            'rule': 3,
            'fixArray': [2]
        },
        'politics': {
            'productId': '1523',
            'secureScore': '50',
            'adTags': '20000111',
            'content_productId': '438647',
            'productType': '15',
            'innerTag': 'news-slice',
            'spm': 'smwp.channel_204.block2_185_5ZEeMr_1_fd',
            'rule': 2,
            'fixArray': None
        },
        'finance': {
            'productId': '1525',
            'secureScore': '50',
            'adTags': '20000111',
            'content_productId': '54401',
            'productType': '15',
            'innerTag': 'news-slice',
            'spm': 'smwp.channel_204.block2_185_5ZEeMr_1_fd',
            'rule': 2,
            'fixArray': None
        },
        'headline': {
            'productId': '1627',
            'secureScore': '75',
            'adTags': '11111111',
            'content_productId': '438647',
            'productType': '15',
            'innerTag': 'news-slice',
            'spm': 'smwp.channel_204.block2_185_5ZEeMr_1_fd',
            'rule': 2,
            'fixArray': None
        }
    }

    # 获取当前页面类型的配置
    config_data = page_configs.get(page_type, page_configs['home'])

    # 动态生成参数
    pv_id = generate_pv_id()
    page_id = generate_page_id()
    request_id = generate_request_id(page_type)

    data = {
        "pvId": pv_id,
        "pageId": page_id,
        "mainContent": {
            "productType": "13",
            "productId": config_data['productId'],
            "secureScore": config_data['secureScore'],
            "categoryId": "47",
            "adTags": config_data['adTags'],
            "authorId": 121135924
        },
        "resourceList": [
            {
                "tplCompKey": "tpl-feed-2-wap-data",
                "isServerRender": False,
                "isSingleAd": False,
                "configSource": "mp",
                "content": {
                    "productId": config_data['content_productId'],
                    "productType": config_data['productType'],
                    "size": 20,
                    "pro": "0,1",
                    "feedType": "XTOPIC_LATEST",  # XTOPIC_LATEST 最新 XTOPIC_SYNTHETICAL 综合
                    "view": "feedMode",
                    "innerTag": config_data['innerTag'],
                    "spm": config_data['spm'],
                    "page": page_number,  # 使用传入的page参数
                    "requestId": request_id
                },
                "adInfo": {
                    "posCode": 10011,
                    "rule": config_data['rule'],
                    "turn": 5,
                    "number": 1,
                    "begin": 5,
                    "mergeType": 0,
                    "fixArray": config_data['fixArray']
                },
                "context": {
                    "mkey": ""
                }
            }
        ]
    }

    page_type_name = {
        'home': '新闻首页',
        'politics': '新闻时政',
        'finance': '财经',
        'headline': '头条'
    }

    try:
        safe_log_info(f"正在请求 {page_type_name.get(page_type, '未知')} page {page_number}...")
        safe_log_info(f"pvId: {pv_id}")
        safe_log_info(f"pageId: {page_id}")
        safe_log_info(f"requestId: {request_id}")

        response = requests.post(
            url=url,
            headers=headers,
            cookies=cookies,
            json=data,
            timeout=30
        )

        safe_log_info(f"状态码: {response.status_code}")

        if response.status_code == 200:
            try:
                json_response = response.json()

                # 提取tpl-feed-2-wap-data中的list数据
                if "data" in json_response and "tpl-feed-2-wap-data" in json_response["data"]:
                    feed_data = json_response["data"]["tpl-feed-2-wap-data"]
                    if "list" in feed_data:
                        item_list = feed_data["list"]
                        safe_log_info(
                            f"{page_type_name.get(page_type, '未知')} page {page_number} 获取到 {len(item_list)} 条数据:")

                        # 处理每个项目
                        for i, item in enumerate(item_list):
                            item_info = extract_item_info(item, i, page_type)
                            item_info['page'] = page_number
                            item_info['item_index'] = i
                            log_item_info(item_info, page_type)

                            # 添加到总数据中
                            all_data.append(item_info)
                    else:
                        safe_log_info(f"{page_type_name.get(page_type, '未知')} page {page_number} 中没有找到list数据")
                else:
                    safe_log_info(
                        f"{page_type_name.get(page_type, '未知')} page {page_number} 中没有找到tpl-feed-2-wap-data数据")

            except Exception as e:
                safe_log_info(f"{page_type_name.get(page_type, '未知')} page {page_number} 数据处理失败: {e}")
        else:
            safe_log_info(
                f"{page_type_name.get(page_type, '未知')} page {page_number} 请求失败，状态码: {response.status_code}")

        safe_log_info("=" * 80)

        return response

    except requests.exceptions.RequestException as e:
        safe_log_info(f"{page_type_name.get(page_type, '未知')} page {page_number} 请求出错: {e}")
        return None


def fetch_news_list(config):
    """获取新闻列表数据"""
    # 存储所有数据的列表
    all_data = []

    pages = int(config['request'].get('pages', '6'))
    page_types = ['home', 'politics', 'finance', 'headline']  # 要请求的所有页面类型

    for page_type in page_types:
        safe_log_info(f"开始获取 {page_type} 的数据...")
        safe_log_info("=" * 40)

        for page in range(pages):  # 0到pages-1
            response = make_request(page, page_type, all_data, config)

            # 添加短暂延迟，避免请求过于频繁
            if page < pages - 1:  # 最后一次不需要延迟
                time.sleep(1)

        # 在不同页面类型之间添加更长延迟
        if page_type != page_types[-1]:
            time.sleep(2)

    safe_log_info(f"共获取到 {len(all_data)} 条新闻列表数据")
    return all_data


def clean_article_area(text):
    """清洗article_aera字段，只保留冒号后的部分"""
    if not text:
        return ""

    # 使用正则表达式匹配冒号后的内容
    match = re.search(r'[：:]\s*(.+)', text)
    if match:
        return match.group(1).strip()
    else:
        return text.strip()


def extract_article_id_and_author(url):
    """从URL中提取文章ID和作者ID"""
    try:
        # 获取最后一个"/"和"?"之间的部分
        match = re.search(r'/([^/?]+)(?:\?|$)', url)
        if match:
            id_part = match.group(1)
            # 用"_"分割，取最后一部分作为作者ID
            parts = id_part.split('_')
            if len(parts) > 1:
                article_id = '_'.join(parts[:-1])  # 文章ID是前面所有部分
                author_id = parts[-1]  # 作者ID是最后一部分
                return article_id, author_id
            else:
                # 如果没有下划线，整个字符串作为文章ID，作者ID为空
                return id_part, ""
        return "", ""
    except Exception as e:
        safe_log_info(f"提取文章ID和作者ID失败: {e}")
        return "", ""


def fetch_comments(article_id, author_id, page_no=1, page_size=20):
    """获取文章评论"""
    if not article_id or not author_id:
        return []

    url = f"https://uis.mp.sohu.com/wap/api/comments?sourceId=mp_{article_id}&pageNo={page_no}&pageSize={page_size}&type=0&accountId={author_id}"

    headers = {
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Accept-Language': 'zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Cache-Control': 'max-age=0'
    }

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.encoding = 'utf-8'

        if response.status_code == 200:
            data = response.json()
            if data.get("code") == 1 and "data" in data and "comments" in data["data"]:
                comments = data["data"]["comments"]

                # 提取需要的字段
                comment_list = []
                for comment in comments:
                    comment_info = {
                        "location": comment.get("location", ""),
                        "content": comment.get("content", ""),
                        "likeCount": comment.get("likeCount", 0),
                        "userId": comment.get("userId", ""),
                        "date": comment.get("date", "")
                    }
                    comment_list.append(comment_info)

                return comment_list
            else:
                safe_log_info(f"  评论接口返回异常: {data.get('code')}, {data.get('message')}")
        else:
            safe_log_info(f"  评论请求失败，状态码: {response.status_code}")

    except Exception as e:
        safe_log_info(f"  获取评论异常: {e}")

    return []


def parse_image_news_script(script_text):
    """解析图片新闻的JavaScript配置"""
    try:
        # 提取cfgs对象部分
        match = re.search(r'var\s+cfgs\s*=\s*({[^;]+});', script_text)
        if not match:
            return None, None, None

        cfgs_str = match.group(1)

        # 使用json5解析JavaScript对象
        cfgs = json5.loads(cfgs_str)

        # 提取所需信息
        ip_address = cfgs.get('ipAddress', '')

        # 提取图片列表
        image_list = cfgs.get('imageList', [])
        content_parts = []

        for img in image_list:
            url = img.get('url', '')
            description = img.get('description', '')

            # 确保URL是完整的
            if url and not url.startswith('http'):
                url = 'https:' + url if url.startswith('//') else 'https://m.sohu.com' + url

            content_parts.append(f"图片URL: {url}")

            # 只添加第一个非空描述
            if description and not any('描述:' in part for part in content_parts):
                content_parts.append(f"描述: {description}")

        content = '\n'.join(content_parts)

        return ip_address, content, cfgs.get('title', '')

    except Exception as e:
        safe_log_info(f"解析图片新闻脚本失败: {e}")
        return None, None, None


def fetch_article_details(url, retry_count=3):
    """获取文章详情"""
    headers = {
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 14_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0 Mobile/15E148 Safari/604.1',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Cache-Control': 'max-age=0'
    }

    # 确保URL是完整的
    if not url.startswith('http'):
        url = 'https://m.sohu.com' + url

    for attempt in range(retry_count):
        try:
            response = requests.get(url, headers=headers, timeout=10)
            response.encoding = 'utf-8'

            if response.status_code == 200:
                tree = html.fromstring(response.text)

                # 首先尝试普通文章的XPath
                push_time_elements = tree.xpath('//footer[@class="info-footer"]/div[1]//text()')
                content_elements = tree.xpath('//article/section/div//text()')
                article_aera_elements = tree.xpath('//article/section/footer/div[1]//text()')

                # 检查是否获取到内容
                push_time = ' '.join([text.strip() for text in push_time_elements if text.strip()])
                content = ' '.join([text.strip() for text in content_elements if text.strip()])
                article_aera_raw = ' '.join([text.strip() for text in article_aera_elements if text.strip()])
                article_aera = clean_article_area(article_aera_raw)

                # 默认内容类型为文章
                content_type = 'article'

                # 如果没有获取到内容，尝试视频新闻的XPath
                if not content:
                    video_content_elements = tree.xpath('//div[@id="videoPlayer"]/div/@data-url')
                    video_push_time_elements = tree.xpath(
                        '//aside[@class="public-time"]/span[@id="videoPublicTime"]//text()')
                    video_article_aera_elements = tree.xpath(
                        '//aside[@class="public-time"]/span[@class="area"]//text()')

                    if video_content_elements:
                        content = video_content_elements[0] if video_content_elements else ''
                        push_time = ' '.join([text.strip() for text in video_push_time_elements if text.strip()])
                        article_aera_raw = ' '.join(
                            [text.strip() for text in video_article_aera_elements if text.strip()])
                        article_aera = clean_article_area(article_aera_raw)
                        content_type = 'video'  # 标记为视频类型
                        safe_log_info("  检测到视频新闻")

                # 如果还是没有内容，尝试图片新闻
                if not content:
                    # 查找包含图片新闻配置的script标签
                    scripts = tree.xpath('//script')
                    for script in scripts:
                        if script.text and 'var cfgs' in script.text:
                            ip_address, image_content, title = parse_image_news_script(script.text)
                            if image_content:
                                content = image_content
                                article_aera = ip_address
                                content_type = 'pic'  # 标记为图片类型
                                safe_log_info("  检测到图片新闻")
                                break

                return {
                    'push_time': push_time,
                    'content': content,
                    'article_aera': article_aera,
                    'content_type': content_type,  # 添加内容类型字段
                    'status': 'success'
                }
            else:
                safe_log_info(f"  请求失败，状态码: {response.status_code}")
                return {
                    'push_time': '',
                    'content': '',
                    'article_aera': '',
                    'content_type': 'unknown',  # 未知类型
                    'status': f'failed_{response.status_code}'
                }

        except requests.exceptions.Timeout:
            safe_log_info(f"  请求超时，尝试次数: {attempt + 1}")
        except requests.exceptions.RequestException as e:
            safe_log_info(f"  请求异常: {e}")
        except Exception as e:
            safe_log_info(f"  解析异常: {e}")

        # 如果不是最后一次尝试，等待后重试
        if attempt < retry_count - 1:
            time.sleep(2)

    return {
        'push_time': '',
        'content': '',
        'article_aera': '',
        'content_type': 'unknown',  # 未知类型
        'status': 'failed_after_retries'
    }


def update_articles_with_details(news_list, conn, config):
    """更新文章详情并写入数据库"""
    if not news_list:
        safe_log_info("没有需要处理的新闻列表")
        return 0

    # 获取已存在的ID
    schema = config['database']['schema']
    table_name = config['database']['table_name']

    existing_ids = get_existing_ids(conn, schema, table_name)
    safe_log_info(f"数据库中已存在 {len(existing_ids)} 条记录")

    # 过滤掉已存在的记录和ID为空的记录
    new_news_list = []
    for item in news_list:
        item_id = item.get('id')
        if not item_id:
            safe_log_info(f"跳过ID为空的文章: {item.get('title', '无标题')[:50]}...")
            continue
        if item_id not in existing_ids:
            new_news_list.append(item)

    if not new_news_list:
        safe_log_info("所有记录已存在或ID为空，无需处理")
        return 0

    safe_log_info(f"开始处理 {len(new_news_list)} 篇新文章...")

    # 创建批次管理器
    batch_manager = DataBatchManager(conn, config)

    # 遍历每篇文章并获取详情
    for i, item in enumerate(new_news_list):
        url = item.get('url', '')

        if not url:
            safe_log_info(f"第 {i + 1} 篇文章没有URL，跳过")
            continue

        page_type_name = {
            'home': '新闻首页',
            'politics': '新闻时政',
            'finance': '财经',
            'headline': '头条'
        }

        page_type = item.get('page_type', 'home')
        safe_log_info(f"处理第 {i + 1}/{len(new_news_list)} 篇文章 ({page_type_name.get(page_type, '未知')}): {url}")

        # 获取文章详情
        details = fetch_article_details(url)

        # 更新数据
        item.update(details)

        # 记录提取的信息
        safe_log_info(f"  push_time: {details['push_time'][:50]}...")
        safe_log_info(f"  article_aera: {details['article_aera']}")
        safe_log_info(f"  content长度: {len(details['content'])}")
        safe_log_info(f"  内容类型: {details['content_type']}")
        safe_log_info(f"  状态: {details['status']}")

        # 提取文章ID和作者ID
        article_id, author_id = extract_article_id_and_author(url)
        safe_log_info(f"  文章ID: {article_id}, 作者ID: {author_id}")

        # 获取评论
        if article_id and author_id:
            safe_log_info("  获取评论中...")
            comments = fetch_comments(article_id, author_id)
            item['comment_list'] = comments
            safe_log_info(f"  获取到 {len(comments)} 条评论")
        else:
            item['comment_list'] = []
            safe_log_info("  无法获取评论，缺少文章ID或作者ID")

        # 确保comment_list是JSON可序列化的
        if 'comment_list' in item and isinstance(item['comment_list'], list):
            # 确保每个评论项都是字典
            for comment in item['comment_list']:
                if not isinstance(comment, dict):
                    item['comment_list'] = []
                    break

        # 添加到批次管理器
        batch_manager.add_data(item)

        # 添加延迟，避免请求过于频繁
        if i < len(new_news_list) - 1:
            time.sleep(1)

    # 确保所有剩余数据都被处理
    batch_manager.finalize()

    return batch_manager.processed_count


def main():
    """主函数"""
    # 设置日志
    global logger
    logger = setup_logging()

    safe_log_info("开始获取搜狐新闻数据...")
    safe_log_info("=" * 60)

    # 加载配置
    config = load_config()

    # 获取数据库连接
    conn = get_db_connection(config)
    if not conn:
        safe_log_info("无法连接数据库，程序退出")
        return

    try:
        # 第一步：获取新闻列表
        safe_log_info("第一步：获取新闻列表")
        safe_log_info("=" * 40)
        news_list = fetch_news_list(config)

        if not news_list:
            safe_log_info("获取新闻列表失败，程序退出")
            return

        safe_log_info("=" * 60)
        safe_log_info("第二步：获取文章详情和评论并写入数据库")
        safe_log_info("=" * 40)

        # 第二步：获取文章详情和评论并写入数据库
        processed_count = update_articles_with_details(news_list, conn, config)

        safe_log_info("=" * 60)
        safe_log_info("所有操作完成！")
        safe_log_info(f"共处理 {processed_count} 篇新文章")

    except Exception as e:
        safe_log_info(f"程序执行过程中发生错误: {e}")
        import traceback
        safe_log_info(f"错误详情: {traceback.format_exc()}")
    finally:
        # 关闭数据库连接
        if conn:
            conn.close()
            safe_log_info("数据库连接已关闭")


if __name__ == "__main__":
    main()