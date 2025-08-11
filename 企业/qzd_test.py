#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/16 14:20
# @Author  : CUI liuliu
# @File    : qzd_test.py

import requests
import mysql.connector
from lxml import etree


headers = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7^",
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6^",
    "priority": "u=0, i^",
    "sec-ch-ua": "^\\^Chromium^^;v=^\\^136^^, ^\\^Microsoft",
    "sec-ch-ua-mobile": "?0^",
    "sec-ch-ua-platform": "^\\^Windows^^^",
    "sec-fetch-dest": "document^",
    "sec-fetch-mode": "navigate^",
    "sec-fetch-site": "none^",
    "sec-fetch-user": "?1^",
    "upgrade-insecure-requests": "1^",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36 Edg/136.0.0.0^"
}
cookies = {
    "smidV2": "20250516140453e9e195aecace64acc19b0b2225d59378007d889f889474840",
    "sajssdk_2015_cross_new_user": "1",
    "sensorsdata2015jssdkchannel": "^%^7B^%^22prop^%^22^%^3A^%^7B^%^22_sa_channel_landing_url^%^22^%^3A^%^22^%^22^%^7D^%^7D",
    "_bl_uid": "g3mI6aejqgOeeh9U94apdXIfF7py",
    "wz_uuid": "X/832d86f977e3d631da437c2071d143e7",
    "Hm_lvt_8b5ea374777742fd73d0561bd1dfca6d": "1747375495",
    "HMACCOUNT": "729E70C6BD6ECEC7",
    "acw_tc": "b0ffbbad174737549682010403481b5ecf226ef09097b5ea5f5ccf7222fb92",
    "sensorsdata2015jssdkcross": "^%^7B^%^22distinct_id^%^22^%^3A^%^22196d7b21297240d-0596169d767bc04-4c657b58-1327104-196d7b212982f90^%^22^%^2C^%^22first_id^%^22^%^3A^%^22^%^22^%^2C^%^22props^%^22^%^3A^%^7B^%^22^%^24latest_traffic_source_type^%^22^%^3A^%^22^%^E7^%^9B^%^B4^%^E6^%^8E^%^A5^%^E6^%^B5^%^81^%^E9^%^87^%^8F^%^22^%^2C^%^22^%^24latest_search_keyword^%^22^%^3A^%^22^%^E6^%^9C^%^AA^%^E5^%^8F^%^96^%^E5^%^88^%^B0^%^E5^%^80^%^BC_^%^E7^%^9B^%^B4^%^E6^%^8E^%^A5^%^E6^%^89^%^93^%^E5^%^BC^%^80^%^22^%^2C^%^22^%^24latest_referrer^%^22^%^3A^%^22^%^22^%^7D^%^2C^%^22identities^%^22^%^3A^%^22eyIkaWRlbnRpdHlfY29va2llX2lkIjoiMTk2ZDdiMjEyOTcyNDBkLTA1OTYxNjlkNzY3YmMwNC00YzY1N2I1OC0xMzI3MTA0LTE5NmQ3YjIxMjk4MmY5MCJ9^%^22^%^2C^%^22history_login_id^%^22^%^3A^%^7B^%^22name^%^22^%^3A^%^22^%^22^%^2C^%^22value^%^22^%^3A^%^22^%^22^%^7D^%^2C^%^22^%^24device_id^%^22^%^3A^%^22196d7b21297240d-0596169d767bc04-4c657b58-1327104-196d7b212982f90^%^22^%^7D",
    "TDC_itoken": "1138204986^%^3A1747376071",
    "ticket": "eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi52TmJXVnZyeFRpc2RPQmRoVm1abVlnLl9ycUJaZ1Z6VDZmWHNvdEZkY3dXZUIxdWhKMkx4c0hfU0xaSHpySHVmVWpNdm5yeEYtb2JsMGxrX1YtUHJXTDdDckxISjAyNWhpN01QNVZRYzY0VHlFX21UQmFXUkZSR0pYTk9qQ2t2ZkZiY1o4X0xfNUcyd1NUNXlkd0kwNGNNR2tMdzJHcjdRUnQ2S3VjVjctbkZnLTMwOFFETGJ1LXlJUGFXVHh3MXZVMXZXa25aQk5xcWZMTlZvaVRJT3lOdnRkSldoNVF3aDJodUhCOTF1c2NWNE03Yl9idWQ1djlmRnJEN0xtSHhKWkJac3U2Y1J4d0t4d3oyYW9RX3U2MmQuTTBMMEZIYmQ0RzJDUHBBOWFvRk9IUQ.I9xJDDwGSkAbXU3JaennD8jweNSa1lT83rgu9uQVLnvAHl2jIaiLQbU3ggRp-1n56OXAk1BL2xSdHPzEdLzFmA",
    "_g_t_": "c2e0c9353da06c28fabeaae92021ed7a",
    "SSO_SESSION_ID": "NTQ0ZDhiNzMtMTM2My00NDU2LTlhODEtZDU5N2YzYzU0MmVl",
    "token": "eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi52TmJXVnZyeFRpc2RPQmRoVm1abVlnLl9ycUJaZ1Z6VDZmWHNvdEZkY3dXZUIxdWhKMkx4c0hfU0xaSHpySHVmVWpNdm5yeEYtb2JsMGxrX1YtUHJXTDdDckxISjAyNWhpN01QNVZRYzY0VHlFX21UQmFXUkZSR0pYTk9qQ2t2ZkZiY1o4X0xfNUcyd1NUNXlkd0kwNGNNR2tMdzJHcjdRUnQ2S3VjVjctbkZnLTMwOFFETGJ1LXlJUGFXVHh3MXZVMXZXa25aQk5xcWZMTlZvaVRJT3lOdnRkSldoNVF3aDJodUhCOTF1c2NWNE03Yl9idWQ1djlmRnJEN0xtSHhKWkJac3U2Y1J4d0t4d3oyYW9RX3U2MmQuTTBMMEZIYmQ0RzJDUHBBOWFvRk9IUQ.I9xJDDwGSkAbXU3JaennD8jweNSa1lT83rgu9uQVLnvAHl2jIaiLQbU3ggRp-1n56OXAk1BL2xSdHPzEdLzFmA",
    "accessToken": "eyJhbGciOiJIUzUxMiJ9.ZXlKNmFYQWlPaUpFUlVZaUxDSmhiR2NpT2lKa2FYSWlMQ0psYm1NaU9pSkJNVEk0UTBKRExVaFRNalUySW4wLi52TmJXVnZyeFRpc2RPQmRoVm1abVlnLl9ycUJaZ1Z6VDZmWHNvdEZkY3dXZUIxdWhKMkx4c0hfU0xaSHpySHVmVWpNdm5yeEYtb2JsMGxrX1YtUHJXTDdDckxISjAyNWhpN01QNVZRYzY0VHlFX21UQmFXUkZSR0pYTk9qQ2t2ZkZiY1o4X0xfNUcyd1NUNXlkd0kwNGNNR2tMdzJHcjdRUnQ2S3VjVjctbkZnLTMwOFFETGJ1LXlJUGFXVHh3MXZVMXZXa25aQk5xcWZMTlZvaVRJT3lOdnRkSldoNVF3aDJodUhCOTF1c2NWNE03Yl9idWQ1djlmRnJEN0xtSHhKWkJac3U2Y1J4d0t4d3oyYW9RX3U2MmQuTTBMMEZIYmQ0RzJDUHBBOWFvRk9IUQ.I9xJDDwGSkAbXU3JaennD8jweNSa1lT83rgu9uQVLnvAHl2jIaiLQbU3ggRp-1n56OXAk1BL2xSdHPzEdLzFmA",
    "creditNo": "^%^22^%^22",
    "x-web-ip": "36.106.207.204, 47.121.110.158, 47.106.31.163, 100.121.99.171",
    ".thumbcache_de0d870e3139ba2368b2e7ea8f11063c": "csRM7Q1iqQb06sLLxQkRiSCSKFZcYwGR/TXwT4vyvv74bxz56s/9DeTEKO77oC8byyvVEU24b2BC5pma4sxV4w^%^3D^%^3D",
    "Hm_lpvt_8b5ea374777742fd73d0561bd1dfca6d": "1747376211^"
}

