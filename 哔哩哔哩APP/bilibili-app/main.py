import os
import logging
from datetime import datetime
from adb_file_copy import ADBCopyManager
from bilibili_cache_merger import CacheMerger
from merge_statistics import MergeStatistics
import sys  # 新增导入，用于获取启动命令
import shutil # 新增导入 shutil 用于本地文件夹删除

# 配置中心
DEFAULT_CONFIG = {
    # 基础工具路径
    # 定义 ADB 工具的路径，用于与安卓设备进行通信，此处指定了本地电脑上 ADB 工具的具体位置
    "adb_path": r"D:\leidian\LDPlayer9\adb.exe",
    # 定义 FFmpeg 工具的路径，用于视频文件的合并等操作，这里使用系统环境变量中配置的 FFmpeg 路径
    "ffmpeg_path": r"D:\ffmpeg\ffmpeg-7.0.2-essentials_build\bin\ffmpeg.exe",

    # 设备与关键字映射
    # 定义一个列表，包含多个设备的配置信息
    "devices": [
        {
            # 设备的唯一标识符，用于区分不同的安卓设备
            "device_id": "emulator-5554",
            # 与该设备相关的关键字，可用于生成特定的路径等
            "keyword": "运动",
            # 表示该设备是否启用，如果为 True 则对该设备进行处理，为 False 则跳过
            "enabled": True  # 完全启用该设备
        },
        {
            "device_id": "emulator-5556",
            "keyword": "瑜伽高清",
            "enabled": False
        },
        {
            "device_id": "emulator-5558",
            "keyword": "汽车高清",
            "enabled": False  # 完全禁用该设备
        }
    ],

    # 路径配置 - 使用模板
    # 安卓设备上视频缓存文件的源文件夹路径
    "source_folder": "/storage/emulated/0/Android/data/tv.danmaku.bili/download/",
    "base_cache_folder": r"F:\bilibili_APP\bilibili_cache",
    "base_output_dir": r"F:\bilibili_APP\bilibili_mp4",

    # 删除策略
    # 从安卓设备拷贝文件到本地后，是否删除安卓设备上的源文件 (此配置现在控制是否删除整个已成功处理的文件夹)
    "delete_complete_device_folders": True,  # <--- 新增配置项
    # 拷贝完成后，是否递归删除安卓设备上的空目录 (此项保留，用于清理拷贝后可能产生的空目录)
    "clean_empty_device_dirs": True,
    # 合并缓存文件后，是否删除本地的缓存文件夹 (此项保留，用于清理本地缓存)
    "delete_after_merge": True,
    # 处理完成后，是否递归清理本地基础缓存目录下的空文件夹 (此项保留，用于清理本地空目录)
    "clean_empty_local_dirs": True,

    # 执行选项
    # 用于文件拷贝操作的线程数量，可根据实际情况调整以提高拷贝效率
    "copy_workers": os.cpu_count(),
    # 用于视频合并操作的线程数量，默认使用系统的 CPU 核心数
    "merge_workers": os.cpu_count(),
    "adb_copy_extensions": ".m4s .json",  # <--- 新增配置项，指定要拷贝的文件扩展名

    # 日志配置
    # 日志的级别，INFO 表示记录一般的信息，可根据需要调整为 DEBUG、WARNING 等
    "log_level": "DEBUG",
    # 是否将日志记录到文件中
    "log_to_file": True,
    # 日志文件保存的文件夹路径
    "log_folder": "logs",
    "upload_to_database": True,  # 表示程序会进行数据库上传
    "get_db_technical_params": True,  #是否统计视频的宽度、 高度、 帧率、 编码这些技术信息到数据库
    "get_db_duration": True, #是否统计视频时长到数据库
    "enable_db_duplicate_check": False,  # <--- 新增配置项，设置为 False 来关闭查重
}

# 全局模式配置
# 取消注释以下其中一行来选择模式
# mode = "skip_copy"  #全局跳过ADB文件拷贝步骤，直接使用已有缓存
# mode = "only_copy"  #仅执行文件拷贝操作，跳过合并和统计
# mode = "only_merge"  #仅执行合并和统计操作，跳过拷贝
# mode = "only_statistics"  #仅执行统计和上传数据库操作，跳过拷贝和合并

