import os
import json
from datetime import datetime
import logging
import cv2
import subprocess
import time
import concurrent.futures
import threading  # 新增导入，用于线程锁

# --- Database Integration ---
import mysql.connector
from mysql.connector import Error

# Database Configuration
MYSQL_CONFIG = {
    'user': 'root',
    'password': 'zq828079',  # **请务必修改为你的数据库密码**
    'host': '192.168.10.70',
    'database': 'data_sql',
    'connection_timeout': 30
}
DB_BATCH_SIZE = 50
DB_VIDEO_EXTENSIONS = ('.mp4', '.mkv', '.avi', '.flv', '.mov', '.wmv', '.webm', '.m4s')

# Switches for how much detail to extract for the DB.
# These could also be passed from main.py's DEFAULT_CONFIG.
GET_DB_VIDEO_TECHNICAL_PARAMS = True
GET_DB_VIDEO_DURATION = True

_db_initialized_flag = False


def _db_init_once(logger_name="Main"):
    global _db_initialized_flag
    logger = logging.getLogger(logger_name)
    if _db_initialized_flag:
        logger.debug("DB_UPLOAD: Database already initialized in this session.")
        return True

    logger.info("DB_UPLOAD: Attempting to initialize database and table 'bilibili_video_file'...")
    conn = None
    cursor = None
    try:
        conn = mysql.connector.connect(user=MYSQL_CONFIG['user'], password=MYSQL_CONFIG['password'],
                                       host=MYSQL_CONFIG['host'],
                                       connection_timeout=MYSQL_CONFIG['connection_timeout'])
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {MYSQL_CONFIG['database']} CHARACTER SET utf8mb4")
        conn.database = MYSQL_CONFIG['database']

        create_table_sql = """
        CREATE TABLE IF NOT EXISTS bilibili_video_file (
            id BIGINT PRIMARY KEY AUTO_INCREMENT,
            title TEXT NOT NULL COMMENT '视频标题',
            author TEXT NOT NULL COMMENT '视频作者',
            category TEXT COMMENT '视频分类 (keyword/subdirectory)',
            file_path TEXT NOT NULL COMMENT '文件完整路径',
            file_name VARCHAR(255) NOT NULL COMMENT '文件名',
            file_size BIGINT COMMENT '文件大小(字节)',
            file_size_gb DECIMAL(10, 6) COMMENT '文件大小(GB)',
            frame_width INT COMMENT '视频宽度(像素)',
            frame_height INT COMMENT '视频高度(像素)',
            fps FLOAT COMMENT '帧率(Frames Per Second)',
            duration_min DECIMAL(10, 2) COMMENT '视频时长(分钟)',
            duration_sec DECIMAL(10, 2) COMMENT '视频时长(秒)',
            encoding TEXT COMMENT '视频编码格式',
            directory TEXT COMMENT '文件所在目录',
            create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
            update_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '记录更新时间',
            UNIQUE KEY unique_file_name (file_name),
            FULLTEXT KEY idx_title (title),
            FULLTEXT KEY idx_author (author),
            FULLTEXT KEY idx_category (category)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """
        cursor.execute(create_table_sql)
        conn.commit()
        logger.info("DB_UPLOAD: Database and table 'bilibili_video_file' initialization complete.")
        _db_initialized_flag = True
        return True
    except Error as e:
        logger.error(f"DB_UPLOAD: Database initialization failed: {e}")
        return False
    finally:
        if conn and conn.is_connected():
            if cursor: cursor.close()
            conn.close()


def _db_parse_title_author_from_filename(file_name, logger_name="Main"):
    logger = logging.getLogger(logger_name)
    try:
        name_without_ext = os.path.splitext(file_name)[0]
        last_dash_index = name_without_ext.rfind('-')
        if last_dash_index != -1:
            title = name_without_ext[:last_dash_index].strip()
            author = name_without_ext[last_dash_index + 1:].strip()
            return title if title else name_without_ext, author if author else "未知作者"
        return name_without_ext, "未知作者"
    except Exception as e:
        logger.warning(f"DB_UPLOAD: Parsing title/author from '{file_name}' failed: {e}")
        return os.path.splitext(file_name)[0], "未知作者"


