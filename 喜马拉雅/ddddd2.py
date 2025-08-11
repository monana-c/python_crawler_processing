#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/20 18:22
# @Author  : CUI liuliu
# @File    : ddddd2.py
import requests
import execjs

pageNum = input("请输入您要查询第几页:")
url = "https://www.ximalaya.com/revision/metadata/v2/channel/albums?pageNum={}&pageSize=50&sort=1&metadata=&groupId=11".format(pageNum)

file_object = open("解密.js", mode="r", encoding="utf-8")
exec_code = file_object.read()

exec_js = execjs.compile(exec_code)
xm_sign = exec_js.call("getSign")

resp = requests.get(url, headers={"Xm-Sign": xm_sign, "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"})
print(resp.text)

