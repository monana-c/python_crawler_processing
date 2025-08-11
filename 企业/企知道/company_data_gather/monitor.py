#!/usr/bin/env python
# -*- coding: utf-8 -*-

import mysql.connector
import socket
from datetime import datetime, date
import time
import json
import os
import logging
import signal  # 新增信号处理

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('monitor.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('monitor')

# 数据库配置（与主爬虫相同）
DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'com_data',
    'charset': 'utf8mb4'
}


class CrawlMonitor:
    def __init__(self):
        self.hostname = socket.gethostname()
        self.today = date.today()
        self.start_time = time.time()
        self.success_count = 0
        self.error_count = 0
        self.last_error = ""
        self.final_report_called = False  # 标记最终报告是否已调用

        # 初始化数据库记录
        self._init_db_record()

    def _init_db_record(self):
        """初始化或获取今天的监控记录"""
        conn = None
        try:
            conn = mysql.connector.connect(**DB_CONFIG)
            cursor = conn.cursor()

            # 检查今天是否已有记录
            cursor.execute(
                "SELECT id FROM crawl_monitor WHERE hostname = %s AND date = %s",
                (self.hostname, self.today)
            )
            record = cursor.fetchone()

            if not record:
                # 创建新记录
                cursor.execute(
                    "INSERT INTO crawl_monitor (hostname, date) VALUES (%s, %s)",
                    (self.hostname, self.today)
                )
                conn.commit()
                logger.info(f"✅ 创建新的监控记录: {self.hostname} - {self.today}")
            else:
                logger.info(f"⏩ 使用现有监控记录: {self.hostname} - {self.today}")

        except Exception as e:
            logger.error(f"❌ 初始化监控记录失败: {str(e)}")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    def record_success(self):
        """记录成功采集"""
        self.success_count += 1
        self._update_db()

    def record_error(self, error_msg):
        """记录错误信息"""
        self.error_count += 1
        self.last_error = error_msg[:500]  # 截断过长的错误信息
        self._update_db()
        logger.error(f"记录错误: {error_msg}")

    def _update_db(self):
        """更新数据库记录"""
        conn = None
        try:
            run_time = int(time.time() - self.start_time)

            conn = mysql.connector.connect(**DB_CONFIG)
            cursor = conn.cursor()

            cursor.execute(
                """UPDATE crawl_monitor 
                SET success_count = %s, 
                    error_count = %s,
                    last_error = %s,
                    run_time = %s,
                    updated_at = NOW()
                WHERE hostname = %s AND date = %s""",
                (self.success_count, self.error_count, self.last_error,
                 run_time, self.hostname, self.today)
            )

            conn.commit()
        except Exception as e:
            logger.error(f"❌ 更新监控记录失败: {str(e)}")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()

    def final_report(self):
        """生成最终报告"""
        if self.final_report_called:
            return  # 防止重复调用

        self.final_report_called = True
        run_time = int(time.time() - self.start_time)
        logger.info(f"📊 最终报告 - 成功: {self.success_count}, 错误: {self.error_count}, 运行: {run_time}秒")

        conn = None
        try:
            conn = mysql.connector.connect(**DB_CONFIG)
            cursor = conn.cursor()

            cursor.execute(
                """UPDATE crawl_monitor 
                SET success_count = %s, 
                    error_count = %s,
                    last_error = %s,
                    run_time = %s,
                    updated_at = NOW()
                WHERE hostname = %s AND date = %s""",
                (self.success_count, self.error_count, self.last_error,
                 run_time, self.hostname, self.today)
            )

            conn.commit()
            logger.info("✅ 监控记录更新完成")
        except Exception as e:
            logger.error(f"❌ 最终更新监控记录失败: {str(e)}")
        finally:
            if conn and conn.is_connected():
                cursor.close()
                conn.close()


# 全局监控实例
monitor = CrawlMonitor()


def handle_shutdown(signum, frame):
    """处理关闭信号"""
    logger.info(f"🛑 收到信号 {signum}，正在生成最终报告...")
    monitor.final_report()
    sys.exit(0)


# 注册信号处理
signal.signal(signal.SIGINT, handle_shutdown)
signal.signal(signal.SIGTERM, handle_shutdown)

if __name__ == "__main__":
    # 测试监控系统
    monitor.record_success()
    monitor.record_success()
    monitor.record_error("测试错误信息")
    monitor.final_report()