def _db_prepare_video_data(video_path, width, height, duration_sec, logger_name="Main"):
    """Prepares a dictionary of video data for database insertion."""
    logger = logging.getLogger(logger_name)
    data = {
        'title': None, 'author': None, 'category': None,
        'file_path': video_path, 'file_name': os.path.basename(video_path),
        'file_size': None, 'file_size_gb': None,
        'frame_width': None, 'frame_height': None, 'fps': None,
        'duration_min': None, 'duration_sec': None,
        'encoding': None, 'directory': os.path.dirname(video_path)
    }

    try:
        data['file_size'] = os.path.getsize(video_path)
        data['file_size_gb'] = data['file_size'] / (1024 ** 3)
    except OSError as e:
        logger.warning(f"DB_UPLOAD: Could not get size for {video_path}: {e}")

    data['title'], data['author'] = _db_parse_title_author_from_filename(data['file_name'], logger_name)
    data['category'] = os.path.basename(data['directory'])

    if width is not None: data['frame_width'] = int(width)
    if height is not None: data['frame_height'] = int(height)

    if duration_sec is not None and duration_sec > 0:
        data['duration_sec'] = float(duration_sec)
        data['duration_min'] = float(duration_sec) / 60

    # Get encoding and FPS if enabled
    if GET_DB_VIDEO_TECHNICAL_PARAMS or GET_DB_VIDEO_DURATION:
        probe_info = probe_video_with_ffmpeg(video_path)  # Use ffprobe for more reliable tech data
        if probe_info:
            if GET_DB_VIDEO_TECHNICAL_PARAMS:
                if data['frame_width'] is None: data['frame_width'] = probe_info.get('width')
                if data['frame_height'] is None: data['frame_height'] = probe_info.get('height')
                data['fps'] = probe_info.get('fps')
                data['encoding'] = probe_info.get('encoding')
            if GET_DB_VIDEO_DURATION and (data['duration_sec'] is None or data['duration_sec'] <= 0):
                duration_from_probe = probe_info.get('duration')
                if duration_from_probe is not None and duration_from_probe > 0:
                    data['duration_sec'] = float(duration_from_probe)
                    data['duration_min'] = float(duration_from_probe) / 60

    # Fallback to OpenCV for basic info if ffprobe failed or not fully enabled
    if (GET_DB_VIDEO_TECHNICAL_PARAMS and (data['frame_width'] is None or data['frame_height'] is None)) or \
            (GET_DB_VIDEO_DURATION and (data['duration_sec'] is None or data['duration_sec'] <= 0)):
        cv_width, cv_height, cv_duration_sec = get_video_info(video_path)
        if GET_DB_VIDEO_TECHNICAL_PARAMS:
            if data['frame_width'] is None: data['frame_width'] = cv_width
            if data['frame_height'] is None: data['frame_height'] = cv_height
            # OpenCV FPS/Encoding is less reliable, might skip here or add if needed
        if GET_DB_VIDEO_DURATION and (data['duration_sec'] is None or data['duration_sec'] <= 0):
            if cv_duration_sec is not None and cv_duration_sec > 0:
                data['duration_sec'] = float(cv_duration_sec)
                data['duration_min'] = float(cv_duration_sec) / 60

    return data


