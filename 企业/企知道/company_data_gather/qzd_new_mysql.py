#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/16 14:20
# @Author  : CUI liuliu and Guo xiaoguo
# @File    : qzd_test0.1.py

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
import hashlib  # 新增用于生成伪唯一码
from monitor import monitor

# 新增日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('qzd_new_mysql.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# 已爬完：北京、河南、湖北、天津、四川、青海

AREA = "青海"

DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'com_data',
    'charset': 'utf8mb4'
}

headers = {
    "cookie": "wz_uuid=X%2F7b7ff4c5ddd5f62b51f03af5caeef792; smidV2=20250528183204f12ca27db30bf933d84f6ac8ec2a158400cd357dcbd778930; _bl_uid=nnm4Xb2b7pFtmI20ky575I1dUUhw; Hm_lvt_8b5ea374777742fd73d0561bd1dfca6d=1748428326; HMACCOUNT=FE0FAE3CCD0560B6; sensorsdata2015jssdkchannel=%7B%22prop%22%3A%7B%22_sa_channel_landing_url%22%3A%22%22%7D%7D; Hm_lvt_9ea3e7293b7c088e0d2c88874b63e7dd=1748597111; HMACCOUNT=FE0FAE3CCD0560B6; Hm_lpvt_9ea3e7293b7c088e0d2c88874b63e7dd=1748597339; SSO_SESSION_ID=MDI0ZTJkMjAtZDExMy00NjAxLWI2N2ItYjE1M2Q2MDY5Mjk4; token=eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi5mRUVmYXU4WlJnVzctZE5RVzJ2aTd3Lnk0Y2hGQ2lLVXlibzFsdDZBeGk4ZGFGYXpJMmZkRDNEQ3NWWHBNU1ROQkUxcmlzSE1KMHZsdXV1dkF4d1dscnFuZ2puU3dMbzNiMnZxeHIxdTN5b0p5cURJZGF1akNIeWtCNXZMbVVLQ29RZXJjOUdxdmxRWmQ1ZXRQWDNQT2d6VzNucTlkOHMxMjg4OGRHQmdEVWFYMGR2NGx4R0NMUEVlYm9RdWJ4UmQ5ejFvTGJsanBwU0g3UHRFSGNpcWdIRGlBX2g1R2VhaG8yLXpoWjNXRHlZamh2cjBJaUJ4MjluSW9PelgyVTl0MXd2MEhfRGxGZVVJajN5VU5Yd2tQR3YudE1URGx3STlIWkd6dXlfYnAwY3QtUQ.pTDIKRdZu-wM_VIGI6bOfuVe6BHvoi6mJtCt8JOeWH9ht29L7oBk0bdWpIEiKQhAgXQaR8StLRKRoi2psOTe3w; sensorsdata2015jssdkcross=%7B%22distinct_id%22%3A%2265d8025ac6974934a8c40a800f3e0e34%22%2C%22first_id%22%3A%221971673004ff14-016d2473769fb5d-18525636-2073600-197167300503b92%22%2C%22props%22%3A%7B%22%24latest_traffic_source_type%22%3A%22%E7%9B%B4%E6%8E%A5%E6%B5%81%E9%87%8F%22%2C%22%24latest_search_keyword%22%3A%22%E6%9C%AA%E5%8F%96%E5%88%B0%E5%80%BC_%E7%9B%B4%E6%8E%A5%E6%89%93%E5%BC%80%22%2C%22%24latest_referrer%22%3A%22%22%7D%2C%22identities%22%3A%22eyIkaWRlbnRpdHlfY29va2llX2lkIjoiMTk3MTY3MzAwNGZmMTQtMDE2ZDI0NzM3NjlmYjVkLTE4NTI1NjM2LTIwNzM2MDAtMTk3MTY3MzAwNTAzYjkyIiwiJGlkZW50aXR5X2xvZ2luX2lkIjoiNjVkODAyNWFjNjk3NDkzNGE4YzQwYTgwMGYzZTBlMzQifQ%3D%3D%22%2C%22history_login_id%22%3A%7B%22name%22%3A%22%24identity_login_id%22%2C%22value%22%3A%2265d8025ac6974934a8c40a800f3e0e34%22%7D%2C%22%24device_id%22%3A%221971673004ff14-016d2473769fb5d-18525636-2073600-197167300503b92%22%7D; accessToken=eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi5mRUVmYXU4WlJnVzctZE5RVzJ2aTd3Lnk0Y2hGQ2lLVXlibzFsdDZBeGk4ZGFGYXpJMmZkRDNEQ3NWWHBNU1ROQkUxcmlzSE1KMHZsdXV1dkF4d1dscnFuZ2puU3dMbzNiMnZxeHIxdTN5b0p5cURJZGF1akNIeWtCNXZMbVVLQ29RZXJjOUdxdmxRWmQ1ZXRQWDNQT2d6VzNucTlkOHMxMjg4OGRHQmdEVWFYMGR2NGx4R0NMUEVlYm9RdWJ4UmQ5ejFvTGJsanBwU0g3UHRFSGNpcWdIRGlBX2g1R2VhaG8yLXpoWjNXRHlZamh2cjBJaUJ4MjluSW9PelgyVTl0MXd2MEhfRGxGZVVJajN5VU5Yd2tQR3YudE1URGx3STlIWkd6dXlfYnAwY3QtUQ.pTDIKRdZu-wM_VIGI6bOfuVe6BHvoi6mJtCt8JOeWH9ht29L7oBk0bdWpIEiKQhAgXQaR8StLRKRoi2psOTe3w; creditNo=%22%22; param_sign=HwTxNW; acw_tc=ac11000117489421335203323e005d1bc577c44a925a515c912eea86547f5d; x-web-ip=36.106.201.241, 119.23.123.161, 47.106.31.188, 100.121.99.221; .thumbcache_de0d870e3139ba2368b2e7ea8f11063c=LhSP/YYTmM1a99Dij62TdH6woE2v1+ek1Xj9cBkZoYvjcpz+TuzjrgIwC100ZhY77usTG75NZ+HK+/54ahHSng%3D%3D; Hm_lpvt_8b5ea374777742fd73d0561bd1dfca6d=1748942239",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.3 Safari/605.1.15"
}

