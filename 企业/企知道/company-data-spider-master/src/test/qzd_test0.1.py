#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/16 14:20
# @Author  : CUI liuliu
# @File    : qzd_test0.1.py

import requests
from lxml import etree
import time
import json
import uuid
from datetime import datetime
from urllib.parse import urljoin
import mysql.connector
from mysql.connector import Error,errorcode
import random

# 已爬完：北京、河北

AREA = "河北"
# # 全局变量缓存字段
# TABLE_COLUMNS = init_table_columns()

DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'company_information',
    'charset': 'utf8mb4'
}

headers = {
    "cookie":"x-web-ip=180.213.195.138,119.23.123.158,120.78.44.180,100.121.99.216; acw_tc=ac11000117482386213906262e007d1e9fd908d9d7c1ce508a476348dcf14d; creditNo=%22%22; Hm_lpvt_8b5ea374777742fd73d0561bd1dfca6d=1748238409; Hm_lvt_8b5ea374777742fd73d0561bd1dfca6d=1748220227; sensorsdata2015jssdkcross=%7B%22distinct_id%22%3A%224b9805c8e1b94594a3612c7dd3383a89%22%2C%22first_id%22%3A%22196fc7da72d2875-080f2b9d6480f28-3d62654b-2073600-196fc7da72e4739%22%2C%22props%22%3A%7B%22%24search_keyword_id%22%3A%221970a59b6fa263a05310a530400d7c3d62654b20736001970a59b6fb4fe4%22%2C%22%24search_keyword_id_type%22%3A%22baidu_other_keyword_id%22%2C%22%24search_keyword_id_hash%22%3A5139293159152155%2C%22%24latest_traffic_source_type%22%3A%22%E8%87%AA%E7%84%B6%E6%90%9C%E7%B4%A2%E6%B5%81%E9%87%8F%22%2C%22%24latest_referrer%22%3A%22https%3A%2F%2Fwww.baidu.com%2F%22%7D%2C%22identities%22%3A%22eyIkaWRlbnRpdHlfY29va2llX2lkIjoiMTk2ZmM3ZGE3MmQyODc1LTA4MGYyYjlkNjQ4MGYyOC0zZDYyNjU0Yi0yMDczNjAwLTE5NmZjN2RhNzJlNDczOSIsIiRpZGVudGl0eV9sb2dpbl9pZCI6IjRiOTgwNWM4ZTFiOTQ1OTRhMzYxMmM3ZGQzMzgzYTg5In0%3D%22%2C%22history_login_id%22%3A%7B%22name%22%3A%22%24identity_login_id%22%2C%22value%22%3A%224b9805c8e1b94594a3612c7dd3383a89%22%7D%2C%22%24device_id%22%3A%22196fc7da72d2875-080f2b9d6480f28-3d62654b-2073600-196fc7da72e4739%22%7D; .thumbcache_de0d870e3139ba2368b2e7ea8f11063c=HiFmp2MtuMUTsHfUyyezIH/VsmAEAiiZbuV54gRdoQCiR3u0HnQ899jbizev1ehdWDuehruS/RXm+D5aeJaZqg%3D%3D; accessToken=eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi5WUnF2RXZuc2pEdk5IN19ENU1ZczZBLnYyNEhXbG5jcENFRFJsc3c0Yno4a0dhMjg2c0JlNkdWa3VpSndzQWZIQTNETFVRSXN1a2tmVjhvdkFJVENycmNVb25SVWtTUjJmRDVJRko3YkVyTjV4SGtrYXZYbl8xdkNkQkVRZ3FZMmtxMk0zWnV4Y2o2bHRiOVRmd2d1Y2hKUHBaZWowSTNlM1A3QVRJcTNCUFBfN3laNGJDY3cwWGlmN1JmTWprdXB5YnJLRzdaalhkdUlnejZaUVo1b2RwNEttV2tDbExtdDhCRUtoR3JzU2ZRamcxWDVtSUJhVkhwRXpVeVlYd2VjU0VEMzF4aXZYbEFkUl9VekotMlE1MC0uaXRGNldibGd2N0lSVzVieGtRdU4yUQ.CwQI-P6I7XsXxJpGV6oWnh2od8jIuVnQ0sLnun_WoSkXoPliHu7Z0dJibKoEL_sdLjY4AOA_cI8Spg7tAXHwHw; param_sign=HdsQMy; token=eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi5WUnF2RXZuc2pEdk5IN19ENU1ZczZBLnYyNEhXbG5jcENFRFJsc3c0Yno4a0dhMjg2c0JlNkdWa3VpSndzQWZIQTNETFVRSXN1a2tmVjhvdkFJVENycmNVb25SVWtTUjJmRDVJRko3YkVyTjV4SGtrYXZYbl8xdkNkQkVRZ3FZMmtxMk0zWnV4Y2o2bHRiOVRmd2d1Y2hKUHBaZWowSTNlM1A3QVRJcTNCUFBfN3laNGJDY3cwWGlmN1JmTWprdXB5YnJLRzdaalhkdUlnejZaUVo1b2RwNEttV2tDbExtdDhCRUtoR3JzU2ZRamcxWDVtSUJhVkhwRXpVeVlYd2VjU0VEMzF4aXZYbEFkUl9VekotMlE1MC0uaXRGNldibGd2N0lSVzVieGtRdU4yUQ.CwQI-P6I7XsXxJpGV6oWnh2od8jIuVnQ0sLnun_WoSkXoPliHu7Z0dJibKoEL_sdLjY4AOA_cI8Spg7tAXHwHw; _g_t_=dcaa18fa311a8898357ee8079ffa24bc; ticket=eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi5WUnF2RXZuc2pEdk5IN19ENU1ZczZBLnYyNEhXbG5jcENFRFJsc3c0Yno4a0dhMjg2c0JlNkdWa3VpSndzQWZIQTNETFVRSXN1a2tmVjhvdkFJVENycmNVb25SVWtTUjJmRDVJRko3YkVyTjV4SGtrYXZYbl8xdkNkQkVRZ3FZMmtxMk0zWnV4Y2o2bHRiOVRmd2d1Y2hKUHBaZWowSTNlM1A3QVRJcTNCUFBfN3laNGJDY3cwWGlmN1JmTWprdXB5YnJLRzdaalhkdUlnejZaUVo1b2RwNEttV2tDbExtdDhCRUtoR3JzU2ZRamcxWDVtSUJhVkhwRXpVeVlYd2VjU0VEMzF4aXZYbEFkUl9VekotMlE1MC0uaXRGNldibGd2N0lSVzVieGtRdU4yUQ.CwQI-P6I7XsXxJpGV6oWnh2od8jIuVnQ0sLnun_WoSkXoPliHu7Z0dJibKoEL_sdLjY4AOA_cI8Spg7tAXHwHw; SSO_SESSION_ID=OGFhNWY1MTEtN2NlYy00OWI0LTk1ZTgtZjlmODg2OGJlOTky; Hm_lpvt_9ea3e7293b7c088e0d2c88874b63e7dd=1748238243; Hm_lvt_9ea3e7293b7c088e0d2c88874b63e7dd=1747992816; sensorsdata2015jssdkchannel=%7B%22prop%22%3A%7B%22_sa_channel_landing_url%22%3A%22%22%7D%7D; _bl_uid=skm4zbh44Iad496RmoLs7Fy8h4R6; smidV2=202505231733388f5dcb74d3ef23b3f259e835037a272d00d00835752a3d820; HMACCOUNT=2CAE070A32BECE95; wz_uuid=X/26d7ce129b53c38afb464ad9b466d397",
    "user-agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.3 Safari/605.1.15"
}


