import json
import random
import time
import execjs
import requests
from playwright.sync_api import Page,Cookie
from typing import Dict, List, Optional, Tuple
from datetime import datetime,timezone
import random
import traceback
from typing import Union, Callable, List, Dict
from gmssl import sm3, func
from pathlib import Path
import os



def convert_cookies(cookies) -> Tuple[str, Dict]:
    if not cookies:
        return "", {}
    cookies = cookies.replace("\n", "")
    cookies_list = cookies.split('; ')
    cookie_dict = dict()
    for cookie in cookies_list:
        if "=" in cookie:
           cookie_dict[cookie.split('=')[0]] = cookie.split('=')[1]
        else:
           cookie_dict[''] = cookie
    return cookies, cookie_dict

def get_web_id():
    """
    生成随机的webid
    Returns:

    """

    def e(t):
        if t is not None:
            return str(t ^ (int(16 * random.random()) >> (t // 4)))
        else:
            return ''.join(
                [str(int(1e7)), '-', str(int(1e3)), '-', str(int(4e3)), '-', str(int(8e3)), '-', str(int(1e11))]
            )

    web_id = ''.join(
        e(int(x)) if x in '018' else x for x in e(None)
    )
    return web_id.replace('-', '')[:19]

def get_ttwid():
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0',
        'Content-Type': 'application/json; charset=utf-8'
    }
    payload = '{"region":"cn","aid":1768,"needFid":false,"service":"www.ixigua.com","migrate_info":{"ticket":"","source":"node"},"cbUrlProtocol":"https","union":true}'
    url ="https://ttwid.bytedance.com/ttwid/union/register/"
    try:
        response = requests.Session().post(url,headers=headers,data=payload)
        response.raise_for_status()
        cookies = response.cookies.get_dict()
        ttwid = cookies.get("ttwid")
        return ttwid
    except Exception as e:
        raise e

def get_webid():
    headers = {
        'Content-Type': 'application/json; charset=utf-8',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0',
        'Referer': "https://www.douyin.com/",
    }
    payload = json.dumps(
        {"app_id": 6383,
         "referer": "https://www.douyin.com/",
         "url": "https://www.douyin.com/",
         "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0",
         "user_unique_id": ""
         }
    )
    url ="https://mcs.zijieapi.com/webid?aid=6383&sdk_version=5.1.18_zip&device_platform=web"
    try:
        response = requests.Session().post(url,headers=headers,data=payload)
        response.raise_for_status()
        web_id = response.json().get("web_id")
        return web_id
    except Exception as e:
        raise e

def get_msToken():
    headers = {
        'Content-Type': 'application/json; charset=utf-8',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0'
    }
    payload = json.dumps({
        "magic": 538969122,
        "version": 1,
        "dataType": 8,
        "ulr": 0,
        "strData":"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",
        "tspFromClient":int((datetime.now(timezone.utc) - datetime(
        1970, 1, 1, tzinfo=timezone.utc)).total_seconds()*1000),
    })
    url ="https://mssdk.bytedance.com/web/common?ms_appid=6383&msToken=WEuwfWeSf1jcBZtRnArDlCkXnXz434S3r1Jor-7o843RwdL-2gjsLpHuLvz9Fc7dzPPAXY-lcpCc360DhRvk4M5L7AXY8Rt7J20TO2sE9rZ5cJB7B1dr2qbh7qcmU-raCaAAMV7QJVXvQ_hHucCwFYSUoPM-1Pp1lgN0hIC9VkVlSW8oY0R-gg%3D%3D"
    try:
        response = requests.Session().post(url,headers=headers,data=payload)
        response.raise_for_status()
        cookies = response.cookies.get_dict()
        msToken = cookies.get("msToken")
        return msToken
    except Exception as e:
        raise e



def get_a_bogus(url: str, params: str, post_data: dict, user_agent: str, page: Page = None):
    """
    获取 a_bogus 参数, 目前不支持post请求类型的签名
    """
    return get_a_bogus_from_js(url, params, user_agent)

def get_a_bogus_from_js(url: str, params: str, user_agent: str):
    """
    通过js获取 a_bogus 参数
    Args:
        url:
        params:
        user_agent:

    Returns:

    """
    libs_path = "D:\python_crawler_processing\collect_mp\douyin\libs"
    douyin_sign_obj = execjs.compile(open(os.path.join(libs_path, 'douyin.js'), encoding='utf-8-sig').read())
    sign_js_name = "sign_datail"
    if "/reply" in url:
        sign_js_name = "sign_reply"
    return douyin_sign_obj.call(sign_js_name, params, user_agent)



def get_a_bogus_from_playright(params: str, post_data: dict, user_agent: str, page: Page):
    """
    通过playright获取 a_bogus 参数
    playwright版本已失效
    Returns:

    """
    if not post_data:
        post_data = ""
    a_bogus = page.evaluate(
        "([params, post_data, ua]) => window.bdms.init._v[2].p[42].apply(null, [0, 1, 8, params, post_data, ua])",
        [params, post_data, user_agent])

    return a_bogus

class BrowserFingerprintGenerator:
    """
    BrowserFingerprintGenerator 用于生成模拟的浏览器指纹信息，用于在不同浏览器环境中进行测试和数据采集。

    类属性:
        browsers (Dict[str, Callable[[], str]]): 浏览器类型和生成浏览器指纹的映射关系。

    方法:
        generate_fingerprint(browser_type="Edge"):
            根据指定的浏览器类型生成浏览器指纹。

        generate_chrome_fingerprint():
            生成 Chrome 浏览器指纹。

        generate_firefox_fingerprint():
            生成 Firefox 浏览器指纹。

        generate_safari_fingerprint():
            生成 Safari 浏览器指纹。

        generate_edge_fingerprint():
            生成 Edge 浏览器指纹。

        _generate_fingerprint(platform="Win32"):
            根据给定的参数生成浏览器指纹字符串。

    使用示例:
    ```python
        chrome_fp = BrowserFingerprintGenerator.generate_fingerprint("Chrome")
        print(chrome_fp)
    ```
    """

    @classmethod
    def generate_fingerprint(cls, browser_type: str = "Edge") -> str:
        """
        根据指定的浏览器类型生成浏览器指纹。 (Generate a browser fingerprint based on the specified browser type.)

        Args:
            browser_type (str): 浏览器类型 (Browser type).

        Returns:
            str: 生成的浏览器指纹字符串 (Generated browser fingerprint string).
        """
        cls.browsers: Dict[str, Callable[[], str]] = {
            "Chrome": cls.generate_chrome_fingerprint,
            "Firefox": cls.generate_firefox_fingerprint,
            "Safari": cls.generate_safari_fingerprint,
            "Edge": cls.generate_edge_fingerprint,
        }
        return cls.browsers.get(browser_type, cls.generate_edge_fingerprint)()

    @classmethod
    def generate_chrome_fingerprint(cls) -> str:
        return cls._generate_fingerprint(platform="Win32")

    @classmethod
    def generate_firefox_fingerprint(cls) -> str:
        return cls._generate_fingerprint(platform="Win32")

    @classmethod
    def generate_safari_fingerprint(cls) -> str:
        return cls._generate_fingerprint(platform="MacIntel")

    @classmethod
    def generate_edge_fingerprint(cls) -> str:
        return cls._generate_fingerprint(platform="Win32")

    @staticmethod
    def _generate_fingerprint(platform: str) -> str:
        """
        根据给定的参数生成浏览器指纹字符串。 (Generate a browser fingerprint string based on the given parameters.)

        Args:
            platform (str): 操作系统平台 (Operating system platform).

        Returns:
            str: 生成的浏览器指纹字符串 (Generated browser fingerprint string).
        """
        inner_width = random.randint(1024, 1920)
        inner_height = random.randint(768, 1080)
        outer_width = inner_width + random.randint(24, 32)
        outer_height = inner_height + random.randint(75, 90)
        screen_x = 0
        screen_y = random.choice([0, 30])
        avail_width = random.randint(1280, 1920)
        avail_height = random.randint(800, 1080)

        fingerprint = (
            f"{inner_width}|{inner_height}|{outer_width}|{outer_height}|"
            f"{screen_x}|{screen_y}|0|0|{avail_width}|{avail_height}|"
            f"{avail_width}|{avail_height}|{inner_width}|{inner_height}|24|24|{platform}"
        )
        return fingerprint

class ABogus:
    """
    ABogus 类用于生成 ABogus 参数。

    类属性:
        array1 (List[int]): 加密请求体 (Encrypted request body).
        array2 (List[int]): 加密请求头 (Encrypted request header).
        array3 (List[int]): 加密 UA (Encrypted User-Agent).
        aid (int): AID 值 (AID value).
        pageId (int): 页面 ID (Page ID).
        salt (str): 加密盐值 (Encryption salt).
        options (List[int]): 请求选项 (Request options).
        ua_key (bytes): UA 加密密钥 (UA encryption key).
        character (str): 自定义 Base64 字符表 (Custom Base64 alphabet).
        character2 (str): 自定义 Base64 字符表 (Custom Base64 alphabet).
        character_list (List[str]): 自定义 Base64 字符表列表 (List of custom Base64 alphabets).
        crypto_utility (CryptoUtility): 加密工具类 (Encryption utility).
        user_agent (str): 自定义 UA (Custom User-Agent).
        browser_fp (str): 浏览器指纹 (Browser fingerprint).
        sort_index (List[int]): 排序索引 (Sort index).
        sort_index_2 (List[int]): 排序索引 (Sort index).

    方法:
        encode_data(data: str, alphabet_index: int = 0) -> str:
            使用指定的字符表对数据进行 Base64 编码 (Encode the data using the specified Base64 alphabet).

        generate_abogus(params: str, request: str = "") -> str:
            生成 ABogus 参数 (Generate the ABogus parameter).

    使用示例:
    ```python
        # 生成 ABogus 参数，置空使用默认 UA 和浏览器指纹
        abogus = ABogus(user_agent="xxx", fp="xxx")
        abogus_param = abogus.generate_abogus("device_platform=webapp&aid=6383&channel=channel_pc_web&aweme_id=7380308675841297704……省略……")
        print(abogus_param[1])
    ```
    """

    def __init__(
        self,
        fp: str = "",
        user_agent: str = "",
        options: List[int] = [0, 1, 14],
    ):
        self.aid = 6383
        self.pageId = 0
        self.salt = "cus"  # 加密盐
        self.array1 = []  # 加密请求体
        self.array2 = []  # 加密请求头 为空
        self.array3 = []  # 加密UA
        self.options = options  # GET [0, 1, 14] POST [0, 1, 8]
        self.ua_key = b"\x00\x01\x0E"  # ua加密key

        self.character = (
            "Dkdpgh2ZmsQB80/MfvV36XI1R45-WUAlEixNLwoqYTOPuzKFjJnry79HbGcaStCe"
        )
        self.character2 = (
            "ckdp1h4ZKsUB80/Mfvw36XIgR25+WQAlEi7NLboqYTOPuzmFjJnryx9HVGDaStCe"
        )
        self.character_list = [self.character, self.character2]  # 自定义base64字符表

        self.crypto_utility = CryptoUtility(
            self.salt, self.character_list
        )  # 加密工具类

        self.user_agent = (
            user_agent
            if user_agent is not None and user_agent != ""
            else "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0"
        )  # 自定义ua，为空则设置一个默认ua

        self.browser_fp = (
            fp
            if fp is not None and fp != ""
            else BrowserFingerprintGenerator.generate_fingerprint("Edge")
        )  # 自定义浏览器指纹，为空则生成Edge指纹

        # fmt: off
        self.sort_index = [
            18, 20, 52, 26, 30, 34, 58, 38, 40, 53, 42, 21, 27, 54, 55, 31, 35, 57, 39, 41, 43, 22, 28,
            32, 60, 36, 23, 29, 33, 37, 44, 45, 59, 46, 47, 48, 49, 50, 24, 25, 65, 66, 70, 71
        ]
        self.sort_index_2 = [
            18, 20, 26, 30, 34, 38, 40, 42, 21, 27, 31, 35, 39, 41, 43, 22, 28, 32, 36, 23, 29, 33, 37,
            44, 45, 46, 47, 48, 49, 50, 24, 25, 52, 53, 54, 55, 57, 58, 59, 60, 65, 66, 70, 71
        ]
        # fmt: on

    def encode_data(self, data: str, alphabet_index: int = 0) -> str:
        """
        使用指定的字符表对数据进行 Base64 编码 (Encode the data using the specified Base64 alphabet).

        Args:
            data (str): 输入数据 (Input data).
            alphabet_index (int): 自定义字符表索引 (Custom alphabet index).

        Returns:
            str: 编码后的数据 (Encoded data).
        """
        return self.crypto_utility.abogus_encode(data, alphabet_index)

    def generate_abogus(self, params: str, request: str = "") -> tuple:
        """
        生成 abogus 参数 (Generate the ABogus parameter).

        Args:
            params (str): 请求参数 (Request parameters).
            request (str): 请求方法，不明确则为空 (Request method, empty if unclear).

        Returns:
            tuple: params 生成的 abogus 参数 和 ua (ABogus parameter generated by params and ua).
        """
        ab_dir = {
            8: 3,  # 固定
            15: {
                "aid": self.aid,
                "pageId": self.pageId,
                "boe": False,
                "ddrt": 7,
                "paths": {
                    "include": [{} for _ in range(7)],
                    "exclude": [],
                },
                "track": {"mode": 0, "delay": 300, "paths": []},
                "dump": True,
                "rpU": "",
            },
            18: 44,
            19: [1, 0, 1, 5],
            66: 0,  # 固定
            69: 0,  # 固定
            70: 0,  # 固定
            71: 0,  # 固定
        }

        # 开始加密时间
        start_encryption = int(time.time() * 1000)

        array1 = self.crypto_utility.params_to_array(
            self.crypto_utility.params_to_array(params)
        )
        array2 = self.crypto_utility.params_to_array(
            self.crypto_utility.params_to_array(request)
        )
        array3 = self.crypto_utility.params_to_array(
            self.crypto_utility.base64_encode(
                StringProcessor.to_ord_str(
                    self.crypto_utility.rc4_encrypt(self.ua_key, self.user_agent)
                ),
                1,
            ),
            add_salt=False,
        )

        # 结束加密时间
        end_encryption = int(time.time() * 1000)

        # 插入加密开始时间
        ab_dir[20] = (start_encryption >> 24) & 255
        ab_dir[21] = (start_encryption >> 16) & 255
        ab_dir[22] = (start_encryption >> 8) & 255
        ab_dir[23] = start_encryption & 255
        ab_dir[24] = int(start_encryption / 256 / 256 / 256 / 256) >> 0
        ab_dir[25] = int(start_encryption / 256 / 256 / 256 / 256 / 256) >> 0

        # 插入请求头配置
        ab_dir[26] = (self.options[0] >> 24) & 255
        ab_dir[27] = (self.options[0] >> 16) & 255
        ab_dir[28] = (self.options[0] >> 8) & 255
        ab_dir[29] = self.options[0] & 255

        # 插入请求方法
        ab_dir[30] = int(self.options[1] / 256) & 255
        ab_dir[31] = (self.options[1] % 256) & 255
        ab_dir[32] = (self.options[1] >> 24) & 255
        ab_dir[33] = (self.options[1] >> 16) & 255

        # 插入请求头加密
        ab_dir[34] = (self.options[2] >> 24) & 255
        ab_dir[35] = (self.options[2] >> 16) & 255
        ab_dir[36] = (self.options[2] >> 8) & 255
        ab_dir[37] = self.options[2] & 255

        # 插入请求体加密
        ab_dir[38] = array1[21]
        ab_dir[39] = array1[22]
        # 插入body加密
        ab_dir[40] = array2[21]
        ab_dir[41] = array2[22]
        # 插入ua加密
        ab_dir[42] = array3[23]
        ab_dir[43] = array3[24]

        # 插入加密结束时间
        ab_dir[44] = (end_encryption >> 24) & 255
        ab_dir[45] = (end_encryption >> 16) & 255
        ab_dir[46] = (end_encryption >> 8) & 255
        ab_dir[47] = end_encryption & 255
        ab_dir[48] = ab_dir[8]
        ab_dir[49] = int(end_encryption / 256 / 256 / 256 / 256) >> 0
        ab_dir[50] = int(end_encryption / 256 / 256 / 256 / 256 / 256) >> 0

        # 插入固定值
        ab_dir[51] = (self.pageId >> 24) & 255
        ab_dir[52] = (self.pageId >> 16) & 255
        ab_dir[53] = (self.pageId >> 8) & 255
        ab_dir[54] = self.pageId & 255
        ab_dir[55] = self.pageId
        ab_dir[56] = self.aid
        ab_dir[57] = self.aid & 255
        ab_dir[58] = (self.aid >> 8) & 255
        ab_dir[59] = (self.aid >> 16) & 255
        ab_dir[60] = (self.aid >> 24) & 255

        # 插入浏览器指纹
        ab_dir[64] = len(self.browser_fp)
        ab_dir[65] = len(self.browser_fp)

        # 获取 ab_dir 中 sort_index 的值
        sorted_values = [ab_dir.get(i, 0) for i in self.sort_index]

        # 将浏览器指纹转换为 ASCII 码列表
        edge_fp_array = StringProcessor.to_char_array(self.browser_fp)

        # 将浏览器指纹长度的低 8 位作为异或值
        ab_xor = (len(self.browser_fp) & 255) >> 8 & 255

        # 进行异或计算
        for index in range(len(self.sort_index_2) - 1):
            if index == 0:
                ab_xor = ab_dir.get(self.sort_index_2[index], 0)
            ab_xor ^= ab_dir.get(self.sort_index_2[index + 1], 0)

        sorted_values.extend(edge_fp_array)
        sorted_values.append(ab_xor)

        abogus_bytes_str = (
            StringProcessor.generate_random_bytes()
            + self.crypto_utility.transform_bytes(sorted_values)
        )

        abogus = self.crypto_utility.abogus_encode(abogus_bytes_str, 0)
        params = "%s&a_bogus=%s" % (params, abogus)
        return (params, abogus, self.user_agent)

class CryptoUtility:
    """
    CryptoUtility 类用于提供加密和编码的工具方法，包括 SM3 哈希、添加盐值、Base64 编码和 RC4 加密等。

    类属性:
        salt (str): 加密盐值 (Encryption salt).
        base64_alphabet (List[str]): 自定义 Base64 字符表 (Custom Base64 alphabet).

    类方法:
        sm3_to_array(input_data: Union[str, List[int]]) -> List[int]:
            计算请求体的 SM3 哈希值，并将结果转换为整数数组。

        add_salt(param: str) -> str:
            为字符串参数添加盐值。

        process_param(param: Union[str, List[int]], add_salt: bool) -> Union[str, List[int]]:
            处理输入参数，根据需要添加盐值。

        params_to_array(param: Union[str, List[int]], add_salt: bool = True) -> List[int]:
            获取输入参数的哈希数组。

        transform_bytes(bytes_list: List[int]) -> str:
            对输入的字节列表进行加密/解密操作，返回处理后的字符串。

        base64_encode(input_string: str, selected_alphabet: int = 0) -> str:
            使用自定义字符表对输入字符串进行 Base64 编码。

        abogus_encode(abogus_bytes_str: str, selected_alphabet: int) -> str:
            对输入的字节字符串进行自定义 Base64 编码，并添加位移和填充。

        rc4_encrypt(key: bytes, plaintext: str) -> bytes:
            使用 RC4 算法加密数据。

    使用示例:
    ```python
        # 计算请求体的 SM3 哈希值
        sm3_hash = CryptoUtility.sm3_to_array("Hello, World!")
        print(sm3_hash)

        # 为字符串参数添加盐值
        salted_param = CryptoUtility.add_salt("Hello, World!")
        print(salted_param)

        # 获取输入参数的哈希数组
        hash_array = CryptoUtility.params_to_array("Hello, World!")
        print(hash_array)

        # 对输入的字节列表进行加密/解密操作
        encrypted_str = CryptoUtility.transform_bytes([72, 101, 108, 108, 111, 44, 32, 87, 111, 114, 108, 100, 33])
        print(encrypted_str)

        # 使用自定义字符表对输入字符串进行 Base64 编码
        base64_str = CryptoUtility.base64_encode("Hello, World!")
        print(base64_str)

        # 对输入的字节字符串进行自定义 Base64 编码，并添加位移和填充
        abogus_str = CryptoUtility.abogus_encode("Hello, World!", 0)
        print(abogus_str)

        # 使用 RC4 算法加密数据
        key = b"key"
        plaintext = "Hello, World!"
        ciphertext = CryptoUtility.rc4_encrypt(key, plaintext)
        print(ciphertext)
    ```
    """

    def __init__(self, salt: str, custom_base64_alphabet: List[str]):
        """
        初始化 CryptoUtility 类
        Initialize the CryptoUtility class.

        Args:
            salt (str): 加密盐值 (Encryption salt).
            custom_base64_alphabet (List[str]): 自定义 Base64 字符表 (Custom Base64 alphabet).
        """
        self.salt = salt
        self.base64_alphabet = custom_base64_alphabet

        # fmt: off
        self.big_array = [
            121, 243,  55, 234, 103,  36,  47, 228,  30, 231, 106,   6, 115,  95,  78, 101, 250, 207, 198,  50,
            139, 227, 220, 105,  97, 143,  34,  28, 194, 215,  18, 100, 159, 160,  43,   8, 169, 217, 180, 120,
            247,  45,  90,  11,  27, 197,  46,   3,  84,  72,   5,  68,  62,  56, 221,  75, 144,  79,  73, 161,
            178,  81,  64, 187, 134, 117, 186, 118,  16, 241, 130,  71,  89, 147, 122, 129,  65,  40,  88, 150,
            110, 219, 199, 255, 181, 254,  48,   4, 195, 248, 208,  32, 116, 167,  69, 201,  17, 124, 125, 104,
             96,  83,  80, 127, 236, 108, 154, 126, 204,  15,  20, 135, 112, 158,  13,   1, 188, 164, 210, 237,
            222,  98, 212,  77, 253,  42, 170, 202,  26,  22,  29, 182, 251,  10, 173, 152,  58, 138,  54, 141,
            185,  33, 157,  31, 252, 132, 233, 235, 102, 196, 191, 223, 240, 148,  39, 123,  92,  82, 128, 109,
             57,  24,  38, 113, 209, 245,   2, 119, 153, 229, 189, 214, 230, 174, 232,  63,  52, 205,  86, 140,
             66, 175, 111, 171, 246, 133, 238, 193,  99,  60,  74,  91, 225,  51,  76,  37, 145, 211, 166, 151,
            213, 206,   0, 200, 244, 176, 218,  44, 184, 172,  49, 216,  93, 168,  53,  21, 183,  41,  67,  85,
            224, 155, 226, 242,  87, 177, 146,  70, 190,  12, 162,  19, 137, 114,  25, 165, 163, 192,  23,  59,
              9,  94, 179, 107,  35,   7, 142, 131, 239, 203, 149, 136,  61, 249,  14, 156
        ]
        # fmt: on

    @staticmethod
    def sm3_to_array(input_data: Union[str, List[int]]) -> List[int]:
        """
        计算请求体的 SM3 哈希值，并将结果转换为整数数组 (Calculate the SM3 hash value of the request body and convert the result to an array of integers).

        Args:
            input_data (Union[str, List[int]]): 输入数据 (Input data).

        Returns:
            List[int]: 哈希值的整数数组 (Array of integers representing the hash value).
        """
        # 如果输入是字符串，则将其编码为字节数组
        if isinstance(input_data, str):
            input_data_bytes = input_data.encode("utf-8")
        else:
            input_data_bytes = bytes(input_data)  # 将 List[int] 转换为字节数组

        # 将字节数组转换为适合 sm3.sm3_hash 函数处理的列表格式
        hex_result = sm3.sm3_hash(func.bytes_to_list(input_data_bytes))

        # 将十六进制字符串结果转换为十进制整数列表
        return [int(hex_result[i : i + 2], 16) for i in range(0, len(hex_result), 2)]

    def add_salt(self, param: str) -> str:
        """
        为字符串参数添加盐值 (Add salt to the string parameter).

        Args:
            param (str): 输入字符串 (Input string).

        Returns:
            str: 添加盐值后的字符串 (String with added salt).
        """
        return param + self.salt

    def process_param(
        self, param: Union[str, List[int]], add_salt: bool
    ) -> Union[str, List[int]]:
        """
        处理输入参数，根据需要添加盐值 (Process input parameter and add salt if needed).

        Args:
            param (Union[str, List[int]]): 输入参数 (Input parameter).
            add_salt (bool): 是否添加盐值 (Whether to add salt).

        Returns:
            Union[str, List[int]]: 处理后的参数 (Processed parameter).
        """
        if isinstance(param, str) and add_salt:
            param = self.add_salt(param)
        return param

    def params_to_array(
        self, param: Union[str, List[int]], add_salt: bool = True
    ) -> List[int]:
        """
        获取输入参数的哈希数组 (Get the hash array of the input parameter).

        Args:
            param (Union[str, List[int]]): 输入参数 (Input parameter).
            add_salt (bool): 是否添加盐值 (Whether to add salt).

        Returns:
            List[int]: 哈希数组 (Hash array).
        """
        processed_param = self.process_param(param, add_salt)
        return self.sm3_to_array(processed_param)

    def transform_bytes(self, bytes_list: List[int]) -> str:
        """
        对输入的字节列表进行加密/解密操作，返回处理后的字符串 (Encrypt/decrypt the input byte list and return the processed string).

        Args:
            bytes_list (List[int]): 输入的字节列表 (Input byte list).

        Returns:
            str: 处理后的字符串 (Processed string).
        """
        # 将字节列表转换为字符字符串
        bytes_str = StringProcessor.to_char_str(bytes_list)
        result_str = []
        index_b = self.big_array[1]
        initial_value = 0

        for index, char in enumerate(bytes_str):
            if index == 0:
                initial_value = self.big_array[index_b]
                sum_initial = index_b + initial_value

                self.big_array[1] = initial_value
                self.big_array[index_b] = index_b
            else:
                sum_initial = initial_value + value_e

            char_value = ord(char)
            sum_initial %= len(self.big_array)
            value_f = self.big_array[sum_initial]
            encrypted_char = char_value ^ value_f
            result_str.append(chr(encrypted_char))

            # 交换数组元素
            value_e = self.big_array[(index + 2) % len(self.big_array)]
            sum_initial = (index_b + value_e) % len(self.big_array)
            initial_value = self.big_array[sum_initial]
            self.big_array[sum_initial] = self.big_array[
                (index + 2) % len(self.big_array)
            ]
            self.big_array[(index + 2) % len(self.big_array)] = initial_value
            index_b = sum_initial

        return "".join(result_str)

    def base64_encode(self, input_string: str, selected_alphabet: int = 0) -> str:
        """
        使用自定义字符表对输入字符串进行 Base64 编码 (Encode the input string using a custom Base64 alphabet).

        Args:
            input_string (str): 输入字符串 (Input string).
            selected_alphabet (int): 选择的自定义 Base64 字符表索引 (Selected custom Base64 alphabet index).

        Returns:
            str: 编码后的字符串 (Encoded string).
        """

        # 将输入字符串转换为ASCII码的二进制形式
        binary_string = "".join(["{:08b}".format(ord(char)) for char in input_string])

        # 补全二进制字符串使其长度为6的倍数
        padding_length = (6 - len(binary_string) % 6) % 6
        binary_string += "0" * padding_length

        # 将二进制字符串分割为6位一组
        base64_indices = [
            int(binary_string[i : i + 6], 2) for i in range(0, len(binary_string), 6)
        ]

        # 根据自定义字符表生成输出字符串
        output_string = "".join(
            [self.base64_alphabet[selected_alphabet][index] for index in base64_indices]
        )

        # 添加等号填充，使符合 Base64 编码规范
        output_string += "=" * (padding_length // 2)

        return output_string

    def abogus_encode(self, abogus_bytes_str: str, selected_alphabet: int) -> str:
        """
        对输入的字节字符串进行自定义 Base64 编码，并添加位移和填充 (Encode the input byte string using a custom Base64 alphabet, and add shifts and padding).

        Args:
            abogus_bytes_str (str): 输入的字节字符串 (Input byte string).
            selected_alphabet (int): 选择的自定义 Base64 字符表索引 (Selected custom Base64 alphabet index).

        Returns:
            str: 编码后的字符串 (Encoded string).
        """
        abogus = []

        for i in range(0, len(abogus_bytes_str), 3):
            if i + 2 < len(abogus_bytes_str):
                n = (
                    (ord(abogus_bytes_str[i]) << 16)
                    | (ord(abogus_bytes_str[i + 1]) << 8)
                    | ord(abogus_bytes_str[i + 2])
                )
            elif i + 1 < len(abogus_bytes_str):
                n = (ord(abogus_bytes_str[i]) << 16) | (
                    ord(abogus_bytes_str[i + 1]) << 8
                )
            else:
                n = ord(abogus_bytes_str[i]) << 16

            for j, k in zip(range(18, -1, -6), (0xFC0000, 0x03F000, 0x0FC0, 0x3F)):
                if j == 6 and i + 1 >= len(abogus_bytes_str):
                    break
                if j == 0 and i + 2 >= len(abogus_bytes_str):
                    break
                abogus.append(self.base64_alphabet[selected_alphabet][(n & k) >> j])

        abogus.append("=" * ((4 - len(abogus) % 4) % 4))
        return "".join(abogus)

    @staticmethod
    def rc4_encrypt(key: bytes, plaintext: str) -> bytes:
        """
        使用 RC4 算法加密数据 (Encrypt data using the RC4 algorithm).

        Args:
            key (bytes): 加密密钥 (Encryption key).
            plaintext (str): 明文数据 (Plaintext data).

        Returns:
            bytes: 加密后的数据 (Encrypted data).
        """
        S = list(range(256))
        j = 0
        for i in range(256):
            j = (j + S[i] + key[i % len(key)]) % 256
            S[i], S[j] = S[j], S[i]

        i = j = 0
        ciphertext = []
        for char in plaintext:
            i = (i + 1) % 256
            j = (j + S[i]) % 256
            S[i], S[j] = S[j], S[i]
            K = S[(S[i] + S[j]) % 256]
            ciphertext.append(ord(char) ^ K)

        return bytes(ciphertext)

class StringProcessor:
    """
    StringProcessor 类用于计算ABogus算法中所需的字符串处理方法。
    包括字符串和 ASCII 码之间的转换、无符号右移运算等。

    类方法:

        to_ord_str(s: str) -> str:
            将字符串转换为 ASCII 码字符串。

        to_ord_array(s: str) -> List[int]:
            将字符串转换为 ASCII 码列表。

        to_char_str(s: str) -> str:
            将 ASCII 码列表转换为字符串。

        to_char_array(s: str) -> List[int]:
            将字符串转换为 ASCII 码列表。

        js_shift_right(val: int, n: int) -> int:
            实现 JavaScript 中的无符号右移运算。

        generate_random_bytes(length: int = 3) -> str:
            生成一组伪随机字节字符串，用于混淆数据。

    使用示例:
    ```python
        # 将字符串转换为 ASCII 码字符串
        ord_str = StringProcessor.to_ord_str("Hello, World!")
        print(ord_str)

        # 将字符串转换为 ASCII 码列表
        ord_array = StringProcessor.to_ord_array("Hello, World!")
        print(ord_array)

        # 将 ASCII 码列表转换为字符串
        char_str = StringProcessor.to_char_str(ord_array)
        print(char_str)

        # 将字符串转换为 ASCII 码列表
        char_array = StringProcessor.to_char_array("Hello, World!")
        print(char_array)

        # 实现 JavaScript 中的无符号右移运算
        shifted_val = StringProcessor.js_shift_right(10, 2)
        print(shifted_val)

        # 生成一组伪随机字节字符串
        random_bytes = StringProcessor.generate_random_bytes(3)
        print(random_bytes)
    ```
    """

    @staticmethod
    def to_ord_str(s: str) -> str:
        """
        将字符串转换为 ASCII 码字符串 (Convert a string to an ASCII code string).

        Args:
            s (str): 输入字符串 (Input string).

        Returns:
            str: 转换后的 ASCII 码字符串 (Converted ASCII code string).
        """
        return "".join([chr(i) for i in s])

    @staticmethod
    def to_ord_array(s: str) -> List[int]:
        """
        将字符串转换为 ASCII 码列表 (Convert a string to a list of ASCII codes).

        Args:
            s (str): 输入字符串 (Input string).

        Returns:
            List[int]: 转换后的 ASCII 码列表 (Converted list of ASCII codes).
        """
        return [ord(char) for char in s]

    @staticmethod
    def to_char_str(s: str) -> str:
        """
        将 ASCII 码列表转换为字符串 (Convert a list of ASCII codes to a string).

        Args:
            s (str): ASCII 码列表 (List of ASCII codes).

        Returns:
            str: 转换后的字符串 (Converted string).
        """
        return "".join([chr(i) for i in s])

    @staticmethod
    def to_char_array(s: str) -> List[int]:
        """
        将字符串转换为 ASCII 码列表 (Convert a string to a list of ASCII codes).

        Args:
            s (str): 输入字符串 (Input string).

        Returns:
            List[int]: 转换后的 ASCII 码列表 (Converted list of ASCII codes).
        """
        return [ord(char) for char in s]

    @staticmethod
    def js_shift_right(val: int, n: int) -> int:
        """
        实现 JavaScript 中的无符号右移运算 (Implement the unsigned right shift operation in JavaScript).

        Args:
            val (int): 输入值 (Input value).
            n (int): 右移位数 (Number of bits to shift right).

        Returns:
            int: 右移后的值 (Value after right shift).
        """
        return (val % 0x100000000) >> n

    @staticmethod
    def generate_random_bytes(length: int = 3) -> str:
        """
        生成一组伪随机字节字符串，用于混淆数据 (Generate a pseudo-random byte string to obfuscate the data).

        Args:
            length (int): 生成的字节序列长度 (Length of the byte sequence to generate).

        Returns:
            str: 生成的伪随机字节字符串 (Generated pseudo-random byte string).
        """

        def generate_byte_sequence() -> List[str]:
            _rd = int(random.random() * 10000)
            return [
                chr(((_rd & 255) & 170) | 1),
                chr(((_rd & 255) & 85) | 2),
                chr((StringProcessor.js_shift_right(_rd, 8) & 170) | 5),
                chr((StringProcessor.js_shift_right(_rd, 8) & 85) | 40),
            ]

        result = []
        for _ in range(length):
            result.extend(generate_byte_sequence())

        return "".join(result)