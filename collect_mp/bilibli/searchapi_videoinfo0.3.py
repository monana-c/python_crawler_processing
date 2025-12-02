# -*- coding: utf-8 -*-
# @Time    : 2025/11/24 12:18
# @Author  : monana_cui
# @File    : searchapi_videoinfo0.2.py
# @Software: PyCharm
# -*- coding: utf-8 -*-
# @Time    : 2025/11/24 12:18
# @Author  : monana_cui
# @File    : searchapi_videoinfo0.2.py
# @Software: PyCharm
from functools import reduce
from hashlib import md5
import urllib.parse
import time
import requests
import json
import re
from datetime import datetime

'''
w_rid、wts解密可用
'''

mixinKeyEncTab = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
    61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
    36, 20, 34, 44, 52
]


def getMixinKey(orig: str):
    '对 imgKey 和 subKey 进行字符顺序打乱编码'
    return reduce(lambda s, i: s + orig[i], mixinKeyEncTab, '')[:32]


def encWbi(params: dict, img_key: str, sub_key: str):
    '为请求参数进行 wbi 签名'
    mixin_key = getMixinKey(img_key + sub_key)
    curr_time = round(time.time())
    params['wts'] = curr_time  # 添加 wts 字段
    params = dict(sorted(params.items()))  # 按照 key 重排参数
    # 过滤 value 中的 "!'()*" 字符
    params = {
        k: ''.join(filter(lambda chr: chr not in "!'()*", str(v)))
        for k, v
        in params.items()
    }
    query = urllib.parse.urlencode(params)  # 序列化参数
    wbi_sign = md5((query + mixin_key).encode()).hexdigest()  # 计算 w_rid
    params['w_rid'] = wbi_sign
    return params


def getWbiKeys() -> tuple[str, str]:
    '获取最新的 img_key 和 sub_key'
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.3',
        'Referer': 'https://www.bilibili.com/'
    }
    resp = requests.get('https://api.bilibili.com/x/web-interface/nav', headers=headers)
    resp.raise_for_status()
    json_content = resp.json()
    img_url: str = json_content['data']['wbi_img']['img_url']
    sub_url: str = json_content['data']['wbi_img']['sub_url']
    img_key = img_url.rsplit('/', 1)[1].split('.')[0]
    sub_key = sub_url.rsplit('/', 1)[1].split('.')[0]
    return img_key, sub_key


def get_video_source(bvid, headers, cookies):
    """获取视频源信息（音视频链接、分辨率、码率）"""
    try:
        # 获取视频基本信息（包含cid）
        api_url = "https://api.bilibili.com/x/web-interface/view"
        params = {'bvid': bvid}

        response = requests.get(api_url, params=params, headers=headers, cookies=cookies, timeout=20)
        response.raise_for_status()
        data = response.json()

        if data.get('code') != 0:
            print(f"API请求失败 (bvid: {bvid}): {data.get('message')}")
            return None

        cid = data['data']['cid']

        # 获取播放信息
        play_api_url = "https://api.bilibili.com/x/player/playurl"
        play_params = {'bvid': bvid, 'cid': cid, 'fnval': 4048}
        play_response = requests.get(play_api_url, params=play_params, headers=headers, cookies=cookies, timeout=20)
        play_response.raise_for_status()
        play_data = play_response.json()

        if play_data.get('code') != 0:
            print(f"播放信息API请求失败 (bvid: {bvid}): {play_data.get('message')}")
            return None

        dash = play_data.get('data', {}).get('dash', {})
        video_streams = dash.get('video', [])
        audio_streams = dash.get('audio', [])

        # 选择最高码率的视频流
        if video_streams:
            best_video = max(video_streams, key=lambda x: x.get('bandwidth', 0))
            video_url = best_video.get('baseUrl', '')
            video_width = best_video.get('width', 0)
            video_height = best_video.get('height', 0)
            video_bandwidth = best_video.get('bandwidth', 0)
        else:
            video_url, video_width, video_height, video_bandwidth = '', 0, 0, 0

        # 选择最高码率的音频流
        if audio_streams:
            best_audio = max(audio_streams, key=lambda x: x.get('bandwidth', 0))
            audio_url = best_audio.get('baseUrl', '')
            audio_bandwidth = best_audio.get('bandwidth', 0)
        else:
            audio_url, audio_bandwidth = '', 0

        return {
            "bandwidth": video_bandwidth,
            "videoUrl": video_url,
            "audioUrl": audio_url,
            "width": video_width,
            "height": video_height
        }

    except Exception as e:
        print(f"获取视频源失败 (bvid: {bvid}): {e}")
        return None


