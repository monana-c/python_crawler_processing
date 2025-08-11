#!/usr/bin/env python
# -*- coding: utf-8 -*-
import sys
import mysql.connector
import socket
from datetime import datetime, date, timedelta
import time
import os
import logging
import signal
import threading
import platform  # 新增
import subprocess  # 新增
import re  # 新增

# 确保日志目录存在
# (日志路径配置保持不变，但确保在脚本实际运行环境下路径是正确的)
# 假设 monitor.py 在 utils 目录下，日志希望在 utils/logs/
script_dir_monitor = os.path.dirname(os.path.abspath(__file__))
log_dir_monitor_path = os.path.join(script_dir_monitor, 'logs')
os.makedirs(log_dir_monitor_path, exist_ok=True)
log_file_monitor = os.path.join(log_dir_monitor_path, 'monitor.log')

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file_monitor, encoding='utf-8'),  # 使用确定的日志路径
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('monitor')

# 数据库配置
DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'com_data',
    'charset': 'utf8mb4',
    'autocommit': False
}

UPDATE_INTERVAL_SECONDS = 60


# --- 辅助函数获取系统信息 ---
def get_serial_number():
    """获取计算机序列号"""
    system = platform.system().lower()
    serial_number = "N/A"
    try:
        if system == "windows":
            # Ensure shell=True is used with caution and only with trusted commands
            result = subprocess.check_output("wmic bios get serialnumber", shell=True, text=True,
                                             stderr=subprocess.DEVNULL,
                                             creationflags=subprocess.CREATE_NO_WINDOW if system == "windows" else 0)
            lines = result.strip().splitlines()
            if len(lines) > 1 and lines[1].strip() and lines[1].strip().lower() != "to be filled by o.e.m.":
                serial_number = lines[1].strip()
        elif system == "linux":
            try:
                # First try reading from sysfs as it's safer
                with open("/sys/class/dmi/id/product_serial", "r") as f:
                    sn_candidate = f.read().strip()
                    if sn_candidate and sn_candidate.lower() != "none" and not sn_candidate.lower().startswith(
                            "o.e.m.") and len(sn_candidate) > 3:  # Basic validation
                        serial_number = sn_candidate
            except FileNotFoundError:
                pass  # Fallback to dmidecode if file not found
            except Exception as e_sysfs:
                logger.debug(f"读取 /sys/class/dmi/id/product_serial 失败: {e_sysfs}")

            if serial_number == "N/A":  # If sysfs failed or gave invalid data
                try:
                    # dmidecode can require root privileges
                    result = subprocess.check_output("dmidecode -s system-serial-number", shell=True, text=True,
                                                     stderr=subprocess.DEVNULL)
                    sn_candidate = result.strip()
                    if sn_candidate and sn_candidate.lower() != "none" and not sn_candidate.lower().startswith(
                            "o.e.m.") and len(sn_candidate) > 3:
                        serial_number = sn_candidate
                except Exception as e_dmi:
                    logger.debug(f"执行 dmidecode 失败: {e_dmi}")
        elif system == "darwin":  # macOS
            try:
                result = subprocess.check_output("ioreg -l | grep IOPlatformSerialNumber", shell=True, text=True,
                                                 stderr=subprocess.DEVNULL)
                match = re.search(r'"IOPlatformSerialNumber"\s*=\s*"([^"]+)"', result)
                if match:
                    sn_candidate = match.group(1)
                    if sn_candidate and len(sn_candidate) > 3:
                        serial_number = sn_candidate
            except Exception as e_ioreg:
                logger.debug(f"执行 ioreg 失败: {e_ioreg}")
    except Exception as e:
        logger.warning(f"获取序列号时发生常规错误: {e}")
    return serial_number if serial_number and serial_number != "N/A" else "N/A"


def get_local_ip_address():
    """获取本机主要的内网IP地址"""
    ip_address = "N/A"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.1)  # Short timeout
        try:
            s.connect(('8.8.8.8', 1))  # Google's public DNS
            ip_address = s.getsockname()[0]
        except Exception:
            # Fallback: Get IP associated with hostname
            try:
                hostname = socket.gethostname()
                ip_address = socket.gethostbyname(hostname)
                if ip_address == "127.0.0.1" or ip_address == "127.0.1.1" or ip_address == "192.168.10.1" or ip_address == "192.168.0.1":  # Try another way if localhost
                    # This part can be OS-specific and more complex to get a "primary" non-loopback IP
                    # For simplicity, we'll stick to the above for now.
                    # A more robust way might involve iterating `socket.if_nameindex()` and `socket.inet_ntoa(fcntl.ioctl(...))` on Linux/macOS
                    # or `ipconfig` / `GetAdaptersAddresses` on Windows.
                    # For now, if gethostbyname returns loopback, we might end up with N/A if the connect method failed.
                    all_ips = socket.gethostbyname_ex(hostname)[2]
                    non_loopback_ips = [ip for ip in all_ips if not ip.startswith("127.")]
                    if non_loopback_ips:
                        ip_address = non_loopback_ips[0]  # Take the first non-loopback
                    else:
                        ip_address = "N/A"  # if only loopback found
            except socket.gaierror:
                ip_address = "N/A"  # if hostname cannot be resolved
        finally:
            s.close()
    except Exception as e:
        logger.warning(f"获取IP地址失败: {e}")
    return ip_address if ip_address and ip_address != "N/A" else "N/A"


