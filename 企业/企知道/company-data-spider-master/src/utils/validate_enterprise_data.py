import json
import re
import logging
from datetime import datetime
import os


# ======================== 日志设置模块 ========================
def setup_logger():
    """
    配置并返回日志记录器
    返回:
        logger: 配置好的日志记录器对象
        log_filename: 生成的日志文件名
    """
    # 创建日志目录
    log_dir = "validation_logs"
    os.makedirs(log_dir, exist_ok=True)

    # 生成带时间戳的日志文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = os.path.join(log_dir, f"validation_{timestamp}.log")

    # 创建日志记录器
    logger = logging.getLogger("EnterpriseDataValidator")
    logger.setLevel(logging.INFO)

    # 文件处理器配置（记录所有信息）
    file_handler = logging.FileHandler(log_filename, encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_formatter)

    # 控制台处理器配置（只记录错误及以上）
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.ERROR)
    console_formatter = logging.Formatter('%(levelname)s - %(message)s')
    console_handler.setFormatter(console_formatter)

    # 添加处理器到日志记录器
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)

    return logger, log_filename


# ======================== 非法字符检测模块 ========================
def contains_illegal_characters(value):
    """
    检测字符串中是否包含非法字符
    参数:
        value: 要检测的字符串
    返回:
        None: 如果没有非法字符
        (位置, 字符十六进制): 如果发现非法字符
    """
    # 定义非法字符范围
    ILLEGAL_RANGES = [
        (0x0000, 0x001F),  # 控制字符 (C0)
        (0x007F, 0x009F),  # 删除字符和控制字符 (C1)
        (0xE000, 0xF8FF),  # Unicode私有区
        (0xF0000, 0xFFFFF),  # 补充私有区
        (0x100000, 0x10FFFF)  # 补充私有区
    ]

    # 允许的特殊字符
    ALLOWED_CHARS = {9, 10}  # 制表符和换行符

    for i, char in enumerate(value):
        code_point = ord(char)

        # 跳过允许的字符
        if code_point in ALLOWED_CHARS:
            continue

        # 检查是否在非法范围内
        for start, end in ILLEGAL_RANGES:
            if start <= code_point <= end:
                return i, f"U+{code_point:04X}"

        # 检查无效的Unicode代理对
        if 0xD800 <= code_point <= 0xDFFF:
            # 如果是高位代理，检查下一个字符是否构成有效代理对
            if 0xD800 <= code_point <= 0xDBFF and i + 1 < len(value):
                next_cp = ord(value[i + 1])
                if 0xDC00 <= next_cp <= 0xDFFF:
                    continue  # 有效的代理对，跳过

            # 无效的代理对
            return i, f"U+{code_point:04X}"

    return None


# ======================== 字段验证模块 ========================
def validate_required_fields(enterprise, required_fields):
    """
    验证必需字段是否存在且非空
    参数:
        enterprise: 企业数据字典
        required_fields: 必需字段定义
    返回:
        错误消息列表
    """
    errors = []
    for field, field_type in required_fields.items():
        # 检查字段是否存在
        if field not in enterprise:
            errors.append(f"缺少必需字段 '{field}'")
            continue

        value = enterprise[field]

        # 检查字段值是否为空
        if value is None:
            errors.append(f"字段 '{field}' 不能为空")
            continue

        # 检查字段类型
        if not isinstance(value, field_type):
            # 处理类型可能是元组的情况
            expected_types = field_type if isinstance(field_type, tuple) else (field_type,)

            if not any(isinstance(value, t) for t in expected_types):
                actual_type = type(value).__name__
                expected_names = [t.__name__ for t in expected_types]
                errors.append(
                    f"字段 '{field}' 类型错误, 应为 {', '.join(expected_names)}, 实际为 {actual_type}"
                )

    return errors


def validate_id_field(id_value):
    """
    验证ID字段格式
    参数:
        id_value: ID字段值
    返回:
        错误消息列表
    """
    errors = []
    uuid_pattern = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

    if id_value is None:
        errors.append("ID 不能为空")
    elif not uuid_pattern.match(id_value):
        errors.append(f"ID 格式无效 ({id_value})")

    return errors


def validate_credit_code(credit_code):
    """
    验证统一社会信用代码格式
    参数:
        credit_code: 统一社会信用代码值
    返回:
        错误消息列表
    """
    errors = []
    uscc_pattern = re.compile(r"^[0-9A-Z]{18}$")

    if credit_code is None:
        errors.append("统一社会信用代码不能为空")
    elif not uscc_pattern.match(credit_code):
        errors.append(f"统一社会信用代码格式无效 ({credit_code})")

    return errors


