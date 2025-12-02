# -*- coding: utf-8 -*-
# @Time    : 2025/11/28 9:10
# @Author  : monana_cui
# @File    : search_res.py
# @Software: PyCharm
import requests
import json


headers = {
    "accept": "application/json, text/plain, */*",
    "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
    "content-type": "application/json;charset=UTF-8",
    "origin": "https://www.xiaohongshu.com",
    "priority": "u=1, i",
    "referer": "https://www.xiaohongshu.com/",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Microsoft Edge\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-site",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0",
    "x-b3-traceid": "2e5eccda075caf58",
    "x-s": "XYS_2UQhPsHCH0c1Pjh9HjIj2erjwjQhyoPTqBPT49pjHjIj2eHjwjQgynEDJ74AHjIj2ePjwjQTJdPIPAZlg98yGLTl2gplJLrIaf8fL0Y1LjR9pM+MqaRNaLMawepn+A4x2bSx4FDUy0bd+FDF8oQOynbC89YDqD+NLgSIpnzMadkiGFRYa/bOyBpMzBrA8Lk+/pmgwrh7ndW94MzTcS8H+Lkn4rYyPSGEa/zDy74B4MmmPrkHaMY/+AYpzpql+aT+c9EIqMQCLDkcpnbLP9IM8LT/Jfznnfl0yLLIaSQQyAmOarGROaHVHdWFH0ijJ9Qx8n+FHdF=",
    "x-s-common": "2UQAPsHC+aIjqArjwjHjNsQhPsHCH0rjNsQhPaHCH0c1Pjh9HjIj2eHjwjQgynEDJ74AHjIj2ePjwjQhyoPTqBPT49pjHjIj2ecjwjHFN0W9N0ZjNsQh+aHCH0rE+AZIPnrAP/HEyfMDwoZMG9Ei4o+Mq0r92e4F2fRF4BP7+0S64ecM+/ZIPeZA+eWIPADjNsQh+jHCHjHVHdW7H0ijHjIj2eWjwjQQPAYUaBzdq9k6qB4Q4fpA8b878FSet9RQzLlTcSiM8/+n4MYP8F8LagY/P9Ql4FpUzfpS2BcI8nT1GFbC/L88JdbFyrSiafp/JDMra7pFLDDAa7+8J7QgabmFz7Qjp0mcwp4fanD68p40+fp8qgzELLbILrDA+9p3JpH9LLI3+LSk+d+DJfpSL98lnLYl49IUqgcMc0mrcDShtMmozBD6qM8FyFSh8o+h4g4U+obFyLSi4nbQz/+SPFlnPrDApSzQcA4SPopFJeQmzBMA/o8Szb+NqM+c4ApQzg8Ayp8FaDRl4AYs4g4fLomD8pzBpFRQ2ezLanSM+Skc47Qc4gcMag8VGLlj87PAqgzhagYSqAbn4FYQy7pTanTQ2npx87+8NM4L89L78p+l4BL6ze4AzB+IygmS8Bp8qDzFaLP98Lzn4AQQzLEAL7bFJBEVL7pwyS8Fag868nTl4e+0n04ApfuF8FSbL7SQyrpotASrpLS92dDFa/YOanS0+Mkc4FbQ4fS9+Bu6qFzP8oP9Lo4naLP78p+D+7+DPbHFaLp9qA+QzFMFpd4panSDqA+AN7+hnDESyp8FGf+p8np8pd4iag8LGnrI+fpD4g4p8AS6q98l49RQ2BlFagYyL9RM4FRdpd4Iq7HFyBppN9L9/o8Szbm7zDS987PlqfRAPLzyyLSk+7+xGfRAP94UzDSbPBLALoz9anSjLDRl4FROqgziagYSq7Yc4A4QyrbSpSmFyrSiN7+8qgz/z7b72nMc4FzQ4DS3a/+Q4ezYzMPFnaRSygpFyDSkJgQQzLRALM8F2DQ6//YIqFbAnnkz8rSkzFHULozwqMm7nrS98o+gqgzMqLSmqM8B+dPlzfYwaLptqM8f/9LAqgzI/b87qLS94fpfpd4panSt8nTAqDlQPA4SzeSN8p4n4bQQPA4A2op7p/zSLLEQzLW3agG7q7Y++fph+78AnLz6qM+c4okQyFIlaLpnLFll494QPMmragYt8/+V+BSoLURSPb87JDSkq0YC4g4QJpkS8nz+8Bp8LozIJSmFPDSk//SQyBW3Jgp7GMmc4BQQ2biRHjIj2eDjw0cI+AGlP0GEPaIj2erIH0iINsQhP/rjwjQ1J7QTGnIjKc==",
    "x-t": "1764292102705",
    "x-xray-traceid": "cd6400850ba6f7f937522c9a919bf591"
}
cookies = {
    "abRequestId": "98d96f2b-9757-575a-bb0d-176732dbd498",
    "xsecappid": "xhs-pc-web",
    "a1": "197001a3129jmd8p5cnhtsur16x7tzottc769ot4550000348039",
    "webId": "a0c8dc663300547e6a4f6a68b57650ad",
    "webBuild": "4.86.0",
    "gid": "yj0DjDiW0W92yjW88y0qySl9JjV6fYU2SIx9W42M7FyKCK28W9ul9j888q4Y8qj8YW02Sqi4",
    "acw_tc": "0a0b12ca17642915444882883e2e2fb2ae889d7e6c1b09bb37d97906180ade",
    "web_session": "0400698dee759b30d44d95bb1d3b4b171df550",
    "websectiga": "a9bdcaed0af874f3a1431e94fbea410e8f738542fbb02df1e8e30c29ef3d91ac",
    "sec_poison_id": "195d8895-8111-4f58-9c57-e9e579e3c197",
    "loadts": "1764292016718",
    "unread": "{%22ub%22:%2269270728000000001e00ecbc%22%2C%22ue%22:%2269284b88000000001f007d5b%22%2C%22uc%22:29}"
}
url = "https://edith.xiaohongshu.com/api/sns/web/v1/search/notes"
data = {
    "keyword": "打底衫推荐内搭",
    "page": 1,
    "page_size": 20,
    "search_id": "2fnbzk7frpqoand5ct6ur",
    "sort": "general",
    "note_type": 0,
    "ext_flags": [],
    "geo": "",
    "image_formats": [
        "jpg",
        "webp",
        "avif"
    ]
}
data = json.dumps(data, separators=(',', ':'))
response = requests.post(url, headers=headers, cookies=cookies, data=data)
print(response.status_code)
print(response.text)
print(response)