#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Time    : 2025/5/22 9:04
# @Author  : CUI liuliu
# @File    : xhs_files_out.py
import subprocess
import os

# 设置 ADB 路径为当前目录下的 adb.exe
ADB_PATH = os.path.join(os.path.dirname(__file__), r"D:\leidian\LDPlayer9\adb.exe")

ADB_HOST = "emulator-5556"  # 雷电模拟器对应的手机
LOCAL_SAVE_PATH = r"F:\xhs_files"
REMOTE_VIDEO_DIRS = ["/sdcard/DCIM/Camera", "/sdcard/Movies"]

def run_cmd(cmd):
    full_cmd = f'"{ADB_PATH}" {cmd}'
    result = subprocess.run(full_cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.stdout.decode("utf-8", errors="ignore").strip()


def connect_adb():
    print(f"🔗 正在连接模拟器 ADB：{ADB_HOST}")
    run_cmd(f"connect {ADB_HOST}")
    devices = run_cmd("devices")
    print(devices)
    if ADB_HOST not in devices:
        raise Exception("❌ ADB 连接失败")

def list_remote_videos():
    video_files = []
    for remote_dir in REMOTE_VIDEO_DIRS:
        print(f"📂 正在扫描远程目录: {remote_dir}")
        output = run_cmd(f'shell ls "{remote_dir}"')
        for line in output.splitlines():
            if line.endswith(".mp4"):
                video_files.append(f"{remote_dir}/{line}")
    return video_files

def pull_videos(video_files):
    os.makedirs(LOCAL_SAVE_PATH, exist_ok=True)
    for video in video_files:
        filename = os.path.basename(video)
        print(f"⬇️ 下载中: {filename}")
        run_cmd(f'pull "{video}" "{os.path.join(LOCAL_SAVE_PATH, filename)}"')
        print(f"✅ 下载完成: {filename}")

if __name__ == "__main__":
    try:
        connect_adb()
        video_list = list_remote_videos()
        if not video_list:
            print("⚠️ 没有找到 .mp4 文件")
        else:
            pull_videos(video_list)
    except Exception as e:
        print(f"❌ 发生错误: {e}")
