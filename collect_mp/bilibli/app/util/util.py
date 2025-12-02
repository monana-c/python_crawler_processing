# -*- coding:utf-8 -*-
# cython: language_level=3
from sys import api_version
import yaml
from kazoo.client import KazooClient, Lock
from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError
import json
import psutil
from pathlib import Path
import os
import logging
import logging.config
from datetime import datetime
import inspect
import configparser

# from onnx.numpy_helper import to_dict

__alls__ = ["zookeeper", "Kafka", "get_config"]


class zookeeper:
    def __init__(self, hosts):
        """
        :param hosts: zk的ip：port如："127.0.0.1:2181"
        """
        self.zk = KazooClient(hosts=hosts)
        self.lock = Lock(self.zk, '/lock')

    def start(self):
        """启动 Zookeeper 客户端连接"""
        self.zk.start()

    def close(self):
        """关闭 Zookeeper 客户端连接"""
        self.zk.stop()
        self.zk.close()

    def register_service(self, service_name, service_path, service_tags):
        """
        注册服务到 Zookeeper

        :param service_name: 服务名称
        :param service_path: 监控路径，例如 /DataColecctServices
        :param service_tags: 服务的标签，如：服务实例名，服务接口，信源等
        """
        with self.lock:
            # 创建服务路径（如果不存在）
            if not self.zk.exists(service_path):
                self.zk.create(service_path, ephemeral=False)

            # 注册服务
            service_node = f"{service_path}/{service_name}"
            self.zk.create(service_node, value=service_tags.encode('utf-8'), ephemeral=True)
            print(f"Service registered: {service_name} -> {service_tags}")
            return self.zk.create_async(service_node, value=service_tags.encode('utf-8'), ephemeral=True).get()

    def deregister_service(self, service_path, service_name):
        """
        注销服务

        :param service_name: 服务名称
        """
        with self.lock:
            # 删除服务节点
            service_node = f"{service_path}/{service_name}"
            if self.zk.exists(service_node):
                self.zk.delete(service_node)
                print(f"Service deregistered: {service_name}")

    def send_service_status(self, status_path, service_status):
        """
        注销服务

        :param status_path: 状态数据地址，注册服务时返回。
        :param service_status: 数据状态封装的格式数据，如：{
               "status": "running",
               "version": "1.0",
               "timestamp": "2023-03-21T14:00:00Z"
        }
        """
        with self.lock:
            try:
                self.zk.set(status_path, str(service_status).encode('utf-8'))
            except Exception as e:
                raise Exception(e)


class Kafka:
    def __init__(self, bootstrap_servers, topic):
        """
        :param bootstrap_servers: ip:port，如果是集群参数传['ip1:port','ip2:port',...]
        :param topic: 实际主题
        """
        self.bootstrap_servers = bootstrap_servers
        self.producer = KafkaProducer(
            bootstrap_servers=bootstrap_servers,
            # value_serializer=lambda v: json.dumps(v).encode('utf-8') #json格式发送消息
            api_version=(3, 6, 0)
        )
        self.topic = topic

    def send_message(self, message):
        try:
            # 发送消息到指定主题
            future = self.producer.send(self.topic, value=message.encode('utf-8'))
            record_metadata = future.get(timeout=100)  # 等待发送完成并获取元数据
            logger.info(
                f"Message sent to topic: {record_metadata.topic}, partition: {record_metadata.partition}, offset: {record_metadata.offset}")
        except Exception as e:
            logger.error(f"Exception while producing message: {e}")

    def consume_message(self, grouped="group1"):
        consumer_config = {
            'bootstrap_servers': self.bootstrap_servers,
            'group_id': grouped,
            'auto_offset_reset': 'earliest',  # 从最早的offset开始消费
            'enable_auto_commit': True,
            'auto_commit_interval_ms': 5000,
            'value_deserializer': lambda x: json.loads(x.decode('utf-8'))  # 假设消息是JSON格式
        }
        consumer = KafkaConsumer(**consumer_config)
        consumer.subscribe([self.topic])
        return consumer

    def close(self):
        self.producer.close()