class CrawlMonitor:
    def __init__(self, update_interval=UPDATE_INTERVAL_SECONDS):
        self.hostname = socket.gethostname()
        self.serial_number = get_serial_number()  # 获取序列号
        self.ip_address = get_local_ip_address()  # 获取IP地址

        self.today = date.today()
        self.session_start_time = time.time()
        self.db_initial_run_time = 0
        self.success_count = 0
        self.error_count = 0
        self.last_error = ""
        self.final_report_called = False
        self.db_conn = None
        self.db_cursor = None
        self._lock = threading.Lock()
        self.update_interval = update_interval
        self.timer_thread = None
        self.running = True

        self._connect_db()
        self._init_or_load_db_record()
        self._start_periodic_update()

    def _connect_db(self):
        """建立数据库连接"""
        try:
            if self.db_conn and self.db_conn.is_connected():
                if self.db_cursor:
                    self.db_cursor.close()
                self.db_conn.close()
            self.db_conn = mysql.connector.connect(**DB_CONFIG)
            self.db_cursor = self.db_conn.cursor()
            logger.info("🔗 数据库连接已建立")
        except Exception as e:
            logger.error(f"❌ 数据库连接失败: {str(e)}")
            self.db_conn = None
            self.db_cursor = None

    def _ensure_db_connection(self):
        """确保数据库连接是活动的，如果不是则尝试重连"""
        if not self.db_conn or not self.db_conn.is_connected():
            logger.warning("数据库连接丢失，尝试重新连接...")
            self._connect_db()
        if not self.db_conn or not self.db_cursor:
            logger.error("❌ 无法重新建立数据库连接。后续数据库操作可能失败。")
            raise ConnectionError("无法连接到数据库")

    def _init_or_load_db_record(self):
        """初始化或从数据库加载今天的监控记录，并更新SN和IP"""
        with self._lock:
            try:
                self._ensure_db_connection()
                # 查询时也包含 serial_number 和 ip_address，但主要用于更新
                self.db_cursor.execute(
                    "SELECT success_count, error_count, run_time, last_error, serial_number, ip_address "
                    "FROM crawl_monitor WHERE hostname = %s AND date = %s",
                    (self.hostname, self.today)
                )
                record = self.db_cursor.fetchone()

                current_sn = self.serial_number
                current_ip = self.ip_address

                if record:
                    db_success_count, db_error_count, db_run_time, db_last_error, db_sn, db_ip = record
                    self.success_count = db_success_count if db_success_count is not None else 0
                    self.error_count = db_error_count if db_error_count is not None else 0
                    self.db_initial_run_time = db_run_time if db_run_time is not None else 0
                    self.last_error = db_last_error if db_last_error else ""

                    log_message = (f"⏩ 加载现有监控记录: {self.hostname} - {self.today} "
                                   f"(成功: {self.success_count}, 错误: {self.error_count}, 已运行: {self.db_initial_run_time}s)")

                    # 检查SN和IP是否有变化，如果有则更新
                    update_fields = {}
                    if db_sn != current_sn:
                        update_fields["serial_number"] = current_sn
                        log_message += f" | SN更新: {db_sn} -> {current_sn}"
                    if db_ip != current_ip:
                        update_fields["ip_address"] = current_ip
                        log_message += f" | IP更新: {db_ip} -> {current_ip}"

                    logger.info(log_message)

                    if update_fields:
                        set_clauses = ", ".join([f"{key} = %s" for key in update_fields.keys()])
                        values = list(update_fields.values()) + [self.hostname, self.today]
                        self.db_cursor.execute(
                            f"UPDATE crawl_monitor SET {set_clauses}, updated_at = NOW() "
                            f"WHERE hostname = %s AND date = %s",
                            tuple(values)
                        )
                        self.db_conn.commit()
                        logger.info(f"SN/IP信息已更新到数据库。")

                else:
                    # 创建新记录，包含SN和IP
                    self.db_cursor.execute(
                        "INSERT INTO crawl_monitor (hostname, serial_number, ip_address, date, success_count, error_count, run_time, last_error, created_at, updated_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW())",
                        (self.hostname, current_sn, current_ip, self.today, 0, 0, 0, "")
                    )
                    self.db_conn.commit()
                    self.success_count = 0
                    self.error_count = 0
                    self.db_initial_run_time = 0
                    logger.info(
                        f"✅ 创建新的监控记录: {self.hostname} (SN: {current_sn}, IP: {current_ip}) - {self.today}")

            except Exception as e:
                logger.error(f"❌ 初始化或加载监控记录失败: {str(e)}", exc_info=True)

    def record_success(self):
        with self._lock:
            self.success_count += 1

    def record_error(self, error_msg):
        with self._lock:
            self.error_count += 1
            self.last_error = str(error_msg)[:500]  # 确保是字符串
        logger.error(f"记录错误: {error_msg}")

    def _update_db(self, is_final_report=False):
        with self._lock:
            if not self.db_conn or not self.db_cursor:
                logger.error("❌ 无法更新数据库：无有效数据库连接。")
                return

            try:
                self._ensure_db_connection()

                # 检查SN和IP是否在运行时发生变化 (不太可能，但为了完整性)
                # 通常SN是固定的，IP可能因网络重连而变，但我们主要在初始化时记录
                # 如果需要运行时也更新IP，可以在这里重新获取 self.ip_address = get_local_ip_address()
                # 但这会增加每次更新的开销，对于监控服务，初始化时获取一次通常足够

                current_session_duration = time.time() - self.session_start_time
                total_run_time = self.db_initial_run_time + int(current_session_duration)

                # 更新时也包含SN和IP，以防初始化时数据库操作失败但程序继续运行
                # 或者如果希望每次更新都刷新这些信息（尽管它们通常不变）
                self.db_cursor.execute(
                    """UPDATE crawl_monitor
                    SET success_count = %s,
                        error_count = %s,
                        last_error = %s,
                        run_time = %s,
                        serial_number = %s, 
                        ip_address = %s,
                        updated_at = NOW()
                    WHERE hostname = %s AND date = %s""",
                    (self.success_count, self.error_count, self.last_error,
                     total_run_time, self.serial_number, self.ip_address,
                     self.hostname, self.today)
                )
                # 检查是否有行被更新，如果没有（例如记录被意外删除），则尝试插入
                if self.db_cursor.rowcount == 0:
                    logger.warning(f"更新监控记录时发现0行受影响，尝试重新插入记录 for {self.hostname} - {self.today}")
                    # 重新调用初始化逻辑中的插入部分，或者一个专门的插入方法
                    # 为简单起见，这里只记录警告。更健壮的做法是尝试重新插入。
                    # 理论上 _init_or_load_db_record 已经处理了记录不存在的情况
                    # 但如果记录在两次更新之间被外部删除，这里会体现
                    # 重新执行插入逻辑（简化版）
                    try:
                        self.db_cursor.execute(
                            "INSERT INTO crawl_monitor (hostname, serial_number, ip_address, date, success_count, error_count, run_time, last_error, created_at, updated_at) "
                            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW(), NOW()) "
                            "ON DUPLICATE KEY UPDATE "  # 以防万一的并发插入
                            "success_count = VALUES(success_count), error_count = VALUES(error_count), last_error = VALUES(last_error), "
                            "run_time = VALUES(run_time), serial_number = VALUES(serial_number), ip_address = VALUES(ip_address), updated_at = NOW()",
                            (self.hostname, self.serial_number, self.ip_address, self.today,
                             self.success_count, self.error_count, total_run_time, self.last_error)
                        )
                        logger.info(f"由于更新0行，已尝试重新插入/更新记录。")
                    except Exception as insert_e:
                        logger.error(f"尝试重新插入监控记录失败: {insert_e}")

                self.db_conn.commit()

                log_level = logger.info if is_final_report else logger.debug
                log_level(
                    f"{'✅ 最终' if is_final_report else '🔄 定时'}监控记录更新到数据库: {self.hostname} (SN: {self.serial_number}, IP: {self.ip_address}) - {self.today}")

            except Exception as e:
                logger.error(f"❌ 更新数据库监控记录失败: {str(e)}", exc_info=True)
                if self.db_conn and self.db_conn.is_connected():  # 检查连接是否仍然有效
                    try:
                        self.db_conn.rollback()
                    except Exception as rb_e:
                        logger.error(f"❌ 回滚失败: {rb_e}")

    def _periodic_update_task(self):
        if self.running:
            self._update_db()
            if self.running:  # 再次检查，因为_update_db可能耗时
                self.timer_thread = threading.Timer(self.update_interval, self._periodic_update_task)
                self.timer_thread.daemon = True
                self.timer_thread.start()

    def _start_periodic_update(self):
        if self.update_interval > 0 and self.running:
            logger.info(f"🕒 启动定时数据库更新，间隔: {self.update_interval}秒")
            self.timer_thread = threading.Timer(self.update_interval, self._periodic_update_task)
            self.timer_thread.daemon = True
            self.timer_thread.start()

    def final_report(self):
        with self._lock:
            if self.final_report_called:
                return
            self.final_report_called = True
            self.running = False

        if self.timer_thread and self.timer_thread.is_alive():
            self.timer_thread.cancel()
            try:
                self.timer_thread.join(timeout=self.update_interval + 5)  # 等待定时器线程结束
            except Exception:
                pass  # 忽略超时等错误
            logger.info("🛑 定时数据库更新已停止。")

        logger.info("📊 正在生成最终报告并更新数据库...")
        self._update_db(is_final_report=True)

        current_session_duration = time.time() - self.session_start_time
        total_run_time = self.db_initial_run_time + int(current_session_duration)

        logger.info(
            f"📊 最终报告 - 主机: {self.hostname} (SN: {self.serial_number}, IP: {self.ip_address}), 日期: {self.today}")
        logger.info(f"  总成功数: {self.success_count}")
        logger.info(f"  总错误数: {self.error_count}")
        logger.info(f"  总运行时间: {timedelta(seconds=total_run_time)}")
        if self.last_error:
            logger.info(f"  最后错误: {self.last_error}")

        self._close_db()

    def _close_db(self):
        with self._lock:
            if self.db_cursor:
                try:
                    self.db_cursor.close()
                except Exception as e:
                    logger.debug(f"关闭游标时出错(忽略): {e}")
                self.db_cursor = None
            if self.db_conn and self.db_conn.is_connected():
                try:
                    self.db_conn.close()
                    logger.info("🔗 数据库连接已关闭")
                except Exception as e:
                    logger.warning(f"关闭连接时出错: {e}")
                self.db_conn = None


