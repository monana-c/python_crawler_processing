# -*- coding: utf-8 -*-
# @Time    : 2025/11/14 13:52
# @Author  : monana_cui
# @File    : toutiao_search0.2.py
# @Software: PyCharm
# -*- coding: utf-8 -*-
import requests
import urllib.parse
import re
import json
import time
import logging
import os
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed

# 设置日志
log_file = 'log/third_search.log'
if not os.path.exists(os.path.dirname(log_file)):
    os.makedirs(os.path.dirname(log_file))

logging.basicConfig(
    filename=log_file,
    filemode='a',
    format='%(asctime)s [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    level=logging.INFO
)

logger = logging.getLogger("third_search")

# 从 curl 命令中提取的URL和请求头
base_url = "https://so.toutiao.com/search"
article_base_url = "https://www.toutiao.com/article/"
comments_url = "https://www.toutiao.com/article/v4/tab_comments/"
fans_url = "https://www.toutiao.com/api/pc/user/fans_stat"

headers = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Connection": "keep-alive",
    "Referer": "https://so.toutiao.com/search",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "same-origin",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "sec-ch-ua": "\"Chromium\";v=\"142\", \"Google Chrome\";v=\"142\", \"Not_A Brand\";v=\"99\"",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "\"Windows\"",
    "Accept": "application/json, text/plain, */*",
    "Priority": "u=1, i"
}

cookies = {
    "tt_webid": "7571749742822000179",
    "_ga": "GA1.1.78469867.1762935375",
    "_tea_utm_cache_4916": "undefined",
    "_S_DPR": "1",
    "_S_IPAD": "0",
    "s_v_web_id": "verify_mhvq8n14_OwRAbdNM_i4Qi_4SYF_8B8F_HZ1QnJxAon0g",
    "ttwid": "1%7Cb7EQe_clrwVJwkrMht-DbqsjgIJhDjYey3l8yFrqQCY%7C1763019636%7Ce8ab219f1be9db10ce4bd4537b4f96583bd1e4d14bd218f31dcd302037e5247d",
    "_S_WIN_WH": "892_911",
    "__ac_nonce": "06915984700bab458dd84",
    "__ac_signature": "_02B4Z6wo00f01hl1hoQAAIDBlN0.DPJ3GpYZVYIAAO9Xd1",
    "__ac_referer": "https://so.toutiao.com/search"
}


def get_as_cp_args():
    zz = {}
    now = round(time.time())
    e = hex(int(now)).upper()[2:]  # 将时间转换成十六进制

    logger.info(f"e: {e}")
    i = hashlib.md5(str(now).encode("utf8")).hexdigest().upper()

    logger.info(f"i: {i}")
    if len(e) != 8:
        zz = {'as': "479BB4B7254C150", 'cp': "7E0AC8874BB0985"}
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
        r = r + e[j + 3] + a[j]
    zz = {
        'as': "A1" + s + e[-3:],
        'cp': e[0:3] + r + "E1"
    }
    logger.info("as和cp参数生成完成: %s", zz)
    return zz


def extract_and_clean_links(html_content):
    """使用 XPath 提取所有 href，清洗并提取对应数字"""
    try:
        from lxml import html
        tree = html.fromstring(html_content)
        hrefs = tree.xpath('//div[@class="result-content"]//div/div/div/div/div/div/a/@href')

        cleaned_third_ids = []
        for href in hrefs:
            url_match = re.search(r"url=([^&]+)", href)
            if url_match:
                url_cleaned = url_match.group(1)
                decoded_url = urllib.parse.unquote(url_cleaned)
                last_slash = decoded_url.rfind("/")
                third_id = decoded_url[:last_slash] if last_slash != -1 else decoded_url
                digits = re.sub(r"[^0-9]", "", third_id)
                cleaned_third_ids.append(digits)

        return cleaned_third_ids

    except Exception as e:
        logger.error(f"解析HTML或提取失败：{e}")
        return []


