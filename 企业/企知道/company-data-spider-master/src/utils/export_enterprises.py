import pymysql
import json
import datetime
import decimal

DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'com_data',
    'charset': 'utf8mb4'
}


# 自定义 JSON 序列化器
class CustomJSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, datetime.datetime) or isinstance(obj, datetime.date):
            return obj.isoformat()  # 转换为 ISO 8601 格式字符串
        elif isinstance(obj, datetime.time):
            return obj.strftime('%H:%M:%S')  # 转换为时间字符串
        elif isinstance(obj, decimal.Decimal):
            return float(obj)  # 转换为浮点数（或 str(obj) 保留精度）
        elif isinstance(obj, bytes):
            return obj.decode('utf-8', 'ignore')  # 字节转字符串
        elif hasattr(obj, '__dict__'):
            return obj.__dict__  # 处理其他自定义对象
        return super().default(obj)


def export_enterprises_to_json():
    # 连接数据库
    connection = pymysql.connect(**DB_CONFIG)
    enterprises_data = []

    try:
        with connection.cursor() as cursor:
            table_name = "enterprises"
            print(f"正在导出表: {table_name}")

            # 获取表结构（可选）
            cursor.execute(f"SHOW COLUMNS FROM {table_name}")
            columns_info = [desc[0] for desc in cursor.description]

            # 获取表数据
            cursor.execute(f"SELECT * FROM {table_name}")
            rows = cursor.fetchall()
            columns = [desc[0] for desc in cursor.description]

            # 将行数据转为字典格式
            for row in rows:
                # 处理特殊类型值
                converted_row = {}
                for col_name, value in zip(columns, row):
                    if isinstance(value, datetime.datetime):
                        value = value.isoformat()
                    elif isinstance(value, datetime.date):
                        value = value.isoformat()
                    elif isinstance(value, datetime.time):
                        value = value.strftime('%H:%M:%S')
                    elif isinstance(value, decimal.Decimal):
                        value = float(value)  # 或 str(value) 保留精度
                    elif isinstance(value, bytes):
                        value = value.decode('utf-8', 'ignore')
                    converted_row[col_name] = value

                enterprises_data.append(converted_row)

    finally:
        connection.close()

    # 导出到JSON文件，使用自定义编码器
    output_file = '/Users/zg/zg-gyh/company_data_gather/enterprises_data.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(
            enterprises_data,
            f,
            ensure_ascii=False,
            indent=2,
            cls=CustomJSONEncoder  # 使用自定义编码器
        )

    print(f"数据导出成功！文件保存为: {output_file}")
    print(f"共导出 {len(enterprises_data)} 条记录")


if __name__ == "__main__":
    export_enterprises_to_json()