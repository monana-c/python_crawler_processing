#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/3/31 18:05
# @Author  : CUI liuliu
# @File    : yt_plus02.py


import yt_dlp
import os
import logging
from datetime import datetime, time
from urllib.parse import urlparse
import time
# ===================== 配置区域 =====================
url_list = {
    # "https://www.youtube.com/playlist?list=PLzHmQ3xFKojVzaDMFss8DRo2jxEKIqqlT":"Relaxing Nature Drone Videos",
    # "https://www.youtube.com/playlist?list=PLzHmQ3xFKojWLbJI_rjAlcHvrvI32VP9Y":"This videos are made for BIG TV Screens",
    # "https://www.youtube.com/playlist?list=PLzHmQ3xFKojVvo0ogD6GmF8PkoGQgMSbZ":"Most Viewed FPV Drone Videos",
    # "https://www.youtube.com/playlist?list=PLzHmQ3xFKojWwPg4ypTo_hzid7ntVZDrA":"5K and more",
    "https://www.bilibili.com/video/BV1Np4y1H7Kt/?spm_id_from=333.337.search-card.all.click":"01",
}

cookies_config = {
    "youtube": r"D:\PycharmProjects\pythonProject\youtube\yt_cookie2.txt",
    "bilibili": r"D:\PycharmProjects\pythonProject\bilibili\bili_cookies.txt"
}

output_base = r"F:\VideoDownloads"  # 下载根目录
log_path = r"F:\VideoDownloads\download_logs"  # 日志目录
max_retries = 3  # 单个视频最大重试次数


# ===================================================

# 初始化日志系统
def setup_logger():
    os.makedirs(log_path, exist_ok=True)
    log_file = os.path.join(log_path, f"download_{datetime.now().strftime('%Y%m%d')}.log")

    logger = logging.getLogger("VideoDownloader")
    logger.setLevel(logging.INFO)

    # 文件处理器
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_formatter)

    # 控制台处理器
    console_handler = logging.StreamHandler()
    console_formatter = logging.Formatter('%(levelname)s: %(message)s')
    console_handler.setFormatter(console_formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


logger = setup_logger()


def get_platform(url):
    """判断URL所属平台"""
    # domain = urlparse(url).netloc.lower()
    if 'youtube' in url:
        return 'youtube'
    elif 'bilibili' in url:
        return 'bilibili'
    else:
        raise ValueError(f"不支持的平台: {url}")


def get_ydl_opts(platform, output_path):
    """获取平台专用配置（已移除固定格式选择）"""
    common_opts = {
        'outtmpl': os.path.join(output_path, '%(title)s.%(ext)s'),
        'retries': 15,  # 增加总重试次数
        'fragment_retries': 20,  # 增加分片重试次数
        'ignoreerrors': True,
        'noprogress': True,
        'progress_hooks': [progress_hook],
        'logger': logger,
        'postprocessors': [{
            'key': 'FFmpegMetadata',
            'add_metadata': True
        }],

        # 网络优化参数
        'concurrent_fragment': 6,  # 并发下载分片数
        'ratelimit': None,  # 禁用速率限制
        'buffersize': 16 * 1024 * 1024,  # 16MB下载缓冲
        'http_chunk_size': 8 * 1024 * 1024,  # 8MB分块下载
        # 超时设置
        'socket_timeout': 30,
        'format_sort': ['vcodec:vp9', 'height', 'fps'],  # 显式指定排序优先级
        'allow_multiple_video_streams': True,
        'allow_multiple_audio_streams': True,
        'check_formats': 'selected',  # 验证格式可用性
        'extractor_args': {
            'youtube': {
                'player_skip': ['ios'],  # 避免移动端低质量格式
                'skip': ['dash', 'hls']
            }
        }

    }

    # 平台头信息配置
    if platform == 'youtube':
        common_opts.update({
            'cookiefile': cookies_config['youtube'],
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept-Language': 'en-US,en;q=0.9'
            }
        })
    elif platform == 'bilibili':
        common_opts.update({
            'cookiefile': cookies_config['bilibili'],
            'http_headers': {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Referer': 'https://www.bilibili.com/'
            }
        })
    return common_opts


