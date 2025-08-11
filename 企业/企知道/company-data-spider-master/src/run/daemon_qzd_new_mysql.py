#!/usr/bin/env python
# -*- coding: utf-8 -*-

import subprocess
import time
import logging
import sys
import os
import signal  # 新增信号处理

os.makedirs("./logs/", exist_ok=True)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('./logs/daemon_qzd.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('daemon')

# 主程序配置
MAIN_SCRIPT = r"D:\PycharmProjects\pythonProject\企知道\company-data-spider-master\src\utils\qzd_spider.py"
MAX_RESTARTS = 10  # 最大重启次数
RESTART_DELAY = 60  # 重启延迟时间（秒）
SUCCESS_EXIT_CODE = 0  # 正常退出代码
MAX_CONSECUTIVE_CRASHES = 3  # 最大连续崩溃次数
CRASH_WINDOW = 300  # 崩溃检测窗口（秒）


def run_main_program():
    """运行主程序"""
    try:
        # 只启动主程序
        main_process = subprocess.Popen([sys.executable, MAIN_SCRIPT])
        main_process.wait()
        return main_process.returncode
    except Exception as e:
        logger.error(f"启动程序异常: {str(e)}")
        return -1


def daemon():
    """守护进程主循环"""
    restarts = 0
    crash_timestamps = []

    while restarts < MAX_RESTARTS:
        logger.info(f"▶ 启动主程序 (第{restarts + 1}次尝试)")
        exit_code = run_main_program()
        now = time.time()

        # 记录崩溃时间
        if exit_code != SUCCESS_EXIT_CODE:
            crash_timestamps.append(now)
            # 移除超出检测窗口的旧记录
            crash_timestamps = [t for t in crash_timestamps if now - t < CRASH_WINDOW]

            # 检查是否连续崩溃
            if len(crash_timestamps) >= MAX_CONSECUTIVE_CRASHES:
                logger.error(f"⚠ 程序在{CRASH_WINDOW}秒内崩溃{MAX_CONSECUTIVE_CRASHES}次，停止重启")
                return

        # 处理退出状态
        if exit_code == SUCCESS_EXIT_CODE:
            logger.info("✅ 主程序正常完成，守护进程退出")
            return
        else:
            logger.warning(f"⚠ 主程序异常退出，代码: {exit_code}")
            restarts += 1
            if restarts < MAX_RESTARTS:
                logger.info(f"⏳ {RESTART_DELAY}秒后重新启动...")
                time.sleep(RESTART_DELAY)

    logger.error(f"❌ 达到最大重启次数({MAX_RESTARTS})，停止尝试")


def handle_shutdown(signum, frame):
    """处理关闭信号"""
    logger.info(f"🛑 收到信号 {signum}，守护进程正在退出...")
    # 这里可以添加清理逻辑
    sys.exit(0)


if __name__ == "__main__":
    # 注册信号处理
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    logger.info("=" * 60)
    logger.info(f"🛡 启动守护进程，监控程序: {MAIN_SCRIPT}")
    logger.info(f"配置: 最大重启={MAX_RESTARTS}, 延迟={RESTART_DELAY}秒")
    logger.info("=" * 60)

    try:
        daemon()
    except KeyboardInterrupt:
        logger.info("🚫 用户中断，守护进程退出")
    except Exception as e:
        logger.exception(f"守护进程异常: {str(e)}")

    logger.info("🛑 守护进程结束")
