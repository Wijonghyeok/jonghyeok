"""Instacart 재구매 상품 추천 비교. Python 3.12, DuckDB 1.5.6.

python instacart-analysis.py <CSV 폴더> > instacart-results.csv
입력: orders.csv, order_products__prior.csv, order_products__train.csv
"""
import csv
import sys
from pathlib import Path

import duckdb


def compare(root):
    db = duckdb.connect()
    db.execute("SET threads=3; SET memory_limit='1800MB'; SET preserve_insertion_order=false")
    for view, name, cols in [
        ("orders", "orders", "order_id, user_id, eval_set, order_number"),
        ("prior", "order_products__prior", "order_id, product_id, reordered"),
        ("train", "order_products__train", "order_id, product_id, reordered"),
    ]:
        db.read_csv(str(root / (name + ".csv"))).project(cols).create_view(view)

    # 비공개 주문의 상품은 알 수 없어 직전 주문을 평가 대상으로 사용
    db.execute("""
        CREATE TEMP TABLE targets AS
        SELECT user_id, 'first' AS sample_name, order_id, order_number AS target
        FROM orders WHERE eval_set = 'train'
        UNION ALL
        SELECT p.user_id, 'validation', p.order_id, p.order_number
        FROM orders p JOIN orders x USING(user_id)
        WHERE x.eval_set = 'test' AND p.eval_set = 'prior'
          AND p.order_number = x.order_number - 1 AND p.order_number >= 5;

        CREATE TEMP TABLE truth AS
        SELECT user_id, product_id FROM targets JOIN train USING(order_id)
        WHERE sample_name = 'first' AND reordered = 1
        UNION ALL
        SELECT user_id, product_id FROM targets JOIN prior USING(order_id)
        WHERE sample_name = 'validation' AND reordered = 1;

        CREATE TEMP TABLE history AS
        SELECT t.user_id, p.product_id, t.target, o.order_number AS seq
        FROM orders o JOIN targets t USING(user_id) JOIN prior p ON p.order_id = o.order_id
        WHERE o.eval_set = 'prior' AND o.order_number < t.target;
    """)
    # 최근 구매 점수는 부동소수점 합산 순서를 고정
    # 고객마다 순위를 따로 계산하므로 메모리에 맞춰 고객 단위로 분할
    query = """
        WITH features AS (
            SELECT user_id, product_id, count(*) AS freq,
                   max(seq) AS last_seq, max(target) AS target,
                   sum(1.0 / (target - seq) ORDER BY seq) AS weight
            FROM history WHERE user_id % 16 = ? GROUP BY user_id, product_id
        ), ranks AS (
            SELECT user_id, product_id,
                row_number() OVER (PARTITION BY user_id ORDER BY (target - last_seq = 1) DESC,
                    freq DESC, last_seq DESC, product_id) AS rl,
                row_number() OVER (PARTITION BY user_id ORDER BY freq DESC,
                    last_seq DESC, product_id) AS rf,
                row_number() OVER (PARTITION BY user_id ORDER BY weight DESC,
                    last_seq DESC, product_id) AS rw
            FROM features
        ), metrics AS (
            SELECT r.user_id,
                count(t.product_id) AS repeats,
                count(t.product_id) FILTER (WHERE rl <= 5) AS last_hits,
                count(t.product_id) FILTER (WHERE rf <= 5) AS freq_hits,
                count(t.product_id) FILTER (WHERE rw <= 5) AS weighted_hits
            FROM ranks r LEFT JOIN truth t USING(user_id, product_id)
            GROUP BY r.user_id
        )
        SELECT sample_name, target - 1 AS n, m.*, weighted_hits - freq_hits AS delta
        FROM metrics m JOIN targets USING(user_id);
    """
    for batch in range(16):
        command = "CREATE TEMP TABLE scored AS " if batch == 0 else "INSERT INTO scored "
        db.execute(command + query, [batch])
    assert db.execute("""
        SELECT count(*) = (SELECT count(*) FROM targets)
           AND count(*) = count(DISTINCT user_id)
           AND sum(repeats) = (SELECT count(*) FROM truth) FROM scored
    """).fetchone()[0]

    # 재구매가 없는 고객도 고객 100명당 적중 차이의 분모에 포함
    rows = db.execute("""
        WITH segments AS (
            SELECT 'overall' AS scope, 'all' AS earlier_orders, * FROM scored
            UNION ALL
            SELECT 'group', CASE WHEN n <= 6 THEN '4-6' WHEN n <= 15 THEN '7-15'
                                 ELSE '16_plus' END, *
            FROM scored WHERE sample_name = 'validation'
            UNION ALL
            SELECT 'count', cast(n AS VARCHAR), * FROM scored WHERE sample_name = 'validation'
        )
        SELECT sample_name, scope, earlier_orders, count(*) AS customers, sum(repeats) AS repeat_items,
               sum(last_hits) AS previous_hits, sum(freq_hits) AS frequency_hits,
               sum(weighted_hits) AS recency_weighted_hits,
               count(*) FILTER (WHERE delta > 0) AS more,
               count(*) FILTER (WHERE delta = 0) AS same,
               count(*) FILTER (WHERE delta < 0) AS fewer,
               round(100.0 * sum(delta) / count(*), 3) AS extra_hits_per_100_customers
        FROM segments GROUP BY sample_name, scope, earlier_orders
        ORDER BY sample_name, CASE scope WHEN 'overall' THEN 1 WHEN 'group' THEN 2 ELSE 3 END, min(n)
    """)
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow([column[0] for column in rows.description])
    output.writerows(rows.fetchall())
    db.close()


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
