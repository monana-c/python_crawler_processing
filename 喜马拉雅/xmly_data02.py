#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/21 8:59
# @Author  : CUI liuliu
# @File    : xmly_data02.py
import requests
import time
import hashlib
import random
import json
from requests.packages.urllib3.exceptions import InsecureRequestWarning

# 忽略 HTTPS 证书验证警告
requests.packages.urllib3.disable_warnings(InsecureRequestWarning)


def get_sign(headers):
    serverTimeUrl = "https://www.ximalaya.com/revision/time"
    response = requests.get(serverTimeUrl, headers=headers, verify=False)
    serverTime = response.text  # 从服务器获取时间戳（字符串）

    nowTime = str(round(time.time() * 1000))  # 当前本地时间戳（毫秒）

    # 核心逻辑：构造 sign 参数
    sign = (
            str(hashlib.md5(f"himalaya-{serverTime}".encode()).hexdigest()) +
            f"({round(random.random() * 100)})" +
            serverTime +
            f"({round(random.random() * 100)})" +
            nowTime
    )

    # 加入 headers 中
    headers["xm-sign"] = sign
    return headers

def get_header():
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/75.0.3770.90 Safari/537.36"
    }
    headers = get_sign(headers)
    return headers

headers = get_header()
print(headers["xm-sign"])
