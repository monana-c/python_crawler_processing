import mysql.connector
from mysql.connector import Error
from contextlib import contextmanager


@contextmanager
def get_mysql_connection(mysql_config):
    connection = None
    try:
        connection = mysql.connector.connect(**mysql_config)
        yield connection
    except Error as e:
        print(f"Error connecting to MySQL: {e}")
        raise
    finally:
        if connection and connection.is_connected():
            connection.close()


def check_duplicate_file(title, owner_name, mysql_config):
    file_name = f"{title} - {owner_name}.mp4"
    try:
        with get_mysql_connection(mysql_config) as connection:
            cursor = connection.cursor()
            query = "SELECT file_name FROM bilibili_video_file WHERE file_name = %s"
            cursor.execute(query, (file_name,))
            result = cursor.fetchone()
            cursor.close()
            return bool(result)
    except Error as e:
        print(f"Database error: {e}")
        return False
    except Exception as e:
        print(f"Unexpected error: {e}")
        return False


def main(
        title="4K超清 飞跃“彩虹之国”南非  狂野与优雅并存  美丽的风景 舒缓的音乐 深度放松您的心情",
        owner_name="海绵高清",
        mysql_user='root',
        mysql_password='zq828079',
        mysql_host='192.168.10.70',
        mysql_database='data_sql'
):
    mysql_config = {
        'user': mysql_user,
        'password': mysql_password,
        'host': mysql_host,
        'database': mysql_database
    }

    return check_duplicate_file(title, owner_name, mysql_config)


if __name__ == "__main__":
    print(main())
