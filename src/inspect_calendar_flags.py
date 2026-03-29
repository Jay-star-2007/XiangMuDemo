from sqlalchemy import create_engine, text
import pandas as pd

# Database configuration
DB_HOST = '192.168.2.231'
DB_PORT = 3306
DB_USER = 'lichenghao'
DB_PASS = 'Xm_260113'
DB_NAME = 'oakamc_dev'

def get_connection_string():
    return f"mysql+pymysql://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

def main():
    try:
        engine = create_engine(get_connection_string())
        with engine.connect() as conn:
            print("Inspecting comm_calendar table data...")
            
            # 1. Check Year End flag
            print("\n--- Checking Year End Flag (2023-12-29 was last trading day of 2023) ---")
            query_year = """
            SELECT calendarday, iftrading, ifyearend, pre_tradingday
            FROM comm_calendar 
            WHERE calendarday BETWEEN '2023-12-28' AND '2024-01-02'
            ORDER BY calendarday
            """
            df_year = pd.read_sql(query_year, conn)
            print(df_year)
            
            # 2. Check Week End / Weekend flag
            # 2023-12-29 is Friday, 2023-12-30 is Saturday
            print("\n--- Checking Week End / Weekend Flag ---")
            query_week = """
            SELECT calendarday, iftrading, ifweekend, pre_tradingday
            FROM comm_calendar 
            WHERE calendarday BETWEEN '2023-12-28' AND '2024-01-02'
            ORDER BY calendarday
            """
            df_week = pd.read_sql(query_week, conn)
            print(df_week)

            # 3. Check specific dates mentioned in user example to understand the logic
            # User said: 2025/12/31 (Wed) vs 2025/12/26 (Fri) for "This Week"
            # Let's check a similar past structure if possible, or just trust the flags.
            # But I should verify what 'ifweekend' means. Does it mean "Is Weekend" or "Is End of Week"?
            # Usually 'ifweekend' means "Is it Sat/Sun".
            # We need to find "Last trading day of the week".
            
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