# 设置默认模式
mode = None  # 默认执行所有步骤


# --- 保存原始的 stdout 和 stderr ---
_original_stdout = sys.stdout
_original_stderr = sys.stderr

class StreamRedirector:
    # ... (StreamRedirector 类保持不变) ...
    def __init__(self, original_stream, logger_instance, log_level):
        self.original_stream = original_stream
        self.logger = logger_instance
        self.log_level = log_level
        self.line_buffer = ''

    def write(self, message):
        if hasattr(self.original_stream, 'write'):
            self.original_stream.write(message)
        # if hasattr(self.original_stream, 'flush'): # flush 应该在 write 之后调用
        #     self.original_stream.flush()

        self.line_buffer += message
        while '\n' in self.line_buffer:
            line, self.line_buffer = self.line_buffer.split('\n', 1)
            if line.strip():
                self.logger.log(self.log_level, line.strip())

    def flush(self):
        if hasattr(self.original_stream, 'flush'):
            self.original_stream.flush()
        # 确保在 flush 时处理剩余的 buffer
        if self.line_buffer.strip():
             self.logger.log(self.log_level, self.line_buffer.strip())
             self.line_buffer = ''


    def isatty(self):
        return hasattr(self.original_stream, 'isatty') and self.original_stream.isatty()


def setup_logging(config):
    # ... (setup_logging 函数保持不变) ...
    log_level_str = config.get("log_level", DEFAULT_CONFIG["log_level"])
    log_level_val = getattr(logging, log_level_str.upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level_val)
    # 清除所有现有的 handlers，避免重复添加
    if root_logger.hasHandlers():
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)

    log_folder_path = config.get("log_folder", DEFAULT_CONFIG["log_folder"])
    log_to_file_flag = config.get("log_to_file", DEFAULT_CONFIG["log_to_file"])

    # 添加控制台处理器
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console_handler = logging.StreamHandler(_original_stderr)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    file_handler = None
    if log_to_file_flag:
        if not os.path.exists(log_folder_path):
            os.makedirs(log_folder_path, exist_ok=True)
        log_file_path = os.path.join(log_folder_path,
                                     f"bilibili_process_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log")
        file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

        # 重定向 stdout 和 stderr 到文件日志 (仅当 log_to_file 为 True 时)
        # 创建一个专门用于重定向的 logger，避免影响其他 logger 的行为
        redirect_logger = logging.getLogger("Redirect")
        redirect_logger.setLevel(logging.DEBUG) # 重定向的 logger 可以捕获所有级别
        redirect_logger.propagate = False # 阻止日志传播到 root logger

        # 将文件 handler 添加到重定向 logger
        if file_handler:
             redirect_logger.addHandler(file_handler)

        # 将 stdout 和 stderr 重定向到这个 logger
        sys.stdout = StreamRedirector(_original_stdout, redirect_logger, logging.INFO)
        sys.stderr = StreamRedirector(_original_stderr, redirect_logger, logging.ERROR)


    # 获取主应用的 logger
    app_specific_logger = logging.getLogger("Main")
    # app_specific_logger.setLevel(log_level_val) # 级别已由 root logger 控制

    return app_specific_logger


def clean_empty_directories(folder):
    # ... (clean_empty_directories 函数保持不变) ...
    if not os.path.exists(folder): return
    # topdown=False ensures we process subdirectories before their parents
    for root, dirs, files in os.walk(folder, topdown=False):
        # Check if the current directory is empty
        if not os.listdir(root):
            try:
                os.rmdir(root)
                # print(f"INFO: 已删除空目录: {root}") # 使用 logger 替代 print
                logging.getLogger("Main").info(f"已删除空目录: {root}")
            except OSError as e:
                # print(f"ERROR: 删除空目录失败: {root}, 错误: {str(e)}") # 使用 logger 替代 print
                logging.getLogger("Main").error(f"删除空目录失败: {root}, 错误: {str(e)}")
        # Optional: handle directories that only contain specific files like .DS_Store etc.
        # This implementation only deletes strictly empty directories after processing children.


