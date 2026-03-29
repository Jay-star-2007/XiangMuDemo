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

# 产品配置
PRODUCT_NAME = '橡木二号'
BENCHMARK_INDEX = '' # 基准证券代码 (默认为空，暂未使用)

# 输出配置
# dirname函数获取当前脚本所在目录（去除文件名）
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# 上一级目录为项目根目录
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
# 输出目录为项目根目录下的output文件夹
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")

# 不输入数据库名时，默认不连接具体数据库
# 返回SQLAlchemy连接字符串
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

def get_calendar_data(engine, start_date, end_date):
    """
    获取日历数据，用于查找特定日期的交易日信息。
    """
    try:
        query = text("""
            SELECT calendarday, ifweekend, ifyearend, ifmonthend
            FROM comm_calendar
            WHERE calendarday >= :start_date AND calendarday <= :end_date
            ORDER BY calendarday
        """)
        with engine.connect() as conn:
            df = pd.read_sql(query, conn, params={"start_date": start_date, "end_date": end_date})
        
        df['calendarday'] = pd.to_datetime(df['calendarday'])
        return df
    except Exception as e:
        logger.error(f"获取日历数据时发生错误: {e}")
        raise

def generate_performance_summary(engine, df_fund, df_index_all, timestamp):
    """
    生成收益率统计表。
    """
    try:
        logger.info("正在生成收益率统计表...")
        
        # 1. 准备数据
        # 确保日期格式
        df_fund['tradingday'] = pd.to_datetime(df_fund['tradingday'])
        df_index_all['tradingday'] = pd.to_datetime(df_index_all['tradingday'])
        
        # 获取 T (最新日期)
        latest_date = df_fund['tradingday'].max()
        start_date_inception = df_fund['tradingday'].min()
        
        # 获取日历数据 (从成立日到最新日，每一天是否是交易日、是否是周末、是否是年尾、是否是月尾等)
        df_calendar = get_calendar_data(engine, start_date_inception, latest_date)
        
        # 辅助函数
        # 根据日期查找复权净值/收盘价，data_type='fund'时返回基金新净值，data_type='index'时返回指数收盘价
        def get_value(date, data_type='fund', stock_id=None):
            if data_type == 'fund':
                row = df_fund[df_fund['tradingday'] == date]
                if not row.empty:
                    return row.iloc[0]['new_net_value']
            else:
                row = df_index_all[(df_index_all['stock_id'] == stock_id) & (df_index_all['tradingday'] == date)]
                if not row.empty:
                    return row.iloc[0]['closeprice']
            return None

        # 辅助函数
        # 查找特定条件的日期
        # 参数解释：
        # target_date: 基准日期。若使用latest_date，则查找距离latest_date最近的符合条件的日期。
        # condition_col: 条件列名，用于筛选日期（如 'ifweekend'、'ifyearend'、'ifmonthend' 等）
        # condition_val: 条件值，用于筛选日期（如 1 表示是周末、年尾、月尾等，2表示否）
        # comparison: 比较运算符，'<' 表示小于，'<=' 表示小于等于
        # 返回：符合条件的最近日期，若不存在则返回 None
        def find_date(target_date, condition_col=None, condition_val=1, comparison='<'):
            # 在日历中查找
            if comparison == '<':
                filtered = df_calendar[(df_calendar[condition_col] == condition_val) & (df_calendar['calendarday'] < target_date)]
                if not filtered.empty:
                    return filtered['calendarday'].max()
            elif comparison == '<=':
                filtered = df_calendar[(df_calendar[condition_col] == condition_val) & (df_calendar['calendarday'] <= target_date)]
                if not filtered.empty:
                    return filtered['calendarday'].max()
            return None

        summary_data = []

        # 指标 1: 当周收益率
        # 结束日: T
        # 开始日: T 之前最近的一个 ifweekend=1
        start_date_week = find_date(latest_date, 'ifweekend', 1, '<')
        if start_date_week:
            summary_data.append({
                'metric': '当周收益率',
                'start_date': start_date_week,
                'end_date': latest_date
            })

        # 指标 2: 近4周收益率
        # 结束日: T
        # 开始日: 在日历表中找到所有 <= T 的 ifweekend=1 日期列表，取倒数第 4 个(包含 T 所在周的上周五)
        # 注意: 如果 T 本身是周五，那么倒数第1个就是 T (或 T前一个周五)，这里我们需要的是 "过去4周"
        # 定义：近4周 = 过去4个完整的交易周。
        # 算法：找到所有 < T 的 ifweekend=1 的日期，按日期倒序排列，取第 4 个 (index 3)
        # 例如：T=Wed，<T 的周五有 F1, F2, F3, F4... -> 取 F4
        
        # 查找所有符合条件的日期
        # df_calendar['calendarday'] < latest_date 
        # 确保只考虑在 latest_date 之前的日期，处理最后日就是最后一个周交易日的情况
        week_ends = df_calendar[(df_calendar['ifweekend'] == 1) & (df_calendar['calendarday'] < latest_date)]
        week_ends = week_ends.sort_values('calendarday', ascending=False)
        
        if len(week_ends) >= 4:
            start_date_4w = week_ends.iloc[3]['calendarday'] # 取第4个
            
            # 只有当开始日 >= 成立日时才计算
            if start_date_4w >= start_date_inception:
                summary_data.append({
                    'metric': '近4周收益率',
                    'start_date': start_date_4w,
                    'end_date': latest_date
                })
            
        # 指标 3: 今年收益率 (YTD)
        # 结束日: T
        # 开始日: 去年年底 (ifyearend=1, < T)
        start_date_ytd = find_date(latest_date, 'ifyearend', 1, '<')
        # 确保开始日不早于成立日太多（如果成立日就是今年，则YTD其实就是成立以来，或者不适用）
        # 这里假设只要能找到去年年底，就算YTD。如果基金今年才成立，start_date_ytd会小于成立日，
        # 此时取值会失败，需要处理。如果start_date_ytd < start_date_inception，说明基金成立于今年，YTD即成立以来。
        if start_date_ytd:
            if start_date_ytd < start_date_inception:
                 # 成立于今年，YTD就是成立以来，如果找不到去年年底的数据，就用成立日。
                 start_date_ytd = start_date_inception
            summary_data.append({
                'metric': '今年收益率',
                'start_date': start_date_ytd,
                'end_date': latest_date
            })

        # 指标 4: 历史年度收益率
        current_year = latest_date.year
        inception_year = start_date_inception.year
        
        # 倒序遍历年份，从去年开始
        for year in range(current_year - 1, inception_year - 1, -1):
            # 结束日: 该年年底
            # 构造该年最后一天作为查找目标
            year_end_target = datetime(year, 12, 31)
            # 找 <= 12/31 的最大ifyearend
            end_date_year = find_date(year_end_target + pd.Timedelta(days=1), 'ifyearend', 1, '<') 
            
            # 开始日: 上一年年底
            start_date_year = find_date(datetime(year, 1, 1), 'ifyearend', 1, '<')
            
            if end_date_year and start_date_year:
                # 如果开始日早于成立日，说明是成立当年
                if start_date_year < start_date_inception:
                    start_date_year = start_date_inception
                
                # 只有当结束日 >= 成立日 时才有效
                if end_date_year >= start_date_inception:
                    summary_data.append({
                        'metric': f'{year}年收益率',
                        'start_date': start_date_year,
                        'end_date': end_date_year
                    })

        # 指标 5: 运作以来收益率
        summary_data.append({
            'metric': '运作以来收益率',
            'start_date': start_date_inception,
            'end_date': latest_date
        })

        # 计算收益率并构建表格
        final_rows = []
        for item in summary_data:
            s_date = item['start_date']
            e_date = item['end_date']
            
            # 获取值
            v_fund_s = get_value(s_date, 'fund')
            v_fund_e = get_value(e_date, 'fund')
            
            v_500_s = get_value(s_date, 'index', '000905')
            v_500_e = get_value(e_date, 'index', '000905')
            
            v_1000_s = get_value(s_date, 'index', '000852')
            v_1000_e = get_value(e_date, 'index', '000852')
            
            # 格式化日期区间
            period_str = f"{s_date.strftime('%Y/%m/%d')} 至 {e_date.strftime('%Y/%m/%d')}"
            
            row = {
                '统计指标': item['metric'],
                '运行期间': period_str,
                '产品收益': None,
                '同期中证500收益': None,
                '同期中证1000收益': None
            }
            
            # 计算收益率
            if v_fund_s and v_fund_e:
                row['产品收益'] = f"{(v_fund_e / v_fund_s - 1) * 100:.2f}%"
            
            if v_500_s and v_500_e:
                row['同期中证500收益'] = f"{(v_500_e / v_500_s - 1) * 100:.2f}%"
                
            if v_1000_s and v_1000_e:
                row['同期中证1000收益'] = f"{(v_1000_e / v_1000_s - 1) * 100:.2f}%"
                
            final_rows.append(row)
            
        # 保存 CSV
        summary_csv_path = os.path.join(OUTPUT_DIR, f"fund_performance_summary_{timestamp}.csv")
        pd.DataFrame(final_rows).to_csv(summary_csv_path, index=False, encoding='utf-8-sig')
        logger.info(f"收益率统计表已保存至: {summary_csv_path}")
        
    except Exception as e:
        logger.error(f"生成收益率统计表时发生错误: {e}")
        import traceback
        traceback.print_exc()