# Global variable to cache table columns
TABLE_COLUMNS = []  # Initialized to an empty list, will be populated by init_table_columns()


def generate_pseudo_uid(enterprise_name, address):
    """生成伪唯一标识符（企业名+地址哈希）"""
    if not enterprise_name:
        enterprise_name = "unknown"
    if not address:
        address = "unknown"

    base_str = f"{enterprise_name}-{address}"
    return f"NA-{hashlib.md5(base_str.encode('utf-8')).hexdigest()[:10]}"


def parse_links(html_content):
    """解析列表页获取链接"""
    try:
        tree = etree.HTML(html_content)
        links = tree.xpath("//div[contains(@class,'img-box')]/a/@href")
        base_url = "https://qiye.qizhidao.com"
        # 使用 urljoin 自动处理相对/绝对路径
        return [urljoin(base_url, link) for link in links]
    except Exception as e:
        logger.error(f"解析列表页链接失败: {str(e)}", exc_info=True)
        return []


def get_db_connection():
    # 示例连接方式，请根据你的数据库设置调整
    import pymysql
    return pymysql.connect(
        host='192.168.10.70',
        user='root',
        password='zq828079',
        database='com_data',
        charset='utf8mb4'
    )


def parse_detail(html_content):
    """解析详情页数据"""
    tree = etree.HTML(html_content)
    data = {
        "id": str(uuid.uuid4()),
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
        "establishment_date": None,  # 修改为None而不是"N/A"
        "data_confidence_score": 0.0,
        "enterprise_activity_score": 0.0,
        "is_chain_brand": 0,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    # try:
    #     # 根据实际网页结构调整以下XPath
    #     data["province"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()[:3]
    # except:
    #     pass
    # 经营类型：企业或个体工商户
    # try:
    #     # 根据实际网页结构调整以下XPath
    #     data["business_type"] = tree.xpath("//span[contains(@class,'test')]//text()")[4].strip()
    # except:
    #     pass
    # 挂牌名
    try:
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
            data["registered_capital_w"] = \
            tree.xpath("//*[@id='businessInfo_num']/div[2]/div[3]/div[1]/div[2]/span/span//text()")[0].strip()[:-4]
            if data["registered_capital_w"] == '':
                data["registered_capital_w"] = 0
        except:
            pass
        # 实缴资金
        try:
            paid_in_capital = tree.xpath(
                "//*[@id='businessInfo_num']/div[2]/div[3]/div[2]/div[2]/span/span//text()"
            )
            if paid_in_capital:
                value_str = paid_in_capital[0].strip()[:-4]  # 去除单位
                # 安全类型转换
                data["paid_in_capital_w"] = int(float(value_str)) if value_str.replace('.', '', 1).isdigit() else 0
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
            tree.xpath("////*[@id='businessInfo_num']/div[2]/div[2]/div[3]/div[2]/span/span//text()")[0].strip()
            if data["establishment_date"] == "--":
                data["establishment_date"] = None
        except:
            pass
        # 区县地址
        # try:
        #     data["District County"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()[3:]
        # except:
        #     pass
        return data
    except Exception as e:
        logger.error(f"解析详情页失败: {str(e)}", exc_info=True)
        return None


def create_unique_index():
    """在数据库表中添加唯一索引（如果不存在）"""
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        # 检查索引是否存在
        check_index_sql = """
            SELECT 1
            FROM information_schema.statistics
            WHERE table_schema = %s
            AND table_name = 'enterprises'
            AND index_name = 'unified_social_credit_code'
        """
        cursor.execute(check_index_sql, (DB_CONFIG['database'],))
        exists = cursor.fetchone()

        if not exists:
            # Create the unique index
            create_index_sql = """
                CREATE UNIQUE INDEX unified_social_credit_code
                ON enterprises (unified_social_credit_code);
            """
            cursor.execute(create_index_sql)
            conn.commit()
            logger.info("✅ 唯一索引 'unified_social_credit_code' 创建成功")
        else:
            logger.info("⏩ 唯一索引 'unified_social_credit_code' 已存在，无需创建")
    except Error as e:
        logger.error(f"❌ 创建索引失败: {str(e)}", exc_info=True)
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def save_to_db(data):
    """保存数据到数据库（依赖唯一索引去重）"""
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()

        # Dynamic construction using global TABLE_COLUMNS
        columns = []
        values = []
        placeholders = []
        for col in TABLE_COLUMNS:
            val = data.get(col)  # Get value from data, default to None if not present

            # 特殊处理日期字段
            if col == "establishment_date" and val == "N/A":
                val = None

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
                f"✅ 保存成功 | 企业: {data.get('enterprise_name_clue', '未命名')} | 代码: {data.get('unified_social_credit_code')}")
            monitor.record_success()
        except mysql.connector.IntegrityError as e:
            if e.errno == errorcode.ER_DUP_ENTRY:
                logger.warning(
                    f"⏩ 跳过重复企业: {data.get('enterprise_name_gongshang')} | 统一代码: {data.get('unified_social_credit_code')}")
            else:
                logger.error(f"数据库完整性错误: {str(e)}", exc_info=True)
                monitor.record_error(f"数据库完整性错误: {str(e)}")
        except Error as e:
            logger.error(f"数据库操作异常: {str(e)}", exc_info=True)
            monitor.record_error(f"数据库错误: {str(e)}")
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def init_table_columns():
    """预加载数据库表字段信息"""
    conn = None
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        cursor = conn.cursor()
        cursor.execute("DESCRIBE enterprises")
        columns = [row[0] for row in cursor.fetchall()]
        logger.info(f"Loaded table columns: {columns}")
        return columns
    except Error as e:
        logger.error(f"❌ 加载表结构失败: {str(e)}", exc_info=True)
        return []
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()


