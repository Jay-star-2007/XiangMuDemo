from sqlalchemy import create_engine, text
import pandas as pd
import logging
import os
import sys
from datetime import datetime

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 数据库配置
DB_HOST = '192.168.2.231'
DB_PORT = 3306
DB_USER = 'lichenghao'
DB_PASS = 'Xm_260113'
DB_NAME = 'oakamc_dev'

# 输出配置
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")

def get_connection_string(db_name=None):
    """
    构建数据库连接字符串。
    """
    if db_name:
        return f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{db_name}"
    return f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}"

def get_db_engine(db_name=DB_NAME):
    """
    创建并返回 SQLAlchemy 引擎。
    """
    return create_engine(get_connection_string(db_name))

def fetch_and_process_data(engine, product_name_cn="橡木二号"):
    """
    查询并处理基金数据：
    1. 查询 product_netvalue_custodian 表
    2. 找到起始日(最开始连续为1的最后一天)
    3. 输出起始日之后的规模数据
    """
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        logger.info(f"正在查询产品 '{product_name_cn}' 的数据...")
        
        # 1. 数据库查询
        query = text("""
            SELECT tradingday, product_account_name_cn, net_asset, net_value, cum_net_value
            FROM product_netvalue_custodian 
            WHERE product_account_name_cn = :product_name 
            ORDER BY tradingday ASC
        """)
        
        with engine.connect() as conn:
            df = pd.read_sql(query, conn, params={"product_name": product_name_cn})
            
        if df.empty:
            logger.warning(f"未找到产品 '{product_name_cn}' 的数据。")
            return

        # 确保 tradingday 是 datetime 类型
        df['tradingday'] = pd.to_datetime(df['tradingday'])
        
        logger.info(f"成功获取 {len(df)} 条记录。")

        # 2. 计算起始日
        # 逻辑：找到最开始连续为 1.0 的最后一天
        start_index = 0
        found_start = False
        
        # 遍历数据
        for i in range(len(df)):
            net_val = df.iloc[i]['net_value']
            # 使用容差判断浮点数是否等于 1.0
            if abs(net_val - 1.0) > 1e-6:
                # 发现第一个不为1的点，那么前一个点就是起始日
                # 如果第一个点就不为1，那么第0个点作为起始日（或者根据业务逻辑调整）
                start_index = max(0, i - 1)
                found_start = True
                break
        
        # 如果所有数据都是1，或者直到最后才不是1
        if not found_start:
             # 如果循环结束都没break，说明所有数据都是1，或者只有一个数据
             start_index = len(df) - 1

        start_date_row = df.iloc[start_index]
        start_date = start_date_row['tradingday']
        
        logger.info(f"起始日（连续为1的最后一天）: {start_date.strftime('%Y-%m-%d')}")
        logger.info(f"起始日净值: {start_date_row['net_value']}")

        # 3. 过滤并输出数据
        # 从起始日开始（包含起始日）
        filtered_df = df.iloc[start_index:].copy()
        
        logger.info("--- 基金总规模数据 (日期 - 产品名称 - 基金规模) ---")
        
        # 准备数据保存
        output_data = []
        
        # 初始化变量
        prev_net_value = 0.0
        prev_first_diff = 0.0
        prev_new_net_value = 1.0  # 初始为1
        
        # 遍历过滤后的数据
        for i, (index, row) in enumerate(filtered_df.iterrows()):
            date_str = row['tradingday'].strftime('%Y-%m-%d')
            product = row['product_account_name_cn']
            asset = row['net_asset']
            current_net_value = row['net_value']
            current_cum_net_value = row['cum_net_value']  # 需要确保SQL查询中包含了此字段
            
            # 计算字段
            if i == 0:
                # 起始日
                net_value_out = 1.0
                cum_net_value_out = 1.0
                first_diff = 0.0
                second_diff = 0.0
                ret = 0.0
                new_net_value = 1.0
                
                # 更新状态
                prev_net_value = current_net_value # 保存原始净值供计算ret使用
                prev_first_diff = current_cum_net_value - current_net_value # 保存原始first_diff
            else:
                net_value_out = current_net_value
                cum_net_value_out = current_cum_net_value
                
                # first_diff = 累计净值 - 单位净值
                first_diff = current_cum_net_value - current_net_value
                
                # second_diff = 本期first_diff - 上期first_diff
                second_diff = first_diff - prev_first_diff
                
                # ret = 当天net_value / (前一天net_value - 当天second_diff) - 1
                # 注意：这里的net_value应该是原始数据的net_value
                if (prev_net_value - second_diff) != 0:
                    ret = current_net_value / (prev_net_value - second_diff) - 1
                else:
                    ret = 0.0 # 避免除以零
                
                # new_net_value = 前一天new_net_value * (1 + ret)
                new_net_value = prev_new_net_value * (1 + ret)
                
                # 更新状态
                prev_net_value = current_net_value
                prev_first_diff = first_diff
                prev_new_net_value = new_net_value

            output_data.append({
                'tradingday': date_str,
                'product_account_name_cn': product,
                'net_asset': asset,
                'net_value': net_value_out,
                'cum_net_value': cum_net_value_out,
                'first_diff': first_diff,
                'second_diff': second_diff,
                'ret': ret,
                'new_net_value': new_net_value
            })
            # 格式化输出
            print(f"{date_str} - {product} - {asset:,.2f} - NewNV: {new_net_value:.4f}")
            
        # 保存到CSV
        fund_csv_path = os.path.join(OUTPUT_DIR, f"fund_data_{product_name_cn}_{timestamp}.csv")
        pd.DataFrame(output_data).to_csv(fund_csv_path, index=False, encoding='utf-8-sig')
        logger.info(f"基金数据已保存至: {fund_csv_path}")

        # 4. 指数数据处理
        process_index_data(engine, start_date, timestamp)
            
    except Exception as e:
        logger.error(f"处理数据时发生错误: {e}")
        import traceback
        traceback.print_exc()

