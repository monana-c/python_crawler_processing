import os
import logging
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed


class ADBCopyManager:
    # 移除 delete_after_copy 参数，因为不再由 ADBCopyManager 内部处理删除
    def __init__(self, adb_path, max_workers=32, clean_empty_dirs=True, extensions=None):
        self.adb_path = adb_path
        # self.delete_after_copy = delete_after_copy # 移除此行
        self.max_workers = max_workers
        self.clean_empty_dirs = clean_empty_dirs
        self.logger = logging.getLogger("ADBCopyManager")
        self.successful_copies = 0
        self.failed_copies = 0
        # self.files_to_delete = [] # 移除此行，不再按文件记录待删除项

        self.logger.debug(f"ADBCopyManager.__init__ received extensions: {extensions!r} (type: {type(extensions)})")

        if extensions:
            if isinstance(extensions, str):
                self.extensions = tuple(
                    ext.strip().lower() for ext in extensions.split() if ext.strip() and ext.startswith('.'))
            elif isinstance(extensions, (list, tuple)):
                self.extensions = tuple(
                    str(ext).strip().lower() for ext in extensions if str(ext).strip() and str(ext).startswith('.'))
            else:
                self.extensions = ()
                self.logger.warning(f"无效的 extensions 类型: {type(extensions)}，将不进行扩展名过滤。")

            if self.extensions and not all(ext.startswith('.') for ext in self.extensions):
                self.logger.warning(
                    f"部分提供的扩展名未使用点号开头: {self.extensions}。过滤可能不按预期工作。确保扩展名如 '.json', '.m4s'")
        else:
            self.extensions = ()

        self.logger.debug(f"ADBCopyManager.__init__ processed self.extensions: {self.extensions!r}")

    def copy_from_device(self, device_id, source_folder, dest_folder):
        self.successful_copies = 0
        self.failed_copies = 0
        # self.files_to_delete = [] # 移除此行

        self.logger.info(f"开始从设备 {device_id} 的 {source_folder} 拷贝文件到 {dest_folder}")
        source_folder_adb = source_folder.replace("\\", "/")

        files_on_device = self._list_files(device_id, source_folder_adb)
        if not files_on_device:
            self.logger.warning(f"在设备 {device_id} 的 {source_folder_adb} 中未找到文件或列出文件失败。")
            return 0, 0

        if self.extensions:
            original_count = len(files_on_device)
            filtered_files = [f for f in files_on_device if any(f.lower().endswith(ext) for ext in self.extensions)]
            self.logger.info(
                f"设备 {device_id}: 从 {original_count} 个文件中筛选出 {len(filtered_files)} 个符合条件的文件 (扩展名: {self.extensions}) 准备拷贝")
            files_to_copy = filtered_files
        else:
            self.logger.info(f"在 {source_folder_adb} 中找到 {len(files_on_device)} 个文件准备拷贝 (无扩展名过滤)")
            files_to_copy = files_on_device

        if not files_to_copy:
            self.logger.info(f"设备 {device_id}: 没有符合过滤条件的文件可供拷贝。")
            return 0, len(files_on_device)

        os.makedirs(dest_folder, exist_ok=True)
        total_to_attempt_copy = len(files_to_copy)

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_file = {}
            for file_path_on_device in files_to_copy:
                try:
                    if not file_path_on_device.startswith(source_folder_adb):
                        self.logger.error(f"文件路径 {file_path_on_device} 不在源文件夹 {source_folder_adb} 内，跳过。")
                        self.failed_copies += 1
                        continue

                    relative_path = os.path.relpath(file_path_on_device, source_folder_adb)
                    dest_file_path = os.path.join(dest_folder, relative_path)
                except ValueError as ve:
                    self.logger.error(f"计算相对路径失败: {file_path_on_device} vs {source_folder_adb}. Error: {ve}")
                    self.failed_copies += 1
                    continue

                dest_dir = os.path.dirname(dest_file_path)
                os.makedirs(dest_dir, exist_ok=True)

                future = executor.submit(self._copy_file, device_id, file_path_on_device, dest_file_path)
                future_to_file[future] = (file_path_on_device, dest_file_path)

            for future in as_completed(future_to_file):
                source_file, dest_file = future_to_file[future]
                try:
                    success = future.result()
                    if success:
                        self.successful_copies += 1
                        # 不再在这里记录文件删除，因为是按文件夹删除
                        # if self.delete_after_copy:
                        #     self.files_to_delete.append(source_file)
                    else:
                        self.failed_copies += 1
                except Exception as e:
                    self.failed_copies += 1
                    self.logger.error(f"拷贝文件时发生异常: {source_file} -> {dest_file}, 错误: {str(e)}")

        self.logger.info(
            f"设备 {device_id}: 拷贝完成. 成功: {self.successful_copies}, 失败: {self.failed_copies}, 总计尝试(过滤后): {total_to_attempt_copy}")
        return self.successful_copies, total_to_attempt_copy

    # 移除 handle_device_file_deletion 和 delete_files_in_batch 方法
    # def handle_device_file_deletion(self, device_id, source_folder_to_clean): ...
    # def delete_files_in_batch(self, device_id, files_on_device): ...

    def delete_folders_on_device(self, device_id, folder_paths_on_device):
        """在安卓设备上删除指定的文件夹列表"""
        deleted_count = 0
        if not folder_paths_on_device:
            self.logger.info(f"设备 {device_id}: 没有需要删除的文件夹。")
            return 0

        self.logger.info(f"设备 {device_id}: 开始删除 {len(folder_paths_on_device)} 个文件夹")
        # 使用线程池并行删除文件夹
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_folder = {executor.submit(self._delete_folder, device_id, f): f for f in folder_paths_on_device}
            for future in as_completed(future_to_folder):
                folder_path = future_to_folder[future]
                try:
                    if future.result():
                        deleted_count += 1
                except Exception as e:
                    self.logger.error(f"删除文件夹 {folder_path} (设备 {device_id}) 时发生异常: {str(e)}")
        return deleted_count

    def _delete_folder(self, device_id, folder_path_on_device):
        """在安卓设备上删除单个文件夹及其内容"""
        try:
            # 使用 rm -r 命令删除文件夹及其内容
            command = [self.adb_path, "-s", device_id, "shell", "rm", "-r", folder_path_on_device]
            self.logger.debug(f"Executing ADB rm -r: {' '.join(command)}")
            # 使用 timeout 确保命令不会无限期挂起
            subprocess.run(command, check=True, capture_output=True, timeout=300) # 增加超时时间
            self.logger.debug(f"已删除设备 {device_id} 上的文件夹: {folder_path_on_device}")
            return True
        except subprocess.TimeoutExpired:
            self.logger.error(f"删除文件夹超时: {folder_path_on_device} (设备 {device_id})")
            return False
        except subprocess.CalledProcessError as e:
            err_msg = e.stderr.decode('utf-8', errors='ignore').strip() if e.stderr else str(e)
            self.logger.error(f"删除文件夹失败: {folder_path_on_device} (设备 {device_id}), ADB错误: {err_msg}")
            return False
        except Exception as e_gen:
            self.logger.error(f"删除文件夹时发生未知错误: {folder_path_on_device} (设备 {device_id}), 错误: {str(e_gen)}")
            return False


    def _copy_file(self, device_id, source_file_on_device, dest_file_local):
        # ... (此方法保持不变) ...
        try:
            command = [self.adb_path, "-s", device_id, "pull", source_file_on_device, dest_file_local]
            subprocess.run(command, check=True, capture_output=True, timeout=300)

            if self._verify_file_size(device_id, source_file_on_device, dest_file_local):
                self.logger.debug(f"成功拷贝: {source_file_on_device} -> {dest_file_local}")
                return True
            else:
                self.logger.error(f"文件验证失败 (大小不匹配): {source_file_on_device} -> {dest_file_local}")
                if os.path.exists(dest_file_local):
                    try:
                        os.remove(dest_file_local)
                    except OSError as e_rm:
                        self.logger.warning(f"删除验证失败的文件 {dest_file_local} 出错: {e_rm}")
                return False
        except subprocess.TimeoutExpired:
            self.logger.error(f"拷贝超时: {source_file_on_device} -> {dest_file_local}")
            return False
        except subprocess.CalledProcessError as e:
            err_msg = e.stderr.decode('utf-8', errors='ignore').strip() if e.stderr else str(e)
            self.logger.error(f"拷贝失败: {source_file_on_device} -> {dest_file_local}, ADB错误: {err_msg}")
            return False
        except Exception as e_gen:
            self.logger.error(f"拷贝时发生未知错误: {source_file_on_device} -> {dest_file_local}, 错误: {str(e_gen)}")
            return False

    def _list_files(self, device_id, folder_on_device):
        # ... (此方法保持不变) ...
        try:
            command = [self.adb_path, "-s", device_id, "shell", "find", folder_on_device, "-type", "f"]
            result = subprocess.run(command, check=True, capture_output=True, text=True, encoding='utf-8',
                                    errors='ignore', timeout=120)

            files = [line.strip() for line in result.stdout.splitlines() if line.strip()]
            if not files:
                self.logger.info(f"设备 {device_id} 在 {folder_on_device} 中未找到文件。")
            return files
        except subprocess.TimeoutExpired:
            self.logger.error(f"列出文件超时: {folder_on_device} (设备 {device_id})")
            return []
        except subprocess.CalledProcessError as e:
            err_msg = e.stderr.strip() if e.stderr else str(e)
            self.logger.error(f"列出文件失败: {folder_on_device} (设备 {device_id}), ADB错误: {err_msg}")
            return []
        except Exception as e_gen:
            self.logger.error(f"列出文件时发生未知错误: {folder_on_device} (设备 {device_id}), 错误: {str(e_gen)}")
            return []

    def _verify_file_size(self, device_id, source_file_on_device, dest_file_local, tolerance=0.01):
        # ... (此方法保持不变) ...
        try:
            cmd_stat = [self.adb_path, "-s", device_id, "shell", "stat", "-c", "%s", source_file_on_device]
            result_stat = subprocess.run(cmd_stat, check=True, capture_output=True, text=True, timeout=30)
            source_size_str = result_stat.stdout.strip()
            if not source_size_str.isdigit():
                self.logger.warning(f"ADB stat 返回非数字大小: '{source_size_str}' for {source_file_on_device}")
                return False
            source_size = int(source_size_str)

            if not os.path.exists(dest_file_local):
                self.logger.warning(f"验证文件大小：本地目标文件不存在 {dest_file_local}")
                return False
            dest_size = os.path.getsize(dest_file_local)

            if source_size == 0 and dest_size == 0:
                return True
            if source_size == 0 and dest_size != 0:
                self.logger.warning(
                    f"文件大小不匹配: 源文件大小为0，但目标文件大小为 {dest_size} for {source_file_on_device}")
                return False
            if source_size != 0 and dest_size == 0:
                self.logger.warning(
                    f"文件大小不匹配: 目标文件大小为0，但源文件大小为 {source_size} for {source_file_on_device}")
                return False

            if abs(source_size - dest_size) <= tolerance * source_size:
                return True
            else:
                self.logger.warning(
                    f"文件大小不匹配: 源 {source_size} (设备), 目标 {dest_size} (本地) for {source_file_on_device}")
                return False
        except subprocess.TimeoutExpired:
            self.logger.warning(f"ADB stat获取文件大小超时: {source_file_on_device}")
            return False
        except subprocess.CalledProcessError as e:
            err_msg = e.stderr.decode('utf-8', errors='ignore').strip() if e.stderr else str(e)
            self.logger.warning(f"ADB stat获取文件大小失败: {source_file_on_device}, 错误: {err_msg}")
            return False
        except ValueError:
            self.logger.warning(f"无法将ADB stat输出转换为整数大小: {source_file_on_device}")
            return False
        except FileNotFoundError:
            self.logger.warning(f"验证文件大小：本地文件在检查时消失 {dest_file_local}")
            return False
        except Exception as e:
            self.logger.warning(f"验证文件大小失败: {source_file_on_device} -> {dest_file_local}, 错误: {str(e)}")
            return False

    def delete_empty_directories(self, device_id, root_folder_on_device):
        # ... (此方法保持不变) ...
        try:
            command = [
                self.adb_path, "-s", device_id, "shell",
                "find", root_folder_on_device, "-depth", "-type", "d", "-empty", "-exec", "rmdir", "{}", ";"
            ]
            result = subprocess.run(command, check=True, capture_output=True, text=True, encoding='utf-8',
                                    errors='ignore', timeout=120)
            if result.stdout.strip() or result.stderr.strip():
                self.logger.debug(
                    f"设备 {device_id}: 清理空目录命令输出: STDOUT='{result.stdout.strip()}', STDERR='{result.stderr.strip()}'")
            self.logger.info(f"设备 {device_id}: 已尝试清理 {root_folder_on_device} 内的空目录。")
        except subprocess.TimeoutExpired:
            self.logger.error(f"清理设备 {device_id} 上 {root_folder_on_device} 内的空目录超时")
        except subprocess.CalledProcessError as e:
            err_msg = e.stderr.strip() if e.stderr else str(e)
            self.logger.error(f"清理设备 {device_id} 上 {root_folder_on_device} 内的空目录失败, ADB错误: {err_msg}")
        except Exception as e:
            self.logger.error(f"清理设备 {device_id} 上 {root_folder_on_device} 内的空目录时发生未知错误: {str(e)}")