def fetch_detail_page(link, max_retries=3, initial_delay=2):
    """带指数退避的详情页请求函数"""
    for attempt in range(max_retries):
        try:
            timeout = (10, 30)  # 连接10秒，读取30秒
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
    """
    获取列表页面，处理网络重试和验证码检测。
    成功时返回HTML内容，405返回“STOP_CRAWLING”，持续失败时返回None。
    """
    for captcha_try_num in range(
            captcha_max_attempts + 1):  # Allows initial attempt + captcha_max_attempts retries after wait
        for network_attempt in range(max_network_retries):
            try:
                logger.debug(
                    f"请求列表页 {url} (网络尝试 {network_attempt + 1}/{max_network_retries}, 验证码等待尝试 {captcha_try_num + 1}/{captcha_max_attempts + 1})")
                response = requests.get(url, headers=headers, timeout=30)
                response.raise_for_status()

                # Check for CAPTCHA content
                if "请点击与最大圆柱体颜色相同的物体" in response.text or "人机校验" in response.text:
                    if captcha_try_num < captcha_max_attempts:
                        logger.warning(
                            f"CAPTCHA detected for {url}! Waiting {captcha_wait_time} seconds before retrying this page.")
                        time.sleep(captcha_wait_time)
                        break  # Break from network_attempt loop to go to the next captcha_try_num
                    else:
                        logger.error(
                            f"❌ CAPTCHA persisted for {url} after {captcha_max_attempts} waits. Skipping this page.")
                        return None  # Failed to bypass CAPTCHA
                else:
                    return response.text  # Success! No CAPTCHA and no network error.

            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 405:
                    logger.info(f"⛔ HTTP 405 error for {url}, likely reached page limit. Terminating crawling.")
                    return "STOP_CRAWLING"
                logger.warning(f"HTTP错误请求列表页: {str(e)} (尝试 {network_attempt + 1}/{max_network_retries})")
            except Exception as e:
                logger.warning(f"请求列表页异常: {str(e)} (尝试 {network_attempt + 1}/{max_network_retries})")

            if network_attempt < max_network_retries - 1:
                delay = initial_network_delay * (5 ** network_attempt) + random.uniform(0, 1)
                logger.info(f"等待 {delay:.1f} 秒后重试网络请求...")
                time.sleep(delay)
        else:  # This 'else' block executes if the inner 'network_attempt' loop completes without a 'break'
            logger.error(f"❌ 列表页网络请求失败，已达最大重试次数: {url}. Skipping CAPTCHA retry for this page.")
            return None  # Persistent network failure

    return None  # Should ideally not be reached if logic is sound. This acts as a final safeguard.


