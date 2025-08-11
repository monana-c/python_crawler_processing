#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/19 15:17
# @Author  : CUI liuliu
# @File    : xmlay.py
import requests
import json

url = "https://mobile.ximalaya.com/mobile-category/v1/search"

headers = {
    "Cookie": "1&_device=android&6da276ff-a99e-34c3-bcf1-fdd4fd82cf0c&9.3.33;channel=and-f6;impl=com.ximalaya.ting.android;osversion=28;fp=009317657x2122q22664v0500g00000220020000000000002000000000000;device_model=PJH110;XUM=ANt1z0P8;XIM=;c-oper=%E4%B8%AD%E5%9B%BD%E7%A7%BB%E5%8A%A8;net-mode=WIFI;res=720%2C1280;AID=NzM0ZjhlZDFmMzZhODk3NA==;manufacturer=OPPO;XD=M/m2VA+hlZJHfbgfG1y+0NmIvkfetO8vvs0MxvcDfwwbGYxsbdysXzB970uQv4WeuYKtKu7xkTCcM7q0kCa0HVR4CWrOkqX9XAt1WqKPfAh50NiLp0RjZRV0Inogi1qlfbFZhiiE4PYP5QM+K7sxCA==;umid=aicd605c8c87b7603cdecdd2f54d5b4243;xm_grade=1;specialModeStatus=0;",
    "Cookie2": "$version=1",
    "Accept": "*/*",
    "User-Agent": "ting_9.3.33(PJH110,Android28)",
    "Content-Type": "application/json; charset=utf-8",
    "Host": "mobile.ximalaya.com",
    "Connection": "Keep-Alive",
    "Accept-Encoding": "gzip"
}

payload = {
    "paidType":0,
    "sortType":4,
    "finishedType":0,
    "pageId":1,
    "categoryId":1005,
    "tags":[[{"metaId":11596,"title":"11596:全球资讯"}]]
           }

response = requests.post(url, headers=headers, data=json.dumps(payload))

# 自动解压 gzip，无需你手动处理
print(response.status_code)
print(response.json())