def main():
    logger = setup_logging(DEFAULT_CONFIG)

    startup_command = " ".join(sys.argv)
    logger.info(f"启动命令: {startup_command}")

    logger.info("\n=== 当前配置 ===")
    for key, value in DEFAULT_CONFIG.items():
        # 避免在日志中直接打印数据库密码
        if key == 'password' and 'MYSQL_CONFIG' in value: # 假设密码配置是 MYSQL_CONFIG['password']
             logger.info(f"{key}: {'********'}")
        else:
             logger.info(f"{key}: {value}")


    if mode is None:
        logger.info("未指定模式，将执行所有处理步骤（拷贝、合并、统计）")
    else:
        logger.info(f"执行模式: {mode}")

    enabled_devices = [d for d in DEFAULT_CONFIG["devices"] if d["enabled"]]
    if not enabled_devices:
        logger.warning("没有启用的设备，将跳过所有设备处理步骤")
        return

    stats = MergeStatistics(output_dir=DEFAULT_CONFIG["base_output_dir"])

    if mode == "only_statistics":
        logger.info("仅执行统计操作，跳过拷贝和合并步骤")
        base_output_dir_stats = DEFAULT_CONFIG["base_output_dir"]
        if not os.path.exists(base_output_dir_stats):

            logger.error(f"错误：基础输出目录不存在 - {base_output_dir_stats}")
            os.makedirs(base_output_dir_stats,exist_ok=True)
            return

        processed_devices_count = stats.scan_and_add_stats_multithreaded(
            enabled_devices,
            base_output_dir_stats,
            max_workers=DEFAULT_CONFIG.get("merge_workers", os.cpu_count())
        )

        total_enabled_devices = len(enabled_devices)
        if processed_devices_count > 0:
            logger.info(f"所有 {processed_devices_count}/{total_enabled_devices} 个启用的设备视频统计信息收集完毕。")
            should_upload = DEFAULT_CONFIG.get("upload_to_database", False)
            stats.finalize(perform_db_upload=should_upload)
        else:
            logger.warning("没有找到任何有效的视频目录进行统计。")

        logger.info("\n=== 所有处理完成 ===")
        return

    # --- Full processing loop for other modes (mode is None or other specific step modes) ---
    # 存储每个设备成功处理的本地缓存文件夹列表
    all_processed_local_folders = {}
    # 创建一个 ADBCopyManager 实例用于后续的设备删除操作
    # 注意：这里不再在循环内创建 ADBCopyManager 实例进行拷贝，而是在循环外创建一次用于删除
    # 如果拷贝和删除需要不同的配置，可以创建两个实例
    # 为了简化，我们先在循环外创建一次用于拷贝和可能的后续删除
    adb_manager_for_copy_and_delete = ADBCopyManager(
        adb_path=DEFAULT_CONFIG["adb_path"],
        # delete_after_copy=False, # 这个参数在 ADBCopyManager.__init__ 中已移除
        max_workers=DEFAULT_CONFIG["copy_workers"],
        clean_empty_dirs=DEFAULT_CONFIG["clean_empty_device_dirs"],
        extensions=DEFAULT_CONFIG.get("adb_copy_extensions")
    )


    for device_conf in enabled_devices:
        device_id = device_conf["device_id"]
        keyword = device_conf["keyword"]
        logger.info(f"\n=== 开始处理设备: {device_id} (关键字: {keyword}) ===")
        cache_folder = os.path.join(DEFAULT_CONFIG["base_cache_folder"], keyword)
        output_dir_device = os.path.join(DEFAULT_CONFIG["base_output_dir"], keyword)
        os.makedirs(cache_folder, exist_ok=True)
        os.makedirs(output_dir_device, exist_ok=True)
        logger.info(f"  本地缓存目录: {cache_folder}")
        logger.info(f"  本地输出目录: {output_dir_device}")

        source_folder_on_device = DEFAULT_CONFIG["source_folder"].replace("\\", "/")

        # --- 拷贝步骤 ---
        if mode is None or mode == "only_copy":
            logger.info(f"\n--- 从设备 {device_id} 拷贝文件到 {cache_folder} ---")
            # 使用循环外创建的 adb_manager_for_copy_and_delete 实例
            success_copies, total_attempted_copies = adb_manager_for_copy_and_delete.copy_from_device(
                device_id=device_id,
                source_folder=source_folder_on_device,
                dest_folder=cache_folder
            )
            stats.add_copy_stats(device_id, total_attempted_copies, success_copies)

            # 拷贝完成后，清理设备上的空目录 (如果配置了)
            if DEFAULT_CONFIG["clean_empty_device_dirs"]:
                 logger.info(f"清理设备 {device_id} 上 {source_folder_on_device} 内的空目录...")
                 adb_manager_for_copy_and_delete.delete_empty_directories(device_id, source_folder_on_device)


            if mode == "only_copy":
                logger.info(f"设备 {device_id} 仅执行拷贝操作完成。")
                continue  # Skip merge and stats for this device in only_copy mode

        # --- 合并步骤 ---
        # 如果不是 only_copy 模式，则执行合并
        if mode is None or mode == "only_merge":
            logger.info(f"\n--- 合并 {cache_folder} 中的缓存文件到 {output_dir_device} ---")
            if not os.path.exists(cache_folder) or not os.path.isdir(cache_folder):
                logger.error(f"错误：本地缓存目录 {cache_folder} 无效或不存在，跳过合并。")
                # 如果缓存目录不存在，则没有文件夹被处理，processed_local_folders 为空
                processed_folders_for_device = []
                success_merges = 0
                total_merges = 0
            else:
                merger = CacheMerger(
                    cache_folder=cache_folder,
                    output_dir=output_dir_device,
                    ffmpeg_path=DEFAULT_CONFIG["ffmpeg_path"],
                    max_workers=DEFAULT_CONFIG["merge_workers"],
                    # 从 DEFAULT_CONFIG 获取配置并传递，如果未配置则默认为 True (开启查重)
                    enable_db_duplicate_check=DEFAULT_CONFIG.get("enable_db_duplicate_check", True)
                )
                # merger.run() 现在返回成功数，总数，以及成功处理的本地文件夹列表
                success_merges, total_merges, processed_folders_for_device = merger.run()
                stats.add_merge_stats(device_id, total_merges, success_merges)

                # 合并完成后，清理本地缓存文件夹 (如果配置了)
                if DEFAULT_CONFIG["delete_after_merge"]:
                    logger.info(f"清理设备 {device_id} 的本地缓存文件夹...")
                    # 遍历成功处理的本地文件夹列表并删除
                    deleted_local_count = 0
                    for folder_to_delete in processed_folders_for_device:
                         try:
                             if os.path.exists(folder_to_delete):
                                 shutil.rmtree(folder_to_delete)
                                 logger.debug(f"已删除本地缓存文件夹: {folder_to_delete}")
                                 deleted_local_count += 1
                             else:
                                 logger.debug(f"本地缓存文件夹不存在，跳过删除: {folder_to_delete}")
                         except Exception as e:
                             logger.error(f"删除本地缓存文件夹失败: {folder_to_delete}, 错误: {str(e)}")
                    logger.info(f"已成功删除 {deleted_local_count}/{len(processed_folders_for_device)} 个本地缓存文件夹。")


            # 收集成功处理的本地文件夹列表，用于后续删除设备上的对应文件夹
            all_processed_local_folders[device_id] = processed_folders_for_device


        logger.info(f"设备 {device_id} (关键字: {keyword}) 处理完成。")

    # --- 所有设备处理循环结束 ---

    # --- 最终统计扫描和数据库上传 ---
    # 只有在执行了合并步骤 (mode is None or only_merge) 后才进行最终统计扫描
    if mode is None or mode == "only_merge":
         logger.info("\n=== 执行最终统计扫描（针对本次合并的视频） ===")
         stats.scan_and_add_stats_multithreaded(
             enabled_devices,
             DEFAULT_CONFIG["base_output_dir"],
             max_workers=DEFAULT_CONFIG.get("merge_workers", os.cpu_count())
         )
         logger.info("最终统计扫描完成。")

         logger.info("\n=== 生成完整处理报告 ===")
         should_upload = DEFAULT_CONFIG.get("upload_to_database", False)
         stats.finalize(perform_db_upload=should_upload)
         logger.info("--- 完整流程的统计报告已生成 (并已尝试数据库上传) ---")


    # --- 清理本地基础缓存目录下的空目录 ---
    if DEFAULT_CONFIG["clean_empty_local_dirs"] and mode not in ["only_copy", "only_statistics"]:
        logger.info(f"\n=== 清理本地基础缓存目录下的空目录: {DEFAULT_CONFIG['base_cache_folder']} ===")
        # 遍历每个设备的缓存子目录进行清理
        for dev_conf_cleanup in enabled_devices:
            keyword = dev_conf_cleanup["keyword"]
            keyword_cache_dir = os.path.join(DEFAULT_CONFIG["base_cache_folder"], keyword)
            if os.path.exists(keyword_cache_dir):
                clean_empty_directories(keyword_cache_dir)
        # 最后清理基础缓存目录本身（如果变空了）
        clean_empty_directories(DEFAULT_CONFIG['base_cache_folder'])


    # --- 清理设备上已成功处理的缓存文件夹 ---
    # 只有在配置了删除设备文件夹且不是 only_statistics 模式时执行
    if DEFAULT_CONFIG["delete_complete_device_folders"] and mode not in ["only_statistics"]:
        logger.info(f"\n=== 清理设备上已成功处理的缓存文件夹 ===")
        # 遍历每个设备及其成功处理的本地文件夹列表
        for device_id, local_folders_to_delete in all_processed_local_folders.items():
            if not local_folders_to_delete:
                logger.info(f"设备 {device_id}: 没有需要删除的已成功处理的缓存文件夹。")
                continue

            logger.info(f"设备 {device_id}: 准备删除 {len(local_folders_to_delete)} 个已成功处理的缓存文件夹...")

            # 将本地路径映射回设备路径
            device_folders_to_delete = []
            # 需要获取该设备的 source_folder 和 keyword 对应的 base_cache_folder 部分
            device_config = next((d for d in enabled_devices if d["device_id"] == device_id), None)
            if not device_config:
                 logger.error(f"无法找到设备 {device_id} 的配置信息，跳过设备删除。")
                 continue

            keyword = device_config["keyword"]
            base_cache_for_device = os.path.join(DEFAULT_CONFIG["base_cache_folder"], keyword)
            source_folder_on_device = DEFAULT_CONFIG["source_folder"].replace("\\", "/")

            for local_folder in local_folders_to_delete:
                try:
                    # 计算本地缓存路径相对于 base_cache_for_device 的相对路径
                    relative_path_from_cache_base = os.path.relpath(local_folder, base_cache_for_device)
                    # 将相对路径与设备上的 source_folder 拼接，得到设备上的原始文件夹路径
                    device_folder = os.path.join(source_folder_on_device, relative_path_from_cache_base).replace("\\", "/") # 确保是ADB路径格式
                    device_folders_to_delete.append(device_folder)
                except ValueError as e:
                    logger.error(f"映射本地路径 {local_folder} 到设备路径失败: {str(e)}")
                    continue # 跳过这个文件夹的删除

            # 调用 ADBCopyManager 的方法删除设备上的文件夹
            if device_folders_to_delete:
                 logger.info(f"设备 {device_id}: 准备删除以下设备文件夹: {device_folders_to_delete}")
                 deleted_count = adb_manager_for_copy_and_delete.delete_folders_on_device(device_id, device_folders_to_delete)
                 logger.info(f"设备 {device_id}: 已成功删除 {deleted_count}/{len(device_folders_to_delete)} 个缓存文件夹。")
            else:
                 logger.info(f"设备 {device_id}: 没有有效的设备文件夹路径需要删除。")


    logger.info("\n=== 所有处理完成 ===")


if __name__ == "__main__":
    # 确保在程序退出前恢复 stdout 和 stderr
    try:
        main()
    finally:
        sys.stdout = _original_stdout
        sys.stderr = _original_stderr
        # 确保所有日志处理器都被关闭
        logging.shutdown()