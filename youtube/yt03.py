#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/3/31 17:14
# @Author  : CUI liuliu
# @File    : yt03.py

import yt_dlp
import os

'''
用于下载YouTube和B站视频
修改对应网站的cookie和输出路径

'''
# ==================================

url_list = [
    "https://www.youtube.com/playlist?list=PLxKIAPWA4Gegm_8Ei48k1rCdhSk6t-FdQ",
    "https://www.youtube.com/playlist?list=PLxKIAPWA4GegdsofSzjD__73Lkz0uqNkv"
]

yt_cookie = r"D:\PycharmProjects\pythonProject\youtube\yt_cookies.txt"  # 使用原始字符串防止转义
bili_cookie = r"D:\PycharmProjects\pythonProject\youtube\bilibli.txt"
output_directory = r"F:\YoutubeDownloads"  # 自定义输出目录

# ==================================
def download_youtube_video(url, cookie_file, output_path):


    # 配置yt-dlp的选项
    ydl_opts = {
        'cookiefile': cookie_file,  # 使用Cookie文件
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',  # 最高画质选择逻辑
        'outtmpl': os.path.join(output_path, '%(title)s.%(ext)s'),  # 自定义输出路径
        'merge_output_format': 'mp4',  # 合并为mp4格式
        'retries': 10,  # 重试次数
        'noprogress': False,  # 显示进度条
        'progress_hooks': [progress_hook],  # 进度回调
        'ignoreerrors': True,  # 忽略错误继续
        'writethumbnail': True,  # 下载封面
        'postprocessors': [
            {  # 嵌入封面
                'key': 'EmbedThumbnail',
                'already_have_thumbnail': False
            },
            {  # 转换元数据
                'key': 'FFmpegMetadata'
            }
        ]
    }

    try:
        # 创建输出目录（如果不存在）
        os.makedirs(output_path, exist_ok=True)

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            # 添加headers避免被识别为机器人
            ydl.params.update({
                'http_headers': {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    'Accept-Language': 'en-US,en;q=0.9'
                }
            })
            ydl.download([url])
        print("\n✅ 视频下载成功！")
    except Exception as e:
        print(f"\n❌ 下载失败: {str(e)}")


def progress_hook(d):
    """下载进度回调函数"""
    if d['status'] == 'downloading':
        percent = d.get('_percent_str', 'N/A')
        speed = d.get('_speed_str', 'N/A')
        eta = d.get('_eta_str', 'N/A')
        print(f"\r下载进度: {percent} | 速度: {speed} | 剩余时间: {eta}", end='', flush=True)


if __name__ == "__main__":
    # 配置参数（按需修改）

    # video_url = "https://www.youtube.com/playlist?list=PLxKIAPWA4Gei3F9q8-P3t3xCm7g5IDQ1b"
    for video_url,i in enumerate(url_list):
        if ".bilibili." in video_url:
            part = video_url.split('/')[:-1]
            out_path = os.path.join(output_directory,f"bilibili_{part}")
            os.makedirs(out_path,exist_ok=True)
            # 开始下载
            print("=" * 40)
            print(f"开始下载任务\nURL: {video_url}\n保存路径: {output_directory}")
            print("=" * 40)

            download_youtube_video(video_url, bili_cookie, out_path)

        if ".youtube." in video_url:
            out_path = os.path.join(output_directory,f"youtube_{i}")
            os.makedirs(out_path,exist_ok=True)
            # 开始下载
            print("=" * 40)
            print(f"开始下载任务\nURL: {video_url}\n保存路径: {output_directory}")
            print("=" * 40)

            download_youtube_video(video_url, bili_cookie, out_path)
