# -*- coding: utf-8 -*-
# @Time    : 2025/11/18 14:29
# @Author  : monana_cui
# @File    : 163_new0.2.py
# @Software: PyCharm
import requests


headers = {
    "sec-ch-ua-platform": "\"Windows\"",
    "Referer": "https://m.163.com/touch/news",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0"
}
url = "https://m.163.com/touch/reconstruct/article/list/BBM54PGAwangning/36-8.html"
response = requests.get(url, headers=headers)

print(response.text)
print(response)