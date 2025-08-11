import subprocess
import os
import sys

# def check_adb_connection():
#     """检查ADB设备是否连接"""
#     result = subprocess.run(['adb', 'devices'], capture_output=True, text=True)
#     if 'device' not in result.stdout:
#         print("错误：未检测到连接的ADB设备")
#         sys.exit(1)
#     print("ADB设备已连接")

def validate_source_path(source_path,adb_path):
    """验证源路径是否存在"""

    check_cmd = f'{adb_path} shell "[ -d {source_path} ] && echo exists"'
    result = subprocess.run(check_cmd, shell=True, capture_output=True, text=True)
    if 'exists' not in result.stdout:
        print(f"错误：源路径 {source_path} 不存在")
        sys.exit(1)
    print("源路径验证通过")

def copy_folders(source_path, output_path,adb_path):
    """主拷贝操作"""
    # 创建输出目录
    os.makedirs(output_path, exist_ok=True)
    
    # 获取文件夹列表
    list_cmd = f'{adb_path} shell "ls -d {source_path}/*/"'
    result = subprocess.run(list_cmd, shell=True, capture_output=True, text=True)
    
    if result.returncode != 0:
        print("获取文件夹列表失败：")
        print(result.stderr)
        sys.exit(1)

    folders = [line.strip() for line in result.stdout.split('\n') if line.strip()]
    
    if not folders:
        print("未找到需要拷贝的文件夹")
        return

    print(f"发现 {len(folders)} 个待拷贝文件夹")
    
    # 逐个拷贝
    for idx, folder in enumerate(folders, 1):
        folder_name = os.path.basename(folder[:-1])  # 去除结尾斜杠
        print(f"正在拷贝 ({idx}/{len(folders)})：{folder_name}")
        
        pull_cmd = f'adb pull "{folder}" "{os.path.join(output_path, folder_name)}"'
        result = subprocess.run(pull_cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"成功：{folder_name}")
        else:
            print(f"失败：{folder_name}")
            print("错误信息：", result.stderr)

if __name__ == "__main__":
    # 配置参数
    source_path = "/sdcard/Android/data/tv.acfundanmaku.video/files/Android/data/tv.acfundanmaku.video/files/local"
    output_path = r"D:\acfun_video"
    adb_path = r"D:\leidian\LDPlayer9\adb.exe"
    # 执行流程
    try:
        # check_adb_connection()
        validate_source_path(source_path,adb_path)
        copy_folders(source_path, output_path,adb_path)
        print("\n操作完成")
    except KeyboardInterrupt:
        print("\n用户中断操作")