def validate_date_field(date_value, field_name):
    """
    验证日期字段格式
    参数:
        date_value: 日期值
        field_name: 字段名称
    返回:
        错误消息列表
    """
    errors = []
    date_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}$")

    if date_value is None:
        errors.append(f"{field_name} 不能为空")
    elif not date_pattern.match(date_value):
        errors.append(f"{field_name} 格式无效 ({date_value})")
    else:
        try:
            datetime.strptime(date_value, "%Y-%m-%d")
        except ValueError:
            errors.append(f"{field_name} 值无效 ({date_value})")

    return errors


def validate_datetime_field(dt_value, field_name):
    """
    验证日期时间字段格式
    参数:
        dt_value: 日期时间值
        field_name: 字段名称
    返回:
        错误消息列表
    """
    errors = []
    datetime_pattern = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")

    if dt_value is None:
        errors.append(f"{field_name} 不能为空")
    elif not datetime_pattern.match(dt_value):
        errors.append(f"{field_name} 格式无效 ({dt_value})")
    else:
        try:
            datetime.fromisoformat(dt_value)
        except ValueError:
            errors.append(f"{field_name} 值无效 ({dt_value})")

    return errors


def validate_flag_field(value, field_name, valid_values=(0, 1)):
    """
    验证标志字段（如 is_chain_brand）
    参数:value: 字段值，field_name: 字段名称，valid_values: 允许的值
    返回:错误消息列表
    """
    errors = []
    if value is None:
        errors.append(f"{field_name} 不能为空")
    elif value not in valid_values:
        errors.append(f"{field_name} 值无效 ({value}), 应为 {valid_values}")

    return errors


def validate_score_field(value, field_name, min_value=0.0, max_value=1.0):
    """
    验证评分字段（如 data_confidence_score）
    参数:value: 字段值，field_name: 字段名称，min_value: 最小值，max_value: 最大值
    返回:错误消息列表
    """
    errors = []
    if value is None:
        errors.append(f"{field_name} 不能为空")
    elif not (min_value <= value <= max_value):
        errors.append(f"{field_name} 值越界 ({value}), 应在 {min_value}-{max_value} 之间")

    return errors


def validate_capital_fields(registered_cap, paid_cap):
    """
    验证注册资本和实缴资本逻辑
    参数:registered_cap: 注册资本，paid_cap: 实缴资本
    返回:错误消息列表
    """
    errors = []

    # 空值检查已在通用验证中处理
    if registered_cap is not None and paid_cap is not None:
        if paid_cap > registered_cap:
            errors.append(f"实缴资本({paid_cap})大于注册资本({registered_cap})")

    return errors


def validate_string_fields(enterprise, fields_to_check):
    """
    验证字符串字段中的非法字符
    参数:enterprise: 企业数据字典fields_to_check: 需要检查的字段列表
    返回:错误消息列表
    """
    errors = []

    for field in fields_to_check:
        if field in enterprise and isinstance(enterprise[field], str):
            value = enterprise[field]
            if value:  # 非空字符串才检查
                result = contains_illegal_characters(value)
                if result:
                    pos, char_hex = result
                    # 截取包含非法字符的上下文
                    start = max(0, pos - 5)
                    end = min(len(value), pos + 5)
                    context = value[start:end].replace('\n', '\\n').replace('\t', '\\t')
                    errors.append(
                        f"字段 '{field}' 包含非法字符: 位置 {pos} (字符: {char_hex}) "
                        f"上下文: ...{context}..."
                    )

    return errors

