import time
from symbol import parameters
import requests
import datetime
from datetime import timedelta
import json
import pandas as pd
import ftfy
from app.util.util import Kafka
class NiumeiSpider():
    def __init__(self,url,page=1):
        self.url = url
        self.page = page

    def request(self):
        url_dict ={
            'https://api.media.beer/v1/news/list2': 'realtime_news',
            'https://api.media.beer/v1/clue/list': 'clue_news'
        }
        p_type = url_dict[self.url]
        self.payload = {}
        self.headers = {
            'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
            'Accept': '*/*',
            'Host': 'api.media.beer',
            'Connection': 'keep-alive'
        }
        #self.date_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        #self.date_time = datetime.datetime.strptime(self.date_time, '%Y-%m-%d %H:%M:%S')
        self.current_time = pd.Timestamp.now()
        if  p_type == 'realtime_news':
            url = self.url+"?format=json&page_index=1&page_size=100"
            response = requests.request("GET", url, headers=self.headers, data=self.payload, verify=False, allow_redirects=False)
            try:
                response = json.loads(ftfy.fix_text(response.content.decode(encoding='utf-8')))

            except:
                response = json.loads(response.text)
            if response['data']['list'] != []:
               data = response['data']['list']
               data = pd.DataFrame.from_dict(data)
               data['published_at'] = pd.to_datetime(data['published_at'])
               #data.set_index('published_at', inplace=True)
            else:
               data = None
        else:
            url = self.url+"?format=json&page_index=1&page_size=100&platform=4&sort=published_at&type=2"
            data = []
            response = requests.request("GET", url, headers=self.headers, data=self.payload, verify=False, allow_redirects=False)
            try:
                response = json.loads(ftfy.fix_text(response.content.decode(encoding='utf-8')))
            except:
                response = json.loads(response.text)
            if response['data']['list'] != []:
               tmp = response['data']['list']
               data.extend(tmp)
            if data != []:
               data = pd.DataFrame.from_dict(data)
               data.drop_duplicates()
               data['published_at'] = pd.to_datetime(data['published_at'])
            else:
               data = None
        return data

    def fetch(self,datas,minutesdiff=35):
        start_time = self.current_time - timedelta(minutes=minutesdiff)
        end_time = self.current_time
        #print (start_time,end_time)
        data = datas[datas['published_at'] >= start_time]
        return data

#url = "https://api.media.beer/v1/clue/list"


def main():
    p = NiumeiSpider('https://api.media.beer/v1/news/list2')  # 新闻
    # p = NiumeiSpider('https://api.media.beer/v1/clue/list') #爆料
    data = p.request()
    minutes_dff = 720
    data = p.fetch(data, minutes_dff)
    data = data.to_dict('records')
    msg_schema = {'config': None, 'news': None}
    config = {
        "sourceCode": "niumei",
        "workName": "niumei_work_1",
        "ip": "192.168.18.158",
        "taskJob": "mp_niumei",
        "collectTime": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    news_schema = ['thirdId', 'websiteName', 'channelName','sourceType','newsType', 'contentType', 'link', 'province', 'area',
                   'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content', 'mark',
                   'commentList']
    news_schema = {i: None for i in news_schema}
    mark_schema = {'sharecount': None, 'commentcount': None, 'likecount': None, 'favoritecount': None,
                   'fanscount': None}
    commentList_schema = []
    news = []
    for i in data:
        if i['mp_type']['name'] == "media.beer":
            websiteName = "牛媒"
        else:
            websiteName = i['mp_type']['name']

        news_schema['thirdId'] = i['id']
        news_schema['websiteName'] = websiteName
        news_schema['channelName'] = i['news_type']['name']
        news_schema['sourceType'] = "新闻资讯"
        news_schema['newsType'] = "资讯"
        news_schema['contentType'] = "article"
        news_schema['link'] = ""
        news_schema['province'] = ""
        news_schema['area'] = ""
        news_schema['avatar'] = ""
        news_schema['author'] = i['reporters'][0]['name'] if len(i['reporters']) > 0 else ""
        news_schema['title'] = i['title']
        news_schema['subTitle'] = ""
        news_schema['desc'] = ""
        #news_schema['publishedTime'] = str(datetime.datetime.strptime(i['published_at'].strftime('%Y-%m-%d %H:%M:%S'),
        #                                                              '%Y-%m-%d %H:%M:%S').timestamp()).split('.')[0]
        news_schema['publishedTime'] = i['published_at'].strftime('%Y-%m-%d %H:%M:%S')
        news_schema['keywords'] = []
        news_schema['content'] = i['abstract']
        mark_schema['sharecount'] = 0
        mark_schema['commentcount'] = i['comment_count']
        mark_schema['likecount'] = i['like_count']
        mark_schema['favoritecount'] = 0
        mark_schema['fanscount'] = 0
        news_schema['mark'] = mark_schema
        news_schema['commentList'] = commentList_schema
        news.append(news_schema)
        news_schema = {}
        mark_schema = {}
    msg_schema['config'] = config
    msg_schema['news'] = news
    msg = str(json.dumps(msg_schema, ensure_ascii=False))
    k = Kafka(['192.168.19.112:9092','192.168.19.113:9092','192.168.19.114:9092'],'raw_news')
    print(f'sendMsg:{msg}')
    k.send_message(msg)


while True:
    while True:
        try:
            main()
            time.sleep(1800)
        except Exception as e:
            print(f"An error occurred: {e}")
            time.sleep(1800)  # 重启间隔为5分钟












