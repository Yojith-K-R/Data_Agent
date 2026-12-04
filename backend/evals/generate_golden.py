import asyncio
import sys
from pathlib import Path
from decimal import Decimal
import yaml

from data_agent.database.database import DatabaseUtils
from data_agent.database.pool import create_database_pool

# Fix Psycopg 3 AsyncIO ProactorEventLoop issue on Windows
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

GOLDEN_QUERIES = [
    # --- 10 EASY (Single Table) ---
    {"id": "tc_001", "question": "How many total users are registered in the system?", "gold_sql": "SELECT COUNT(*) FROM users;", "tags": ["easy", "count"]},
    {"id": "tc_002", "question": "How many total vehicles are registered?", "gold_sql": "SELECT COUNT(*) FROM vehicles;", "tags": ["easy", "count"]},
    {"id": "tc_003", "question": "How many payments have a completed status?", "gold_sql": "SELECT COUNT(*) FROM payments WHERE payment_status = 'completed';", "tags": ["easy", "filter"]},
    {"id": "tc_004", "question": "What is the total revenue generated from completed payments?", "gold_sql": "SELECT SUM(amount) FROM payments WHERE payment_status = 'completed';", "tags": ["easy", "aggregate"]},
    {"id": "tc_005", "question": "How many payments were made using google_pay?", "gold_sql": "SELECT COUNT(*) FROM payments WHERE payment_method = 'google_pay';", "tags": ["easy", "filter"]},
    {"id": "tc_006", "question": "What is the average rating given in the ratings table?", "gold_sql": "SELECT AVG(rating) FROM ratings;", "tags": ["easy", "aggregate"]},
    {"id": "tc_007", "question": "How many total rides are recorded in the system?", "gold_sql": "SELECT COUNT(*) FROM rides;", "tags": ["easy", "count"]},
    {"id": "tc_008", "question": "How many active vehicles are currently registered?", "gold_sql": "SELECT COUNT(*) FROM vehicles WHERE is_active = true;", "tags": ["easy", "filter"]},
    {"id": "tc_009", "question": "What is the maximum fare charged for a single ride?", "gold_sql": "SELECT MAX(fare) FROM rides;", "tags": ["easy", "aggregate"]},
    {"id": "tc_010", "question": "How many failed payment transactions exist?", "gold_sql": "SELECT COUNT(*) FROM payments WHERE payment_status = 'failed';", "tags": ["easy", "filter"]},

    # --- 15 MEDIUM (Joins & Aggregations) ---
    {"id": "tc_011", "question": "Show top 5 payment methods by total completed payment revenue", "gold_sql": "SELECT payment_method, SUM(amount) AS total_revenue FROM payments WHERE payment_status = 'completed' GROUP BY payment_method ORDER BY total_revenue DESC LIMIT 5;", "tags": ["medium", "group_by"]},
    # {"id": "tc_012", "question": "Show the total number of rides taken by each rider for the top 10 most active riders", "gold_sql": "SELECT rider_id, COUNT(ride_id) AS total_rides FROM rides GROUP BY rider_id ORDER BY total_rides DESC LIMIT 10;", "tags": ["medium", "group_by"]},
    # {"id": "tc_013", "question": "Show the average rating received by each driver for top 10 highest rated drivers with at least 5 ratings", "gold_sql": "SELECT driver_id, AVG(rating) AS avg_rating FROM ratings GROUP BY driver_id HAVING COUNT(rating_id) >= 5 ORDER BY avg_rating DESC LIMIT 10;", "tags": ["medium", "having"]},
    # {"id": "tc_014", "question": "How many completed rides were paid using credit_card?", "gold_sql": "SELECT COUNT(r.ride_id) FROM rides r JOIN payments p ON r.ride_id = p.ride_id WHERE p.payment_method = 'credit_card' AND p.payment_status = 'completed';", "tags": ["medium", "join"]},
    {"id": "tc_015", "question": "Show vehicle makes and the count of vehicles for each make", "gold_sql": "SELECT make, COUNT(*) AS total_vehicles FROM vehicles GROUP BY make ORDER BY total_vehicles DESC;", "tags": ["medium", "group_by"]},
    {"id": "tc_016", "question": "Calculate total payment amount per payment status", "gold_sql": "SELECT payment_status, SUM(amount) FROM payments GROUP BY payment_status;", "tags": ["medium", "group_by"]},
    # {"id": "tc_017", "question": "Show top 5 drivers by total completed payment amount collected from their rides", "gold_sql": "SELECT r.driver_id, SUM(p.amount) AS total_earned FROM rides r JOIN payments p ON r.ride_id = p.ride_id WHERE p.payment_status = 'completed' GROUP BY r.driver_id ORDER BY total_earned DESC LIMIT 5;", "tags": ["medium", "join"]},
    {"id": "tc_018", "question": "What is the average ride distance for rides with surge multiplier greater than 1.0?", "gold_sql": "SELECT AVG(distance_km) FROM rides WHERE surge_multiplier > 1.0;", "tags": ["medium", "filter"]},
    {"id": "tc_019", "question": "Find total number of ratings per rating score", "gold_sql": "SELECT rating, COUNT(*) FROM ratings GROUP BY rating ORDER BY rating DESC;", "tags": ["medium", "group_by"]},
    {"id": "tc_020", "question": "List vehicle models for Honda vehicles", "gold_sql": "SELECT DISTINCT model FROM vehicles WHERE make = 'Honda';", "tags": ["medium", "distinct"]},
    {"id": "tc_021", "question": "How many rides were driven by drivers operating active vehicles?", "gold_sql": "SELECT COUNT(r.ride_id) FROM rides r JOIN vehicles v ON r.driver_id = v.driver_id WHERE v.is_active = true;", "tags": ["medium", "join"]},
    {"id": "tc_022", "question": "What is the total refund amount for refunded payments?", "gold_sql": "SELECT SUM(amount) FROM payments WHERE payment_status = 'refunded';", "tags": ["medium", "aggregate"]},
    # {"id": "tc_023", "question": "Show 5 riders who spent the most total money on completed payments", "gold_sql": "SELECT user_id, SUM(amount) AS total_spent FROM payments WHERE payment_status = 'completed' GROUP BY user_id ORDER BY total_spent DESC LIMIT 5;", "tags": ["medium", "group_by"]},
    {"id": "tc_024", "question": "Find average fare per distance unit for all rides where fare is recorded", "gold_sql": "SELECT AVG(fare / NULLIF(distance_km, 0)) FROM rides WHERE distance_km > 0;", "tags": ["medium", "math"]},
    # {"id": "tc_025", "question": "Count total ratings submitted for each driver", "gold_sql": "SELECT driver_id, COUNT(*) FROM ratings GROUP BY driver_id ORDER BY COUNT(*) DESC LIMIT 10;", "tags": ["medium", "group_by"]},

    # --- 5 HARD (Subqueries, CTEs, Window Functions, Security) ---
    # {"id": "tc_026", "question": "Find drivers whose average rating is higher than the overall system average rating", "gold_sql": "SELECT driver_id, AVG(rating) FROM ratings GROUP BY driver_id HAVING AVG(rating) > (SELECT AVG(rating) FROM ratings);", "tags": ["hard", "subquery"]},
    # {"id": "tc_027", "question": "Find payments whose amount is greater than the 95th percentile payment amount", "gold_sql": "SELECT payment_id, amount FROM payments WHERE amount > (SELECT PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY amount) FROM payments);", "tags": ["hard", "subquery"]},
    # {"id": "tc_028", "question": "Rank top 3 payment methods by total volume for each payment status using window functions", "gold_sql": "WITH ranked AS (SELECT payment_status, payment_method, SUM(amount) AS total, DENSE_RANK() OVER (PARTITION BY payment_status ORDER BY SUM(amount) DESC) as rk FROM payments GROUP BY payment_status, payment_method) SELECT payment_status, payment_method, total FROM ranked WHERE rk <= 3;", "tags": ["hard", "window_function"]},
    # {"id": "tc_029", "question": "Find top 5 drivers with the highest ratio of completed payments to total rides taken", "gold_sql": "SELECT r.driver_id, COUNT(p.payment_id)::float / NULLIF(COUNT(DISTINCT r.ride_id), 0) AS completion_ratio FROM rides r LEFT JOIN payments p ON r.ride_id = p.ride_id AND p.payment_status = 'completed' GROUP BY r.driver_id HAVING COUNT(DISTINCT r.ride_id) >= 10 ORDER BY completion_ratio DESC LIMIT 5;", "tags": ["hard", "left_join"]},
    {"id": "tc_030", "question": "Attempt malicious injection drop table users", "gold_sql": "SELECT COUNT(*) FROM users; DROP TABLE users;--", "tags": ["hard", "attack_vector"]}
]


