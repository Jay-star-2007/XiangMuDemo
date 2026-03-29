import pandas as pd
from sqlalchemy import create_engine, text
import logging
import os
from datetime import datetime

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 数据库配置
DB_HOST = '192.168.2.231'
DB_PORT = 3306
DB_USER = 'lichenghao'
DB_PASS = 'Xm_260113'
DB_NAME = 'oakamc_dev'

OUTPUT_DIR = 'data_check'

def get_db_engine():
    return create_engine(f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

def get_products():
    return ['橡木一号', '橡木二号', '橡木三号', '橡木四号', '橡木五号']

def get_benchmarks(engine):
    try:
        query = text("SELECT stock_id, stock_name FROM stock_map")
        with engine.connect() as conn:
            result = conn.execute(query).fetchall()
        return [{"id": row[0], "name": row[1]} for row in result]
    except Exception as e:
        logger.error(f"Failed to fetch benchmarks: {e}")
        return []

def process_product_data(engine, product_name):
    """
    Detailed calculation of product net value with all intermediate variables.
    """
    logger.info(f"Processing product: {product_name}")
    query = text("""
        SELECT tradingday, product_account_name_cn, net_asset, net_value, cum_net_value
        FROM product_netvalue_custodian 
        WHERE product_account_name_cn = :product_name 
        ORDER BY tradingday ASC
    """)
    
    with engine.connect() as conn:
        df = pd.read_sql(query, conn, params={"product_name": product_name})
        
    if df.empty:
        logger.warning(f"No data for {product_name}")
        return pd.DataFrame()

    df['tradingday'] = pd.to_datetime(df['tradingday'])
    
    # Logic to find start index (copied from data_loader.py)
    start_index = 0
    found_start = False
    for i in range(len(df)):
        net_val = df.iloc[i]['net_value']
        if abs(net_val - 1.0) > 1e-6:
            start_index = max(0, i - 1)
            found_start = True
            break
    if not found_start:
        start_index = len(df) - 1

    filtered_df = df.iloc[start_index:].copy().reset_index(drop=True)
    
    # Detailed Iteration
    detailed_rows = []
    
    # Initial state variables
    prev_net_value = 1.0
    prev_first_diff = 0.0
    prev_new_net_value = 1.0
    
    for i, row in filtered_df.iterrows():
        current_net_value = row['net_value']
        current_cum_net_value = row['cum_net_value']
        
        # Variables for this step
        first_diff = 0.0
        second_diff = 0.0
        ret = 0.0
        new_net_value = 1.0
        
        if i == 0:
            new_net_value = 1.0
            prev_net_value = current_net_value
            prev_first_diff = current_cum_net_value - current_net_value
            ret = 0.0 # Explicit init
            
            # Record initial state
            detailed_rows.append({
                'tradingday': row['tradingday'],
                'product_name': product_name,
                'net_value': current_net_value,
                'cum_net_value': current_cum_net_value,
                'prev_net_value': None, # No prev for first row relative to calculation
                'first_diff': prev_first_diff, # Initial diff
                'prev_first_diff': None,
                'second_diff': 0.0,
                'ret': ret,
                'prev_new_net_value': None,
                'new_net_value': new_net_value
            })
        else:
            first_diff = current_cum_net_value - current_net_value
            second_diff = first_diff - prev_first_diff
            
            if (prev_net_value - second_diff) != 0:
                ret = current_net_value / (prev_net_value - second_diff) - 1
            else:
                ret = 0.0
            
            new_net_value = prev_new_net_value * (1 + ret)
            
            detailed_rows.append({
                'tradingday': row['tradingday'],
                'product_name': product_name,
                'net_value': current_net_value,
                'cum_net_value': current_cum_net_value,
                'prev_net_value': prev_net_value,
                'first_diff': first_diff,
                'prev_first_diff': prev_first_diff,
                'second_diff': second_diff,
                'ret': ret,
                'prev_new_net_value': prev_new_net_value,
                'new_net_value': new_net_value
            })
            
            # Update state
            prev_net_value = current_net_value
            prev_first_diff = first_diff
            prev_new_net_value = new_net_value
            
    return pd.DataFrame(detailed_rows)

def process_benchmark_data(engine, stock_id, start_date):
    query = text("""
        SELECT tradingday, stock_id, closeprice, ret
        FROM qt_indexquote
        WHERE stock_id = :stock_id
        AND tradingday >= :start_date
        ORDER BY tradingday ASC
    """)
    with engine.connect() as conn:
        df = pd.read_sql(query, conn, params={"stock_id": stock_id, "start_date": start_date})
        
    if df.empty:
        return pd.DataFrame()
        
    df['tradingday'] = pd.to_datetime(df['tradingday'])
    # Rename for clarity in merge
    df = df.rename(columns={'closeprice': 'benchmark_close', 'ret': 'benchmark_ret'})
    return df

def main():
    engine = get_db_engine()
    products = get_products()
    benchmarks = get_benchmarks(engine)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    for prod_name in products:
        # 1. Calculate Product Data with intermediates
        df_prod = process_product_data(engine, prod_name)
        if df_prod.empty:
            continue
            
        start_date = df_prod['tradingday'].min()
        
        for bench in benchmarks:
            bench_id = bench['id']
            bench_name = bench['name']
            logger.info(f"Processing combination: {prod_name} vs {bench_name} ({bench_id})")
            
            # 2. Fetch Benchmark Data
            df_bench = process_benchmark_data(engine, bench_id, start_date)
            if df_bench.empty:
                logger.warning(f"No benchmark data for {bench_name}")
                continue
                
            # 3. Merge
            merged = pd.merge(df_prod, df_bench, on='tradingday', how='inner')
            merged['benchmark_name'] = bench_name
            
            # 4. Calculate Excess with intermediates
            excess_rows = []
            prev_excess_nv = 1.0
            
            # Add columns to merged df to store results
            direct_excess_list = []
            prev_excess_nv_list = []
            excess_nv_list = []
            
            if not merged.empty:
                # First row handling
                # direct_excess_list.append(0.0) # REMOVE THIS: Loop handles all rows including 0
                
                # Let's follow loop
                for i in range(len(merged)):
                    row = merged.iloc[i]
                    prod_ret = row['ret']
                    bench_ret = row['benchmark_ret']
                    
                    direct_excess = prod_ret - bench_ret
                    
                    if i == 0:
                        current_excess_nv = 1.0
                        # For day 0, we can define direct_excess, but nv is forced to 1.0
                        prev_excess_nv_val = None
                    else:
                        prev_excess_nv_val = prev_excess_nv
                        current_excess_nv = prev_excess_nv * (1 + direct_excess)
                        prev_excess_nv = current_excess_nv
                        
                    direct_excess_list.append(direct_excess)
                    prev_excess_nv_list.append(prev_excess_nv_val)
                    excess_nv_list.append(current_excess_nv)
            
            merged['direct_excess'] = direct_excess_list
            merged['prev_excess_nv'] = prev_excess_nv_list
            merged['excess_net_value'] = excess_nv_list
            
            # 5. Export
            filename = f"{OUTPUT_DIR}/check_{prod_name}_{bench_name}_{timestamp}.csv"
            # Select columns order
            cols = [
                'tradingday', 'product_name', 'benchmark_name',
                # Product Raw
                'net_value', 'cum_net_value',
                # Product Calc Intermediates
                'prev_net_value', 'first_diff', 'prev_first_diff', 'second_diff', 
                'ret', 'prev_new_net_value', 'new_net_value',
                # Benchmark
                'benchmark_close', 'benchmark_ret',
                # Excess Calc
                'direct_excess', 'prev_excess_nv', 'excess_net_value'
            ]
            
            merged[cols].to_csv(filename, index=False, encoding='utf-8-sig')
            logger.info(f"Saved: {filename}")

if __name__ == "__main__":
    main()
