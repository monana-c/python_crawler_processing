import requests
from lxml import html

headers = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "zh-CN,zh;q=0.9",
    "priority": "u=0, i",
    "referer": "https://s.weibo.com/weibo?q=%E7%9F%B3%E6%B2%B9&Refer=topic_weibo",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "same-origin",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
}
cookies = {
    "SCF": "AuVu5TlhPX7b49JjargeHq5slHee1bSXTrVDK1gSlZJhNuNoB5RKqj5jeh1Z2TmgnnWZChIxgF8GGD3X1-hEeAY.",
    "SUB": "_2A25EEVyoDeRhGeBP6FUU9CvJwjqIHXVnb9BgrDV8PUNbmtAYLXHdkW1NRXcsty-mq-7iH0hDCMwqetSfZqp4Fk-p",
    "SUBP": "0033WrSXqPxfM725Ws9jqgMF55529P9D9WWcBJr1hKk8SEBW6rrlMfoP5JpX5KzhUgL.Foqpe0MfSh-f1Kq2dJLoIEBLxK-LBoMLB-zLxK-L1KeLBK.LxKqLB-qL12zLxK-L1-2L1-qt",
    "ALF": "02_1765587448",
    "_s_tentry": "weibo.com",
    "Apache": "4083878466652.7427.1762997459879",
    "SINAGLOBAL": "4083878466652.7427.1762997459879",
    "ULV": "1762997459882:1:1:1:4083878466652.7427.1762997459879:"
}
url = "https://s.weibo.com/weibo"
params = {
    "q": "石油",
    "Refer": "topic_weibo",
    "page": "3"
}
response = requests.get(url, headers=headers, cookies=cookies, params=params)

# 解析HTML内容
tree = html.fromstring(response.content)

# 使用XPath提取所有mid值
mid_values = tree.xpath('//*[@id="pl_feedlist_index"]/div/div/@mid')

# 打印所有mid值
print("提取到的mid值:")
for mid in mid_values:
    print(mid)

# 打印提取到的mid数量
print(f"\n总共提取到 {len(mid_values)} 个mid值")