def _db_insert_videos_batch(video_data_list, logger_name="Main"):
    logger = logging.getLogger(logger_name)
    if not video_data_list:
        logger.info("DB_UPLOAD: No video data to insert into database.")
        return 0, 0

    success_count = 0
    failed_count = 0
    conn = None
    cursor = None

    try:
        conn = mysql.connector.connect(**MYSQL_CONFIG)
        cursor = conn.cursor(prepared=True)

        update_clauses = [
            "title = VALUES(title)", "author = VALUES(author)", "category = VALUES(category)",
            "file_path = VALUES(file_path)", "file_size = VALUES(file_size)",
            "file_size_gb = VALUES(file_size_gb)",
            "directory = VALUES(directory)",
            "update_time = NOW()"  # Always update timestamp
        ]
        # Conditionally add technical/duration fields to update clause
        if GET_DB_VIDEO_TECHNICAL_PARAMS:
            update_clauses.extend(["frame_width = VALUES(frame_width)", "frame_height = VALUES(frame_height)",
                                   "fps = VALUES(fps)", "encoding = VALUES(encoding)"])
        if GET_DB_VIDEO_DURATION:
            update_clauses.extend(["duration_min = VALUES(duration_min)", "duration_sec = VALUES(duration_sec)"])

        update_sql_part = ", ".join(update_clauses)

        # Ensure all columns are in the INSERT part, even if not updated on duplicate
        insert_columns = [
            'title', 'author', 'category', 'file_path', 'file_name', 'file_size', 'file_size_gb',
            'frame_width', 'frame_height', 'fps', 'duration_min', 'duration_sec', 'encoding', 'directory'
        ]
        insert_sql_template = f"""
        INSERT INTO bilibili_video_file 
        ({', '.join(insert_columns)})
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE {update_sql_part}
        """

        records_to_insert = []
        for vd in video_data_list:
            records_to_insert.append((
                vd.get('title'), vd.get('author'), vd.get('category'), vd.get('file_path'), vd.get('file_name'),
                vd.get('file_size'), vd.get('file_size_gb'), vd.get('frame_width'), vd.get('frame_height'),
                vd.get('fps'), vd.get('duration_min'), vd.get('duration_sec'), vd.get('encoding'), vd.get('directory')
            ))

        cursor.executemany(insert_sql_template, records_to_insert)
        conn.commit()
        success_count = len(records_to_insert)
        logger.info(
            f"DB_UPLOAD: Batch of {len(records_to_insert)} records processed (inserted/updated). Affected rows: {cursor.rowcount}")

    except Error as e:
        logger.error(f"DB_UPLOAD: Database batch insert/update error: {e}")
        failed_count = len(video_data_list)
    finally:
        if conn and conn.is_connected():
            if cursor: cursor.close()
            conn.close()
    return success_count, failed_count


# --- End Database Integration ---


