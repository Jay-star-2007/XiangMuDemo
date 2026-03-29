from sqlalchemy import create_engine
from sqlalchemy.orm import Session
import pandas as pd
import logging
import re

from core.config import settings
from db.repositories import CalendarRepository, IndexRepository, OptionRepository, ProductRepository

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def get_connection_string(db_name=None):
    """构建数据库连接字符串"""
    _db_name = db_name or settings.db_name
    return f"mysql+pymysql://{settings.db_user}:{settings.db_pass}@{settings.db_host}:{settings.db_port}/{_db_name}"

def get_db_engine(db_name=None):
    """创建并返回 SQLAlchemy 引擎"""
    return create_engine(get_connection_string(db_name))

def get_product_info(engine, product_name):
    """
    部分一：获取产品基本信息
    
    逻辑更新：
    1. 根据中文名 product_name 查找 product_account_name (ID)
    2. 查询 product_netvalue_custodian 获取最晚 tradingday
    3. 查询 product_element 获取 fund_name 和其他信息
    """
    try:
        with Session(engine) as session:
            repo = ProductRepository(session)
            info = repo.get_product_info_data(product_name)
            if not info:
                logger.warning(f"未找到产品 '{product_name}' 对应的 ID")
                return {}

            product_id = info.product_id
            latest_date = info.latest_date

            latest_date_cn = ""
            if latest_date:
                latest_date_cn = f"{latest_date.year}年{latest_date.month}月{latest_date.day}日"

            est_date = info.establishment_date

            establishment_date_cn = ""
            if est_date:
                establishment_date_cn = f"{est_date.year}年{est_date.month}月{est_date.day}日"
            element_info = info.element_info
            fund_name = info.fund_name
            latest_asset = info.latest_asset
            latest_net_value = info.latest_net_value
            cum_net_value = info.cum_net_value

        return {
            "product_name": product_name, # 中文名
            "product_id": product_id,
            "latest_date": latest_date.strftime('%Y-%m-%d') if latest_date else "",
            "latest_date_cn": latest_date_cn, # 新增：中文格式日期
            "establishment_date_cn": establishment_date_cn, # 新增：成立时间
            "fund_name": fund_name, # 新增：基金全名
            "element_info": element_info, # 新增：完整 element 信息
            "latest_net_value": latest_net_value,
            "latest_asset": latest_asset,
            "cum_net_value": cum_net_value
        }

    except Exception as e:
        logger.error(f"获取产品信息失败: {e}")
        return {}

def load_product_data(engine, product_name):
    """
    获取并处理产品数据 
    接收参数：
    - engine: SQLAlchemy 数据库引擎
    - product_name: 产品名称 (e.g., '橡木一号')
    返回: DataFrame (包含处理后的净值序列)
    返回的 DataFrame 包含以下列：
    - tradingday: 交易日日期 (datetime)
    - net_asset: 净值资产 (float)
    - new_net_value: 计算后的新净值值 (float)
    - net_asset: 净值资产 (float)
    - ret: 日收益率 (float)
    """
    try:
        logger.info(f"正在查询产品 '{product_name}' 的数据...")

        with Session(engine) as session:
            repo = ProductRepository(session)
            rows = repo.get_product_rows(product_name)

        df = pd.DataFrame(
            rows,
            columns=['tradingday', 'product_account_name_cn', 'net_asset', 'net_value', 'cum_net_value']
        )
            
        if df.empty:
            logger.warning(f"未找到产品 '{product_name}' 的数据。")
            return pd.DataFrame()

        # 时间转换格式化
        df['tradingday'] = pd.to_datetime(df['tradingday'])
        
        # 计算起始日逻辑，默认从第一个非1.0的前一个交易日开始，即最后一个连续net_value为1.0的交易日
        start_index = 0
        found_start = False
        
        for i in range(len(df)):
            net_val = df.iloc[i]['net_value']
            # 找到第一个非1.0的交易日
            if abs(net_val - 1.0) > 1e-6:
                # 取非1.0值的前一个交易日
                start_index = max(0, i - 1)
                found_start = True
                break
        # 如果所有值都是1.0，取最后一个交易日
        if not found_start:
            start_index = len(df) - 1

        # 过滤数据
        # 从起始日开始取所有数据切片、深拷贝、重置索引
        # drop = True 表示不保留旧索引，直接从 0 开始编号
        # 不加 drop=True 会保留旧索引
        filtered_df = df.iloc[start_index:].copy().reset_index(drop=True)
        
        # 计算逻辑：
        # 1. 从起始日开始，每个交易日的 new_net_value 初始值为 1.0
        # 2. 计算 ret：current_net_value / (prev_net_value - second_diff) - 1
        # 3. 更新 new_net_value：prev_new_net_value * (1 + ret)
        output_data = []
        prev_net_value = 1.0
        prev_first_diff = 0.0
        prev_new_net_value = 1.0
        
        for i, row in filtered_df.iterrows():
            current_net_value = row['net_value']
            current_cum_net_value = row['cum_net_value']
            
            if i == 0:
                new_net_value = 1.0
                prev_net_value = current_net_value
                prev_first_diff = current_cum_net_value - current_net_value
                ret = 0.0
            else:
                first_diff = current_cum_net_value - current_net_value
                second_diff = first_diff - prev_first_diff
                
                if (prev_net_value - second_diff) != 0:
                    ret = current_net_value / (prev_net_value - second_diff) - 1
                # 处理分母为0的情况
                else:
                    ret = 0.0
                
                new_net_value = prev_new_net_value * (1 + ret)
                
                prev_net_value = current_net_value
                prev_first_diff = first_diff
                prev_new_net_value = new_net_value

            output_data.append({
                'tradingday': row['tradingday'],
                'new_net_value': new_net_value,
                'net_asset': row['net_asset'],
                'cum_net_value': row['cum_net_value'], # 保留原始累计净值
                'net_value': row['net_value'],         # 保留原始单位净值
                'ret': ret
            })  
            
        return pd.DataFrame(output_data)

    except Exception as e:
        logger.error(f"加载产品数据失败: {e}")
        return pd.DataFrame()

