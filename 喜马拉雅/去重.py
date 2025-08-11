#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/7/14 9:26
# @Author  : CUI liuliu
# @File    : 去重.py

import os
import argparse
import logging
import re
from pathlib import Path
from collections import defaultdict


def normalize_filename(name: str) -> str:
    """
    标准化文件名，去除末尾的重复标记如 (1)、(2) 等
    :param name: 原始文件名
    :return: 标准化后的文件名
    """
    # 匹配末尾的括号数字模式，如 (1)、(2)、（1）、（2）等
    pattern = r"[\s\u00a0]*[\(\（][0-9]+[\)\）]$"
    match = re.search(pattern, name)
    if match:
        # 移除匹配到的重复标记
        return name[:match.start()]
    return name


def deduplicate_audio_files(folder_path, keep_extension='.m4a'):
    """
    去重相同名称的音频文件，只保留指定格式的文件
    同时处理文件名末尾带有 (1)、(2) 等重复标记的文件
    :param folder_path: 目标文件夹路径
    :param keep_extension: 要保留的音频文件扩展名（默认.m4a）
    """
    # 支持的音频扩展名
    audio_extensions = {'.m4a', '.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma'}

    # 按标准化文件名分组收集所有音频文件
    file_groups = defaultdict(list)

    # 遍历文件夹中的所有文件
    for file_path in Path(folder_path).rglob('*'):
        if file_path.is_file():
            file_ext = file_path.suffix.lower()

            # 只处理音频文件
            if file_ext in audio_extensions:
                # 标准化文件名（去除重复标记）
                normalized_name = normalize_filename(file_path.stem)
                # 使用标准化文件名作为分组键
                file_groups[(file_path.parent, normalized_name)].append(file_path)

    # 处理每组文件
    removed_count = 0
    kept_count = 0

    for (parent, normalized_name), files in file_groups.items():
        # 如果只有一个文件，跳过
        if len(files) == 1:
            kept_count += 1
            logging.info(f"保留唯一文件: {files[0]}")
            continue

        # 查找要保留的.m4a文件
        keep_file = None
        other_files = []

        for file_path in files:
            # 检查是否是带重复标记的文件
            has_duplicate_mark = normalize_filename(file_path.stem) != file_path.stem

            if file_path.suffix.lower() == keep_extension and not has_duplicate_mark:
                # 优先保留无重复标记的指定格式文件
                keep_file = file_path
            else:
                other_files.append(file_path)

        # 如果没有找到合适的保留文件，选择第一个无重复标记的文件
        if not keep_file:
            # 优先选择无重复标记的文件
            non_duplicate_files = [f for f in files if normalize_filename(f.stem) == f.stem]
            if non_duplicate_files:
                keep_file = non_duplicate_files[0]
            else:
                # 如果没有无重复标记的文件，选择第一个文件
                keep_file = files[0]

        # 删除其他文件
        for file_path in files:
            if file_path != keep_file:
                try:
                    file_path.unlink()  # 删除文件
                    removed_count += 1
                    logging.info(f"已删除: {file_path}")
                except Exception as e:
                    logging.error(f"删除失败: {file_path} - {str(e)}")

        kept_count += 1
        logging.info(f"保留: {keep_file}")

    return kept_count, removed_count


def main():
    # 设置命令行参数
    parser = argparse.ArgumentParser(description='音频文件去重脚本 - 保留.m4a格式并处理重复标记')
    parser.add_argument('folder', help='目标文件夹路径')
    parser.add_argument('--keep', default='.m4a', help='要保留的音频格式（默认.m4a）')
    parser.add_argument('--log', help='日志文件路径（默认: audio_deduplicate.log）', default='audio_deduplicate.log')

    args = parser.parse_args()

    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(args.log, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )

    # 检查文件夹是否存在
    folder_path = Path(args.folder)
    if not folder_path.is_dir():
        logging.error(f"文件夹不存在: {folder_path}")
        return

    # 开始处理文件
    logging.info(f"开始处理文件夹: {folder_path}")
    logging.info(f"保留格式: {args.keep}, 处理重复标记如 (1)、(2) 等")
    kept_count, removed_count = deduplicate_audio_files(folder_path, args.keep.lower())

    # 打印摘要
    logging.info("\n处理完成!")
    logging.info(f"保留文件数: {kept_count}")
    logging.info(f"删除文件数: {removed_count}")
    logging.info(f"去重后的音频文件已保留在: {folder_path}")


if __name__ == "__main__":
    main()