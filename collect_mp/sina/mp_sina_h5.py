# -*- coding:utf-8 -*-
# cython: language_level=3
import requests
from bs4 import BeautifulSoup
import json
import re
from datetime import datetime
import ftfy
from geonamescache import GeonamesCache
import cpca
import pandas as pd
from app.util.util import Kafka
import time

class SinaSpider():
    def __init__(self):
        self.url =''
        self.headers = {
            'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
            'Accept': '*/*',
            # 'Host': 'sinanews.sina.cn',
            'Connection': 'keep-alive'
        }
        self.payload = {}
    def request(self,url):
        self.url = url
        try:
           response = requests.request("GET", self.url, headers=self.headers, data=self.payload)

           # 创建 BeautifulSoup 对象
           #soup = BeautifulSoup(response.text, 'html.parser')
           # 打印整个文档树结构（可选）
           response.encoding = 'utf-8'
           content = response.text
        except Exception as e:
           print (e)
           content = None
        headers = {
            'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
            'Accept': '*/*',
            # 'Host': 'sinanews.sina.cn',
            'Connection': 'keep-alive'
        }
        self.headers = headers
        return content

    def praser_response(self,content,pattern):
        pattern = re.compile(pattern)
        matches = pattern.findall(content)
        if matches:
           datas = matches[0]
           datas = datas.replace('SM = ', '')
           datas = datas.replace('};', '}')
           datas = datas.replace('</script>', '')
           datas =datas.replace('SM=','')
           datas = datas.strip()
           datas = json.loads(datas)
           try:
              datas = datas['data']['data']
           except:
              try:
                  datas = datas['data']['apiRes']['data']
              except:
                  datas = datas['data']
        else:
           datas = None
        return datas

    def get_hotlist(self,url):
        self.url = url
        content = self.request(self.url)
        pattern = re.compile("SM = \{.*?\};")
        datas = self.praser_response(content,pattern)
        items = datas['hotList']
        news = []
        for item in items:
            data = {}
            data['title'] = item['info']['title']
            data['url'] = item['base']['base']['url']
            data['rank'] = item['base']['decoration'][0]['rank']['text']
            news.append(data)
        return news
    #热榜进去每一条
    def get_newslist(self,url):
        self.url = url
        content = self.request(self.url)
        pattern = re.compile("SM = \{.*?\</script>")
        datas = self.praser_response(content, pattern)
        global news
        try:
           keyword = datas['keyword']
           items = datas['feed']
           news = []
           if items != []:
              for item in items:
                  data = {}
                  data['keyword'] = keyword
                  data['url'] = item['link'].split('?')[0]
                  #data['url'] = item['link']
                  news.append(data)
           else:
               data = {}
               data['keyword'] = keyword
               data['url'] = ''
               news.append(data)
        except Exception as e:
            news = []
            data = {}
            if datas:
                     try:
                         datas = datas['components'][1]['data'][0]
                         data['keyword'] = datas['title']
                         data['url'] = datas['url'].split('?')[0]
                         news.append(data)
                     except:
                         datas = datas['components'][0]
                         #print (datas['data'])
                         data['keyword'] = datas['data']['forumList'][0]['title']
                         data['url'] =url
                         news.append(data)

            else:
                soup = BeautifulSoup(content, 'html.parser')
                head = soup.head
                title = head.title.text
                title = title.split('|')[0].strip()
                data['keyword'] = title
                data['url'] = url
                news.append(data)
        return news

    def get_article(self,url, h_head, h_main):
        try:
            section = h_main.section
            article = section.article
        except:
            article = h_main
        news_schema = ['thirdId', 'websiteName', 'channelName','sourceType', 'newsType', 'contentType', 'link', 'province', 'area',
                   'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content', 'mark',
                   'commentList']
        mark_schema = {'sharecount': 0, 'commentcount': 0, 'likecount': 0, 'favoritecount': 0,
                       'fanscount': 0}
        commentList_schema = []
        # / thirdId
        pattern = re.compile("__docId:\s*'.*?\'")
        matches = pattern.findall(h_head.prettify())
        if matches:
            thirdId = matches[0].split(':')[-1].replace("'", '').strip()
        else:
            thirdId = url.split('/')[-1].replace('.html', '').replace('.shtml', '')
        # websiteName
        websiteName = "新浪新闻"

        # channelName
        try:
            channelName = h_head.find('meta', attrs={'property': "article:published_first"})['content'].split(',')[0]
        except:
            try:
               channelName = h_main.header.h2.text.replace('\n', '')
            except:
                try:
                    channelName = h_head.find('meta', attrs={'name': "mediaid"})['content']
                except:
                    channelName = h_main.div['data-title']
        # newsType
        newsType = "news"

        # contentType
        try:
           router_uri = h_head.find('meta', attrs={'name': "router-uri"})['content']
           type = router_uri.split('/')[-2]
        except:
            try:
                type = article.find('div', attrs={'class': "article"})['id']
            except:
                pattern = re.compile("__suda:\s*'.*?\'")
                matches = pattern.findall(h_head.prettify())
                type = matches[0].split(':')[-1].replace("'", '').strip()
        if type == 'artcile': type = 'article'
        contentType = type
        # link
        link = url

        # avatar
        try:
            avatar = article.em.img['src']
        except:
            avatar = ''
        # author
        try:
            author = h_head.find('meta', attrs={'property': "article:author"})['content']
        except:
            author = section.h2.text.replace('\n', '')

        # title
        title = h_head.title.text
        # subTitle
        subTitle = ''
        # desc
        desc = h_head.find('meta', attrs={'name': "description"})['content']
        # publishedTime
        try:
            publishedTime = h_head.find('meta', attrs={'property': "article:published_time"})['content']
            publishedTime = publishedTime.split('+')[0].replace('T', ' ')
        except:
            publishedTime = section.figcaption.span.text.replace('\n', '').replace('发表于 ','')+ ':00'
            publishedTime = publishedTime.replace('/','-')
        #publishedTime = datetime.strptime(publishedTime, '%Y-%m-%d %H:%M:%S')
        #publishedTime = str(int(publishedTime.timestamp()))

        # keywords
        keywords = h_head.find('meta', attrs={'name': "keywords"})['content']

        # content
        try:
            content = article.find('section', attrs={'class': 'art_pic_card art_content'}).text.strip().replace(' ', '')
        except:
            try:
                content = article.find_all('p')
                content = ''.join([p.text for p in content])
            except:
                content = section.find_all('p')
                content = ''.join([p.text for p in content])
        content = re.sub('\n\s*\n', '\n', content)
        #province
        province = ""
        # area
        area = content.split('：')[-1]
        gc = GeonamesCache()
        cities = gc.get_cities()
        city_names =','.join([','.join(city['alternatenames']) for city in list(cities.values())])
        if area in city_names:
           df = cpca.transform([area])
           province = df.to_dict('records')[0]['省']
        else:
             df = cpca.transform([area])
             province = df.to_dict('records')[0]['省']
             area = df.to_dict('records')[0]['区']
             if not area:
                area = df.to_dict('records')[0]['市']
                if not area:
                    area =''
             if not province:
                df1 = cpca.transform([content])
                province = df1.to_dict('records')[0]['省']
                area = df1.to_dict('records')[0]['区']
                if not province:
                    province = ''
                if not area:
                    area = ''
        mark =mark_schema
        commentList =commentList_schema
        sourceType ='新闻资讯'
        values = [thirdId, websiteName, channelName, sourceType,newsType, contentType, link,province, area, avatar,
                  author, title, subTitle, desc, publishedTime, keywords, content,mark,commentList]
        news = dict(zip(news_schema, values))

        return news

    def get_video(self, url, h_head, h_body):
        try:
           b_headers = h_body.find_all('header')
           b_headers1 = b_headers[0]
           b_headers2 = b_headers[1]
        except Exception as e:
           b_headers1 = None
           b_headers2 = None

        news_schema = ['thirdId', 'websiteName', 'channelName','sourceType','newsType', 'contentType', 'link', 'province', 'area',
                       'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content', 'mark',
                       'commentList']
        mark_schema = {'sharecount': 0, 'commentcount': 0, 'likecount': 0, 'favoritecount': 0,
                       'fanscount': 0}
        commentList_schema = []
        # / thirdId
        pattern = re.compile("__docId:\s*'.*?\'")
        matches = pattern.findall(h_head.prettify())
        if matches:
            thirdId = matches[0].split(':')[-1].replace("'", '').strip()
        else:
            thirdId = url.split('/')[-1].replace('.html', '')
        # websiteName
        websiteName = "新浪新闻"

        # channelName
        try:
            channelName = b_headers1.h2.a.text.replace('\n', '')
        except:
            channelName = "新浪新闻"
        channelName = "新浪新闻"
        # newsType
        newsType = "news"

        # contentType
        router_uri = h_head.find('meta', attrs={'name': "router-uri"})['content']
        type = router_uri.split('/')[-2]
        contentType = type
        # link
        link = url
        # avatar
        try:
            avatar = b_headers2.img['src']
        except:
            avatar = ''
        # author
        try:
            author = b_headers2.b.text.replace('\n', '')
        except:
            author = ''
        # title
        title = h_head.title.text.replace('\n', '').strip()
        # subTitle
        subTitle = ''
        # desc
        desc = h_head.find('meta', attrs={'name': "description"})['content']
        # publishedTime
        try:
            publishedTime = h_head.find('meta', attrs={'name': "createtime"})['content']
            #publishedTime = datetime.strptime(publishedTime, '%Y-%m-%d %H:%M:%S')
            #publishedTime = str(int(publishedTime.timestamp()))
        except Exception as e:
            publishedTime = ''

        # keywords
        keywords = h_head.find('meta', attrs={'name': "keywords"})['content']

        # content
        pattern = re.compile('''"videoContent":`.*?\`,''')
        matches = pattern.findall(h_head.prettify())
        if matches:
            content = matches[0].split(':`')[1].replace('`,', '')
        else:
            content = title
        # province
        province = ""
        # area
        area = ""
        #
        mark = mark_schema
        commentList = commentList_schema
        sourceType = '新闻资讯'
        values = [thirdId, websiteName, channelName,sourceType, newsType, contentType, link, province, area, avatar,
                  author, title, subTitle, desc, publishedTime, keywords, content, mark, commentList]
        news = dict(zip(news_schema, values))
        news.update({'videoFlag':1})
        return news

    def get_photo(self,url, html):
        h_head = html.head
        body = html.body
        b_header = body.header
        main = body.main
        articles = main.find_all('article')
        news_schema = ['thirdId', 'websiteName', 'channelName','sourceType','newsType', 'contentType', 'link', 'province', 'area',
                   'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content', 'mark',
                   'commentList']
        mark_schema = {'sharecount': 0, 'commentcount': 0, 'likecount': 0, 'favoritecount': 0,
                       'fanscount': 0}
        commentList_schema = []
        # / thirdId
        pattern = re.compile("__docId:\s*'.*?\'")
        matches = pattern.findall(html.prettify())
        if matches:
            thirdId = matches[0].split(':')[-1].replace("'", '').strip()
        else:
            thirdId = url.split('/')[-1].replace('.html', '')
        # websiteName
        websiteName = "新浪新闻"

        # channelName
        try:
            channelName = h_head.find('meta', attrs={'property': "article:published_first"})['content'].split(',')[0]
        except:
            channelName = b_header.h2.text.replace('\n', '').strip()
        # newsType
        newsType = "资讯"

        # contentType
        router_uri = h_head.find('meta', attrs={'name': "router-uri"})['content']
        type = router_uri.split('/')[-2]
        contentType = type
        # link
        link = url

        # avatar
        avatar = articles[0].em.img['src']
        # author
        author = articles[0].h2.text.replace('\n', '').strip()
        # title
        title = h_head.title.text.replace('\n', '').strip()
        # subTitle
        subTitle = ''
        # desc
        desc = html.find('meta', attrs={'name': "description"})['content']
        # publishedTime
        publishedTime = articles[0].time.text.replace('\n', '').replace(' ','')
        now = datetime.now()
        year = now.year
        month = now.month
        if month >= int(publishedTime.split('月')[0].replace('0','')):
           publishedTime = str(year)+'-'+publishedTime.replace('月','-').replace('日',' ')+':00'
        else:
           publishedTime = str(year-1)+'-'+publishedTime.replace('月','-').replace('日',' ')+':00'
        # keywords
        keywords = html.find('meta', attrs={'name': "keywords"})['content']
        # content
        content = articles[1].text
        content = re.sub('\n\s*\n', '\n', content)
        #province
        province = ""
        # area
        area = ""
        #
        mark = mark_schema
        commentList = commentList_schema
        sourceType = '新闻资讯'
        values = [thirdId, websiteName, channelName, sourceType,newsType, contentType, link, province, area, avatar,
                  author, title, subTitle, desc, publishedTime, keywords, content, mark, commentList]
        news = dict(zip(news_schema, values))
        return news
    def get_group_news(self,url):
        headers = {
            'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
            'Accept': 'application/json',
            'Host': 'newsapp.sina.cn',
            'Connection': 'keep-alive'
        }
        news_schema = ['thirdId', 'websiteName', 'channelName', 'sourceType','newsType', 'contentType', 'link', 'province', 'area',
                       'avatar', 'author', 'title', 'subTitle', 'desc', 'publishedTime', 'keywords', 'content', 'mark',
                       'commentList']
        mark_schema = {'sharecount': 0, 'commentcount': 0, 'likecount': 0, 'favoritecount': 0,
                       'fanscount': 0}
        commentList_schema = {"area":"","avatar":"","author":"","content":"","mark":{"sharecount":0,"commentcount":0,"likecount":0,"favoritecount":0,"fanscount":0}}
        self.headers = headers
        response = self.request(url)
        try:
            response = json.loads(ftfy.fix_text(response.content.decode(encoding='utf-8')))
        except:
            response = json.loads(response)
        datas = response['data'][1:]
        datas = [{'mid':data['info']['columnInfo']['mid'],'dataid':data['base']['base']['dataid'].split(':')[-1],'url':data['base']['base']['url'],'text':data['info']['text'],'mediaInfo':data['info']['mediaInfo'],'comm':data['info']['interactionInfo']['comment'],'likeInfo':data['info']['interactionInfo']['likeInfo'],'fansNum':data['info']['columnInfo']['fansNum']} for data in datas]
        commids = [data['comm']['commentId'] for data in datas]
        comments = [self.get_comments(commid) for commid in commids]
        contents = [self.get_group_news_content(data['url']) for data in datas]
        items =[]
        for item in datas:
            dataid = item['dataid']
            item_comms = [comm[dataid] for comm in comments if dataid == list(comm.keys())[0]][0]
            commentLists = [
                {"area": "%s" %item_comm['area'],
                 "avatar": "%s" %item_comm['profile_img'],
                 "author": "%s" %item_comm['nick'],
                 "content": "%s" %item_comm['content'],
                 "mark": {"sharecount": 0,
                          "commentcount": int(item_comm['count_layer']),
                          "likecount": int(item_comm['agree']),
                          "favoritecount": 0,
                          "fanscount": 0
                          }
                 }  for item_comm in item_comms['cmntlist']]
            if 'commentCount' not in list(item['comm'].keys()):
                item['comm']['commentCount'] ='0'
            if 'count' not in list(item['likeInfo'].keys()):
                item['likeInfo']['count'] = '0'
            mark = {'sharecount': 0, 'commentcount': int(item['comm']['commentCount']), 'likecount': int(item['likeInfo']['count']), 'favoritecount': 0,
             'fanscount': item['fansNum']}
            item_content = [content[dataid] for content in contents if dataid == list(content.keys())[0]][0]
            if 'ipHome' not in list(item['mediaInfo'].keys()):
                item['mediaInfo']['ipHome'] =''
            new = [dataid,"新浪新闻","","社交平台","社交","other",item['url'],"",item['mediaInfo']['ipHome'],item['mediaInfo']['avatar'],item['mediaInfo']['name'],"","",item['text'],"",item_content['keywords'],item_content['text'],mark,commentLists]
            new = dict(zip(news_schema, new))
            items.append(new)
        return items

    def get_comments(self,commentId):
        headers = {
            'User-Agent': 'Apifox/1.0.0 (https://apifox.com)',
            'Accept': 'application/json',
            'Host': 'comment5.sina.cn',
            'Connection': 'keep-alive'
        }
        self.headers = headers
        newsid = commentId.split('_')[0]
        url = "https://comment5.sina.cn/page/info?channel=ds&newsid="+ newsid + "&commentId=" + commentId + "&thread=2&t_size=2&list=hot"
        response = self.request(url)
        try:
            response = json.loads(response)
            comments = { response['result']['news']['url']:{'cmntlist': response['result']['cmntlist']}}
        except:
            comments = None
        return comments

    def get_group_news_content(self,url):
        try:
           response = self.request(url)
           soup = BeautifulSoup(response, 'html.parser')
           head = soup.head
           keywords = head.find('meta', attrs={'name': "keywords"})['content']
           pattern = re.compile("SM=\{.*?\}}}}")
           response = self.praser_response(response, pattern)
           #print(response)
           dataid = response['base']['base']['dataid'].split(':')[-1]
           text = response['weibo']['info']['text']
           content = {dataid:{'keywords':keywords,'text': text}}
        except Exception as e:
           #content = None
           raise e
        return content

    #解析新闻本体
    def praser_news(self,url):
        global data
        data = None
        self.url = url
        content = self.request(self.url)
        #print (content)
        if content:
           soup = BeautifulSoup(content, 'html.parser')
           head = soup.head
           try:
               router_uri = head.find('meta', attrs={'name': "router-uri"})['content']
               type = router_uri.split('/')[-2]
           except:
               try:
                  type = soup.body.find('div', attrs={'class': "article"})['id']
               except:
                  pattern = re.compile("__suda:\s*'.*?\'")
                  matches = pattern.findall(head.prettify())
                  type = matches[0].split(':')[-1].replace("'",'').strip()
           print (type)
           if type == 'artcile': type = 'article'
           if type == 'article':
               try:
                   body = soup.body
                   if body.main:
                      main = body.main
                   else:
                      main = soup.body
                   data = self.get_article(self.url, head, main)
               except Exception as e:
                   raise e
           elif type == 'video':
               try:
                   body = soup.body
                   data = self.get_video(self.url, head, body)
               except Exception as e:
                   raise e
           elif type == 'photo':
               try:
                   html = soup.html
                   data = self.get_photo(self.url, html)
               except Exception as e:
                   raise e
           elif type == 'group':
               try:
                   pattern = re.compile("SM = \{.*?\</script>")
                   datas = self.praser_response(content, pattern)
                   print (datas)
                   title = datas['meta']['title']
                   dataid = datas['meta']['dataid']
                   cTime = datas['meta']['cTime']
                   channelName = datas['components'][1]['meta']['title']
                   blog_api_url = "https://newsapp.sina.cn/forum/list?dataid=" + dataid + "&tabId=theme_hot&cursor="
                   #这里写请求接口逻辑
                   blog_articles = self.get_group_news(blog_api_url)
                   blog_articles = pd.DataFrame.from_dict(blog_articles)
                   blog_articles['title'] = title
                   blog_articles['channelName'] = channelName
                   blog_articles['publishedTime'] = cTime
                   data = blog_articles.to_dict(orient='records')
               except Exception as e:
                   raise e
        return data

