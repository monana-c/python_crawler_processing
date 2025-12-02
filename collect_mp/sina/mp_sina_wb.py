# -*- coding:utf-8 -*-
# cython: language_level=3
import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime
import ftfy
#from hdfs.config import catch
from geonamescache import GeonamesCache
import cpca
import pandas as pd

from app.util.util import Kafka
import time
from urllib.parse import parse_qs, unquote, urlencode


def format_datetime(date_string):
    #eg:'Fri Dec 20 17:00:23 +0800 2024' -> '2024-12-20 17:00:23'
    try:
       # 定义日期时间格式
       ori_date_format = "%a %b %d %H:%M:%S %z %Y"
       tag_date_format = "%Y-%m-%d %H:%M:%S"
       # 使用 strptime 解析为 datetime 对象
       parsed_datetime = datetime.strptime(date_string, ori_date_format)
       formatted_string = parsed_datetime.strftime(tag_date_format)
    except ValueError as e:
        print(e)
        formatted_string = date_string
    return formatted_string

class WeiboSpider():
    def __init__(self):
        self.url =''
        self._host = "https://m.weibo.cn"
        self.headers = {
            "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "accept-language": "zh-CN,zh;q=0.9",
            "cache-control": "max-age=0",
            "priority": "u=0, i",
            "referer": "https://visitor.passport.weibo.cn/",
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
    def request(self, url):
        self.url = url
        try:
            response = requests.request("GET", self.url, headers=self.headers)
            response.encoding = 'utf-8'
        except Exception as e:
            print(e)
            response = None
            pass
        return response

    def get_creator_container_info(self,creator_id):
        """
        根据用户ID获取用户详情
        Args:
        creator_id:
        Returns:
        """
        url = self._host +'/u/'+ creator_id
        print(url)
        response = self.request(url)
        if response:
           cookies_dict = response.cookies.get_dict()
           print(cookies_dict)
           m_weibocn_params = cookies_dict.get("M_WEIBOCN_PARAMS")
           m_weibocn_params_dict = parse_qs(unquote(m_weibocn_params))
        else:
            m_weibocn_params_dict ={}
        return {
            "fid_container_id": m_weibocn_params_dict.get("fid", [""])[0],
            "lfid_container_id": m_weibocn_params_dict.get("lfid", [""])[0]
        }

    def get_creator_info_by_id(self,creator_id):
        api_prefix = "/api/container/getIndex"
        url = self._host + api_prefix
        container_info = self.get_creator_container_info(creator_id)
        if not container_info.get("fid_container_id")=="":
           params = {
            "jumpfrom": "weibocom",
            "type": "uid",
            "value": creator_id,
            "containerid": container_info["fid_container_id"],
            }
           url = (f"{url}?"f"{urlencode(params)}")
           response = self.request(url)
           try:
              response = response.json()
              data = response.get("data", {})
              createor_info = data.get("userInfo", {})
              if data.get("tabsInfo"):
                  tabs = data.get("tabsInfo", {}).get("tabs", [])
                  for tab in tabs:
                      if tab.get("tabKey") == "weibo":
                          container_info["lfid_container_id"] = tab.get("containerid")
                          break
              createor_info.update(container_info)
           except Exception as e:
               print(e)
               createor_info ={}
        else:
            createor_info = {}
        return createor_info

    def get_notes_by_creator(self,creator_id, container_id, since_id='0'):
        """
                获取博主的笔记
                Args:
                    creator_id: 博主ID
                    container_id: 容器ID
                    since_id: 上一页最后一条笔记的ID,0 拿最新页
                Returns:
        """
        api_prefix = "/api/container/getIndex"
        url = self._host + api_prefix
        params = {
            "jumpfrom": "weibocom",
            "type": "uid",
            "value": creator_id,
            "containerid": container_id,
            "since_id": since_id
        }
        url = (f"{url}?"f"{urlencode(params)}")
        response = self.request(url)
        try:
           response = response.json()
           data = response.get("data", {})
           notes = data.get("cards", [])
           notes = [note for note in notes if note.get("card_type") == 9]
        except Exception as e:
            print(e)
            notes = []
        return notes

    def get_note_info_details(self,note_id):
        """
        根据帖子ID获取详情
        :param note_id:
        :return:
        """
        url = f"https://m.weibo.cn/detail/{note_id}"
        response = self.request(url)
        comments = self.get_note_comments(note_id)
        try:
           response = response.text
           match = re.search(r'var \$render_data = (\[.*?\])\[0\]', response, re.DOTALL)
           if match:
              render_data_json = match.group(1)
              render_data_dict = json.loads(render_data_json)
              note_detail = render_data_dict[0].get("status")
              note_item = {
                "mblog": note_detail
              }
              if comments:
                 note_item.update({"comments": comments})
              else:
                 note_item.update({"comments": {}})
              note_item.update({"link":url})
              return note_item
           else:
              return dict()
        except Exception as e:
            print(e)
            return dict()

    def get_note_comments(self, mid_id, max_id=-1):
        """get notes comments
        :param mid_id: 微博ID
        :param max_id: 分页参数ID
        :return:
        """
        api_prefix = "/comments/hotflow"
        url = self._host + api_prefix
        params = {
            "id": mid_id,
            "mid": mid_id,
            "max_id_type": 0,
        }
        if max_id > 0:
           params.update({"max_id": max_id})
        url = (f"{url}?"f"{urlencode(params)}")
        response = self.request(url)
        try:
           response = response.json()
           data = response.get("data", {})
        except Exception as e:
            print(e)
            data = dict()
        return data

    def get_data_model(self,data):
        """
            Update weibo note
            Args:
                note_item:

            Returns:
        """
        if not data:
            return None
        mblog = data.get("mblog")
        user_info = mblog.get("user")
        note_id = mblog.get("id")
        content_text = mblog.get("text")
        clean_text = re.sub(r"<.*?>", "", content_text)
        note_link = data.get("link")
        comments = data["comments"].get("data",[])
        fanscount = lambda s: int(float(s[:-1]) * 100000000) if s[-1] == "亿" else int(float(s[:-1]) * 10000) if s[-1] == "万" else int(s)
        save_content_item = {
            # 微博信息
            "thirdId": note_id,
            "websiteName": "微博",
            "channelName": "其他",
            "sourceType":"社交平台",
            "newsType":"社交",
            "contentType": "other",
            "title": mblog.get("status_title"),
            "subTitle": "",
            "desc": "",
            "keywords": "",
            "content": clean_text,
            "publishedTime": format_datetime(mblog.get("created_at")),
            "link": note_link,
            "avatar": user_info.get("profile_image_url", ""),
            "author": user_info.get("screen_name", ""),
            "province": "",
            #"area": mblog.get("region_name", "").replace("发布于 ", ""),
            "area":"",
            "mark": {'sharecount': mblog.get("reposts_count", 0),
                     'commentcount': mblog.get("comments_count", 0),
                     'likecount': mblog.get("attitudes_count", 0),
                     'favoritecount': mblog.get("favoritecount", 0),
                     'fanscount': fanscount(mblog.get("user").get("followers_count","0")),
                     },
            "commentList":[{"area": comment.get("source","").replace("来自", ""),
                           "avatar": comment.get("user",{}).get("profile_image_url",""),
                           "author": comment.get("user",{}).get("screen_name",""),
                           "content":  re.sub(r"<.*?>", "", comment.get("text","")),
                           "mark":{"sharecount":0,
                                   "commentcount": len(comment.get("comments",[])) if isinstance(comment.get("comments",[]),list) else 0,
                                   "likecount":comment.get("like_count",0),
                                   "favoritecount": comment.get("favoritecount",0),
                                   "fanscount": fanscount(comment.get("user",{}).get("followers_count","0"))
                                   }
                            } for comment in comments
                ]
        }
        return save_content_item

def main():
    config = {
        "sourceCode": "weibo",
        "workName": "sina_weibo",
        "ip": "192.168.18.158",
        "taskJob": "mp_sina_wb",
        "collectTime": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    users_dict = {
        "index_0": {"id":"2656274875","desc":"央视新闻"},
        "index_1": {"id":"3881380517","desc":"新华日报‌"},
        "index_2": {"id":"2803301701","desc":"人民日报‌"},
        "index_3": {"id":"1887790981","desc":"广州日报‌"},
        "index_4": {"id":"1682207150","desc":"南方日报‌"},
        "index_5": {"id":"2286908003","desc":"人民网‌"},
        "index_6": {"id":"1699540307","desc":"中国之声"},
        #"index_7": {"id":"7629456929","desc":"新华视点‌"},
        "index_8": {"id":"1699432410","desc":"新华社"},
        "index_9": {"id":"1787920531","desc":"中国网事‌"},
        "index_10": {"id":"1784473157","desc":"中国新闻网‌"},
        "index_11": {"id":"1704819467","desc":"经济之声"},
        #"index_12": {"id": "1575527140", "desc": "微泰州‌"},
        "index_12": {"id": "1575527140", "desc": "江苏卫视‌"},
        "index_13": {"id": "2258717480", "desc": "江苏消防‌"},
        "index_14": {"id": "2233270392", "desc": "江苏气象‌"},
        "index_15": {"id": "2998045524", "desc": "苏州发布‌"},
        "index_16": {"id": "2097024354", "desc": "南京发布‌"},
        "index_17": {"id": "1909250714", "desc": "双流发布‌"},
        "index_18": {"id": "3703679100", "desc": "今日张店‌"},
        "index_19": {"id": "5211979483", "desc": "杭州发布‌"},
        "index_20": {"id": "1906874803", "desc": "锦绣青羊‌"},
        "index_21": {"id": "2539961154", "desc": "上海发布‌"},
        "index_22": {"id": "1523766213", "desc": "成都发布"},
        "index_23": {"id": "3429300952", "desc": "中国石化"},
        "index_24": {"id": "5655420911", "desc": "中国石油"},
        "index_25": {"id": "5155200857", "desc": "中国石化塔河炼化公司"},
        "index_26": {"id": "3977814580", "desc": "中国石化镇海炼化公司"},
        "index_27": {"id": "3260512505", "desc": "中国石化燕山石化公司"},
        "index_28": {"id": "5139749450", "desc": "中国石化天津石化公司"},
        "index_29": {"id": "3582003857", "desc": "中国石化上海石化股份公司"},
        "index_30": {"id": "3910314890", "desc": "中石化武汉石化"},
        "index_31": {"id": "1888081704", "desc": "中国石化齐鲁石化"},
        "index_32": {"id": "3934472563", "desc": "中国石化湖南石化"},
        "index_33": {"id": "3787503270", "desc": "中国石化九江石化公司"},
        "index_34": {"id": "3977972848", "desc": "中国石化金陵石化公司"},
        "index_35": {"id": "2694287412", "desc": "中国石化西安石化"},
        "index_36": {"id": "2772903901", "desc": "中国石化石家庄炼化公司"},
        "index_37": {"id": "3196958992", "desc": "中国石化川维化工公司"},
        "index_38": {"id": "2001980047", "desc": "图说海油"}
    }
    msg={}
    user_ids = [v.get("id","") for v in list(users_dict.values())]
    p = WeiboSpider()
    for user_id in user_ids:
        user_info = p.get_creator_info_by_id(user_id)
        time.sleep(3)
        if user_info:
            print(f"get batch with:%s"%user_id)
            try:
                notes = p.get_notes_by_creator(user_id, user_info["lfid_container_id"], '0')
                time.sleep(3)
                blogs = []
                for note in notes:
                    note_id = note.get("mblog").get("id")
                    note_details = p.get_note_info_details(note_id)
                    data = p.get_data_model(note_details)
                    blogs.append(data)
                    time.sleep(3)
                if len(blogs) >0:
                   msg['news'] = blogs
                   msg['config'] = config
                   msg = str(json.dumps(msg, ensure_ascii=False))
                   k = Kafka(['192.168.19.112:9092','192.168.19.113:9092','192.168.19.114:9092'], 'raw_news')
                   print(f'sendMsg:{msg}')
                   k.send_message(msg)
                   msg = {}
                else:
                    print("No datas need to push!")
            except Exception as e:
                print(e)
                pass


# while True:
#     while True:
#         try:
main()
            # time.sleep(600)
        # except Exception as e:
        #     print(f"An error occurred: {e}")
        #     time.sleep(600)  # 重启间隔为5分钟












