# 企业数据采集与验证系统

这个项目提供了一套完整的解决方案，用于从"企知道"网站爬取企业数据，存储到MySQL数据库，导出为JSON格式，并进行数据验证。系统包含四个核心脚本，各司其职，协同工作。

## 系统架构

```mermaid
graph LR
    A[爬虫守护进程] --> B[主爬虫程序]
    B --> C[(MySQL数据库)]
    C --> D[数据导出工具]
    D --> E[JSON数据文件]
    E --> F[数据验证工具]
```

## 脚本说明

### 1. `daemon_qzd_new_mysql.py` - 爬虫守护进程

**功能**：
- 监控主爬虫程序的运行状态
- 自动重启崩溃的爬虫程序
- 实现指数退避策略防止频繁重启
- 记录运行日志

**主要特性**：
- 最大重启次数限制（默认10次）
- 崩溃检测窗口（默认5分钟）
- 连续崩溃保护机制
- 详细的日志记录

**使用方法**：
```bash
python daemon_qzd_new_mysql.py
```

### 2. `qzd_new_mysql.py` - 主爬虫程序

**功能**：
- 从"企知道"网站爬取企业数据
- 解析企业详细信息
- 将数据存储到MySQL数据库
- 实现UUID生成和唯一索引
- 支持指数退避重试机制

**爬取字段包括**：
- 企业名称（挂牌名和注册名）
- 统一社会信用代码
- 注册地址和经营地址
- 注册资本和实缴资本
- 法定代表人
- 成立日期
- 行业分类
- 员工规模
- 数据置信度和企业活跃度评分

**使用方法**：
```bash
python qzd_new_mysql.py
```

### 3. `export_enterprises.py` - 数据导出工具

**功能**：
- 从MySQL数据库导出企业数据
- 转换为JSON格式
- 处理特殊数据类型（日期、时间、Decimal等）
- 保存为UTF-8编码的JSON文件

**使用方法**：
```bash
python export_enterprises.py
```

### 4. `validate_enterprise_data.py` - 数据验证工具

**功能**：
- 验证JSON数据文件是否符合规范
- 检查字段完整性、类型和格式
- 检测非法字符（控制字符、私有区字符等）
- 验证数据逻辑关系（如实缴资本≤注册资本）
- 生成详细的验证报告

**验证内容**：
1. 文件编码和JSON格式验证
2. 必需字段存在性检查
3. 字段类型验证
4. 特殊格式验证（UUID、统一信用代码等）
5. 日期/时间格式验证
6. 数值范围验证
7. 资本逻辑验证
8. 非法字符检测

**使用方法**：
```bash
python validate_enterprise_data.py
```

## 系统依赖

### Python库依赖
- requests
- lxml
- mysql-connector-python
- pymysql
- logging
- uuid
- datetime
- re
- json
- decimal

### 数据库配置
所有数据库相关脚本使用以下配置：
```python
DB_CONFIG = {
    'user': 'root',
    'password': 'zq828079',
    'host': '192.168.10.70',
    'database': 'com_data',
    'charset': 'utf8mb4'
}
```

## 使用流程

1. **启动爬虫**：
   ```bash
   python daemon_qzd_new_mysql.py
   ```

2. **监控爬虫状态**：
   查看`daemon_qzd.log`和`qzd_new_mysql.log`了解运行情况

3. **导出数据**（爬取完成后）：
   ```bash
   python export_enterprises.py
   ```

4. **验证数据**：
   ```bash
   python validate_enterprise_data.py
   ```

## 日志系统

所有脚本都配置了详细的日志记录：
- 文件日志：保存到当前目录的日志文件中
- 控制台日志：实时显示运行状态
- 日志级别：INFO及以上（错误信息会同时输出到控制台）

## 最佳实践

1. **定期运行验证**：在数据导出后立即运行验证脚本，确保数据质量
2. **监控守护进程**：确保爬虫持续运行，及时处理异常
3. **数据库维护**：定期优化数据库表结构，添加必要索引
4. **更新爬虫策略**：根据网站变化调整解析逻辑

## 注意事项

1. 爬虫脚本中的Cookie信息需要定期更新
2. 验证脚本会创建`validation_logs`目录存储历史日志
3. 数据导出路径可在`export_enterprises.py`中配置
4. 非法字符检测包括控制字符、删除字符和Unicode私有区字符

## 贡献指南

欢迎提交Pull Request改进项目：
1. 修复已知问题
2. 优化爬虫解析逻辑
3. 增强数据验证规则
4. 改进错误处理和日志记录
5. 添加新功能

请确保所有更改都经过充分测试，并更新相应的文档。