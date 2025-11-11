# -*- coding: utf-8 -*-
import urllib.parse
import requests



import hashlib

def get_as_cp_args():
    zz ={}
    now = round(time.time())
    #print (time.time())
    #print (now)  # 获取计算机时间
    e = hex(int(now)).upper()[2:]  # hex()转换一个整数对象为十六进制的字符串表示
    print (f"e:{e}")
    #print (e)
    i = hashlib.md5(str(int(now)).encode("utf8")).hexdigest().upper() # hashlib.md5().hexdigest

    print (f"i:{i}")
    if len(e)!=8:
        zz = {'as': "479BB4B7254C150",
            'cp': "7E0AC8874BB0985"}
        return zz
    n=i[:5]
    print(f"n:{n}")
    a=i[-5:]
    print(f"a:{a}")
    r = ""
    s = ""
    for i in range(5):
        s = s+n[i]+e[i]
    for j in range(5):
        r = r+e[j+3]+a[j]
    zz = {
            'as': "A1" + s + e[-3:],
            'cp': e[0:3] + r + "E1"
        }
    return zz


def get_json():
    url = "https://www.toutiao.com/api/pc/feed/"
    headers = {
        "content-type": "application/x-www-form-urlencoded",
        "user-agent": "Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/74.0.3729.131 Safari/537.36"
        #"referer": "https://www.toutiao.com/ch/news_tech/",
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
        "keyword":"deepseek"
    }
    decode_url = url + "?" + urllib.parse.urlencode(params)
    params["_signature"] = "_02B4Z6wo00f01SXL1cAAAIDC2jQqPKkN8vUl6dFAAC6j6a"
    resp = requests.get(url, headers=headers, params=params)
    print (resp.url)
    print(resp.json())

def test_search():
    url = "https://so.toutiao.com/search?dvpf=pc&source=trending_card&keyword=deepseek"

    payload = {}
    headers = {
        'Cookie': '_ga=GA1.1.1800388748.1741804974;tt_webid=7480995070985995810; _tea_utm_cache_4916=undefined;_S_DPR=1; _S_IPAD=0;s_v_web_id=verify_m86rv8xr_914gXw2I_W0V0_4cvH_B78Q_cKjh5dOSYmlZ; _S_WIN_WH=1920_945;notRedShot=1;__ac_nonce=067d27c0c00d46cca907c; __ac_signature=_02B4Z6wo00f01LP7kJgAAIDAhN9UxbhtXGSz25QAAEsxbb;__ac_referer=https://www.toutiao.com/; __ac_nonce=067d28e5500cb6d27a881; ttwid=1%7Csu24OK5psSIkm0tdsNelv8kpgZ-b3wIcN8r9pZjAZVM%7C1741847301%7C17d11f6cfabcf0f5cb6a9f9ce34ea0a15afdee453c968b4eec7ef842d69a5187; tt_webid=7480995070985995810',
        'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
        'Content-Type': 'text/html; charset=utf-8',
        'Accept': '*/*',
        'Host': 'so.toutiao.com',
        'Connection': 'keep-alive'
    }

    response = requests.request("GET", url, headers=headers, data=payload)

    print(response.text)

if __name__ == '__main__':
    get_json()
    test_search()