def load_index_data(engine, stock_id, start_date):
    """
    获取并处理指数数据
    接收参数：
    - engine: SQLAlchemy 数据库引擎
    - stock_id: 指数股票ID (e.g., '000905')
    - start_date: 开始日期 (str, e.g., '2023-01-01')
    返回: DataFrame (包含处理后的指数净值序列)
    返回的 DataFrame 包含以下列：
    - tradingday: 交易日日期 (datetime)
    - net_value: 归一化后的stock净值 (float)
    - ret: 日收益率 (float)
    """
    try:
        if not stock_id:
            return pd.DataFrame()
            
        logger.info(f"正在查询指数数据 {stock_id}...")

        with Session(engine) as session:
            repo = IndexRepository(session)
            rows = repo.get_index_rows(stock_id, start_date)

        df = pd.DataFrame(rows, columns=['tradingday', 'stock_id', 'closeprice', 'ret'])
            
        if df.empty:
            return pd.DataFrame()
            
        df['tradingday'] = pd.to_datetime(df['tradingday'])
        
        # 归一化处理
        base_price = df.iloc[0]['closeprice']
        
        output_data = []
        for _, row in df.iterrows():
            # 计算股票的归一化净值
            net_value = row['closeprice'] / base_price
            output_data.append({
                'tradingday': row['tradingday'],
                'net_value': round(net_value, 4),# 保留4位小数
                'ret': row['ret']
            })
            
        return pd.DataFrame(output_data)

    except Exception as e:
        logger.error(f"加载指数数据失败: {e}")
        return pd.DataFrame()

def get_calendar_data(engine, start_date, end_date):
    """
    获取日历数据 
    接收参数：
    - engine: SQLAlchemy 数据库引擎
    - start_date: 开始日期 (str, e.g., '2023-01-01')
    - end_date: 结束日期 (str, e.g., '2023-12-31')
    返回: DataFrame (包含处理后的日历数据)
    返回的 DataFrame 包含以下列：
    - calendarday: 日历日期 (datetime)
    - ifweekend: 是否为周末 (bool)
    - ifyearend: 是否为年尾 (bool)
    - ifmonthend: 是否为月尾 (bool)
    """
    try:
        with Session(engine) as session:
            repo = CalendarRepository(session)
            rows = repo.get_calendar_rows(start_date, end_date)

        df = pd.DataFrame(rows, columns=['calendarday', 'ifweekend', 'ifyearend', 'ifmonthend'])
        
        df['calendarday'] = pd.to_datetime(df['calendarday'])
        return df
    except Exception as e:
        logger.error(f"获取日历数据时发生错误: {e}")
        return pd.DataFrame()

def get_product_options(engine):
    """
    从 product_netvalue_custodian 表获取所有产品选项
    返回: List[Dict]
    """
    try:
        with Session(engine) as session:
            repo = OptionRepository(session)
            result = repo.get_product_options_rows()
            
        options = []
        for row in result:
            if row[0] and row[1]:
                options.append({
                    "value": row[1],  # product_account_name_cn (保持不变，兼容现有后端逻辑)
                    "label": row[1],  # product_account_name_cn (显示用)
                    "product_account_name": row[0] # product_account_name (ID，预留用于未来关联)
                })
        
        # 按前缀和数字排序
        def sort_key(item):
            name = item['product_account_name']
            # 尝试匹配 "前缀+数字" 的模式
            match = re.match(r'^(.*?)(\d+)$', name)
            if match:
                prefix = match.group(1)
                num = int(match.group(2))
                return (prefix, num)
            return (name, 0)
            
        options.sort(key=sort_key)
        
        return options
    except Exception as e:
        logger.error(f"获取产品选项失败: {e}")
        return []

