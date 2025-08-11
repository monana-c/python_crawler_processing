import subprocess
import os
import sys

def get_connected_devices(adb_path):
    """获取已连接的ADB设备列表"""
    result = subprocess.run([adb_path, 'devices'], capture_output=True, text=True)
    devices = []
    for line in result.stdout.split('\n'):
        if '\tdevice' in line:
            devices.append(line.split('\t')[0])
    return devices

def validate_source_path(source_path, adb_path, device_serial):
    """验证指定设备上的源路径是否存在"""
    check_cmd = f'{adb_path} -s {device_serial} shell "[ -d {source_path} ] && echo exists"'
    result = subprocess.run(check_cmd, shell=True, capture_output=True, text=True)
    if 'exists' not in result.stdout:
        print(f"设备 {device_serial} 错误：源路径 {source_path} 不存在")
        return False
    print(f"设备 {device_serial} 源路径验证通过")
    return True

def copy_folders(source_path, output_path, adb_path, device_serial):
    """为指定设备执行拷贝操作"""
    os.makedirs(output_path, exist_ok=True)
    
    list_cmd = f'{adb_path} -s {device_serial} shell "ls -d {source_path}/*/"'
    result = subprocess.run(list_cmd, shell=True, capture_output=True, text=True)
    
    if result.returncode != 0:
        print(f"设备 {device_serial} 获取文件夹列表失败：")
        print(result.stderr)
        return

    folders = [line.strip() for line in result.stdout.split('\n') if line.strip()]
    
    if not folders:
        print(f"设备 {device_serial} 未找到需要拷贝的文件夹")
        return

    print(f"设备 {device_serial} 发现 {len(folders)} 个待拷贝文件夹")
    
    for idx, folder in enumerate(folders, 1):
        folder_name = os.path.basename(folder[:-1])
        print(f"设备 {device_serial} 正在拷贝 ({idx}/{len(folders)})：{folder_name}")
        
        pull_cmd = f'{adb_path} -s {device_serial} pull "{folder}" "{os.path.join(output_path, folder_name)}"'
        result = subprocess.run(pull_cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode == 0:
            print(f"设备 {device_serial} 成功：{folder_name}")
        else:
            print(f"设备 {device_serial} 失败：{folder_name}")
            print("错误信息：", result.stderr)

if __name__ == "__main__":
    source_path = "/sdcard/Android/data/tv.acfundanmaku.video/files/Android/data/tv.acfundanmaku.video/files/local"
    base_output_path = r"D:\acfun_video"
    adb_path = r"D:\leidian\LDPlayer9\adb.exe"

    try:
        devices = get_connected_devices(adb_path)
        if not devices:
            print("错误：未检测到连接的ADB设备")
            sys.exit(1)
        
        print(f"找到 {len(devices)} 个设备：{', '.join(devices)}")
        
        for device in devices:
            print(f"\n正在处理设备：{device}")
            device_output_path = os.path.join(base_output_path, device)
            if validate_source_path(source_path, adb_path, device):
                copy_folders(source_path, device_output_path, adb_path, device)
        
        print("\n所有设备操作完成")
    except KeyboardInterrupt:
        print("\n用户中断操作")