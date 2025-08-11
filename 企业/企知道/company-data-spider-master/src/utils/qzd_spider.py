#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/6/5 16:22
# @Author  : CUI liuliu
# @File    : qzd_spider.py


# !/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/16 14:20
# @Author  : CUI liuliu and Guo xiaoguo
# @File    : qzd_new_mysql.py
import os
import signal  # For signal handling
import sys  # For sys.exit in signal handler

import requests
from lxml import etree
import time
import json
import uuid
from datetime import datetime
from urllib.parse import urljoin
import mysql.connector
from mysql.connector import Error, errorcode
import random
import logging
import hashlib
# Updated monitor import
from monitor import CrawlMonitor, register_monitor_instance, handle_shutdown as monitor_handle_shutdown

# Global monitor instance, initialized in main()
monitor_instance = None

# --- Logging Configuration ---
# Determine the directory of the current script
script_dir = os.path.dirname(os.path.abspath(__file__))
# Assume logs directory is two levels up (e.g., project_root/run/logs)
# Adjust this path according to your project structure
log_dir_path = os.path.join(script_dir, '..', '..', 'run', 'logs')
# Or, if logs should be relative to this script's directory:
# log_dir_path = os.path.join(script_dir, 'logs')

os.makedirs(log_dir_path, exist_ok=True)
log_file_path = os.path.join(log_dir_path, 'qzd_new_mysql.log')

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file_path, encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

DB_CONFIG = {
    'user': 'root',
    'host': '192.168.10.70',
    'password': "zq828079",
    'database': 'com_data',
    'charset': 'utf8mb4'
}

headers = {
    "cookie": "sensorsdata2015jssdkchannel=%7B%22prop%22%3A%7B%22_sa_channel_landing_url%22%3A%22%22%7D%7D; wz_uuid=X/4968d8beb6567497d5733417d1e96455; smidV2=202505261553225dd1b9226a380ae92c971a4545b7d33700b2f243c0e2fd190; _bl_uid=Rymg0bbh4kys9mjRR5dndIe081hX; sensorsdata2015jssdkcross=%7B%22distinct_id%22%3A%2265d8025ac6974934a8c40a800f3e0e34%22%2C%22first_id%22%3A%221970b945ec52c56-079b5b17ab28868-26011f51-1327104-1970b945ec62dc2%22%2C%22props%22%3A%7B%22%24latest_traffic_source_type%22%3A%22%E8%87%AA%E7%84%B6%E6%90%9C%E7%B4%A2%E6%B5%81%E9%87%8F%22%2C%22%24latest_referrer%22%3A%22https%3A%2F%2Fwww.baidu.com%2Fs%22%2C%22%24latest_search_keyword%22%3A%22%E4%BC%81%E7%9F%A5%E9%81%93%22%7D%2C%22identities%22%3A%22eyIkaWRlbnRpdHlfY29va2llX2lkIjoiMTk3MGI5NDVlYzUyYzU2LTA3OWI1YjE3YWIyODg2OC0yNjAxMWY1MS0xMzI3MTA0LTE5NzBiOTQ1ZWM2MmRjMiIsIiRpZGVudGl0eV9sb2dpbl9pZCI6IjY1ZDgwMjVhYzY5NzQ5MzRhOGM0MGE4MDBmM2UwZTM0In0%3D%22%2C%22history_login_id%22%3A%7B%22name%22%3A%22%24identity_login_id%22%2C%22value%22%3A%2265d8025ac6974934a8c40a800f3e0e34%22%7D%2C%22%24device_id%22%3A%221970b945ec52c56-079b5b17ab28868-26011f51-1327104-1970b945ec62dc2%22%7D; accessToken=; token=; Hm_lvt_9ea3e7293b7c088e0d2c88874b63e7dd=1748245964,1748326355,1748513885,1748936996; Hm_lpvt_9ea3e7293b7c088e0d2c88874b63e7dd=1748936996; HMACCOUNT=F081145A8779E44B; Hm_lvt_8b5ea374777742fd73d0561bd1dfca6d=1748315210,1748423929,1748914651,1748936997; acw_tc=ac11000117490938573704235e007ec0ac5b2706331d08884596476eccc6c2; x-web-ip=180.213.200.131, 119.23.123.188, 47.106.31.190, 100.121.108.28; .thumbcache_de0d870e3139ba2368b2e7ea8f11063c=j3VK3v1TxbLLxyERNtLZjSAgaHfg7LIALEAsq+o3/0T6ZxE8sXyUptPwOVI5lB/HnEfcUAMpWxNEuUwlHH+4ug%3D%3D; Hm_lpvt_8b5ea374777742fd73d0561bd1dfca6d=1749095067",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.3 Safari/605.1.15"
}