def select_best_formats(formats):
    """智能选择最佳音视频组合（增强版）"""
    # 有效性验证：排除无法下载的格式
    valid_formats = [
        f for f in formats
        if not f.get('is_unavailable')
           and f.get('protocol') in ('https', 'http')
    ]

    # 视频流筛选增强逻辑
    video_streams = []
    for f in valid_formats:
        if f.get('vcodec') == 'none':
            continue  # 跳过纯音频流

        # 标准化分辨率数据（处理类似'2160p'的字符串）
        height = f.get('height') or 0
        if isinstance(height, str) and height.endswith('p'):
            height = int(height[:-1])
        f['_calc_height'] = height

        # 计算综合质量分（分辨率 + 帧率 + 码率）
        fps = float(f.get('fps', 0))
        vbr = float(f.get('vbr', 0))
        f['_video_score'] = (
                height * 10000 +  # 分辨率权重最大
                fps * 100 +
                vbr
        )

        video_streams.append(f)

    # 视频排序：质量分 > 编码优先级（AV1 > VP9 > H265 > H264）
    video_streams.sort(key=lambda x: (
        -x['_video_score'],
        -_codec_priority(x.get('vcodec', ''))
    ))

    # 音频流筛选增强逻辑
    audio_streams = []
    for f in valid_formats:
        if f.get('acodec') == 'none':
            continue  # 跳过纯视频流

        # 计算音频质量分（比特率 + 采样率）
        abr = float(f.get('abr', 0))
        asr = float(f.get('asr', 0)) if f.get('asr') else 0
        f['_audio_score'] = abr * 1000 + asr

        audio_streams.append(f)

    # 音频排序：质量分 > 编码优先级（Opus > AAC > MP3）
    audio_streams.sort(key=lambda x: (
        -x['_audio_score'],
        -_audio_codec_priority(x.get('acodec', ''))
    ))

    # 最佳组合选择逻辑
    best_video = video_streams[0] if video_streams else None
    best_audio = audio_streams[0] if audio_streams else None

    # 有效性验证：检查格式是否可合并
    if best_video and best_audio:
        if _check_compatibility(best_video, best_audio):
            return f"{best_video['format_id']}+{best_audio['format_id']}"

    # 回退策略：尝试选择最佳单文件
    fallback = max(
        valid_formats,
        key=lambda x: x.get('width', 0) * x.get('height', 0) * float(x.get('fps', 1)) + float(x.get('abr', 0)),
        default=None
    )
    return fallback['format_id'] if fallback else 'best'


def _codec_priority(codec: str) -> int:
    """视频编码器优先级"""
    codec = codec.split('.')[0].lower()
    return {
        'av01': 4,  # AV1编码优先
        'vp9': 3,
        'h265': 2,
        'hevc': 2,
        'h264': 1,
        'avc': 1,
    }.get(codec, 0)


def _audio_codec_priority(codec: str) -> int:
    """音频编码器优先级"""
    codec = codec.split('.')[0].lower()
    return {
        'opus': 3,
        'flac': 2,
        'aac': 2,
        'mp3': 1,
    }.get(codec, 0)


def _check_compatibility(video_fmt, audio_fmt) -> bool:
    """增强版兼容性检测"""
    video_ext = video_fmt.get('ext', '')
    audio_ext = audio_fmt.get('ext', '')

    # FFmpeg支持跨格式合并的组合
    cross_compatible = [
        ('webm', 'webm'),
        ('mp4', 'm4a'),
        ('mkv', 'opus')
    ]

    return (video_ext, audio_ext) in cross_compatible or video_ext == audio_ext


def progress_hook(d):
    """自定义进度回调"""
    if d['status'] == 'downloading':
        info = (
            f"进度: {d.get('_percent_str', 'N/A')} | "
            f"速度: {d.get('_speed_str', 'N/A')} | "
            f"剩余时间: {d.get('_eta_str', 'N/A')}"
        )
        logger.info(info)


def safe_download(url, output_path):
    """带重试机制的下载函数"""
    platform = get_platform(url)
    ydl_opts = get_ydl_opts(platform, output_path)

    for attempt in range(max_retries):
        try:
            # 第一阶段：获取格式信息
            with yt_dlp.YoutubeDL({**ydl_opts, 'skip_download': True}) as ydl:
                info_dict = ydl.extract_info(url, download=False)

                # 添加格式排序日志
                if info_dict and 'formats' in info_dict:
                    sorted_formats = sorted(
                        info_dict['formats'],
                        key=lambda x: x.get('width', 0) * x.get('height', 0),
                        reverse=True
                    )
                    logger.info("前3个可用视频格式：")
                    for fmt in sorted_formats[:3]:
                        logger.info(
                            f"ID:{fmt['format_id']} | "
                            f"{fmt.get('width')}x{fmt.get('height')} | "
                            f"{fmt.get('vcodec')} | "
                            f"{fmt.get('fps', 0)}fps"
                        )

                selected_format = select_best_formats(info_dict.get('formats', []))
                ydl_opts['format'] = selected_format
                logger.debug(f"最终选择格式：{selected_format}")

            # 第二阶段：执行下载
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])

            logger.info(f"✅ 下载成功: {url}")
            return True

        except Exception as e:
            logger.warning(f"⚠️ 第{attempt + 1}次尝试失败: {str(e)}", exc_info=True)
            time.sleep(min(2 ** attempt, 60))

    logger.error(f"❌ 下载失败（已尝试{max_retries}次）: {url}")
    return False


def main():
    logger.info("=" * 50)
    logger.info("视频下载任务启动")
    logger.info(f"总任务数: {len(url_list)}")
    logger.info("=" * 50)

    for idx, (url, title) in enumerate(url_list.items(), 1):
        try:
            logger.info(f"\n▶ 开始处理任务 {idx}/{len(url_list)}")
            logger.info(f"标题: {title}")
            logger.info(f"URL: {url}")

            # 创建平台专用目录
            platform = get_platform(url)
            output_path = os.path.join(output_base, platform, datetime.now().strftime("%Y%m%d"), title)
            os.makedirs(output_path, exist_ok=True)

            logger.info(f"保存路径: {output_path}")

            if safe_download(url, output_path):
                logger.info(f"▌ 任务 {idx} 完成")
            else:
                logger.warning(f"▌ 任务 {idx} 失败")

        except Exception as e:
            logger.error(f"⚠️ 任务处理异常: {str(e)}")
            continue

    logger.info("=" * 50)
    logger.info("所有任务处理完成")
    logger.info("=" * 50)


if __name__ == "__main__":
    main()