def extract_article_content(article_url, item_id):
    """从文章页面提取指定XPath的文本内容"""
    try:
        logger.info(f"[third_search] 请求文章页面: {article_url}")
        response = requests.get(article_url, headers=headers, cookies=cookies)
        logger.info(f"[third_search] 文章页面响应状态码: {response.status_code}")

        if response.status_code == 200:
            from lxml import html
            tree = html.fromstring(response.text)

            # 提取标题
            title_element = tree.xpath('//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/h1')
            title = title_element[0].text_content().strip() if title_element else "未找到标题"

            # 提取点赞数
            like_element = tree.xpath('//*[@id="root"]/div[2]/div[1]/div/div[2]/div/div[1]')
            like_count = like_element[0].text_content().strip() if like_element else "未找到点赞数"

            # 提取发布日期
            publishedtime_element = tree.xpath('//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[1]/span[1]')
            publishedtime = publishedtime_element[0].text_content().strip() if publishedtime_element else "未找到发布日期"

            # 提取作者
            author_element = tree.xpath('//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[1]/span[3]/a')
            author = author_element[0].text_content().strip() if author_element else "未找到作者"

            # 提取作者链接
            author_link_element = tree.xpath(
                '//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[1]/span[3]/a/@href')
            author_link = author_link_element[0] if author_link_element else "未找到作者链接"

            # 提取文章内容
            article_element = tree.xpath('//*[@id="root"]/div[2]/div[2]/div[1]/div/div/div/div/div[2]/article[1]')
            article_text = article_element[0].text_content().strip() if article_element else "未找到文章内容"

            logger.info(
                f"[third_search] 提取到文章信息: 标题={title}, 点赞数={like_count}, 发布日期={publishedtime}, 作者={author}")

            return {
                "title": title,
                "like_count": like_count,
                "publishedtime": publishedtime,
                "author": author,
                "author_link": author_link,
                "content": article_text,
                "item_id": item_id
            }
        else:
            logger.error(f"[third_search] 请求文章失败，状态码: {response.status_code}")
            return {"error": f"请求文章失败，状态码: {response.status_code}"}

    except Exception as e:
        logger.error(f"[third_search] 提取文章内容失败: {e}")
        return {"error": f"提取文章内容失败: {e}"}


def get_comments(item_id):
    """获取文章评论"""
    comments = []
    for offset in range(0, 41, 20):  # offset: 0, 20, 40
        params = {
            "aid": "24",
            "app_name": "toutiao_web",
            "offset": str(offset),
            "count": "20",
            "group_id": item_id,
            "item_id": item_id,
        }
        try:
            response = requests.get(comments_url, headers=headers, params=params, cookies=cookies)
            if response.status_code == 200:
                data = response.json()
                if "data" in data:
                    for comment_data in data["data"]:
                        if "comment" in comment_data:
                            comment = {
                                "text": comment_data["comment"].get("text", ""),
                                "digg_count": comment_data["comment"].get("digg_count", 0),
                                "publish_loc_info": comment_data["comment"].get("publish_loc_info", ""),
                                "create_time": comment_data["comment"].get("create_time", ""),
                                "user_name": comment_data["comment"].get("user_name", ""),
                                "user_id": comment_data["comment"].get("user_id", ""),
                            }
                            comments.append(comment)
                else:
                    logger.warning(f"[third_search] 评论接口返回无数据: {item_id}")
            else:
                logger.error(f"[third_search] 评论接口请求失败: {response.status_code}")
        except Exception as e:
            logger.error(f"[third_search] 获取评论失败: {e}")
    return comments


def get_fans_info(author_link):
    """获取作者粉丝信息"""
    if not author_link or author_link == "未找到作者链接":
        return {"error": "未找到作者链接"}

    # 提取token（作者链接最后一个“/”和倒数第二个“/”之间的字符串）
    token_parts = author_link.split("/")
    if len(token_parts) >= 3:
        token = token_parts[-2]
    else:
        return {"error": "无法提取token"}

    data = {
        "token": token
    }
    try:
        response = requests.post(fans_url, headers=headers, data=data, cookies=cookies)
        if response.status_code == 200:
            result = response.json()
            if "data" in result:
                return {
                    "digg_count": result["data"].get("digg_count", 0),
                    "fans": result["data"].get("fans", 0),
                    "following": result["data"].get("following", 0),
                }
            else:
                logger.warning(f"[third_search] 粉丝接口返回无数据: {author_link}")
                return {"error": "粉丝接口返回无数据"}
        else:
            logger.error(f"[third_search] 粉丝接口请求失败: {response.status_code}")
            return {"error": f"粉丝接口请求失败: {response.status_code}"}
    except Exception as e:
        logger.error(f"[third_search] 获取粉丝信息失败: {e}")
        return {"error": f"获取粉丝信息失败: {e}"}


