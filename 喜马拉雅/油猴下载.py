#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/20 17:40
# @Author  : CUI liuliu
# @File    : 油猴下载.py
import os

# 设置目标文件夹路径（修改为你自己的路径）
folder_path = r"C:\你的\目标文件夹路径"

# 遍历该文件夹中的所有文件
for filename in os.listdir(folder_path):
    # 跳过已经是 .mp3 结尾的文件
    if not filename.endswith(".mp3"):
        old_path = os.path.join(folder_path, filename)
        new_filename = filename + ".mp3"
        new_path = os.path.join(folder_path, new_filename)
        os.rename(old_path, new_path)
        print(f"已重命名: {filename} -> {new_filename}")
