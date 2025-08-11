
import os
import json
import logging
import re
from difflib import SequenceMatcher

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# ===== 配置参数 =====
# 视频文件所在根目录（如：E:/bilibili_cache/download/12345678/80/video.m4s）
VIDEO_DIR = r"E:\bilibili_mp4\摩托车高清"

# entry.json所在根目录（如：E:/bilibili_cache/entry/12345678/entry.json）
ENTRY_JSON_DIR = r"E:\bilibili_cache\摩托车高清"

# 匹配阈值（0.0-1.0），用于判断视频标题和entry.json中的标题是否匹配
MATCH_THRESHOLD = 0.8


# ==================

def sanitize_filename(filename):
    """清理非法文件名"""
    invalid_chars = r'\/:*?"<>|'
    return ''.join(c for c in filename if c not in invalid_chars)


def similar(a, b):
    """计算两个字符串的相似度"""
    return SequenceMatcher(None, a, b).ratio()


def find_matching_video(title, video_files):
    """在视频文件列表中查找最匹配的标题"""
    # 移除标题中的常见符号和多余空格
    clean_title = re.sub(r'[^\w\s]', '', title).lower().strip()

    best_match = None
    highest_score = 0

    for video_file in video_files:
        # 提取视频文件名（不含扩展名）
        video_title = os.path.splitext(video_file)[0]
        clean_video_title = re.sub(r'[^\w\s]', '', video_title).lower().strip()

        # 计算相似度
        score = similar(clean_title, clean_video_title)

        if score > highest_score and score >= MATCH_THRESHOLD:
            highest_score = score
            best_match = video_file

    return best_match


def main():
    if not os.path.exists(VIDEO_DIR):
        logging.error(f"错误: 视频目录不存在 - {VIDEO_DIR}")
        return

    if not os.path.exists(ENTRY_JSON_DIR):
        logging.error(f"错误: entry.json目录不存在 - {ENTRY_JSON_DIR}")
        return

    total_processed = 0
    total_files = 0

    # 收集所有视频文件
    video_files = []
    for root, _, files in os.walk(VIDEO_DIR):
        for file in files:
            if file.endswith('.mp4'):
                video_files.append(os.path.join(root, file))

    logging.info(f"找到 {len(video_files)} 个视频文件")

    # 递归查找所有entry.json文件
    entry_files = []
    for root, _, files in os.walk(ENTRY_JSON_DIR):
        for file in files:
            if file == "entry.json":
                entry_files.append(os.path.join(root, file))

    logging.info(f"找到 {len(entry_files)} 个entry.json文件")

    # 处理每个entry.json，尝试匹配视频文件
    for entry_file in entry_files:
        try:
            with open(entry_file, 'r', encoding='utf-8') as f:
                entry = json.load(f)

            # 提取标题和作者信息
            title = entry.get('title', '')
            if not title:
                continue

            owner_name = entry.get('owner_name') or entry.get('owner', {}).get('name', 'unknown_owner')

            # 在视频文件中查找匹配的标题
            matching_video = find_matching_video(title, video_files)

            if matching_video:
                # 清理文件名
                safe_title = sanitize_filename(title)
                safe_owner = sanitize_filename(owner_name)

                # 生成新文件名
                file_ext = os.path.splitext(matching_video)[1]
                new_filename = f"{safe_title} - {safe_owner}{file_ext}"
                new_path = os.path.join(os.path.dirname(matching_video), new_filename)

                # 执行重命名
                os.rename(matching_video, new_path)
                logging.info(f"已重命名: {matching_video} -> {new_path}")
                total_processed += 1

                # 从列表中移除已处理的视频
                video_files.remove(matching_video)
            else:
                logging.info(f"未找到匹配的视频: {title}")

        except Exception as e:
            logging.error(f"处理entry.json失败: {entry_file}, 错误: {str(e)}")

    # 输出未匹配的视频
    if video_files:
        logging.info(f"未匹配的视频文件: {len(video_files)} 个")
        for video in video_files:
            logging.info(f"  - {video}")

    logging.info(f"处理完成: 成功匹配 {total_processed} 个视频")


if __name__ == "__main__":
    main()