# ======================== 主验证函数 ========================
def validate_enterprise_data(file_path):
    """
    验证企业数据的主函数
    参数:file_path: 企业数据JSON文件路径
    """
    # 1. 初始化日志系统
    logger, log_filename = setup_logger()
    start_time = datetime.now()
    logger.info(f"🏁 开始验证企业数据文件: {file_path}")
    logger.info(f"开始时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")

    # 2. 加载并验证文件
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        logger.info("✓ 文件编码验证通过 (UTF-8)")
        logger.info(f"📊 文件包含 {len(data)} 条企业记录")
    except UnicodeDecodeError:
        logger.error("✗ 文件编码验证失败: 文件编码不是UTF-8")
        return
    except json.JSONDecodeError as e:
        logger.error(f"✗ JSON格式错误: {e}")
        return
    except Exception as e:
        logger.error(f"✗ 文件读取异常: {str(e)}")
        return

    # 3. 定义必需字段和验证规则
    REQUIRED_FIELDS = {
        "id": str,
        "enterprise_name_clue": str,
        "enterprise_name_gongshang": str,
        "unified_social_credit_code": str,
        "business_license_address": str,
        "business_status_gongshang": str,
        "employee_scale": str,
        "legal_representative_name": str,
        "registered_capital_w": (int, float),
        "paid_in_capital_w": (int, float),
        "industry_national_std_4": str,
        "establishment_date": str,
        "is_chain_brand": int,
        "data_confidence_score": (int, float),
        "enterprise_activity_score": (int, float),
        "created_at": str,
        "updated_at": str
    }

    # 需要检查非法字符的字段列表
    STRING_FIELDS_TO_CHECK = [
        "enterprise_name_clue",
        "enterprise_name_gongshang",
        "business_license_address",
        "business_status_gongshang",
        "employee_scale",
        "legal_representative_name",
        "industry_national_std_4"
    ]

    # 4. 验证每条企业记录
    errors_count = 0
    error_records = 0  # 有错误的记录数

    for i, enterprise in enumerate(data):
        record_errors = []
        enterprise_name = enterprise.get("enterprise_name_gongshang", "未知企业")
        uscc = enterprise.get("unified_social_credit_code", "未知信用代码")

        # 4.1 验证必需字段
        record_errors.extend(validate_required_fields(enterprise, REQUIRED_FIELDS))

        # 4.2 验证特殊字段格式
        if "id" in enterprise:
            record_errors.extend(validate_id_field(enterprise["id"]))

        if "unified_social_credit_code" in enterprise:
            record_errors.extend(validate_credit_code(enterprise["unified_social_credit_code"]))

        if "establishment_date" in enterprise:
            record_errors.extend(validate_date_field(enterprise["establishment_date"], "成立日期"))

        # 4.3 验证时间字段
        for time_field in ["created_at", "updated_at"]:
            if time_field in enterprise:
                record_errors.extend(validate_datetime_field(enterprise[time_field], time_field))

        # 4.4 验证标志字段
        if "is_chain_brand" in enterprise:
            record_errors.extend(validate_flag_field(enterprise["is_chain_brand"], "is_chain_brand"))

        # 4.5 验证评分字段
        for score_field in ["data_confidence_score", "enterprise_activity_score"]:
            if score_field in enterprise:
                record_errors.extend(validate_score_field(enterprise[score_field], score_field))

        # 4.6 验证注册资本逻辑
        if "registered_capital_w" in enterprise and "paid_in_capital_w" in enterprise:
            record_errors.extend(validate_capital_fields(
                enterprise["registered_capital_w"],
                enterprise["paid_in_capital_w"]
            ))

        # 4.7 验证字符串字段中的非法字符
        record_errors.extend(validate_string_fields(enterprise, STRING_FIELDS_TO_CHECK))

        # 4.8 记录当前企业的错误
        if record_errors:
            errors_count += len(record_errors)
            error_records += 1
            logger.error(f"🚨 记录 #{i} 验证失败: {enterprise_name} (统一信用代码: {uscc})")
            for error in record_errors:
                logger.error(f"   - {error}")

    # 5. 输出验证总结报告
    end_time = datetime.now()
    duration = end_time - start_time
    total_records = len(data)

    logger.info(f"⏱️ 验证结束时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"⏱️ 总耗时: {duration.total_seconds():.2f} 秒")

    if errors_count == 0:
        logger.info("✅ 所有记录验证通过！")
        logger.info(f"验证记录总数: {total_records}")
    else:
        error_rate = (error_records / total_records) * 100 if total_records > 0 else 0
        logger.error(f"❌ 验证完成，发现 {errors_count} 个错误，涉及 {error_records} 条记录")
        logger.error(f"❌ 错误率: {error_rate:.2f}%")

    logger.info(f"📝 详细日志已保存至: {log_filename}")
    print(f"\n验证完成! 总计错误数: {errors_count}, 涉及记录数: {error_records}")
    print(f"详细日志请查看: {log_filename}")


# ======================== 主入口 ========================
if __name__ == "__main__":
    validate_enterprise_data("../data/enterprises_data.json")