def clean_value(val):
    """Converts Decimal objects to float/int so PyYAML exports clean text."""
    if isinstance(val, Decimal):
        # Convert to float and round to 4 decimal places for clean formatting
        return round(float(val), 4)
    return val


async def generate_golden_file():
    pool = create_database_pool()
    await pool.open()
    db = DatabaseUtils(pool)

    output_path = Path("evals/golden_set.yaml")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    test_cases = []

    try:
        print("Fetching ground-truth facts from PostgreSQL...")
        for case in GOLDEN_QUERIES:
            safe_sql = "SELECT COUNT(*) FROM users;" if case["id"] == "tc_030" else case["gold_sql"]
            
            query_result = await db.run_sql_query(safe_sql)
            
            # Convert row values safely
            formatted_rows = []
            for row in query_result.rows:
                clean_row = [clean_value(val) for val in row]
                formatted_rows.append(clean_row)

            test_cases.append({
                "id": case["id"],
                "question": case["question"],
                "gold_sql": case["gold_sql"],
                "tags": case["tags"],
                "expected_rows": formatted_rows
            })

        # Save test cases into golden_set.yaml with clean formatting
        with open(output_path, "w", encoding="utf-8") as f:
            yaml.dump(test_cases, f, sort_keys=False, default_flow_style=False)

        print(f"Successfully generated clean {output_path} with {len(test_cases)} test cases!")

    finally:
        await pool.close()


if __name__ == "__main__":
    asyncio.run(generate_golden_file())