def process_article(third_id, keyword):
    """处理单篇文章，获取评论和粉丝信息"""
    article_url = f"{article_base_url}{third_id}/"
    item_id = third_id  # 假设 third_id 就是 item_id

    # 获取文章内容
    article_info = extract_article_content(article_url, item_id)
    if "error" in article_info:
        logger.error(f"[third_search] 文章提取失败: {third_id}")
        return

    # 获取评论
    logger.info(f"[third_search] 开始获取评论: {third_id}")
    comments = get_comments(item_id)
    logger.info(f"[third_search] 获取到 {len(comments)} 条评论: {third_id}")

    # 获取粉丝信息
    logger.info(f"[third_search] 开始获取粉丝信息: {third_id}")
    fans_info = get_fans_info(article_info["author_link"])
    if "error" in fans_info:
        logger.error(f"[third_search] 粉丝信息获取失败: {third_id}")

    # 构造符合要求的 output_data
    output_data = {
        "thirdId": third_id,
        "websiteName": "头条",
        "channelName": "石油",
        "sourceType": "社交平台",
        "contentType": "other",
        "title": article_info["title"],
        "keywords": keyword,
        "content": article_info["content"],
        "publishedTime": article_info["publishedtime"],
        "link": article_url,
        "author_link": f"https://www.toutiao.com{article_info['author_link']}" if article_info[
                                                                                      "author_link"] != "未找到作者链接" else "",
        "author": article_info["author"],
        "mark": {
            "commentcount": len(comments),
            "like_count": article_info["like_count"],
            "fans_info": {
                "digg_count": fans_info.get("digg_count", "0"),
                "fans": fans_info.get("fans", "0"),
                "following": fans_info.get("following", "0")
            }
        },
        "commentList": comments
    }

    # 打印所有信息
    print("\n=== 文章信息 ===")
    print(f"标题: {output_data['title']}")
    print(f"作者: {output_data['author']}")
    print(f"链接: {output_data['link']}")
    print(f"发布时间: {output_data['publishedTime']}")
    print(f"点赞数: {output_data['mark']['like_count']}")

    print("\n=== 作者粉丝信息 ===")
    print(f"点赞总量: {output_data['mark']['fans_info']['digg_count']}")
    print(f"粉丝数: {output_data['mark']['fans_info']['fans']}")
    print(f"关注人数: {output_data['mark']['fans_info']['following']}")

    print("\n=== 评论信息 ===")
    for i, comment in enumerate(comments[:3], 1):  # 只打印前3条评论
        print(f"\n评论 {i}:")
        print(f"内容: {comment['text']}")
        print(f"点赞数: {comment['digg_count']}")
        print(f"时间: {comment['create_time']}")
        print(f"作者: {comment['user_name']} (ID: {comment['user_id']})")

    # 保存到JSON文件
    with open(f"output/article_{third_id}.json", "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=4)
    logger.info(f"[third_search] 数据已保存到 article_{third_id}.json")


def main():
    try:
        keyword = "石油"  # 从 base_url 的 params 中提取
        for page_num in range(1, 4):  # 遍历1-3页
            logger.info(f"[third_search] 开始爬取第 {page_num} 页")
            print(f"\n===== 开始爬取第 {page_num} 页 =====")

            # 动态生成 search_id
            # now = round(time.time())
            # as_cp = get_as_cp_args()
            # search_id = hashlib.md5(f"{as_cp['as']}{as_cp['cp']}{now}".encode("utf8")).hexdigest().upper()
            # 生成时间戳部分
            timestamp = time.strftime("%Y%m%d%H%M%S")

            # 生成10字节随机数并转换为十六进制
            random_bytes = os.urandom(10)
            random_hex = random_bytes.hex().upper()  # 转换为大写十六进制

            # 组合成 search_id
            search_id = timestamp + random_hex
            logger.info(f"[third_search] 第 {page_num} 页 search_id: {search_id}")

            params = {
                "dvpf": "pc",
                "source": "pagination",
                "keyword": keyword,
                "pd": "information",
                "action_type": "pagination",
                "page_num": str(page_num),
                "search_id": search_id,
                "from": "news",
                "cur_tab_title": "news"
            }

            logger.info(f"[third_search] 请求 URL: {base_url}, 参数: {params}")
            print(f"请求 URL: {base_url}")
            print(f"请求参数: {params}")

            try:
                response = requests.get(base_url, headers=headers, cookies=cookies, params=params)
                logger.info(f"[third_search] 第 {page_num} 页响应状态码: {response.status_code}")
                print(f"第 {page_num} 页响应状态码: {response.status_code}")

                if response.status_code == 200:
                    logger.info(f"[third_search] 第 {page_num} 页请求成功")
                    print(f"===== 第 {page_num} 页请求成功 =====")

                    # 提取页面中所有的 href 值
                    hrefs = extract_and_clean_links(response.text)

                    logger.info(f"[third_search] 第 {page_num} 页提取到的 third_ids: {hrefs}")
                    print(f"第 {page_num} 页提取到的 third_ids:")
                    for third_id in hrefs:
                        print(third_id)

                        # 使用多线程处理每篇文章
                        with ThreadPoolExecutor(max_workers=3) as executor:
                            future = executor.submit(process_article, third_id, keyword)
                            future.result()  # 等待任务完成

                        time.sleep(2)  # 每篇文章间隔2秒
                else:
                    logger.error(f"[third_search] 第 {page_num} 页请求失败，状态码: {response.status_code}")
                    print(f"第 {page_num} 页请求失败，状态码: {response.status_code}")

            except requests.RequestException as e:
                logger.error(f"[third_search] 第 {page_num} 页请求错误: {e}")
                print(f"第 {page_num} 页请求错误: {e}")

    except Exception as e:
        logger.error(f"[third_search] 主程序异常: {e}")
        print(f"主程序异常: {e}")



if __name__ == "__main__":
    main()