def timestamp_to_datetime(timestamp):
    """将时间戳转换为年月日小时分钟的格式"""
    try:
        # 假设时间戳是秒级
        dt = datetime.fromtimestamp(timestamp)
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError, OSError):
        return ""


def parse_cookie_string(cookie_str):
    """将cookie字符串转换为字典"""
    cookies = {}
    for item in cookie_str.split(';'):
        if '=' in item:
            key, value = item.strip().split('=', 1)
            cookies[key] = value
    return cookies


def get_comments(aid, headers,cookies, max_requests=3):
    """获取视频评论"""
    comments = []
    next_offset = ""
    first_offset = ""  # 保存第一次请求后的offset值

    for request_count in range(max_requests):
        try:
            img_key, sub_key = getWbiKeys()
            # 构造评论请求参数
            if request_count == 0:
                # 第一次请求，使用空字符串
                pagination_str = '{"offset":""}'
            else:
                # 后续请求，使用第一次请求后获取的offset值
                pagination_str = f'{{"offset":"{first_offset}"}}'

            comment_params = {
                'oid': aid,
                'type': '1',
                'mode': '3',
                'pagination_str': pagination_str,
                'plat': '1',
                'web_location': '1315875',
                'seek_rpid': ''
            }

            # 生成签名参数
            signed_comment_params = encWbi(params=comment_params, img_key=img_key, sub_key=sub_key)

            # 发送评论请求
            comment_url = "https://api.bilibili.com/x/v2/reply/wbi/main"
            comment_response = requests.get(comment_url, params=signed_comment_params, headers=headers,timeout=20)
            comment_response.raise_for_status()
            comment_data = comment_response.json()

            if comment_data.get('code') != 0:
                print(f"评论API请求失败 (aid: {aid}, 请求次数: {request_count + 1}): {comment_data.get('message')}")
                break

            # 如果是第一次请求，保存offset值供后续请求使用
            if request_count == 0:
                first_offset = comment_data.get('data', {}).get('cursor', {}).get('pagination_reply', {}).get(
                    'next_offset', '')
                print(f"  第一次请求获取到的offset: {first_offset}")

            # 提取评论数据
            replies = comment_data.get('data', {}).get('replies', [])
            print(f"  第 {request_count + 1} 次评论请求，获取到 {len(replies)} 条评论")

            for reply in replies:
                comment_item = {
                    "comment_id": reply.get('rpid', ''),
                    "like_counts": reply.get('like', 0),
                    "repl_counts": reply.get('rcount', 0),
                    "pub_time": timestamp_to_datetime(reply.get('ctime', 0)),
                    "content": reply.get('content', {}).get('message', ''),
                    "author_info": {
                        "authorid": reply.get('member', {}).get('mid', ''),
                        "author_name": reply.get('member', {}).get('uname', ''),
                        "author_sex": reply.get('member', {}).get('sex', ''),
                        # "author_ip": reply.get('reply_control', {}).get('location', '')
                    }
                }
                comments.append(comment_item)

            # 添加短暂延迟，避免请求过快
            time.sleep(0.5)

        except Exception as e:
            print(f"获取评论失败 (aid: {aid}, 请求次数: {request_count + 1}): {e}")
            break

    return comments