# --- 全局实例和信号处理 ---
_monitor_instance = None


def register_monitor_instance(monitor_obj):
    global _monitor_instance
    _monitor_instance = monitor_obj


def handle_shutdown(signum, frame):
    logger.info(
        f"🛑 收到信号 {signal.Signals(signum).name if isinstance(signum, int) and signum in signal.Signals._value2member_map_ else signum}，正在生成最终报告...")
    if _monitor_instance:
        if not _monitor_instance.final_report_called:  # 避免重复调用
            _monitor_instance.final_report()
    else:
        logger.warning("Monitor 实例未注册，无法生成最终报告。")
    sys.exit(0)


if __name__ == "__main__":
    print("启动测试监控程序 (Ctrl+C 退出)...")

    # 修改日志路径，使其在测试时也明确
    test_log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs_test')
    os.makedirs(test_log_dir, exist_ok=True)
    test_log_file = os.path.join(test_log_dir, 'monitor_test.log')

    # 重新配置logger用于测试，避免写入主日志文件
    for handler in logger.handlers[:]:  # 移除旧的handler
        logger.removeHandler(handler)
    logger.addHandler(logging.FileHandler(test_log_file, encoding='utf-8'))
    logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.DEBUG)  # 测试时可以开DEBUG级别

    logger.info(f"测试SN: {get_serial_number()}")
    logger.info(f"测试IP: {get_local_ip_address()}")

    test_monitor = CrawlMonitor(update_interval=5)  # 5秒更新一次用于测试
    register_monitor_instance(test_monitor)

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    try:
        count = 0
        while count < 15:  # 运行一小段时间
            count += 1
            if count % 4 == 0:
                test_monitor.record_error(f"模拟测试错误第 {count // 4} 次")
            else:
                test_monitor.record_success()

            logger.info(
                f"模拟操作: 主机={test_monitor.hostname}, SN={test_monitor.serial_number}, IP={test_monitor.ip_address}, "
                f"成功={test_monitor.success_count}, 错误={test_monitor.error_count}"
            )
            time.sleep(1.5)

        logger.info("模拟运行结束，准备生成最终报告。")

    except KeyboardInterrupt:
        logger.info("用户中断测试。")
    finally:
        if test_monitor and not test_monitor.final_report_called:
            test_monitor.final_report()
        print("测试监控程序已退出。")