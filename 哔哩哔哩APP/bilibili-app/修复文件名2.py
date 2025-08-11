import os
import re
import logging

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def remove_quality_info(filename):
    """去掉文件名中的质量信息，如 - 1080P"""
    return re.sub(r' - \d+p', '', filename, flags=re.IGNORECASE)

def sanitize_filename(filename):
    """清理非法文件名"""
    invalid_chars = r'\/:*?"<>|'
    return ''.join(c for c in filename if c not in invalid_chars)

def check_and_add_delete_mark(files):
    """检查文件名，标题相同且不带作者的加上待删除标记"""
    title_dict = {}
    for file in files:
        base_name = os.path.splitext(file)[0]
        if ' - ' in base_name:
            title = base_name.split(' - ')[0]
        else:
            title = base_name
        if title not in title_dict:
            title_dict[title] = []
        title_dict[title].append(file)

    for title, file_list in title_dict.items():
        if len(file_list) > 1:
            no_author_files = [f for f in file_list if ' - ' not in os.path.splitext(f)[0]]
            for file in no_author_files:
                base_name, ext = os.path.splitext(file)
                new_base_name = sanitize_filename(f"{base_name} 待删除")
                new_file = f"{new_base_name}{ext}"
                # 处理文件名冲突
                new_file = handle_filename_conflict(new_file)
                os.rename(file, new_file)
                logging.info(f"已重命名: {file} -> {new_file}")

def handle_filename_conflict(file_path):
    """处理文件名冲突，添加序号"""
    base_name, ext = os.path.splitext(file_path)
    counter = 2
    while os.path.exists(file_path):
        new_base_name = f"{base_name} ({counter})"
        file_path = f"{new_base_name}{ext}"
        counter += 1
    return file_path

def main(directory):
    if not os.path.exists(directory):
        logging.error(f"错误: 目录不存在 - {directory}")
        return

    # 遍历目录下的所有文件
    all_files = []
    for root, _, files in os.walk(directory):
        for file in files:
            file_path = os.path.join(root, file)
            all_files.append(file_path)

            # 去掉文件名中的质量信息
            base_name, ext = os.path.splitext(file)
            new_base_name = remove_quality_info(base_name)
            new_base_name = sanitize_filename(new_base_name)
            new_file = f"{new_base_name}{ext}"
            new_file_path = os.path.join(root, new_file)

            # 处理文件名冲突
            new_file_path = handle_filename_conflict(new_file_path)

            if file_path != new_file_path:
                os.rename(file_path, new_file_path)
                logging.info(f"已重命名: {file_path} -> {new_file_path}")

    # 处理标题相同的文件
    check_and_add_delete_mark(all_files)

    logging.info("处理完成")

if __name__ == "__main__":
    # 请将此路径替换为你的视频文件所在的目录
    video_directory = r"E:\bilibili_mp4\摩托车高清"
    main(video_directory)