# 数据库配置
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "root123456",
    "database": "crawler_data",
    "charset": "utf8mb4"
}

# 自定义区域值
AREA = "广东"

# 创建数据表SQL
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS qzd_data (
    id INT AUTO_INCREMENT PRIMARY KEY,
    area VARCHAR(50) NOT NULL,
    company VARCHAR(255) DEFAULT NULL,
    link VARCHAR(500) NOT NULL UNIQUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def create_connection():
    """创建数据库连接"""
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except mysql.connector.Error as err:
        print(f"数据库连接失败: {err}")
        return None


def insert_data(conn, data):
    """批量插入数据"""
    insert_sql = """
   INSERT IGNORE INTO qzd_data (area, company, link)
    VALUES (%s, %s, %s)
    """
    try:
        with conn.cursor() as cursor:
            cursor.executemany(insert_sql, data)
            conn.commit()
            print(f"成功插入 {cursor.rowcount} 条数据")
        return True
    except mysql.connector.Error as err:
        print(f"数据库操作失败: {err}")
        conn.rollback()
        return False


def parse_links(html_content):
    """解析页面获取链接"""
    try:
        tree = etree.HTML(html_content)
        links = tree.xpath("//*[@id='searchCompanyPage-listBox']/div/div[2]/div[1]/div[1]/div/div/span[1]/h2/a/@href")

        return [("https://qiye.qizhidao.com" + link) for link in links]
    except Exception as e:
        print(f"解析失败: {str(e)}")
        return []


def main():
    for i in range(100,200):
        url = f"https://qiye.qizhidao.com/lib/sc574fbf54a3dce4b0590d925199d86d9f/page-{i}/"

        try:
            response = requests.get(url, headers=headers, cookies=cookies)
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            print(f"请求失败: {e}")
            return

        # 解析链接
        links = parse_links(response.text)
        if not links:
            print("未找到有效链接")
            return

        # 准备插入数据
        data = [(AREA, None, link) for link in links]

        # 数据库操作
        conn = create_connection()
        if conn:
            try:
                # 创建表
                with conn.cursor() as cursor:
                    cursor.execute(CREATE_TABLE_SQL)
                    conn.commit()

                # 插入数据
                if insert_data(conn, data):
                    print("数据写入完成")
            finally:
                conn.close()
        else:
            print("数据库连接失败")


if __name__ == "__main__":
    main()