def process_index_data(engine, start_date, timestamp):
    """
    查询并处理指数数据：
    1. 查询 qt_indexquote 表 (stock_id 000905, 000852)
    2. 计算相对于起始日(start_date)的 net_value
    3. 输出处理后的数据
    """
    try:
        logger.info(f"正在查询指数数据 (起始日: {start_date.strftime('%Y-%m-%d')})...")
        
        query = text("""
            SELECT tradingday, stock_id, closeprice
            FROM qt_indexquote
            WHERE stock_id IN ('000905', '000852')
            AND tradingday >= :start_date
            ORDER BY stock_id, tradingday
        """)
        
        with engine.connect() as conn:
            df = pd.read_sql(query, conn, params={"start_date": start_date})
            
        if df.empty:
            logger.warning("未找到符合条件的指数数据。")
            return
            
        df['tradingday'] = pd.to_datetime(df['tradingday'])
        
        # 按 stock_id 分组处理
        for stock_id, group in df.groupby('stock_id'):
            # 确保按日期排序
            group = group.sort_values('tradingday')
            
            # 找到起始日的收盘价作为基准
            # 注意：group中的第一条不一定是start_date当天（如果当天没数据），这里取group中的第一条作为基准
            # 如果严格要求必须是start_date当天，需要额外判断
            base_row = group.iloc[0]
            
            # 如果第一条数据的日期不是 start_date，说明起始日当天可能没有指数数据，打印警告
            if base_row['tradingday'] != start_date:
                logger.warning(f"指数 {stock_id} 在起始日 {start_date.date()} 没有数据，使用最近的日期 {base_row['tradingday'].date()} 作为基准。")
            
            base_price = base_row['closeprice']
            
            logger.info(f"--- 指数 {stock_id} 表现 (基准价格: {base_price}) ---")
            
            # 计算 net_value 并输出
            index_output_data = []
            for _, row in group.iterrows():
                current_price = row['closeprice']
                # 公式：当天closeprice/起始日closeprice
                net_value = current_price / base_price
                
                date_str = row['tradingday'].strftime('%Y-%m-%d')
                
                index_output_data.append({
                    'tradingday': date_str,
                    'stock_id': stock_id,
                    'net_value': round(net_value, 4)
                })
                
                print(f"{date_str} - {stock_id} - {net_value:.4f}")
            
            # 保存到CSV
            index_csv_path = os.path.join(OUTPUT_DIR, f"index_data_{stock_id}_{timestamp}.csv")
            pd.DataFrame(index_output_data).to_csv(index_csv_path, index=False, encoding='utf-8-sig')
            logger.info(f"指数 {stock_id} 数据已保存至: {index_csv_path}")
                
    except Exception as e:
        logger.error(f"处理指数数据时发生错误: {e}")
        raise

def main():
    try:
        # 确保输出目录存在
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        
        logger.info(f"连接数据库: {DB_HOST} ({DB_NAME})...")
        engine = get_db_engine()
        
        # 测试连接
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            logger.info("数据库连接成功。")
            
        # 执行数据获取和处理
        fetch_and_process_data(engine)
            
    except Exception as e:
        logger.error(f"发生错误: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