def main():
    # 获取最新的密钥
    img_key, sub_key = getWbiKeys()

    # 搜索参数
    keyword = '中文歌单'
    page = 4

    # 构造请求参数
    params = {
        'category_id': '',
        'search_type': 'video',
        'ad_resource': '5654',
        '__refresh__': 'true',
        '_extra': '',
        'context': '',
        'page': str(page),
        'page_size': '42',
        'pubtime_begin_s': '0',
        'pubtime_end_s': '0',
        'from_source': '',
        'from_spmid': '333.337',
        'platform': 'pc',
        'highlight': '1',
        'single_column': '0',
        'keyword': keyword,
        'qv_id': '3066Qy537kkar1Vxb8RKc5qwkdUz84Jh',
        'source_tag': '3',
        'gaia_vtoken': '',
        'dynamic_offset': '72',
        'web_roll_page': '1',
        'web_location': '1430654'
    }

    # 生成签名参数
    signed_params = encWbi(params=params, img_key=img_key, sub_key=sub_key)

    # 构造完整的URL
    base_url = 'https://api.bilibili.com/x/web-interface/wbi/search/type'
    query_string = urllib.parse.urlencode(signed_params)
    full_url = f'{base_url}?{query_string}'

    print(f"生成的URL: {full_url}")

    # 设置请求头
    headers = {
        'accept': '*/*',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6',
        'origin': 'https://search.bilibili.com',
        'priority': 'u=1, i',
        'referer': 'https://search.bilibili.com/all?keyword=%E4%B8%AD%E6%96%87%E6%AD%8C%E5%8D%95&from_source=webtop_search&spm_id_from=333.1007&search_source=3&page=4&o=72',
        'sec-ch-ua': '"Chromium";v="142", "Microsoft Edge";v="142", "Not_A Brand";v="99"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-site',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0'
    }

    comment_headers = {
        "accept": "*/*",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6",
        "origin": "https://www.bilibili.com",
        "priority": "u=1, i",
        "referer": "https://www.bilibili.com",
        "sec-ch-ua": '"Chromium";v="142", "Microsoft Edge";v="142", "Not_A Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-site",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0"
    }

    # 设置cookies
    cookies = {
        'enable_web_push': 'DISABLE',
        'rpdid': '|(k|~lluumRJ0J\'u~J|ml~Rk)',
        'buvid_fp': 'a22acd07567177ce6984b9e995a4a6fb',
        'hit-dyn-v2': '1',
        'LIVE_BUVID': 'AUTO8417337283036310',
        'PVID': '13',
        'enable_feed_channel': 'ENABLE',
        'header_theme_version': 'OPEN',
        'theme-tip-show': 'SHOWED',
        'theme-avatar-tip-show': 'SHOWED',
        'theme-switch-show': 'SHOWED',
        'blackside_state': '0',
        'CURRENT_BLACKGAP': '0',
        'buvid3': 'AA9A3BA1-6FD8-E40B-206F-B9FEFACEB43438700infoc',
        'b_nut': '1760750138',
        '_uuid': 'B71FB8C1-32F2-F2E4-D836-AFF6F76C86DD38666infoc',
        'buvid4': 'C50A7A3C-D781-5A6D-E806-12004BC4FBDB48909-023100412-uk4/G28K78xv+bI7/gWAxYB6sF6i+GYwaBZs14tPQvgNy3Ufg/U71Q%3D%3D',
        'DedeUserID': '396929467',
        'DedeUserID__ckMd5': '9bde414cda3ce6a8',
        'CURRENT_QUALITY': '112',
        'home_feed_column': '5',
        'bili_ticket': 'eyJhbGciOiJIUzI1NiIsImtpZCI6InMwMyIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NjM5NTQ0NzUsImlhdCI6MTc2MzY5NTIxNSwicGx0IjotMX0.oI1vJJQnNAFfhGRam9DUMmBqfye176_FJphMWuYD2Dw',
        'bili_ticket_expires': '1763954415',
        'SESSDATA': 'd826c774%2C1779247276%2Cc6f68%2Ab2CjBUies9b3jV0e-37W4tW0s9MT4VsKbQWjLMbte5oDmSprZ1-ZzxgRCpFde4-JTZkqsSVm1uSmF4SE5wdnRpbGdVdkpmVVhaeTNVUFRuaVI4eW5QcGZKTGlFS0lQdktDNEE2WFRqbnhvQklBSFZfSUJ5c2ZLNWVlRGRXVGtwQXY0NGY3Q29aWFl3IIEC',
        'bili_jct': 'b08c28c275a68e4ebcce415bff9d5256',
        'CURRENT_FNVAL': '2000',
        'b_lsid': '434A1068F_19AB3558CCA',
        'browser_resolution': '1912-954',
        'bp_t_offset_396929467': '1138625568523157504',
        'sid': '8iecuz8r'
    }

    # 解析评论cookies字符串为字典
    comment_cookies_str = "CURRENT_QUALITY=112;b_lsid=F3222497_19AB4665666;theme-tip-show=SHOWED;enable_feed_channel=ENABLE;home_feed_column=5;LIVE_BUVID=AUTO8417337283036310;buvid4=C50A7A3C-D781-5A6D-E806-12004BC4FBDB48909-023100412-uk4/G28K78xv+bI7/gWAxYB6sF6i+GYwaBZs14tPQvgNy3Ufg/U71Q%3D%3D;CURRENT_FNVAL=2000;header_theme_version=OPEN;buvid3=AA9A3BA1-6FD8-E40B-206F-B9FEFACEB43438700infoc;sid=57ubeb4u;SESSDATA=73ecb026%2C1779506604%2C5432e%2Ab2CjDPFLySJaFrc85dIQO2mCmMHBGjWozOwvBYVFTo9lRRTFQamiM-V-y0yzPCbo4zOmgSVnVWeWlHa3FGWGdhbDZhX2hyUVJSaE1McUZoaXdpeVJwS1ZTMlRWbUlTa015TjctcjRRbGJtRzJEcHNTVEdMM1FNWURyZkhHd3JtSnZGcVhlWmZCLXBBIIEC;theme-avatar-tip-show=SHOWED;b_nut=1760750138;_uuid=B71FB8C1-32F2-F2E4-D836-AFF6F76C86DD38666infoc;bili_jct=72cdb875a7b7bf8c2a23c01352025d09;bili_ticket=eyJhbGciOiJIUzI1NiIsImtpZCI6InMwMyIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3NjQyMTE4NTksImlhdCI6MTc2Mzk1MjU5OSwicGx0IjotMX0.F2LxNoGxJrfpkq4v4zqR2YCkzoTxFEGyvCm-9Fy7hm4;bili_ticket_expires=1764211799;blackside_state=0;bmg_af_switch=1;bmg_src_def_domain=i1.hdslb.com;bp_t_offset_396929467=1138673182530600960;browser_resolution=1912-954;buvid_fp=a22acd07567177ce6984b9e995a4a6fb;CURRENT_BLACKGAP=0;DedeUserID=396929467;DedeUserID__ckMd5=9bde414cda3ce6a8;enable_web_push=DISABLE;hit-dyn-v2=1;PVID=13;rpdid=|(k|~lluumRJ0J'u~J|ml~Rk);theme-switch-show=SHOWED"
    comment_cookies = parse_cookie_string(comment_cookies_str)

    # 发送搜索请求
    try:
        response = requests.get(full_url, headers=headers, cookies=cookies)
        response.raise_for_status()

        print(f"搜索请求成功，状态码: {response.status_code}")
        data = response.json()

        # 检查API响应是否成功
        if data.get('code') != 0:
            print(f"API请求失败: {data.get('message')}")
            return

        results = data.get('data', {}).get('result', [])
        print(f"获取到 {len(results)} 个结果")

        # 处理每个结果
        processed_results = []
        for i, item in enumerate(results):
            print(f"处理第 {i + 1} 个结果...")

            # 提取基本信息
            content_type = item.get('type', '')
            aid = item.get('aid', '')
            bvid = item.get('bvid', '')
            author = item.get('author', '')
            mid = item.get('mid', '')
            title = item.get('title', '')
            arcurl = item.get('arcurl', '')
            description = item.get('description', '')
            pubdate = item.get('pubdate', 0)
            tag = item.get('tag', '')
            duration = item.get('duration', '')
            play = item.get('play', 0)
            review = item.get('review', 0)
            favorites = item.get('favorites', 0)
            like = item.get('like', 0)
            danmaku = item.get('danmaku', 0)

            # 转换发布时间格式
            pub_time_str = timestamp_to_datetime(pubdate)

            # 获取视频源信息
            content_info = {}
            if bvid:
                content_info = get_video_source(bvid, headers, cookies)

            # 获取评论数据
            comment_list = []
            if aid:
                print(f"  获取评论数据 (aid: {aid})...")
                # 设置特定视频的referer
                video_comment_headers = comment_headers.copy()
                # video_comment_headers['referer'] = f'https://www.bilibili.com/video/{bvid}'

                comment_list = get_comments(aid,video_comment_headers,cookies)
                print(f"  获取到 {len(comment_list)} 条评论")

            # 构建结果字典
            result_item = {
                "content_type": content_type,
                "aid": aid,
                "bvid": bvid,
                "author": author,
                "author_id": mid,
                "content_title": title,
                "content_url": arcurl,
                "description": description,
                "pub_time": pub_time_str,  # 使用转换后的时间字符串
                "content_tag": tag,
                "data_volume": {
                    "play_counts": play,
                    "comment_count": review,
                    "favorites": favorites,
                    "like": like,
                    "danmaku": danmaku
                },
                "content_info": {
                    "duration": duration,
                    **content_info  # 合并视频源信息
                },
                "comment_list": comment_list  # 添加评论列表
            }

            processed_results.append(result_item)

            # 添加延迟，避免请求过快
            time.sleep(1)

        # 保存结果到JSON文件
        filename = f"result_{keyword}_{page}.json"
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(processed_results, f, ensure_ascii=False, indent=2)

        print(f"结果已保存到: {filename}")
        print(f"成功处理 {len(processed_results)} 个视频")

    except requests.exceptions.RequestException as e:
        print(f"请求失败: {e}")
    except Exception as e:
        print(f"处理过程中发生错误: {e}")


if __name__ == '__main__':
    main()