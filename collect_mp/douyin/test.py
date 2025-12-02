import requests

def get_proxy():
    return requests.get("http://192.168.19.203:5010/get/").json()

def delete_proxy(proxy):
    requests.get("http://192.168.19.203:5010/delete/?proxy={}".format(proxy))

# your spider code

def getHtml():
    # ....
    retry_count = 5
    proxy = get_proxy().get("proxy")
    print (proxy)
    while retry_count > 0:
        try:
            html = requests.get('https://httpbin.org/ip', proxies={"http": f"http://{proxy}"})
            # 使用代理访问
            return html.status_code
        except Exception:
            retry_count -= 1
    # 删除代理池中代理
    #delete_proxy(proxy)
    return None


print (getHtml())