def main():
    config = {
        "sourceCode": "sina",
        "workName": "sina_work_1",
        "ip": "192.168.19.158",
        "taskJob": "mp_sina_h5",
        "collectTime": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    msg_schema = {'config': None, 'news': None}
    msgs = []
    p = SinaSpider()
    hotlist = p.get_hotlist('https://sinanews.sina.cn/h5/top_news_list.d.html')  # 得到列表集合
    for news in hotlist:
        url = news['url']
        print(url)
        news = p.get_newslist(url)
        # print (news)
        for new in news:
            print(new)
            if new['url'] != '':
                try:
                    res = p.praser_news(new['url'])
                    if isinstance(res, dict):
                        msgs.append(res)
                    else:
                        msgs.extend(res)
                except Exception as e:
                    print(e)
                    pass
        if len(msgs) >0:
           msg_schema['config'] = config
           msg_schema['news'] = msgs
           msg = str(json.dumps(msg_schema, ensure_ascii=False))
           k = Kafka(['192.168.19.112:9092','192.168.19.113:9092','192.168.19.114:9092'], 'raw_news')
           print(f'sendMsg:{msg}')
           k.send_message(msg)
           msgs =[]
        else:
           print("No datas need to push!")

    #print(msgs)

while True:
    while True:
        try:
            main()
            time.sleep(600)
        except Exception as e:
            print(f"An error occurred: {e}")
            time.sleep(600)  # 重启间隔为5分钟






























