# -*- coding: utf-8 -*-
import time
import urllib.parse
import requests
import hashlib
import logging
import threading
import os

# 创建并配置日志文件
log_filename = "log.txt"

if not os.path.exists(os.path.dirname(log_filename)):
    os.makedirs(os.path.dirname(log_filename))

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s.%(msecs)03d %(levelname)s: %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S',
                    filename=log_filename,
                    filemode='a',
                    encoding="utf-8")

logger = logging.getLogger("ToutiaoCrawler")
logger.setLevel(logging.INFO)

def get_as_cp_args():
    zz = {}
    now = round(time.time())
    e = hex(int(now)).upper()[2:]  # 将时间转换成十六进制

    logger.info(f"e: {e}")
    i = hashlib.md5(str(now).encode("utf8")).hexdigest().upper()

    logger.info(f"i: {i}")
    if len(e) != 8:
        zz = {'as': "479BB4B7254C150",
              'cp': "7E0AC8874BB0985"}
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
        r = r + e[j+3] + a[j]
    zz = {
        'as': "A1" + s + e[-3:],
        'cp': e[0:3] + r + "E1"
    }
    logger.info("as和cp参数生成完成: %s", zz)
    return zz


def get_json():
    url = "https://www.toutiao.com/api/pc/feed/"
    headers = {
        "content-type": "application/x-www-form-urlencoded",
        "user-agent": "Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/74.0.3729.131 Safari/537.36"
    }
    params = {
        "category": "news_tech",
        "utm_source": "toutiao",
        "widen": "1",
        "max_behot_time": "1741861256",
        "max_behot_time_tmp": "1741861256",
        "tadrequire": "true",
        "as": get_as_cp_args().get("as"),
        "cp": get_as_cp_args().get("cp"),
        "keyword": "deepseek"
    }
    decode_url = url + "?" + urllib.parse.urlencode(params)
    logger.info(f"API 请求 URL: {decode_url}")

    try:
        resp = requests.get(url, headers=headers, params=params)
        logger.info("请求状态码: %s", resp.status_code)

        if resp.status_code == 200:
            logger.info("请求成功，响应为 JSON 格式")
            logger.info("JSON 回应内容: %s", resp.json())
            # 为了控制台输出，可以使用以下语句
            # print("JSON 回应内容: ", resp.json())
        else:
            logger.error("请求失败，状态码: %s", resp.status_code)
    except requests.RequestException as e:
        logger.error("请求出错: %s", e)


def search():
    url = "https://so.toutiao.com/search?dvpf=pc&source=trending_card&keyword=deepseek"

    payload = {}
    headers = {
        'Cookie': '_ga=GA1.1.1800388748.1741804974;tt_webid=7480995070985995810; _tea_utm_cache_4916=undefined;_S_DPR=1; _S_IPAD=0;s_v_web_id=verify_m86rv8xr_914gXw2I_W0V0_4cvH_B78Q_cKjh5dOSYmlZ; _S_WIN_WH=1920_945;notRedShot=1;__ac_nonce=067d27c0c00d46cca907c; __ac_signature=_02B4Z6wo00f01LP7kJgAAIDAhN9UxbhtXGSz25QAAEsxbb;__ac_nonce=067d28e5500cb6d27a881; ttwid=1%7Csu24OK5psSIkm0tdsNelv8kpgZ-b3wIcN8r9pZjAZVM%7C1741847301%7C17d11f6cfabcf0f5cb6a9f9ce34ea0a15afdee453c968b4eec7ef842d69a5187; tt_webid=7480995070985995810',  # 可自定义或者从配置读取
        'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
        'Content-Type': 'text/html; charset=utf-8',
        'Accept': '*/*',
        'Host': 'so.toutiao.com',
        'Connection': 'keep-alive'
    }

    try:
        response = requests.get(url, headers=headers, params=payload)
        logger.info("请求返回内容: %s", response.text)
    except requests.RequestException as e:
        logger.error("请求出错: %s", e)
