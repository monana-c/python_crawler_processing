import os
import json
import logging
import subprocess
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading  # 引入 threading

from check_duplicate import check_duplicate_file

MYSQL_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'data_sql',
    'connection_timeout': 30
}

class CacheMerger:
    def __init__(self, cache_folder, output_dir, ffmpeg_path="ffmpeg", max_workers=4, enable_db_duplicate_check=True):
        self.cache_folder = cache_folder
        self.output_dir = output_dir
        self.ffmpeg_path = ffmpeg_path
        self.max_workers = max_workers
        self.logger = logging.getLogger("CacheMerger")
        self.successful_merges = 0
        self.total_videos = 0
        self.processed_local_folders = []
        self.enable_db_duplicate_check = enable_db_duplicate_check
        self.merged_filenames_global = set()  # 全局文件名跟踪
        self.filename_lock = threading.Lock()  # 线程锁

    def run(self):
        self.logger.info(f"开始合并 {self.cache_folder} 中的缓存文件")
        video_folders = self._find_valid_video_folders()
        self.total_videos = len(video_folders)

        if not video_folders:
            self.logger.warning("未找到可合并的视频文件夹")
            return 0, 0, []

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(self._merge_video, folder): folder for folder in video_folders}
            for future in as_completed(futures):
                folder = futures[future]
                try:
                    if future.result():  # True means successfully processed (merged or skipped appropriately)
                        self.successful_merges += 1
                        self.processed_local_folders.append(folder)
                except Exception as e:
                    self.logger.error(f"合并过程中发生异常处理文件夹 {folder}: {str(e)}")
        return self.successful_merges, self.total_videos, self.processed_local_folders

    def _find_valid_video_folders(self):
        valid_folders = []
        for root, dirs, files in os.walk(self.cache_folder):
            if "entry.json" in files:
                valid_folders.append(root)
        return valid_folders

    def _merge_video(self, folder):
        entry_path = self._find_file_recursive(folder, "entry.json")
        if not entry_path:
            self.logger.warning(f"跳过 {folder}：在及其子文件夹中未找到entry.json文件")
            return False

        try:
            with open(entry_path, "r", encoding="utf-8") as f:
                entry_data = json.load(f)

            original_title = entry_data.get('title', 'unknown_title')
            owner_name = entry_data.get('owner_name') or entry_data.get('owner', {}).get('name', 'unknown_owner')

            # --- Database Duplicate Check (using original identifiers) ---
            if self.enable_db_duplicate_check:
                if check_duplicate_file(original_title, owner_name, MYSQL_CONFIG):
                    self.logger.info(
                        f"跳过 {folder}：视频 (原始标题: '{original_title}', 作者: '{owner_name}') 已存在于数据库中，无需合并。")
                    return True  # Considered processed
            # --- End Database Duplicate Check ---

            video_file = self._find_file_recursive(folder, "video.m4s")
            audio_file = self._find_file_recursive(folder, "audio.m4s")

            if not video_file:
                self.logger.warning(f"跳过 {folder}：在及其子文件夹中未找到video.m4s文件")
                return False

            video_file_size = os.path.getsize(video_file)
            audio_file_size = os.path.getsize(audio_file) if audio_file and os.path.exists(audio_file) else 0
            current_video_combined_size = video_file_size + audio_file_size

            if video_file_size == 0:  # If video.m4s is empty, it's likely an incomplete/corrupt download
                self.logger.warning(f"跳过 {folder}: video.m4s 文件为空 (大小为0).")
                return False  # Not considered processed, but an error/skip state

            final_output_path = None
            MAX_FILENAME_ATTEMPTS = 100  # Max attempts to find a unique filename
            SIZE_COMPARISON_TOLERANCE_BYTES = 1024  # 1KB tolerance for file size comparison

            for attempt_count in range(MAX_FILENAME_ATTEMPTS):
                current_iterated_title = original_title
                if attempt_count > 0:
                    current_iterated_title = f"{original_title} ({attempt_count})"

                current_base_filename = f"{current_iterated_title} - {owner_name}.mp4"
                current_base_filename = self._sanitize_filename(current_base_filename)
                potential_output_path = os.path.join(self.output_dir, current_base_filename)

                with self.filename_lock:  # 获取全局锁
                    if os.path.exists(potential_output_path):
                        existing_file_size = os.path.getsize(potential_output_path)
                        # Check if existing file size matches the current video's combined m4s size
                        if abs(existing_file_size - current_video_combined_size) < SIZE_COMPARISON_TOLERANCE_BYTES:
                            self.logger.info(
                                f"跳过 {folder}：输出文件 '{potential_output_path}' 已存在且大小匹配当前视频源。")
                            return True  # True duplicate on disk, considered processed
                        else:
                            # File exists but size is different, log and try next iteration
                            self.logger.info(
                                f"输出文件 '{potential_output_path}' 已存在但大小不同 (现有: {existing_file_size}B, 当前源: {current_video_combined_size}B). 尝试下一个文件名。")
                            # Continue to the next attempt_count
                    elif current_base_filename not in self.merged_filenames_global:  # 在全局 set 中检查
                        self.merged_filenames_global.add(current_base_filename)  # 标记为已使用
                        final_output_path = potential_output_path
                        break  # 找到可用文件名
                    # 如果文件名已在全局 set 中，继续循环

            if final_output_path is None:
                self.logger.error(
                    f"处理 {folder} 失败：无法为视频 '{original_title} - {owner_name}.mp4' 找到合适的文件名（已尝试 {MAX_FILENAME_ATTEMPTS} 次）。")
                return False  # Failed to find a name

            # Proceed with merging to final_output_path
            if self._merge_files(video_file, audio_file, final_output_path):
                return True  # Merge successful

        except json.JSONDecodeError as e:
            self.logger.error(f"解析 {entry_path} 失败：{str(e)}")
        except Exception as e:
            self.logger.error(f"处理文件夹 {folder} 时发生异常：{str(e)}")
        return False  # Any other exception means failure for this folder

    def _find_file_recursive(self, folder, filename):
        for root, _, files in os.walk(folder):
            if filename in files:
                return os.path.join(root, filename)
        return None

    def _merge_files(self, video_path, audio_path, output_path):
        command = [self.ffmpeg_path, "-y", "-i", video_path]

        if audio_path and os.path.exists(audio_path):
            command.extend(["-i", audio_path, "-c:v", "copy", "-c:a", "aac"])
        else:
            if audio_path:  # Log only if audio_path was expected but not found
                self.logger.warning(f"音频文件 {audio_path} 未找到或无效，将尝试无音频合并到 {output_path}。")
            command.extend(["-c:v", "copy", "-an"])  # no audio

        command.extend(["-threads", str(self.max_workers), "-loglevel", "error", output_path])

        try:
            # self.logger.debug(f"Executing FFmpeg command: {' '.join(command)}")
            result = subprocess.run(
                command,
                check=True,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='ignore'
            )
            self.logger.info(f"合并成功：{output_path}")
            return True
        except subprocess.CalledProcessError as e:
            error_message = e.stderr.strip() if e.stderr else str(e)
            self.logger.error(f"FFmpeg合并失败 ({output_path}): {error_message}")
            if os.path.exists(output_path) and os.path.getsize(output_path) == 0:
                try:
                    os.remove(output_path)
                    self.logger.info(f"已删除因合并失败产生的空文件: {output_path}")
                except OSError as rm_err:
                    self.logger.warning(f"删除失败的空文件 {output_path} 时出错: {rm_err}")
            return False
        except Exception as e:
            self.logger.error(f"合并文件时发生其他错误 ({output_path})：{str(e)}")
            return False

    def _sanitize_filename(self, filename):
        invalid_chars = r'\/:*?"<>|'
        for char in invalid_chars:
            filename = filename.replace(char, "_")
        filename = filename.strip(". ")
        return filename

    def get_processed_local_folders(self):
        return self.processed_local_folders