def main():
    global TABLE_COLUMNS
    try:
        # Initialization
        TABLE_COLUMNS = init_table_columns()  # Populate global TABLE_COLUMNS
        create_unique_index()  # Create unique index

        for i in range(1, 501):
            url = f"https://qiye.qizhidao.com/lib/sc5902921f1f146fbb5c6761382a5824b1/page-{i}/"
            logger.info(f"\n▄▄▄▄▄ 开始处理第 {i} 页 ▄▄▄▄▄")

            # Initial random delay before attempting to fetch the page
            page_load_delay = 15 + random.random() * 50
            logger.debug(f"随机延迟 {page_load_delay:.1f} 秒 before page {i} request.")
            time.sleep(page_load_delay)

            # Use the new fetch_list_page function
            list_page_html = fetch_list_page(url)

            if list_page_html == "STOP_CRAWLING":
                logger.info("收到停止抓取信号（HTTP 405）。终止抓取。")
                break  # Exit the main loop if 405 is encountered
            if list_page_html is None:
                logger.error(f"跳过第 {i} 页，因为列表页获取失败或CAPTCHA未通过。")
                monitor.record_error(f"列表页 {i} 获取失败/CAPTCHA未通过")
                continue  # Skip to the next page

            # Process the successfully fetched list page
            try:
                links = parse_links(list_page_html)
                if not links:
                    logger.info(f"第 {i} 页未找到有效链接，可能已达末页或页面结构改变。")
                    # Consider breaking here if no links implies end of data, or continue if it might be an anomaly.
                    # For now, let's break, assuming empty links means end of relevant content.
                    break

                for link in links:
                    try:
                        logger.info(f"正在处理详情页: {link}")
                        time.sleep(10 + random.random() * 50)  # Random delay for detail page to avoid being blocked

                        # Fetch detail page with retries
                        html_content = fetch_detail_page(link)
                        if html_content is None:
                            logger.warning(f"无法获取详情页内容，跳过: {link}")
                            monitor.record_error(f"详情页 {link} 获取失败")
                            continue

                        detail_data = parse_detail(html_content)
                        if detail_data:
                            save_to_db(detail_data)
                            # Log saving is handled within save_to_db now
                        else:
                            logger.warning(f"详情页数据解析失败，跳过: {link}")
                            monitor.record_error(f"详情页 {link} 解析失败")

                    except Exception as e:
                        logger.error(f"处理详情页 {link} 失败: {str(e)}", exc_info=True)
                        monitor.record_error(f"处理详情页 {link} 异常: {str(e)}")
                        continue  # Continue to the next link
            except Exception as e:
                logger.error(f"响应处理失败 for page {i}: {str(e)}", exc_info=True)
                monitor.record_error(f"列表页 {i} 响应处理异常: {str(e)}")
                continue  # Continue to the next page
    except Exception as e:
        logger.error(f"主程序异常: {str(e)}", exc_info=True)
        monitor.record_error(f"主程序异常: {str(e)}")
    finally:
        # Generate final report
        monitor.final_report()


if __name__ == "__main__":
    main()