class MergeStatistics:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        self.video_count = 0
        self.total_size = 0
        self.total_duration = 0  # in seconds
        self.start_time = datetime.now()
        self.copy_stats = {}
        self.merge_stats = {}
        # Shared resources that need locking
        self.processed_files = set()
        self.invalid_files = set()
        self.videos_for_db = []
        self._lock = threading.Lock()  # 新增：线程锁

        self.logger = logging.getLogger("Main")

    def add_video_stats(self, video_path):
        """
        Collects basic stats for in-app summary AND prepares detailed data for DB.
        Uses a lock to protect shared resources.
        """
        # Acquire the lock before accessing shared state
        with self._lock:
            if video_path in self.processed_files or video_path in self.invalid_files:
                self.logger.debug(f"Skipping already processed/invalid file for app stats: {video_path}")
                return

            if not os.path.exists(video_path) or os.path.getsize(video_path) < 1024:
                self.logger.warning(f"APP_STATS: Skipping invalid/small file: {video_path}")
                self.invalid_files.add(video_path)
                return

            # Release lock temporarily if getting video info is long and doesn't modify shared state
            # Re-acquire before modifying shared state again

        # Getting video info can be outside the lock if it doesn't modify shared state
        # get_video_info and probe_video_with_ffmpeg should be thread-safe if they don't use shared mutable state
        width, height, duration_sec = None, None, None

        # Use ffprobe first for more reliable tech data and duration
        probe_info = probe_video_with_ffmpeg(video_path)
        if probe_info:
            width = probe_info.get('width')
            height = probe_info.get('height')
            duration_sec = probe_info.get('duration')
            # fps and encoding are also in probe_info, but we get them in _db_prepare_video_data

        # Fallback to OpenCV if ffprobe failed or didn't get duration
        if duration_sec is None or duration_sec <= 0:
            cv_width, cv_height, cv_duration_sec = get_video_info(video_path)
            if cv_duration_sec is not None and cv_duration_sec > 0:
                duration_sec = cv_duration_sec
            # Use OpenCV width/height as fallback if needed
            if width is None: width = cv_width
            if height is None: height = cv_height

        if duration_sec is None or duration_sec <= 0:
            with self._lock:  # Re-acquire lock to add to invalid_files
                self.logger.warning(
                    f"APP_STATS: Could not determine valid duration for {video_path}. Skipping for app stats and DB.")
                self.invalid_files.add(video_path)
            return

        # Acquire lock again to update shared aggregate stats and lists
        with self._lock:
            self.processed_files.add(video_path)
            self.video_count += 1
            try:
                self.total_size += os.path.getsize(video_path)  # Get size again if not already successful
            except OSError:
                pass  # Size might have failed before, ignore if it fails again
            self.total_duration += duration_sec
            self.logger.info(
                f"APP_STATS: Added: {os.path.basename(video_path)}, Res: {width}x{height}, Dur: {duration_sec:.2f}s")

            # Prepare detailed data for database upload
            # _db_prepare_video_data itself doesn't modify shared state, can be called outside lock
            # But appending to self.videos_for_db must be inside the lock
            db_video_data = _db_prepare_video_data(video_path, width, height, duration_sec, self.logger.name)
            if db_video_data:
                self.videos_for_db.append(db_video_data)
                self.logger.debug(f"DB_QUEUE: Queued for DB: {db_video_data['file_name']}")

    def add_copy_stats(self, device_id, total_files, success_files):
        # These methods are called sequentially per device in main, no need for lock here
        self.copy_stats[device_id] = {"total": total_files, "success": success_files,
                                      "failed": total_files - success_files}
        self.logger.info(f"APP_STATS: Copy from {device_id}: Total {total_files}, Success {success_files}")

    def add_merge_stats(self, device_id, total_files, success_files):
        # These methods are called sequentially per device in main, no need for lock here
        self.merge_stats[device_id] = {"total": total_files, "success": success_files,
                                       "failed": total_files - success_files}
        self.logger.info(f"APP_STATS: Merge for {device_id}: Total {total_files}, Success {success_files}")

    # 新增方法：扫描单个设备的输出目录并收集统计信息
    def _process_device_output_directory(self, device_id, keyword, base_output_dir):
        """
        扫描单个设备的输出目录，找到视频文件，并调用 add_video_stats。
        在线程池中执行。
        """
        device_specific_output_dir = os.path.join(base_output_dir, keyword)
        if not os.path.exists(device_specific_output_dir):
            self.logger.warning(
                f"设备 {device_id} (关键字: {keyword}) 的输出目录不存在 - {device_specific_output_dir}")
            return 0  # Return count of files processed in this thread

        self.logger.info(
            f"线程 {threading.current_thread().name}: 开始统计设备 {device_id} (关键字: {keyword}) 的视频于目录: {device_specific_output_dir}")

        video_count_in_thread = 0
        for root, _, files in os.walk(device_specific_output_dir):
            for file_name in files:
                if file_name.lower().endswith(DB_VIDEO_EXTENSIONS):
                    video_path = os.path.join(root, file_name)
                    # add_video_stats handles checking processed_files and adding to shared lists with lock
                    self.add_video_stats(video_path)
                    video_count_in_thread += 1

        self.logger.info(
            f"线程 {threading.current_thread().name}: 完成统计设备 {device_id} (关键字: {keyword}) 的视频，共处理 {video_count_in_thread} 个文件")
        return video_count_in_thread  # Return count for this thread

    # 新增方法：协调多线程扫描
    def scan_and_add_stats_multithreaded(self, device_configs, base_output_dir, max_workers):
        """
        对多个设备的输出目录进行多线程扫描和统计。
        """
        self.logger.info(f"开始多线程扫描和统计 {len(device_configs)} 个设备的输出目录...")
        total_files_processed_across_threads = 0
        processed_devices_count = 0

        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_device = {}
            for device_config in device_configs:
                device_id = device_config["device_id"]
                keyword = device_config["keyword"]
                # Submit the task for each device's directory
                future = executor.submit(self._process_device_output_directory, device_id, keyword, base_output_dir)
                future_to_device[future] = (device_id, keyword)

            # Process results as they complete
            for future in concurrent.futures.as_completed(future_to_device):
                device_id, keyword = future_to_device[future]
                try:
                    files_processed_in_thread = future.result()
                    total_files_processed_across_threads += files_processed_in_thread
                    processed_devices_count += 1
                    # Logging inside _process_device_output_directory is more granular
                except Exception as e:
                    self.logger.error(f"统计设备 {device_id} (关键字: {keyword}) 视频时发生错误: {e}")
                    # Optionally increment a failed device count

        self.logger.info(f"多线程扫描完成。共处理了 {total_files_processed_across_threads} 个文件。")
        # Note: self.video_count, self.total_size, self.total_duration, etc.
        # are already updated by add_video_stats within the threads.
        # The final aggregate stats are available in the self object.
        return processed_devices_count  # Return number of devices whose tasks completed

    def finalize(self, perform_db_upload=False):
        end_time = datetime.now()
        processing_duration = end_time - self.start_time
        total_size_gb = self.total_size / (1024 ** 3) if self.total_size > 0 else 0
        total_duration_hours = self.total_duration / 3600 if self.total_duration > 0 else 0

        self.logger.info("\n=== 应用程序处理统计 ===")
        # These aggregate stats are collected across all threads via add_video_stats
        self.logger.info(f"处理视频总数 (有效): {self.video_count}")
        self.logger.info(f"视频总大小: {total_size_gb:.2f} GB")
        self.logger.info(f"视频总时长: {total_duration_hours:.2f} 小时")
        self.logger.info(f"应用处理总耗时: {str(processing_duration)}")
        self.logger.info(f"处理期间识别的无效文件数: {len(self.invalid_files)}")

        if self.copy_stats:
            self.logger.info("\n--- 拷贝统计 ---")
            for dev_id, data in self.copy_stats.items():
                self.logger.info(f"设备 {dev_id}: 总数 {data['total']}, 成功 {data['success']}, 失败 {data['failed']}")
        if self.merge_stats:
            self.logger.info("\n--- 合并统计 ---")
            for dev_id, data in self.merge_stats.items():
                self.logger.info(f"设备 {dev_id}: 总数 {data['total']}, 成功 {data['success']}, 失败 {data['failed']}")

        if perform_db_upload:
            self.logger.info("\n=== 数据库上传统计 ===")
            # Access videos_for_db (shared list) - no need for lock here as threads are done
            if not self.videos_for_db:
                self.logger.info("DB_UPLOAD: 没有视频信息可供上传到数据库。")
            else:
                if _db_init_once(self.logger.name):
                    total_to_upload = len(self.videos_for_db)
                    db_success_count = 0
                    db_failed_count = 0

                    num_batches = (total_to_upload + DB_BATCH_SIZE - 1) // DB_BATCH_SIZE
                    for i in range(num_batches):
                        batch_start = i * DB_BATCH_SIZE
                        batch_end = batch_start + DB_BATCH_SIZE
                        current_db_batch = self.videos_for_db[batch_start:batch_end]
                        self.logger.info(f"DB_UPLOAD: 上传批次 {i + 1}/{num_batches}, 数量: {len(current_db_batch)}")
                        s, f = _db_insert_videos_batch(current_db_batch, self.logger.name)
                        db_success_count += s
                        db_failed_count += f

                    self.logger.info(
                        f"DB_UPLOAD: 上传完成。总尝试: {total_to_upload}, 成功 (插入/更新): {db_success_count}, 失败: {db_failed_count}")
                else:
                    self.logger.error("DB_UPLOAD: 数据库初始化失败，跳过上传。")
            self.videos_for_db.clear()
        else:
            self.logger.info("数据库上传操作已跳过 (配置未启用)。")


