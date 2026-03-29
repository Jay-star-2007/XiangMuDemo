import pandas as pd
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

# 1: 几何超额 (Product / Index)
# 2: 算术超额 (Product_Ret - Index_Ret)
# extra_mode = 1 # Deprecated, passed as argument

# 图像中超额数据的初始计算（初始的归一化，不包含后续的系数校正）
def calculate_excess_series(product_df, benchmark_df, mode=1):
    """
    部分二：计算超额收益序列 (超额净值)
    接收参数：
    - product_df: 产品数据 DataFrame (包含ret、tradingday列、net_asset列、new_net_value列)
    - benchmark_df: 对比指数数据 DataFrame (包含ret、tradingday列、net_value列)
    - mode: 1=几何(除法), 2=算术(做差)
    返回: DataFrame (包含超额净值序列)
    返回的 DataFrame 包含以下列：
    - tradingday: 交易日日期 (datetime)
    - excess_net_value: 超额净值 (float)
    """
    if product_df.empty or benchmark_df.empty:
        return pd.DataFrame()

    try:
        # 1. merge两个DataFrame
        # 使用 inner join（how='inner'） 确保日期对齐（on='tradingday'），只有在产品和指数都有数据的交易日才会保留
        # suffixes=('_prod', '_bench') 为了区分产品和指数的ret列，分别添加后缀 '_prod' 和 '_bench'
        # 超额只与产品ret和指数ret相关，不涉及net_asset和new_net_value
        merged = pd.merge(
            product_df[['tradingday', 'ret', 'new_net_value']], 
            benchmark_df[['tradingday', 'ret', 'net_value']], 
            on='tradingday', 
            how='inner', 
            suffixes=('_prod', '_bench')
        )
        # 排序确保按日期顺序计算，按tradingday升序排序
        merged = merged.sort_values('tradingday').reset_index(drop=True)
        
        # 模式1: 几何超额 (Product / Index)
        if mode == 1:
            merged['excess_net_value'] = merged['new_net_value'] / merged['net_value']
            return merged[['tradingday', 'excess_net_value']]

        # 2. 计算直接超额收益 (模式2: 算术超额)
        # 对所有行：直接超额 = 产品ret - 指数ret
        merged['direct_excess'] = merged['ret_prod'] - merged['ret_bench']
        
        # 3. 超额净值化计算
        # 先单独计算excess_nv这一列
        excess_nv_list = []
        prev_excess_nv = 1.0
        
        # 第一天默认设为1.0
        if not merged.empty:
            excess_nv_list.append(1.0)
            
            # 从第二天开始计算
            for i in range(1, len(merged)):
                current_direct_excess = merged.loc[i, 'direct_excess']
                # 公式: 前一天超额净值 * (1 + 当天直接超额)
                current_excess_nv = prev_excess_nv * (1 + current_direct_excess)
                excess_nv_list.append(current_excess_nv)
                
                # 更新 prev
                prev_excess_nv = current_excess_nv
                
        merged['excess_net_value'] = excess_nv_list
        
        return merged[['tradingday', 'excess_net_value']]

    except Exception as e:
        logger.error(f"计算超额净值失败: {e}")
        return pd.DataFrame() 

def calculate_max_drawdown(df, start_date, end_date, value_col='new_net_value'):
    """
    计算指定时间段的最大回撤
    输入：
    - df: DataFrame (包含日期和净值)
    - start_date: 开始日期 (datetime)
    - end_date: 结束日期 (datetime)
    - value_col: 净值列名
    输出：
    - max_drawdown: 最大回撤 (float, 负数或0)
    """
    if df.empty:
        return 0.0
    
    try:
        # 切片获取该时间段的数据
        mask = (df['tradingday'] >= start_date) & (df['tradingday'] <= end_date)
        sub_df = df.loc[mask].copy()
        
        if sub_df.empty:
            return 0.0
            
        # 确保按时间排序
        sub_df = sub_df.sort_values('tradingday')
        
        # 获取净值序列
        net_values = sub_df[value_col]
        
        # 计算历史累计最大值
        cum_max = net_values.cummax()
        
        # 计算回撤序列: (当前值 / 历史最大值) - 1
        drawdowns = (net_values / cum_max) - 1
        
        # 取最小值作为最大回撤
        max_drawdown = drawdowns.min()
        
        # 如果是NaN（可能因为数据问题），返回0
        if pd.isna(max_drawdown):
            return 0.0
            
        return max_drawdown
        
    except Exception as e:
        logger.error(f"计算最大回撤失败: {e}")
        return 0.0
 

