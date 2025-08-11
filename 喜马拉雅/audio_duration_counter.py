#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/7/10 15:27
# @Author  : CUI liuliu
# @File    : audio_duration_counter.py

import os
import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from pydub.utils import mediainfo
from tqdm import tqdm

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('audio_duration.log', mode='w', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

# 支持的音频后缀
AUDIO_EXTENSIONS = {'.mp3', '.wav', '.flac', '.m4a', '.aac', '.ogg', '.wma', '.opus'}

def get_audio_duration(file_path):
    """获取单个音频文件时长（秒）"""
    try:
        info = mediainfo(file_path)
        duration = float(info['duration'])
        logging.debug(f"文件: {file_path}, 时长: {duration:.2f} 秒")
        return duration
    except Exception as e:
        logging.warning(f"无法读取文件: {file_path}, 错误: {e}")
        return 0.0

def find_audio_files(root_dir):
    """递归查找音频文件"""
    audio_files = []
    for root, dirs, files in os.walk(root_dir):
        for file in files:
            if os.path.splitext(file)[1].lower() in AUDIO_EXTENSIONS:
                audio_files.append(os.path.join(root, file))
    return audio_files

def main(folder_to_scan, max_workers=10):
    logging.info(f"开始统计文件夹: {folder_to_scan}")

    # 找到所有一级子文件夹（不包含自身）
    subfolders = [os.path.join(folder_to_scan, d) for d in os.listdir(folder_to_scan)
                  if os.path.isdir(os.path.join(folder_to_scan, d))]

    # 加上根目录自身
    all_folders = [folder_to_scan] + subfolders

    folder_durations = {}

    # 对每个文件夹统计
    for folder in all_folders:
        folder_name = os.path.basename(folder)
        audio_files = find_audio_files(folder)
        logging.info(f"文件夹 [{folder_name}] 中找到 {len(audio_files)} 个音频文件")

        total_duration = 0.0
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {executor.submit(get_audio_duration, f): f for f in audio_files}

            for future in tqdm(as_completed(future_to_file), total=len(future_to_file),
                               desc=f"统计: {folder_name}", leave=False):
                try:
                    duration = future.result()
                    total_duration += duration
                except Exception as e:
                    logging.error(f"统计文件出错: {future_to_file[future]}, 错误: {e}")

        folder_durations[folder_name] = {
            "total_duration_seconds": total_duration,
            "total_duration_hours": total_duration / 3600
        }
        logging.info(f"文件夹 [{folder_name}] 音频总时长: {total_duration/3600:.2f} 小时")

    # 统计根目录及子文件夹的总时长
    grand_total_seconds = sum(fd["total_duration_seconds"] for fd in folder_durations.values())
    grand_total_hours = grand_total_seconds / 3600
    logging.info(f"整个文件夹 [{os.path.basename(folder_to_scan)}] 总时长: {grand_total_hours:.2f} 小时")

    # 保存到 JSON
    result = {
        "grand_total_seconds": grand_total_seconds,
        "grand_total_hours": grand_total_hours,
        "folders": folder_durations
    }

    with open('result.json', 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    logging.info("结果已保存到 result.json")

if __name__ == '__main__':
    # 修改为你想扫描的文件夹
    folder_to_scan = r'W:\项目\ASR音频\0718转写完数据处理中'
    main(folder_to_scan)