# --- Helper functions for video metadata (assumed to be here or imported) ---
# Keep get_video_info and probe_video_with_ffmpeg as they are.
# They should be thread-safe as they operate on independent file paths.
def get_video_info(video_path):
    logger = logging.getLogger("Main")
    cap = None
    try:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.warning(f"OpenCV无法打开视频文件: {video_path}")
            return None, None, None
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        # fps = cap.get(cv2.CAP_PROP_FPS) # Less reliable than ffprobe
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        duration = 0
        if cap.get(cv2.CAP_PROP_POS_MSEC) > 0:  # Try POS_MSEC first
            duration = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
        elif cap.get(cv2.CAP_PROP_FPS) > 0 and frame_count > 0:  # Fallback to frame_count / fps
            duration = frame_count / cap.get(cv2.CAP_PROP_FPS)
        else:
            logger.debug(f"OpenCV: Could not get duration for {video_path} via POS_MSEC or frame_count/fps.")
            duration = None  # Explicitly set to None if calculation failed

        return width, height, duration if duration is not None and duration > 0 else None
    except Exception as e:
        logger.warning(f"OpenCV获取视频信息失败: {video_path}, 错误: {str(e)}")
        return None, None, None
    finally:
        if cap: cap.release()


def probe_video_with_ffmpeg(video_path):
    logger = logging.getLogger("Main")
    try:
        ffmpeg_executable = "ffprobe"  # Assuming ffprobe is in PATH

        cmd = [
            ffmpeg_executable, "-v", "error",
            "-show_entries", "stream=width,height,duration,codec_name,avg_frame_rate",
            "-select_streams", "v:0",
            "-of", "json", video_path
        ]
        # Use subprocess.run for better control and error handling
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore', timeout=30)

        if result.returncode != 0:
            logger.warning(f"ffprobe执行失败 for {video_path}: {result.stderr.strip()}")
            return None

        info = json.loads(result.stdout)
        if not info.get('streams') or not info['streams'][0]:
            logger.warning(f"ffprobe: 未找到视频流信息 for {video_path}")
            return None

        stream = info['streams'][0]

        duration_val = 0.0
        duration_str = stream.get('duration')
        if duration_str:
            try:
                duration_val = float(duration_str)
            except ValueError:
                logger.warning(f"ffprobe返回的duration格式无效 ('{duration_str}') for {video_path}")

        fps_val = None
        fps_str = stream.get('avg_frame_rate')
        if fps_str and '/' in fps_str:
            try:
                num, den = map(float, fps_str.split('/'))
                if den != 0: fps_val = num / den
            except ValueError:
                logger.warning(f"ffprobe返回的avg_frame_rate格式无效 ('{fps_str}') for {video_path}")

        return {
            'width': stream.get('width'),
            'height': stream.get('height'),
            'duration': duration_val if duration_val > 0 else None,
            'encoding': stream.get('codec_name'),
            'fps': fps_val
        }
    except subprocess.TimeoutExpired:
        logger.error(f"ffprobe对 {video_path} 执行超时。")
        return None
    except json.JSONDecodeError as e:
        logger.error(
            f"ffprobe JSON解码失败 for {video_path}: {e}. Output: {result.stdout if 'result' in locals() else 'N/A'}")
        return None
    except FileNotFoundError:
        logger.error(f"ffprobe命令未找到。请确保FFmpeg已安装并添加到系统PATH中。")
        return None
    except Exception as e:
        logger.warning(f"ffmpeg探测视频失败: {video_path}, 错误: {str(e)}")
        return None