def fetch_and_process_data(engine, product_name_cn=PRODUCT_NAME):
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
        
        # with 语句确保连接在使用后被正确关闭
        # engine.connect()返回一个数据库连接对象
        # read_sql执行查询并返回DataFrame
        # params参数传递查询参数，防止SQL注入
        with engine.connect() as conn:
            df = pd.read_sql(query, conn, params={"product_name": product_name_cn})
            
        if df.empty:
            logger.warning(f"未找到产品 '{product_name_cn}' 的数据。")
            return

        # 确保 tradingday 是 datetime 类型
        # to_datetime自动解析多种常见日期/时间格式
        df['tradingday'] = pd.to_datetime(df['tradingday'])
        
        logger.info(f"成功获取 {len(df)} 条记录。")

        # 2. 计算起始日
        # 逻辑：找到最开始连续为 1.0 的最后一天
        start_index = 0
        found_start = False
        
        # 遍历数据
        for i in range(len(df)):
            # iloc[i]获取第i行数据
            # ['net_value']获取net_value列值
            net_val = df.iloc[i]['net_value']
            # 使用容差判断浮点数是否等于 1.0
            if abs(net_val - 1.0) > 1e-6:
                # 发现第一个不为1的点，那么前一个点就是起始日
                # 如果第一个点就不为1，那么第0个点作为起始日（或者根据业务逻辑调整）
                start_index = max(0, i - 1)
                found_start = True
                break
        
        if not found_start:
             # 如果循环结束都没break，即found_start为False，说明所有数据都是1，或者只有一个数据
             start_index = len(df) - 1 # 最后一个点作为起始日

        start_date_row = df.iloc[start_index]
        start_date = start_date_row['tradingday']
        
        # logger.info(f"起始日（连续为1的最后一天）: {start_date.strftime('%Y-%m-%d')}")
        # logger.info(f"起始日净值: {start_date_row['net_value']}")

        # 3. 过滤并输出产品数据
        # 从起始日开始（包含起始日）
        filtered_df = df.iloc[start_index:].copy()
        # logger.info("--- 基金总规模数据 (日期 - 产品名称 - 基金规模) ---")
        
        # 准备数据保存
        output_data = []
        
        # 初始化变量
        prev_net_value = 1.0
        prev_first_diff = 0.0
        prev_new_net_value = 1.0  # 初始为1
        
        # 遍历过滤后的数据
        # iterrows()返回(index, row)元组，index是行索引，row是Series对象
        # enumerate()为每个元素添加序号，从0开始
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
                prev_net_value = current_net_value # 保存前一天净值供计算ret使用
                prev_first_diff = current_cum_net_value - current_net_value # 保存前一天first_diff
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
                
                # new_net_value = 前一天new_net_value * (1 + ret)，prev_new_net_value初始值为1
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
            # print(f"{date_str} - {product} - {asset:,.2f} - NewNV: {new_net_value:.4f}")
            
        # 保存到CSV
        fund_csv_path = os.path.join(OUTPUT_DIR, f"fund_data_{product_name_cn}_{timestamp}.csv")
        df_fund_out = pd.DataFrame(output_data)
        df_fund_out.to_csv(fund_csv_path, index=False, encoding='utf-8-sig')
        logger.info(f"基金数据已保存至: {fund_csv_path}")
        
        # 4. 指数数据处理
        # 获取处理后的指数数据
        # process_index_data()返回选中指数数据在start_date后的df
        df_index_all = process_index_data(engine, start_date, timestamp)
        
        # 5. 生成收益率统计表
        # df_index_all is not None确认df_index_all是否为空（没有被赋值）
        # not df_index_all.empty确认df_index_all是否为空，至少有1行数据
        if df_index_all is not None and not df_index_all.empty:
            # 接收处理过的指数和产品数据，生成收益率统计表
            generate_performance_summary(engine, df_fund_out, df_index_all, timestamp)
            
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
        
        # 按 stock_id 分组处理 (保持原有逻辑用于生成详细 CSV)
        # 每一次循环，group 就是一个只包含相同 stock_id 的子 DataFrame
        # group结构和df相同，只是筛选了stock_id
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
            
            # logger.info(f"--- 指数 {stock_id} 表现 (基准价格: {base_price}) ---")
            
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
                
                # print(f"{date_str} - {stock_id} - {net_value:.4f}")
            
            # 保存到CSV
            index_csv_path = os.path.join(OUTPUT_DIR, f"index_data_{stock_id}_{timestamp}.csv")
            pd.DataFrame(index_output_data).to_csv(index_csv_path, index=False, encoding='utf-8-sig')
            logger.info(f"指数 {stock_id} 数据已保存至: {index_csv_path}")
            
        return df # 返回指数数据供统计表使用
                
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