def parse_links(html_content):
    """解析列表页获取链接"""
    try:
        tree = etree.HTML(html_content)
        links = tree.xpath("//div[contains(@class,'img-box')]/a/@href")
        base_url = "https://qiye.qizhidao.com"
        # 使用 urljoin 自动处理相对/绝对路径
        return [urljoin(base_url, link) for link in links]
    except Exception as e:
        print(f"解析失败: {str(e)}")
        return []


def parse_detail(html_content):
    """解析详情页数据"""
    tree = etree.HTML(html_content)
    data = {
        "id": str(uuid.uuid4()),
        "area": AREA,
        "update_type":0,
        "update_desc": "N/A",
        "business_type": "N/A",
        "display_name": "N/A",
        "registered_name": "N/A",
        "standardized_address": "N/A",
        "province":"N/A",
        "city":"N/A",
        "street":"N/A",
        "community":"N/A",
        "road":"N/A",
        "house_number":"N/A",
        "building":"N/A",
        "unit":"N/A",
        "floor":"N/A",
        "room":"N/A",
        "address_desc":"N/A",
        "unified_credit_code": "N/A",
        "reg_address": "N/A",
        "business_status": "N/A",
        "employees Number": 0,
        "legal_person": "N/A",
        "reg_capital": "N/A",
        "paid_capital": 0,
        "industry_code": "N/A",
        "establish_date": "N/A",
        "confidence_rating":"N/A",
        "activity_level":"N/A",
        "chain_brand":"N/A",
        "merchant_industry":"N/A",
        "contact_phone":"N/A",
        "is_street_front":0,
        "adjacent_road":"N/A",
        "longitude":0,
        "latitude":0,
        "creat_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        # "update_time":"",
        "district": "N/A",
        "District County": "N/A"
    }
    try:
        # 根据实际网页结构调整以下XPath
        data["province"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()[:3]
    except:
        pass
    # 经营类型：企业或个体工商户
    try:
        # 根据实际网页结构调整以下XPath
        data["business_type"] = tree.xpath("//span[contains(@class,'test')]//text()")[4].strip()
    except:
        pass
    # 挂牌名
    try:
        data["display_name"] = tree.xpath("//div[contains(@class,'name')]//text()")[2].strip()
    except:
        pass
    # 经营地址
    try:
        data["standardized_address"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()
    except:
        pass
    # 注册名称
    try:
        data["registered_name"] = tree.xpath("//div[contains(@class,'name')]//text()")[2].strip()
    except:
        pass
    # 统一社会信用代码
    try:
        data["unified_credit_code"] = tree.xpath("//span[contains(@class,'text-num')]//text()")[0].strip()
    except:
        pass
    # 注册地址
    try:
        data["reg_address"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()
    except:
        pass
    # 经营状态
    try:
        data["business_status"] = tree.xpath("////*[@id='businessInfo_num']/div[2]/div[2]/div[2]/div[2]/span/span//text()")[0].strip()
    except:
        pass
    # 员工规模
    try:
        data["employees Number"] = tree.xpath("////*[@id='businessInfo_num']/div[2]/div[6]/div[2]/div[2]/span/span[1]//text()")[0].strip()
    except:
        pass
    # 法定代表人
    try:
        data["legal_person"] = tree.xpath("//a[contains(@class,'companyName linkTextCommon underline')]//text()")[0].strip()
    except:
        pass
    # 注册资金
    try:
        data["reg_capital"] = tree.xpath("//*[@id='businessInfo_num']/div[2]/div[3]/div[1]/div[2]/span/span//text()")[0].strip()[:-4]
        if data["reg_capital"] == '':
            data['reg_capital'] = 0
    except:
        pass
    # 实缴资金
    try:
        data["paid_capital"] = tree.xpath("////*[@id='businessInfo_num']/div[2]/div[3]/div[2]/div[2]/span/span//text()")[0].strip()[:-4]
        if data["paid_capital"] == '':
            data["paid_capital"] = 0
    except:
        pass
    # 所属行业
    try:
        data["industry_code"] = tree.xpath("////*[@id='businessInfo_num']/div[2]/div[6]/div[1]/div[2]/span/span//text()")[0].strip()
    except:
        pass
    # 成立日期
    try:
        data["establish_date"] = tree.xpath("////*[@id='businessInfo_num']/div[2]/div[2]/div[3]/div[2]/span/span//text()")[0].strip()
        if data["establish_date"] == "--":
            data["establish_date"] = None
    except:
        pass
    # 区县地址
    try:
        data["District County"] = tree.xpath("//div[contains(@class,'filter-source')]//text()")[0].strip()[3:]
    except:
        pass
    return data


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
            AND table_name = 'enterprise_merchant_info' 
            AND index_name = 'idx_unified_credit_code'
        """
        cursor.execute(check_index_sql, (DB_CONFIG['database'],))
        exists = cursor.fetchone()

        if not exists:
            # 创建唯一索引
            create_index_sql = """
                ALTER TABLE enterprise_merchant_info 
                ADD UNIQUE INDEX idx_unified_credit_code (unified_credit_code)
            """
            cursor.execute(create_index_sql)
            conn.commit()
            print("✅ 唯一索引创建成功")
        else:
            print("⏩ 唯一索引已存在，无需创建")

    except Error as e:
        if e.errno == errorcode.ER_DUP_KEYNAME:
            print("⏩ 索引已存在")
        else:
            print(f"❌ 创建索引失败: {str(e)}")
        conn.rollback() if conn else None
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

        # 动态构建插入语句（使用缓存字段）
        columns = []
        values = []
        for col in TABLE_COLUMNS:  # 需提前缓存字段（见步骤3）
            val = data.get(col, None)
            columns.append(f"`{col}`")
            values.append(val)

        insert_sql = f"""
            INSERT INTO enterprise_merchant_info 
            ({', '.join(columns)})
            VALUES ({', '.join(['%s'] * len(values))})
        """
        try:
            cursor.execute(insert_sql, values)
            conn.commit()
            print(f"✅ 保存成功 | 企业: {data.get('display_name', '未命名')}")
        except mysql.connector.IntegrityError as e:
            # 捕获唯一键冲突错误（错误码 1062）
            if e.errno == errorcode.ER_DUP_ENTRY:
                print(f"⏩ 跳过重复企业 | 统一社会信用代码: {data.get('unified_credit_code')}")
            else:
                raise e
        except Error as e:
            print(f"数据库操作异常: {str(e)}")
            conn.rollback()
    except Exception as e:
        print(f"系统异常: {str(e)}")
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
        cursor.execute("DESCRIBE enterprise_merchant_info")
        columns = [row[0] for row in cursor.fetchall()]
        return columns
    except Error as e:
        print(f"加载表结构失败: {str(e)}")
        return []
    finally:
        if conn and conn.is_connected():
            cursor.close()
            conn.close()

def save_to_file(data):
    """追加数据到txt文件"""
    with open("output.txt", "a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")

def fetch_detail_page(link, max_retries=3, initial_delay=2):
    """手动实现带重试的详情页请求函数"""
    for attempt in range(max_retries):
        try:
            # 发送请求（连接超时5秒，读取超时20秒）
            detail_resp = requests.get(link, headers=headers, timeout=(5, 20))
            detail_resp.raise_for_status()  # 检查HTTP状态码（如404/500等）
            return detail_resp.text  # 请求成功，返回页面内容

        except Exception as e:  # 捕获请求异常（如超时、连接错误等）
            if attempt < max_retries - 1:  # 非最后一次尝试
                delay = initial_delay * (3 ** attempt)  # 指数退避（可选）
                print(f"请求失败（第 {attempt + 1} 次）: {str(e)}，{delay} 秒后重试...")
                time.sleep(delay)  # 等待后重试
            else:
                raise e  # 最后一次尝试失败，抛出异常

    return None  # 所有重试均失败（理论上不会执行到这里）

# 修改后的main函数（部分）
def main():
    # 初始化操作
    create_unique_index()  # 创建唯一索引
    global TABLE_COLUMNS
    TABLE_COLUMNS = init_table_columns()  # 预加载字段

    for i in range(239, 2000):  # 调整最大页数
        url = f"https://qiye.qizhidao.com/lib/a00b00c00d00e00f00g04h00i00k00/sca6aec391ce92c1bec76fd77473a1b7ae/page-{i}/"
        print(f"\n正在处理第 {i} 页")
        time.sleep(10 + random.random() * 45)  # 随机延迟10-45秒

        # 列表页请求重试逻辑
        max_retries = 3
        success = False
        response = None

        for attempt in range(max_retries):
            try:
                print(f"请求列表页（尝试 {attempt + 1}/{max_retries}）")
                response = requests.get(url, headers=headers, timeout=15)
                response.raise_for_status()
                success = True
                break  # 请求成功则跳出重试循环
            except requests.exceptions.HTTPError as e:
                if e.response.status_code == 405:
                    print(f"⛔ 第 {i} 页访问被拒绝，可能已达分页上限")
                    break  # 特殊状态码直接终止流程
                else:
                    print(f"HTTP错误: {str(e)}")
            except Exception as e:
                print(f"请求异常: {str(e)}")

            # 失败时执行指数退避等待
            if attempt < max_retries - 1:
                delay = (2 ** attempt) + random.random()
                print(f"{delay:.1f}秒后重试...")
                time.sleep(delay)

        # 检查请求最终状态
        if not success:
            print(f"❌ 列表页请求失败（已达最大重试次数），跳过第 {i} 页")
            continue
        if response is None:
            continue

        # 处理响应内容
        try:
            links = parse_links(response.text)
            if not links:
                print("未找到有效链接，可能已达末页")
                break

            for link in links:
                try:
                    print(f"\n正在处理: {link}")
                    time.sleep(10 + random.random() * 25)  # 随机延迟避免被封

                    # 调用带重试的请求函数（最多重试3次，初始延迟1秒）
                    html_content = fetch_detail_page(link, max_retries=3, initial_delay=2)
                    detail_data = parse_detail(html_content)
                    detail_data["link"] = link

                    save_to_file(detail_data)
                    save_to_db(detail_data)
                    print(f"✅ 已保存: {detail_data['display_name']}")

                except Exception as e:
                    print(f"详情页处理失败（最终重试后）: {link} - {str(e)}")
                    continue

        except Exception as e:
            print(f"响应处理失败: {str(e)}")
            continue



if __name__ == "__main__":
    main()