def get_benchmark_options(engine):
    """
    从 stock_map 表获取所有指数选项
    接收参数：
    - engine: SQLAlchemy 数据库引擎
    返回: List[Dict] (包含指数选项)
    每个选项是一个字典，包含以下键值对：
    - value: 指数股票ID (e.g., '000905')
    - label: 指数名称 (e.g., '中证500指数 (000905)')
    """
    try:
        with Session(engine) as session:
            repo = OptionRepository(session)
            result = repo.get_benchmark_options_rows()
            
        options = [{"value": row[0], "label": f"{row[1]} ({row[0]})"} for row in result]
        return options
    except Exception as e:
        logger.error(f"获取指数选项失败: {e}")
        return []

def validate_and_adjust_dates(df_product, start_date=None, end_date=None):
    """
    根据产品数据有效性校验并调整起止日期
    
    参数:
    - df_product: 包含 'tradingday' 列的 DataFrame
    - start_date: 用户输入的起始日期 (str 或 datetime)
    - end_date: 用户输入的结束日期 (str 或 datetime)
    
    返回:
    - tuple: (adjusted_start_date, adjusted_end_date, warning_message)
      日期为 datetime 对象，若无输入则为 None。warning_message 为空字符串表示无调整。
    """
    if df_product.empty:
        return None, None, "暂无产品数据"
        
    valid_dates = pd.to_datetime(df_product['tradingday']).sort_values().reset_index(drop=True)
    min_date = valid_dates.iloc[0]
    max_date = valid_dates.iloc[-1]
    
    adj_start = None
    adj_end = None
    msg_parts = []
    
    # 处理起始日期
    if start_date:
        try:
            s_date = pd.to_datetime(start_date)
            
            if s_date < min_date:
                adj_start = min_date
                msg_parts.append(f"起始日超出范围，已调整为 {min_date.strftime('%Y-%m-%d')}")
            elif s_date > max_date:
                adj_start = max_date
                msg_parts.append(f"起始日超出范围，已调整为 {max_date.strftime('%Y-%m-%d')}")
            else:
                # 在范围内，检查是否有数据
                if s_date in valid_dates.values:
                    adj_start = s_date
                else:
                    # 寻找最近的后续有数据的日子
                    future_dates = valid_dates[valid_dates > s_date] # 布尔索引，从 valid_dates 列表中，筛选出所有比 s_date晚的日期
                    if not future_dates.empty:
                        adj_start = future_dates.iloc[0]
                        msg_parts.append(f"起始日无数据，已延后至 {adj_start.strftime('%Y-%m-%d')}")
                    # 这部分逻辑上不会被执行，因为这种可能在前面已经被过滤
                    else:
                        adj_start = max_date # 无后续数据，调整为最大日期
                        msg_parts.append(f"起始日无后续数据，已调整为 {max_date.strftime('%Y-%m-%d')}")
        except Exception as e:
            logger.error(f"日期解析错误: {e}")
            msg_parts.append("起始日期格式错误")
                    
    # 处理结束日期
    if end_date:
        try:
            # e_date是用户输入的结束日期，max_date是产品数据的最大日期
            e_date = pd.to_datetime(end_date)            
            if e_date > max_date:
                adj_end = max_date
                msg_parts.append(f"结束日超出范围，已调整为 {max_date.strftime('%Y-%m-%d')}")
            elif e_date < min_date:
                adj_end = min_date
                msg_parts.append(f"结束日超出范围，已调整为 {min_date.strftime('%Y-%m-%d')}")
            else:
                if e_date in valid_dates.values:
                    adj_end = e_date
                else:
                    # 在范围内，但无数据，寻找最近的前一个有数据的日子
                    past_dates = valid_dates[valid_dates < e_date]
                    if not past_dates.empty:
                        adj_end = past_dates.iloc[-1]
                        msg_parts.append(f"结束日无数据，已提前至 {adj_end.strftime('%Y-%m-%d')}")
                    else:
                        adj_end = min_date
        except Exception as e:
            logger.error(f"日期解析错误: {e}")
            msg_parts.append("结束日期格式错误")

    return adj_start, adj_end, "; ".join(msg_parts)