TABLE_COLUMNS = []


def generate_pseudo_uid(enterprise_name, address):
    if not enterprise_name:
        enterprise_name = "unknown"
    if not address:
        address = "unknown"
    base_str = f"{enterprise_name}-{address}"
    return f"NA-{hashlib.md5(base_str.encode('utf-8')).hexdigest()[:10]}"


def parse_links(html_content):
    try:
        tree = etree.HTML(html_content)
        links = tree.xpath("//div[contains(@class,'img-box')]/a/@href")
        base_url = "https://qiye.qizhidao.com"
        return [urljoin(base_url, link) for link in links]
    except Exception as e:
        logger.error(f"解析列表页链接失败: {str(e)}", exc_info=True)
        return []


def get_db_connection():
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as e:
        logger.error(f"数据库连接失败 (get_db_connection): {e}")
        raise


def parse_detail(html_content, province=None, city=None):
    """解析详情页数据"""
    tree = etree.HTML(html_content)
    data = {
        "id": str(uuid.uuid4()),
        "province": province,  # Added province
        "city": city,  # Added city
        "enterprise_name_clue": "N/A",
        "enterprise_name_gongshang": "N/A",
        "unified_social_credit_code": "N/A",
        "business_license_address": "N/A",
        "business_status_gongshang": "N/A",
        "employee_scale": 0,
        "legal_representative_name": "N/A",
        "registered_capital_w": 0,
        "paid_in_capital_w": 0,
        "industry_national_std_4": "N/A",
        "establishment_date": None,
        "data_confidence_score": 0.0,
        "enterprise_activity_score": 0.0,
        "is_chain_brand": 0,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    # 挂牌名
    try:
        data["enterprise_name_clue"] = tree.xpath("//h1[contains(@class,'companyName')]//text()")[0].strip()
    except:
        pass
    # 经营地址
    try:
        data["standardized_address"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()
    except:
        pass
    # 注册名称
    try:
        data["enterprise_name_gongshang"] = tree.xpath("//h1[contains(@class,'companyName')]//text()")[0].strip()
    except:
        pass
    # 统一社会信用代码
    try:
        data["unified_social_credit_code"] = tree.xpath("//span[contains(@class,'text-num')]//text()")[0].strip()
    except:
        pass
    # 注册地址
    try:
        data["business_license_address"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()
    except:
        pass
    # 经营状态
    try:
        data["business_status_gongshang"] = tree.xpath(
            "//*[@id='__layout']/div/div[2]/div[2]/div/div[1]/div[1]/div[1]/div[1]/div[2]/div[2]/div/span[1]/span/span//text()")[
            0].strip()
    except:
        pass
    # 员工规模
    try:
        employee_scale = tree.xpath("//*[@id='businessInfo_num']/div[2]/div[6]/div[2]/div[2]/span/span[1]//text()")[
            0].strip()
        data["employee_scale"] = int(employee_scale) if employee_scale.isdigit() else 0
    except:
        data["employee_scale"] = 0
    # 法定代表人
    try:
        data["legal_representative_name"] = \
            tree.xpath("//a[contains(@class,'companyName linkTextCommon underline')]//text()")[0].strip()
    except:
        pass
    # 注册资金
    try:
        reg_capital_str = tree.xpath("//*[@id='businessInfo_num']/div[2]/div[3]/div[1]/div[2]/span/span//text()")[
            0].strip()
        import re
        match = re.search(r'(\d+\.?\d*)', reg_capital_str)
        if match:
            data["registered_capital_w"] = float(match.group(1))
        else:
            data["registered_capital_w"] = 0
        if reg_capital_str == '':
            data["registered_capital_w"] = 0
    except:
        data["registered_capital_w"] = 0
        pass
    # 实缴资金
    try:
        paid_in_capital = tree.xpath(
            "//*[@id='businessInfo_num']/div[2]/div[3]/div[2]/div[2]/span/span//text()"
        )
        if paid_in_capital:
            value_str = paid_in_capital[0].strip()
            import re
            match = re.search(r'(\d+\.?\d*)', value_str)
            if match:
                data["paid_in_capital_w"] = float(match.group(1))
            else:
                data["paid_in_capital_w"] = 0
        else:
            data["paid_in_capital_w"] = 0
    except Exception as e:
        logger.error(f"解析实缴资金异常: {str(e)}")
        data["paid_in_capital_w"] = 0
    # 所属行业
    try:
        industry_1 = tree.xpath(
            "//*[@id='__layout']/div/div[2]/div[2]/div/div[1]/div[1]/div[1]/div[3]/div[1]/div[3]/div[1]/div/div/div[2]/span[1]//text()")[
            0].strip()
        industry_2 = tree.xpath(
            "//*[@id='__layout']/div/div[2]/div[2]/div/div[1]/div[1]/div[1]/div[3]/div[1]/div[3]/div[1]/div/div/div[2]/span[3]//text()")[
            0].strip()
        data["industry_national_std_4"] = industry_1 + "-" + industry_2
    except:
        pass
    # 成立日期
    try:
        data["establishment_date"] = \
            tree.xpath("//*[@id='businessInfo_num']/div[2]/div[2]/div[3]/div[2]/span/span//text()")[0].strip()
        if data["establishment_date"] == "--" or not data["establishment_date"]:
            data["establishment_date"] = None
    except:
        data["establishment_date"] = None
        pass

    return data


def create_unique_index():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        check_index_sql = """
            SELECT 1
            FROM information_schema.statistics
            WHERE table_schema = %s
            AND table_name = 'enterprises'
            AND index_name = 'idx_unified_social_credit_code'
        """
        cursor.execute(check_index_sql, (DB_CONFIG['database'],))
        exists = cursor.fetchone()

        if not exists:
            create_index_sql = """
                CREATE UNIQUE INDEX idx_unified_social_credit_code
                ON enterprises (unified_social_credit_code);
            """
            cursor.execute(create_index_sql)
            conn.commit()
            logger.info("✅ 唯一索引 'idx_unified_social_credit_code' 创建成功")
        else:
            logger.info("⏩ 唯一索引 'idx_unified_social_credit_code' 已存在，无需创建")
    except Error as e:
        logger.error(f"❌ 创建索引失败: {str(e)}", exc_info=True)
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def save_to_db(data):
    conn = None
    global monitor_instance
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        columns = []
        values = []
        placeholders = []
        for col in TABLE_COLUMNS:
            val = data.get(col)
            if col == "establishment_date" and val == "N/A":
                val = None
            if col in ["employee_scale", "registered_capital_w", "paid_in_capital_w"] and isinstance(val, str):
                try:
                    val = float(val) if '.' in val else int(val)
                except ValueError:
                    logger.warning(f"字段 {col} 值 '{val}' 无法转换为数字，将设为0/None")
                    val = 0

            columns.append(f"`{col}`")
            values.append(val)
            placeholders.append("%s")

        insert_sql = f"""
            INSERT INTO enterprises
            ({', '.join(columns)})
            VALUES ({', '.join(placeholders)})
        """
        try:
            cursor.execute(insert_sql, values)
            conn.commit()
            logger.info(
                f"✅ 保存成功 | 省份: {data.get('province', 'N/A')} | 企业: {data.get('enterprise_name_clue', '未命名')} | 代码: {data.get('unified_social_credit_code')}")
            if monitor_instance:
                monitor_instance.record_success()
        except mysql.connector.IntegrityError as e:
            if e.errno == errorcode.ER_DUP_ENTRY:
                logger.warning(
                    f"⏩ 跳过重复企业: {data.get('enterprise_name_gongshang')} | 统一代码: {data.get('unified_social_credit_code')}")
            else:
                logger.error(f"数据库完整性错误: {str(e)} | 数据: {data}", exc_info=True)
                if monitor_instance:
                    monitor_instance.record_error(f"数据库完整性错误: {str(e)}")
        except Error as e:
            logger.error(f"数据库操作异常: {str(e)} | 数据: {data}", exc_info=True)
            if monitor_instance:
                monitor_instance.record_error(f"数据库错误: {str(e)}")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def init_table_columns():
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DESCRIBE enterprises")
        columns = [row[0] for row in cursor.fetchall()]
        logger.info(f"加载的表字段: {columns}")
        if 'province' not in columns:
            logger.warning("数据库表 'enterprises' 中缺少 'province' 字段，请添加。")
        if 'city' not in columns:
            logger.warning("数据库表 'enterprises' 中缺少 'city' 字段，请添加。")
        return columns
    except Error as e:
        logger.error(f"❌ 加载表结构失败: {str(e)}", exc_info=True)
        return []
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def fetch_detail_page(link, max_retries=3, initial_delay=2):
    for attempt in range(max_retries):
        try:
            timeout = (10, 30)
            logger.debug(f"尝试请求详情页 {link} (第{attempt + 1}次)")
            detail_resp = requests.get(link, headers=headers, timeout=timeout)
            detail_resp.raise_for_status()
            return detail_resp.text
        except Exception as e:
            logger.warning(f"请求详情页失败（第{attempt + 1}/{max_retries}次）: {link} - {str(e)}")
            if attempt < max_retries - 1:
                delay = initial_delay * (5 ** attempt) + random.uniform(0, 1)
                logger.info(f"等待 {delay:.1f} 秒后重试详情页请求...")
                time.sleep(delay)
            else:
                logger.error(f"❌ 请求详情页失败已达最大重试次数: {link}")
    return None


def fetch_list_page(url, max_network_retries=3, initial_network_delay=5,
                    captcha_wait_time=180, captcha_max_attempts=2):
    for captcha_try_num in range(captcha_max_attempts + 1):
        for network_attempt in range(max_network_retries):
            try:
                logger.debug(
                    f"请求列表页 {url} (网络尝试 {network_attempt + 1}/{max_network_retries}, 验证码等待尝试 {captcha_try_num + 1}/{captcha_max_attempts + 1})")
                response = requests.get(url, headers=headers, timeout=30)
                response.raise_for_status()
                if "请点击与最大圆柱体颜色相同的物体" in response.text or "人机校验" in response.text:
                    if captcha_try_num < captcha_max_attempts:
                        logger.warning(
                            f"CAPTCHA detected for {url}! Waiting {captcha_wait_time} seconds before retrying this page.")
                        time.sleep(captcha_wait_time)
                        break
                    else:
                        logger.error(
                            f"❌ CAPTCHA persisted for {url} after {captcha_max_attempts} waits. Skipping this page.")
                        return None
                else:
                    return response.text
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 405:
                    logger.info(
                        f"⛔ HTTP 405 error for {url}, likely reached page limit. Terminating crawling for this region.")
                    return "STOP_CRAWLING"
                logger.warning(f"HTTP错误请求列表页: {str(e)} (尝试 {network_attempt + 1}/{max_network_retries})")
            except Exception as e:
                logger.warning(f"请求列表页异常: {str(e)} (尝试 {network_attempt + 1}/{max_network_retries})")

            if network_attempt < max_network_retries - 1:
                delay = initial_network_delay * (5 ** network_attempt) + random.uniform(0, 1)
                logger.info(f"等待 {delay:.1f} 秒后重试网络请求...")
                time.sleep(delay)
        else:  # Inner loop (network_attempt) completed without returning
            logger.error(f"❌ 列表页网络请求失败，已达最大重试次数: {url}. Skipping CAPTCHA retry for this page.")
            return None  # Failed all network retries for current CAPTCHA attempt
    return None  # Failed all CAPTCHA attempts


def crawl_region(province_name, city_name, base_url_pattern, start_page=1, max_pages=20):
    global monitor_instance
    logger.info(f"\n⭐⭐⭐⭐⭐ 开始抓取区域: {province_name} {city_name if city_name else ''} ⭐⭐⭐⭐⭐")

    consecutive_empty_pages = 0  # 连续跳过页计数器

    for i in range(start_page, start_page + max_pages):
        url = base_url_pattern.replace('{page}', str(i))
        logger.info(f"\n▄▄▄▄▄ 开始处理 {province_name} {city_name if city_name else ''} 第 {i} 页 ▄▄▄▄▄")
        logger.info(f"URL: {url}")

        page_load_delay = 15 + random.random() * 50
        logger.debug(f"随机延迟 {page_load_delay:.1f} 秒 before page {i} request for {province_name}.")
        time.sleep(page_load_delay)

        list_page_html = fetch_list_page(url)

        if list_page_html == "STOP_CRAWLING":
            logger.info(
                f"收到停止抓取信号（HTTP 405）for {province_name} {city_name if city_name else ''}。终止当前区域抓取。")
            break
        if list_page_html is None:
            logger.error(
                f"跳过 {province_name} {city_name if city_name else ''} 第 {i} 页，因为列表页获取失败或CAPTCHA未通过。")
            consecutive_empty_pages += 1  # 增加连续跳过计数
            if consecutive_empty_pages >= 3:
                logger.info(f"已连续跳过 {consecutive_empty_pages} 页，提前终止当前区域抓取。")
                return "SKIPPED"  # 返回跳过状态
            if monitor_instance:
                monitor_instance.record_error(f"列表页 {province_name} 页 {i} 获取失败/CAPTCHA未通过")
            continue
        else:
            consecutive_empty_pages = 0  # 重置计数器

        try:
            links = parse_links(list_page_html)
            if not links:
                logger.info(
                    f"{province_name} {city_name if city_name else ''} 第 {i} 页未找到有效链接，可能已达末页或页面结构改变。")
                consecutive_empty_pages += 1  # 增加连续跳过计数
                if consecutive_empty_pages >= 3:
                    logger.info(f"已连续跳过 {consecutive_empty_pages} 页，提前终止当前区域抓取。")
                    return "SKIPPED"  # 返回跳过状态
                continue
            else:
                consecutive_empty_pages = 0  # 重置计数器

            for link in links:
                try:
                    logger.info(f"正在处理详情页: {link} (来自 {province_name} {city_name if city_name else ''})")
                    time.sleep(10 + random.random() * 50)

                    html_content = fetch_detail_page(link)
                    if html_content is None:
                        logger.warning(f"无法获取详情页内容，跳过: {link}")
                        if monitor_instance:
                            monitor_instance.record_error(f"详情页 {link} 获取失败")
                        continue

                    detail_data = parse_detail(html_content, province=province_name, city=city_name)
                    if detail_data:
                        # Ensure province and city are in detail_data before saving
                        if 'province' not in detail_data:
                            detail_data['province'] = province_name
                        if city_name and 'city' not in detail_data:  # Add city only if city_name is provided
                            detail_data['city'] = city_name
                        save_to_db(detail_data)
                    else:
                        logger.warning(f"详情页数据解析失败，跳过: {link}")
                        if monitor_instance:
                            monitor_instance.record_error(f"详情页 {link} 解析失败")

                except Exception as e:
                    logger.error(f"处理详情页 {link} 失败: {str(e)}", exc_info=True)
                    if monitor_instance:
                        monitor_instance.record_error(f"处理详情页 {link} 异常: {str(e)}")
                    continue
        except Exception as e:
            logger.error(f"{province_name} {city_name if city_name else ''} 列表页 {i} 响应处理失败: {str(e)}",
                         exc_info=True)
            if monitor_instance:
                monitor_instance.record_error(f"列表页 {province_name} 页 {i} 响应处理异常: {str(e)}")
            continue
    logger.info(f"区域 {province_name} {city_name if city_name else ''} 抓取完成或达到页数上限。")
    return "COMPLETED"  # 返回完成状态


def main():
    global TABLE_COLUMNS
    global monitor_instance

    province_name = "湖北"

    # 1. Initialize Monitor System
    monitor_instance = CrawlMonitor()
    register_monitor_instance(monitor_instance)

    # 2. Register signal handlers
    def qzd_shutdown_handler(signum, frame):
        logger.info(f"🛑 qzd_new_mysql.py 收到信号 {signum}，准备退出...")
        if monitor_instance and not monitor_instance.final_report_called:
            monitor_instance.final_report()
        sys.exit(0)

    signal.signal(signal.SIGINT, qzd_shutdown_handler)
    signal.signal(signal.SIGTERM, qzd_shutdown_handler)

    try:
        TABLE_COLUMNS = init_table_columns()
        if not TABLE_COLUMNS:
            logger.error("无法加载表结构，程序退出。")
            if monitor_instance:
                monitor_instance.record_error("无法加载表结构，启动失败")
            return

        create_unique_index()

        # 连接数据库获取数据
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        # 查询省份数据
        cursor.execute("SELECT city, link_id FROM province_data WHERE province = %s", (province_name,))
        cities_data = cursor.fetchall()

        if not cities_data:
            logger.error(f"在province_data表中未找到省份 '{province_name}' 的数据")
            return

        # 查询filters
        cursor.execute("SELECT filters FROM qzd_filter")
        filters_data = cursor.fetchall()

        if not filters_data:
            logger.error("在qzd_filter表中未找到任何filters")
            return

        cursor.close()
        conn.close()

        logger.info(f"找到 {len(cities_data)} 个城市和 {len(filters_data)} 个filters")

        # 遍历所有城市和filter组合
        consecutive_skipped_filters = 0  # 连续跳过过滤器计数器

        for city_data in cities_data[1:]:
            city = city_data['city']
            link_id = city_data['link_id']

            consecutive_skipped_filters = 0  # 重置城市切换时的计数器

            for filter_data in filters_data[1:]:
                filter_value = filter_data['filters']

                # 构造基础URL模式
                base_url_pattern = f"https://qiye.qizhidao.com/lib/{filter_value}/{link_id}/page-{{page}}/"
                logger.info(f"准备抓取: 省份={province_name}, 城市={city}, filter={filter_value}, link_id={link_id}")

                try:
                    result = crawl_region(province_name, city, base_url_pattern, start_page=1, max_pages=20)

                    if result == "SKIPPED":
                        consecutive_skipped_filters += 1
                        logger.warning(f"⚠️ 当前过滤器已被跳过，连续跳过的过滤器数量: {consecutive_skipped_filters}")

                        # 检查是否需要跳过当前城市
                        if consecutive_skipped_filters >= 3:
                            logger.warning(f"⚠️ 已连续跳过 {consecutive_skipped_filters} 个过滤器，跳过当前城市: {city}")
                            break  # 跳出过滤器循环，进入下一个城市
                    else:
                        consecutive_skipped_filters = 0  # 重置计数器

                except Exception as e:
                    logger.error(f"抓取过程中发生未处理异常: {str(e)}", exc_info=True)
                    if monitor_instance:
                        monitor_instance.record_error(f"抓取任务异常: {str(e)}")
                    consecutive_skipped_filters += 1  # 异常情况也计入跳过

    except Exception as e:
        logger.error(f"主程序未捕获异常: {str(e)}", exc_info=True)
        if monitor_instance:
            monitor_instance.record_error(f"主程序未捕获异常: {str(e)}")
    finally:
        if monitor_instance and not monitor_instance.final_report_called:
            logger.info("qzd_new_mysql.py 主程序执行 finally块，调用 monitor.final_report()")
            monitor_instance.final_report()
        logger.info("qzd_new_mysql.py 主程序结束。")


if __name__ == "__main__":
    main()