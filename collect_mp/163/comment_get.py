# -*- coding: utf-8 -*-
# @Time    : 2025/11/19 16:01
# @Author  : monana_cui
# @File    : comment_get.py
# @Software: PyCharm
import requests


headers = {
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Connection": "keep-alive",
    "Referer": "https://m.163.com/",
    "Sec-Fetch-Dest": "script",
    "Sec-Fetch-Mode": "no-cors",
    "Sec-Fetch-Site": "same-site",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "sec-ch-ua": "\\Chromium;v=\\142, \\Google",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\\Windows"
}
cookies = {
    "P_INFO": "13752493025|1762829540|0|mail163|00&99|null&null&null#tij&null#10#0#0|&0||13752493025",
    "_ntes_origin_from": "",
    "_ntes_nuid": "bcf67e62ecbbebf31cc620c1ab0b41b7"
}
url = "https://comment.api.163.com/api/v1/products/a2869674571f77b5a0867c3d71db5856/threads/FDOLQF1E050835RB/comments/newList"
params = {
    "offset": "2000",
    "limit": "10",
    "headLimit": "3",
    "tailLimit": "2",
    "ibc": "newswap",
    "showLevelThreshold": "5",
    "callback": "callback_1763539207759"
}
response = requests.get(url, headers=headers, cookies=cookies, params=params)

print(response.text)
print(response)