def read_yaml(config_name, config_path):
    """
    config_name:需要读取的配置内容
    config_path:配置文件路径
    """
    if config_name and config_path:
        with open(config_path, 'r', encoding='utf-8') as f:
            conf = yaml.safe_load(f.read())
        if config_name in conf.keys():
            return conf[config_name.upper()]
        else:
            raise KeyError('未找到对应的配置信息')
    else:
        raise ValueError('请输入正确的配置名称或配置文件路径')


def get_config(config_name, config_path=None):
    if not config_path:
        pwd = Path(__file__).resolve()
        root_path = pwd.parent.parent.parent
        config_path = os.path.join(root_path, 'config/config.yaml')
    if not config_name:
        config_name = 'PRODUCTION'
    conf = read_yaml(config_name, config_path)

    # 配置日志文件
    if not os.path.exists(conf['LOGGING_PATH']):
        os.mkdir(conf['LOGGING_PATH'])
    # 日志设置
    with open(conf['LOGGING_CONFIG_PATH'], 'r', encoding='utf-8') as f:
        dict_conf = yaml.safe_load(f.read())
    logging.config.dictConfig(dict_conf)
    return conf


# print (get_config('PRODUCTION', config_path=None))

def init_loging_config(config_file='config.ini'):
    """
    初始化日志配置
    Args:
        config_file: 配置文件路径
    """
    # 读取配置文件，尝试多种编码
    config = configparser.ConfigParser()

    # 尝试多种编码读取配置文件
    encodings = ['utf-8', 'gbk', 'gb2312', 'utf-8-sig']
    read_success = False

    for encoding in encodings:
        try:
            with open(config_file, 'r', encoding=encoding) as f:
                config.read_file(f)
            read_success = True
            print(f"成功使用 {encoding} 编码读取配置文件")
            break
        except UnicodeDecodeError:
            continue
        except FileNotFoundError:
            print(f"配置文件 {config_file} 不存在，使用默认配置")
            break

    # 如果所有编码都失败，使用默认配置
    if not read_success:
        print("无法读取配置文件，使用默认日志配置")
        config.add_section('logging')
        config.set('logging', 'log_filename', 'bilibili_video_search.log')

    # 获取日志文件名
    log_filename = config.get('logging', 'log_filename', fallback='bilibili_video_search.log')

    # 创建log目录（如果不存在）
    log_dir = "log"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)

    # 使用配置的日志文件名
    log_filepath = os.path.join(log_dir, log_filename)

    # 配置日志格式
    log_format = "%(asctime)s %(name)s %(levelname)s (%(filename)s:%(lineno)d) - %(message)s"
    date_format = '%Y-%m-%d %H:%M:%S'

    # 配置日志处理器
    handlers = {
        'console': {
            'class': 'logging.StreamHandler',
            'level': 'INFO',
            'formatter': 'standard',
            'stream': 'ext://sys.stdout'
        },
        'file': {
            'class': 'logging.handlers.RotatingFileHandler',
            'level': 'INFO',
            'formatter': 'standard',
            'filename': log_filepath,
            'maxBytes': 10485760,  # 10MB
            'backupCount': 5,
            'encoding': 'utf8'
        }
    }

    # 配置日志格式器
    formatters = {
        'standard': {
            'format': log_format,
            'datefmt': date_format
        }
    }

    # 配置日志器
    loggers = {
        '': {  # root logger
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False
        },
        'MediaCrawler': {
            'handlers': ['console', 'file'],
            'level': 'INFO',
            'propagate': False
        }
    }

    # 配置日志字典
    logging_config = {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': formatters,
        'handlers': handlers,
        'loggers': loggers
    }

    # 应用日志配置
    logging.config.dictConfig(logging_config)

    # 获取logger实例
    _logger = logging.getLogger("MediaCrawler")
    _logger.info(f"日志文件已创建: {log_filepath}")
    _logger.info(f"日志配置来自: {config_file}")

    return _logger


logger = init_loging_config()