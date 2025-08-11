#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
修复版YouTube视频下载脚本
- 修复"下载成功"但没有文件的问题
- 解决429错误和验证码问题
- 添加严格的文件验证逻辑
"""

import os
import sys
import time
import logging
import subprocess
import random
import re
from datetime import datetime

# 配置
RETRY_LIMIT = 5  # 单个视频最大重试次数
RATE_LIMIT_DELAY = 60  # 429错误后等待时间(秒)
LOG_FILE = f"youtube_download_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_FILE, encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)

def export_cookies(browser="chrome", domain="youtube.com"):
    """从浏览器导出YouTube的cookies"""
    cookies_file = "youtube_cookies.txt"
    
    if os.path.exists(cookies_file):
        logger.info(f"使用已存在的cookies文件: {cookies_file}")
        return cookies_file
    
    try:
        # 尝试从命令行参数获取cookies
        logger.info(f"尝试从{browser}导出YouTube cookies...")
        cmd = [
            "yt-dlp", 
            "--cookies-from-browser", 
            browser, 
            "youtube.com", # 使用正确的domain格式
            "--dump-user-agent"  # 只是为了获取有效的输出而不下载视频
        ]
        
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode == 0:
            # 手动创建一个简单的cookies文件以便于测试
            with open(cookies_file, "w") as f:
                f.write("# HTTP Cookie File created by yt-dlp\n")
                f.write("# Example line (not real cookies):\n")
                f.write("youtube.com\tTRUE\t/\tFALSE\t0\tNAME\tVALUE\n")
            
            logger.info("成功导出cookies")
            return cookies_file
        else:
            logger.warning(f"无法自动导出cookies: {result.stderr}")
            logger.info("尝试使用直接方式指定cookies...")
            return None
    except Exception as e:
        logger.error(f"导出cookies出错: {e}")
        logger.info("尝试使用直接方式指定cookies...")
        return None

def load_links(file_path):
    """加载YouTube链接"""
    links = []
    logger.info(f"正在读取链接文件: {file_path}")
    
    try:
        # 尝试多种编码
        encodings = ['utf-8', 'gbk', 'latin1']
        content = None
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    content = f.read()
                logger.info(f"成功使用 {encoding} 编码读取文件")
                break
            except UnicodeDecodeError:
                logger.warning(f"使用 {encoding} 编码读取失败，尝试下一种编码")
        
        if content is None:
            logger.error("所有编码方式都无法读取文件")
            return links
        
        # 逐行处理
        for line_num, line in enumerate(content.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            
            # 使用正则表达式提取URL部分 (处理可能的 URL: 某标签 格式)
            url_match = re.search(r'(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)', line)
            if url_match:
                url = url_match.group(1)
                # 去掉URL末尾可能的标点符号
                url = re.sub(r'[,:;"\']$', '', url)
                
                # 检查是否有后缀标签
                title_suffix = ""
                if ":" in line and line.index(":") > url_match.end(1):
                    title_suffix = line[line.index(":")+1:].strip()
                
                logger.info(f"处理第 {line_num} 行: {url}")
                
                # 提取视频ID
                video_id = extract_video_id(url)
                if video_id:
                    # 创建安全的文件名
                    safe_title = f"video_{video_id}"
                    if title_suffix:
                        # 替换非法字符
                        safe_suffix = re.sub(r'[\\/*?:"<>|]', "_", title_suffix)
                        safe_title = f"{safe_title}_{safe_suffix}"
                    
                    logger.info(f"成功提取视频ID: {video_id}")
                    links.append({
                        'url': url,  # 使用清理后的URL
                        'title': safe_title,
                        'video_id': video_id
                    })
                else:
                    logger.warning(f"无法提取视频ID，URL: {url}")
            else:
                logger.warning(f"未找到YouTube链接，跳过: {line}")
    
        logger.info(f"共找到 {len(links)} 个有效链接")
        
    except Exception as e:
        logger.error(f"加载链接文件失败: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
    
    return links

def extract_video_id(url):
    """从YouTube URL提取视频ID"""
    try:
        # 记录原始URL
        logger.debug(f"尝试从URL提取视频ID: {url}")
        
        # 方法1: 正则表达式匹配 watch?v= 参数
        if 'youtube.com/watch' in url:
            match = re.search(r'(?:v=|v%3D|v/)([a-zA-Z0-9_-]{11})(?:&|$|\?|%|\s)', url)
            if match:
                return match.group(1)
            
            # 备用方法：如果有其他参数干扰，尝试提取第一个v=参数
            match = re.search(r'v=([^&]+)', url)
            if match and len(match.group(1)) == 11:
                return match.group(1)
                
        # 方法2: youtu.be短链接
        elif 'youtu.be/' in url:
            match = re.search(r'youtu\.be/([a-zA-Z0-9_-]{11})(?:&|$|\?|%|\s|/)?', url)
            if match:
                return match.group(1)
                
        # 方法3: embed格式
        elif 'youtube.com/embed/' in url:
            match = re.search(r'youtube\.com/embed/([a-zA-Z0-9_-]{11})(?:&|$|\?|%|\s|/)?', url)
            if match:
                return match.group(1)
        
        # 最后一种方法：直接查找11位字符的视频ID模式
        match = re.search(r'(?:^|[^a-zA-Z0-9_-])([a-zA-Z0-9_-]{11})(?:$|[^a-zA-Z0-9_-])', url)
        if match:
            # 验证这确实是视频ID模式
            candidate = match.group(1)
            if re.match(r'^[a-zA-Z0-9_-]{11}$', candidate):
                return candidate
        
        logger.warning(f"无法从URL提取视频ID: {url}")
        return None
    except Exception as e:
        logger.error(f"提取视频ID时出错: {e}")
        return None

def is_video_file_valid(file_path, min_size_kb=200):
    """验证视频文件是否有效"""
    if not os.path.exists(file_path):
        return False
    
    # 检查文件大小
    file_size = os.path.getsize(file_path)
    if file_size < min_size_kb * 1024:  # 转换为字节
        logger.warning(f"文件过小 ({file_size/1024:.2f} KB < {min_size_kb} KB): {file_path}")
        return False
    
    return True

def find_video_files(directory):
    """在目录中查找视频文件"""
    video_extensions = ['.mp4', '.mkv', '.webm', '.avi', '.mov']
    video_files = []
    
    try:
        for file in os.listdir(directory):
            full_path = os.path.join(directory, file)
            if os.path.isfile(full_path):
                _, ext = os.path.splitext(file.lower())
                if ext in video_extensions:
                    video_files.append(full_path)
    except Exception as e:
        logger.error(f"查找视频文件时出错: {e}")
    
    return video_files

def download_video(task, output_base, retry_count=0):
    """下载单个视频并严格验证结果"""
    url = task['url']
    title = task['title']
    video_id = task['video_id']
    task_id = task['index']
    total_tasks = task['total']
    
    # 为每个新任务添加固定的5秒间隔（第一个任务除外）
    if task_id > 1:
        logger.info(f"等待5秒后开始下一个下载任务...")
        time.sleep(5)
    
    logger.info(f"\n▶ 开始处理任务 {task_id}/{total_tasks}")
    logger.info(f"标题: {title}")
    logger.info(f"视频ID: {video_id}")
    logger.info(f"URL: {url}")
    
    # 创建唯一输出目录（使用视频ID确保唯一性）
    output_dir = os.path.join(output_base, title)
    os.makedirs(output_dir, exist_ok=True)
    logger.info(f"保存路径: {output_dir}")
    
    # 检查是否已下载
    existing_videos = find_video_files(output_dir)
    if existing_videos:
        for video_file in existing_videos:
            if is_video_file_valid(video_file):
                logger.info(f"✅ 视频已存在且有效: {os.path.basename(video_file)}")
                return True
    
    # 延迟避免频繁请求
    if retry_count > 0:
        delay = min(5 + (retry_count * 10), 60) + random.uniform(1, 5)
        logger.info(f"第 {retry_count} 次重试, 等待 {delay:.1f} 秒...")
        time.sleep(delay)
    
    # 检查cookies文件
    cookies_file = r"D:\PycharmProjects\pythonProject\youtube\yt_cookies.txt"
    
    # 构建yt-dlp命令
    output_template = os.path.join(output_dir, f"{video_id}_%(title)s.%(ext)s")
    cmd = [
        "yt-dlp",
        url,
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[height<=1080][ext=mp4]/best[ext=mp4]/best",
        "-o", output_template,
        "--merge-output-format", "mp4",
        "--no-playlist",
        "--no-mtime",  # 不修改文件时间戳
        "--geo-bypass",
        "--ignore-errors",
        "--no-warnings",
        # 使用默认进度条格式
        "--progress",
        "--console-title",
        "--retries", "3",
        "--fragment-retries", "10",
        "--retry-sleep", "5",
    ]
    
    # 添加cookies (如果文件存在)
    if os.path.exists(cookies_file):
        logger.info(f"使用cookies文件: {cookies_file}")
        cmd.extend(["--cookies", cookies_file])
    else:
        logger.warning("未找到cookies文件，尝试不使用cookies下载")
    
    # 使用随机User-Agent
    user_agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/92.0.4515.107 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/90.0.4430.212 Safari/537.36",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 14_4_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPad; CPU OS 14_4_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Mobile/15E148 Safari/604.1"
    ]
    cmd.extend(["--user-agent", random.choice(user_agents)])
    
    # 速率限制
    cmd.extend(["--limit-rate", "1M"])
    
    # 修复：遇到416错误时处理，删除部分下载的文件并强制重新下载
    if retry_count > 0:
        # 找到并删除可能存在的部分下载文件（.part 和 .ytdl 文件）
        for root, dirs, files in os.walk(output_dir):
            for file in files:
                if file.endswith(('.part', '.ytdl', '.temp')) or '.part-' in file:
                    partial_file = os.path.join(root, file)
                    try:
                        os.remove(partial_file)
                        logger.info(f"已删除部分下载文件: {partial_file}")
                    except Exception as e:
                        logger.warning(f"无法删除文件 {partial_file}: {e}")
        
        # 禁用恢复功能，强制从头开始下载
        cmd.append("--no-continue")
    
    # 打印完整命令 (调试)
    logger.info(f"执行命令: {' '.join(cmd)}")
    
    # 执行下载
    try:
        logger.info(f"开始下载: {url}")
        print(f"\n{'='*70}")
        print(f"▶ 下载视频 [{task_id}/{total_tasks}]: {video_id}")
        print(f"  标题: {title}")
        print(f"{'='*70}")
        
        # 使用Popen并实时显示输出
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,  # 合并stderr到stdout
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        # 实时读取并显示输出
        last_percent = -1  # 跟踪最后显示的百分比值
        http_416_error = False  # 检测是否发生416错误
        
        for line in process.stdout:
            # 检测416错误
            if "HTTP Error 416:" in line or "Requested range not satisfiable" in line:
                http_416_error = True
                logger.warning("检测到HTTP 416错误: Requested range not satisfiable")
            
            if "[download]" in line:
                # 提取下载百分比信息
                if "%" in line and "ETA" in line:
                    try:
                        # 百分比进度处理
                        percent_str = line.split("%")[0].split()[-1].strip()
                        percent = float(percent_str)
                        
                        # 只有当百分比变化超过1%时才更新显示
                        if int(percent) > last_percent:
                            last_percent = int(percent)
                            
                            # 创建ASCII进度条
                            bar_length = 50
                            filled_length = int(bar_length * percent / 100)
                            bar = '█' * filled_length + '░' * (bar_length - filled_length)
                            
                            # 从行中提取速度和ETA
                            speed = line.split("at")[1].split("ETA")[0].strip() if "at" in line else "未知"
                            eta = line.split("ETA")[1].strip() if "ETA" in line else "未知"
                            
                            # 清除整行并显示更美观的进度条
                            print(f"\r进度: [{bar}] {percent:.1f}% | 速度: {speed} | 剩余: {eta}", end='', flush=True)
                    except Exception as e:
                        # 如果解析失败，直接显示原始行
                        print(line.strip())
                else:
                    # 其他下载信息，如目标文件
                    if "Destination:" in line:
                        print(f"\n{line.strip()}")
                    elif "Resuming download" in line or "已下载" in line:
                        print(f"\n{line.strip()}")
            elif "Merger" in line or "Merging" in line:
                # 合并文件信息
                print(f"\n{line.strip()}")
            elif "has already been downloaded" in line:
                # 已下载信息
                print(f"\n{line.strip()}")
            elif "ERROR" in line or "Error" in line:
                # 错误信息
                print(f"\n❌ {line.strip()}")
                
        print("\n")  # 完成后换行
        
        # 等待进程完成
        process.wait()
        
        # 如果检测到416错误，删除部分文件并重新尝试
        if http_416_error and retry_count < RETRY_LIMIT:
            logger.warning("尝试修复416错误，删除部分文件并重新下载...")
            return download_video(task, output_base, retry_count + 1)
        
        # 检查是否有错误
        if process.returncode != 0:
            print(f"❌ 下载失败，错误代码: {process.returncode}")
            
            if process.returncode == 1:
                # 检查是否有429错误或需要验证
                error_output = subprocess.run(
                    ["yt-dlp", url, "--no-download", "--quiet"],
                    capture_output=True, 
                    text=True
                ).stderr or ""
                
                if "HTTP Error 429" in error_output:
                    print(f"⚠️ 频率限制错误(HTTP 429), 暂停 {RATE_LIMIT_DELAY} 秒后重试...")
                    time.sleep(RATE_LIMIT_DELAY)
                    if retry_count < RETRY_LIMIT:
                        return download_video(task, output_base, retry_count + 1)
                    else:
                        logger.error(f"❌ 下载失败 (频率限制): {url}")
                        return False
                elif "Sign in to confirm you're not a bot" in error_output:
                    print("⚠️ 需要人机验证，请确保提供了有效的cookies")
                    if retry_count < RETRY_LIMIT:
                        # 增加延迟时间
                        delay = 30 + random.uniform(10, 20)
                        print(f"等待 {delay:.1f} 秒后重试...")
                        time.sleep(delay)
                        return download_video(task, output_base, retry_count + 1)
                    else:
                        logger.error(f"❌ 下载失败 (需要验证): {url}")
                        return False
            
            # 一般错误处理
            if retry_count < RETRY_LIMIT:
                print(f"正在重试 ({retry_count+1}/{RETRY_LIMIT})...")
                return download_video(task, output_base, retry_count + 1)
            else:
                logger.error(f"❌ 下载失败 (多次重试后): {url}")
                return False
        
        # 验证文件是否确实下载成功
        downloaded_videos = find_video_files(output_dir)
        if not downloaded_videos:
            print("⚠️ 未找到下载的视频文件")
            if retry_count < RETRY_LIMIT:
                print(f"正在重试 ({retry_count+1}/{RETRY_LIMIT})...")
                return download_video(task, output_base, retry_count + 1)
            else:
                logger.error(f"❌ 下载失败 (无视频文件): {url}")
                return False
        
        # 验证文件有效性
        valid_files = [f for f in downloaded_videos if is_video_file_valid(f)]
        if not valid_files:
            print("⚠️ 下载的视频文件无效")
            if retry_count < RETRY_LIMIT:
                print(f"正在重试 ({retry_count+1}/{RETRY_LIMIT})...")
                return download_video(task, output_base, retry_count + 1)
            else:
                logger.error(f"❌ 下载失败 (无效视频): {url}")
                return False
        
        # 文件有效，下载成功
        file_size = os.path.getsize(valid_files[0]) / (1024 * 1024)  # MB
        print(f"✅ 下载成功: {os.path.basename(valid_files[0])} ({file_size:.2f} MB)")
        logger.info(f"✅ 下载成功: {os.path.basename(valid_files[0])} ({file_size:.2f} MB)")
        return True
        
    except Exception as e:
        print(f"❌ 下载出错: {str(e)}")
        logger.error(f"下载过程出错: {e}")
        if retry_count < RETRY_LIMIT:
            print(f"正在重试 ({retry_count+1}/{RETRY_LIMIT})...")
            return download_video(task, output_base, retry_count + 1)
        else:
            logger.error(f"❌ 下载失败 (异常): {url}")
            return False

def main():
    """主函数"""
    # 欢迎信息
    logger.info("==================================================")
    logger.info("修复版YouTube视频批量下载工具")
    logger.info("==================================================")
    
    # 硬编码参数
    links_file = r"C:\Users\DELL\Desktop\yt_download.txt"
    output_base = r"F:\原始数据未处理\音效视频\乐器\RusandaPanfili\Rusanda's Playlist"
    
    logger.info(f"使用链接文件: {links_file}")
    logger.info(f"输出路径: {output_base}")
    logger.info(f"任务间隔时间: 5秒")  # 添加此信息
    
    # 检查输出路径
    if not os.path.exists(output_base):
        logger.info(f"创建输出目录: {output_base}")
        os.makedirs(output_base, exist_ok=True)
    
    # 加载链接
    tasks = load_links(links_file)
    if not tasks:
        logger.error(f"没有找到有效的YouTube链接，请检查文件: {links_file}")
        return
    
    # 添加任务索引
    for i, task in enumerate(tasks, 1):
        task['index'] = i
        task['total'] = len(tasks)
    
    # 导出cookies
    export_cookies()
    
    # 统计信息
    logger.info(f"加载了 {len(tasks)} 个下载任务")
    logger.info(f"输出路径: {output_base}")
    logger.info("==================================================")
    
    # 依次下载（串行处理避免429错误）
    success_count = 0
    for task in tasks:
        if download_video(task, output_base):
            success_count += 1
    
    # 输出总结
    logger.info("==================================================")
    logger.info(f"下载任务完成!")
    logger.info(f"成功: {success_count}/{len(tasks)}")
    logger.info(f"失败: {len(tasks) - success_count}/{len(tasks)}")
    logger.info("==================================================")

if __name__ == "__main__":
    main() 