def compute_performance_summary(engine, df_product, df_benchmark=None, df_default=None, calendar_loader=None, custom_start_date=None, custom_end_date=None, excess_mode=1):
    """
    部分三：生成收益率统计表
    
    参数:
    - engine: 数据库引擎 (用于查询日历)
    - df_product: 产品数据 DataFrame
    - df_benchmark: 对比指数数据 (可选)
    - df_default: 默认指数数据 (通常为万得全A等权)
    - calendar_loader: 获取日历数据的函数引用
    - custom_start_date: 自定义起始日 (datetime)
    - custom_end_date: 自定义结束日 (datetime)
    - excess_mode: 1=几何(除法), 2=算术(做差)
    """
    try:
        if df_product.empty:
            return []

        # 确保日期格式
        df_product['tradingday'] = pd.to_datetime(df_product['tradingday'])
        if df_benchmark is not None and not df_benchmark.empty:
            df_benchmark['tradingday'] = pd.to_datetime(df_benchmark['tradingday'])
        if df_default is not None and not df_default.empty:
            df_default['tradingday'] = pd.to_datetime(df_default['tradingday'])

        # 确定统计的基准时间点
        latest_date = custom_end_date if custom_end_date else df_product['tradingday'].max()
        start_date_inception = custom_start_date if custom_start_date else df_product['tradingday'].min()
        
        # 确保 latest_date 和 start_date_inception 是 datetime 对象
        latest_date = pd.to_datetime(latest_date)
        start_date_inception = pd.to_datetime(start_date_inception)

        # 获取日历数据 (需要覆盖整个可能的时间范围)
        # 为了安全起见，我们获取从产品最早数据前一年到最新的日历（开始的基准日可能是在上一年的年末交易日）
        cal_start = df_product['tradingday'].min() - pd.Timedelta(days=365)
        cal_end = df_product['tradingday'].max()
        # 加载日历的结束时间为max(产品最后交易日，用户自定义结束日)
        if latest_date > cal_end: cal_end = latest_date
        
        df_calendar = calendar_loader(engine, cal_start, cal_end)

        
        # 辅助函数: 获取df中tradingday等于date的value_col列的值
        def get_value(date, df, value_col='new_net_value'):
            if df is None or df.empty:
                return None
            # row也是DataFrame
            row = df[df['tradingday'] == date]
            if not row.empty:
                return row.iloc[0][value_col]
            return None

        # 辅助函数: 查找日期 
        # 参数解释：
        # target_date: 基准日期。若使用latest_date，则查找距离latest_date最近的符合条件的日期。
        # condition_col: 条件列名，用于筛选日期（如 'ifweekend'、'ifyearend'、'ifmonthend' 等）
        # condition_val: 条件值，用于筛选日期（如 1 表示是周末、年尾、月尾等，2表示否）
        # comparison: 比较运算符，'<' 表示小于，'<=' 表示小于等于
        # 返回：符合条件的最近日期，若不存在则返回 None
        def find_date(target_date, condition_col=None, condition_val=1, comparison='<'):
            if comparison == '<':
                filtered = df_calendar[(df_calendar[condition_col] == condition_val) & (df_calendar['calendarday'] < target_date)]
                if not filtered.empty:
                    return filtered['calendarday'].max()
            elif comparison == '<=':
                filtered = df_calendar[(df_calendar[condition_col] == condition_val) & (df_calendar['calendarday'] <= target_date)]
                if not filtered.empty:
                    return filtered['calendarday'].max()
            return None

        # 存储日期数据
        periods = []
        
        # 查找符合条件的日期，先不处理net_value等数据
        # 若没有符合条件的日期，则不append到periods，在表格里对应行消失（不展示）
        # 比如产品只发售2周，可以不展示近4周的数据，而直接在运作以来里展示
        # 1. 当周
        start_date_week = find_date(latest_date, 'ifweekend', 1, '<')
        if start_date_week:
            periods.append({'metric': '当周收益率', 'start': start_date_week, 'end': latest_date})
            
        # 2. 近4周
        week_ends = df_calendar[(df_calendar['ifweekend'] == 1) & (df_calendar['calendarday'] < latest_date)]
        week_ends = week_ends.sort_values('calendarday', ascending=False) # 从最新日期开始排序
        if len(week_ends) >= 4:
            start_date_4w = week_ends.iloc[3]['calendarday']
            if start_date_4w >= start_date_inception:
                periods.append({'metric': '近4周收益率', 'start': start_date_4w, 'end': latest_date})
                
        # 3. 今年 (YTD)
        start_date_ytd = find_date(latest_date, 'ifyearend', 1, '<')
        if start_date_ytd:
            if start_date_ytd < start_date_inception:
                start_date_ytd = start_date_inception
            periods.append({'metric': '今年收益率', 'start': start_date_ytd, 'end': latest_date})
            
        # 4. 历史年度
        current_year = latest_date.year
        inception_year = start_date_inception.year
        # current_year - 1 从当前年之前开始（已经有YTD了）
        # inception_year - 1，range不包含终点
        for year in range(current_year - 1, inception_year - 1, -1):
            year_end_target = datetime(year, 12, 31)
            end_date_year = find_date(year_end_target + pd.Timedelta(days=1), 'ifyearend', 1, '<')
            if year == inception_year:
                start_date_year = start_date_inception
            else:
                start_date_year = find_date(datetime(year, 1, 1), 'ifyearend', 1, '<')
            
            # start_date_year是循环到的年度的起始日，是date而不是year
            if end_date_year and start_date_year:
                # 确保start_date_year不早于产品上市日期
                if start_date_year < start_date_inception:
                    start_date_year = start_date_inception
                # 确保end_date_year不晚于产品上市日期
                if end_date_year >= start_date_inception:
                    periods.append({'metric': f'{year}年收益率', 'start': start_date_year, 'end': end_date_year})
                    
        # 5. 运作以来
        periods.append({'metric': '运作以来收益率', 'start': start_date_inception, 'end': latest_date})
        # logger.info(f"periods: {periods}")
        
        # 计算逻辑
        summary_rows = []
        for p in periods:
            s_date = p['start']
            e_date = p['end']
            
            # 产品收益
            v_prod_s = get_value(s_date, df_product, 'new_net_value')
            v_prod_e = get_value(e_date, df_product, 'new_net_value')
            prod_ret = (v_prod_e / v_prod_s - 1) if (v_prod_s and v_prod_e) else None
            
            row = {
                'metric': p['metric'],
                'period': f"{s_date.strftime('%Y/%m/%d')} 至 {e_date.strftime('%Y/%m/%d')}",
                'product_return': f"{prod_ret * 100:.2f}%" if prod_ret is not None else "--"
            }
            
            # 计算最大回撤 (新增)
            mdd = calculate_max_drawdown(df_product, s_date, e_date)
            row['max_drawdown'] = f"{mdd * 100:.2f}%"
            
            # 日志输出最大回撤信息
            logger.info(f"时间段: {row['period']} ({row['metric']}), 最大回撤: {row['max_drawdown']}")
            
            if df_benchmark is not None and not df_benchmark.empty:
                # 对比指数模式
                v_bench_s = get_value(s_date, df_benchmark, 'net_value')
                v_bench_e = get_value(e_date, df_benchmark, 'net_value')
                bench_ret = (v_bench_e / v_bench_s - 1) if (v_bench_s and v_bench_e) else None
                
                row['benchmark_return'] = f"{bench_ret * 100:.2f}%" if bench_ret is not None else "--"
                
                # 超额收益
                if prod_ret is not None and bench_ret is not None:
                    if excess_mode == 1:
                        # 模式1: 几何超额 (1+Rp)/(1+Rb) - 1
                        # prod_ret 是 (End/Start - 1)
                        try:
                            excess = (1 + prod_ret) / (1 + bench_ret) - 1
                        except ZeroDivisionError:
                            excess = 0.0
                    else:
                        # 模式2: 算术超额 Rp - Rb
                        excess = prod_ret - bench_ret
                    
                    row['excess_return'] = f"{excess * 100:.2f}%"
                else:
                    row['excess_return'] = "--"
            else:
                # 默认模式 (万得全A等权)
                v_def_s = get_value(s_date, df_default, 'net_value')
                v_def_e = get_value(e_date, df_default, 'net_value')
                ret_def = (v_def_e / v_def_s - 1) if (v_def_s and v_def_e) else None
                
                row['index_default_return'] = f"{ret_def * 100:.2f}%" if ret_def is not None else "--"
                
            summary_rows.append(row)
            
        return summary_rows

    except Exception as e:
        logger.error(f"生成统计表失败: {e}")
        import traceback
        traceback.print_exc()
        return []
