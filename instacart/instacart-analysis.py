"""Rebuild the portfolio tables from Instacart CSVs. Python 3.13, DuckDB 1.5.6, NumPy 2.3.5."""

from pathlib import Path
import tempfile
import csv
import sys
import duckdb
import numpy as np

if len(sys.argv) not in (2, 3):
    raise SystemExit("python instacart-analysis.py <CSV folder> [output folder]")
root = Path(sys.argv[1]).resolve()
outdir = Path(sys.argv[2]) if len(sys.argv) == 3 else Path(__file__).resolve().parent / "results"
outdir.mkdir(exist_ok=True, parents=True)


def save(name, fields, rows):
    with (outdir / (name + ".csv")).open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields.split())
        w.writerows(rows)


db = duckdb.connect()
db.execute("SET threads=3; SET memory_limit='1500MB'; SET preserve_insertion_order=false")
scratch = tempfile.TemporaryDirectory()
db.execute("SET temp_directory = ?", [scratch.name])
for file, name in [
    ("orders", "orders"),
    ("order_products__prior", "prior"),
    ("order_products__train", "train"),
]:
    db.read_csv(str(root / (file + ".csv"))).create_view(name)
db.execute(
    """
CREATE TEMP TABLE base AS
SELECT user_id, 0 AS sample, order_id, order_number AS target FROM orders WHERE eval_set='train'
UNION ALL
SELECT p.user_id, 1, p.order_id, p.order_number
FROM orders p JOIN orders x USING(user_id)
WHERE x.eval_set='test' AND p.eval_set='prior' AND p.order_number=x.order_number-1;
CREATE TEMP TABLE prior_items AS
SELECT o.user_id::INTEGER AS uid, p.product_id::INTEGER AS pid, (t.target-o.order_number)::SMALLINT AS distance,
       p.reordered AS repeat_flag
FROM orders o JOIN base t USING(user_id) JOIN prior p ON p.order_id=o.order_id
WHERE o.eval_set='prior' AND o.order_number<t.target;
"""
)
assert (
    db.execute(
        """select count(*), count(distinct b.user_id), count(distinct x.order_id), count(distinct b.order_id),
    count(*) filter(where b.order_id=x.order_id) from base b join orders x on x.user_id=b.user_id and x.order_number=b.target-1 and x.eval_set='prior'"""
    ).fetchone()
    == (206209, 206209, 206209, 206209, 0)
)


# 평가 순서를 한 건 앞당길 때 정답과 구매 이력을 모두 다시 구성한다.
def evaluate(shift):
    db.execute(
        f"""
    CREATE OR REPLACE TEMP TABLE targets AS
    SELECT user_id,sample,order_id,target-{shift} AS target FROM base;
    CREATE OR REPLACE TEMP TABLE truth AS
    SELECT user_id,product_id FROM base JOIN train USING(order_id) WHERE sample=0 AND reordered=1 AND {shift}=0
    UNION ALL
    SELECT user_id,product_id FROM base JOIN prior USING(order_id) WHERE sample=1 AND reordered=1 AND {shift}=0
    UNION ALL
    SELECT uid,pid FROM prior_items WHERE distance=1 AND repeat_flag=1 AND {shift}=1;
    CREATE OR REPLACE TEMP VIEW hist AS
    SELECT uid,pid,distance-{shift} as gap FROM prior_items WHERE distance>{shift};
    """
    )

    t = db.execute("select user_id, sample, target-1 as n from targets order by 1").fetchnumpy()
    assert np.array_equal(t["user_id"], np.arange(1, 206210))
    # 같은 고객의 같은 상품을 주문마다 한 번만 계산. 평가 주문은 적중 여부를 표시할 때만 참조.
    k = np.arange(1, 101, dtype=float)
    rules = {
        "inverse": 1 / k,
        **{f"exp{r}": (r / 100) ** (k - 1) for r in (70, 75, 78, 80, 82, 85, 90)},
    }
    names = ["frequency", "previous", *rules]
    out = {key: np.zeros(206209, dtype=np.int16) for key in names}
    truth_count = 0
    for lo in range(1, 206210, 12000):
        hi = lo + 12000
        a = db.execute(
            f"""select uid,pid,gap, (r.user_id is not null) as hit from hist h
        left join truth r on uid=r.user_id and pid=r.product_id
        where uid>={lo} and uid<{hi} order by uid,pid,gap desc"""
        ).fetchnumpy()
        uid, pid, g = a["uid"], a["pid"], a["gap"]
        flip = (uid[1:] != uid[:-1]) | (pid[1:] != pid[:-1])
        assert g.min() > 0 and not np.any((~flip) & (g[1:] == g[:-1]))
        start = np.r_[0, np.flatnonzero(flip) + 1]
        end = np.r_[start[1:], len(uid)]
        u = uid[start]
        last = g[end - 1]
        freq = end - start
        hit = a["hit"][start]
        truth_count += int(hit.sum())
        # 원래 배열은 고객·상품 번호 오름차순. 안정 정렬로 마지막 동점은 작은 상품 번호 우선.
        ix = np.r_[0, np.flatnonzero(u[1:] != u[:-1]) + 1]
        assert np.array_equal(u[ix], t["user_id"][lo - 1 : hi - 1])
        take = ix[:, None] + np.arange(5)
        valid = take < np.r_[ix[1:], len(u)][:, None]
        take[~valid] = 0

        def score(key, by):
            order = np.lexsort((last, *by, u))
            out[key][lo - 1 : hi - 1] = (hit[order[take]] & valid).sum(axis=1)

        score("frequency", [-freq])
        score("previous", [-freq, last != 1])
        product = np.cumsum(np.r_[True, flip], dtype=np.int32) - 1
        for name, weights in rules.items():
            s = np.zeros(len(u))
            np.add.at(s, product, weights[g - 1])
            score(name, [-s])

    assert truth_count == db.execute("select count(*) from truth").fetchone()[0]

    assert all(((v >= 0) & (v <= 5)).all() for v in out.values())
    assert all(np.array_equal(v[t["n"] <= 2], out["frequency"][t["n"] <= 2]) for v in out.values())
    out["by_history"] = np.where(t["n"] < 16, out["exp80"], out["exp85"])
    return t, out


last, a = evaluate(0)
earlier, b = evaluate(1)
assert np.array_equal(last["sample"], earlier["sample"]) and np.array_equal(last["n"] - 1, earlier["n"])
first = last["sample"] == 0
valid = ~first
assert (first.sum(), valid.sum()) == (131209, 75000)
assert tuple(np.quantile(last["n"][first], [1 / 3, 2 / 3])) == (6, 15)
assert [a[k][first].sum() for k in ("previous", "frequency", "inverse")] == [225387, 232279, 240647]


# 같은 주문에 대한 적중 수 차이. 시점이 달라지면 구간도 다시 정한다.
def masks(n):
    return {
        "all": n > 0,
        "1-2": n <= 2,
        "3-6": (3 <= n) & (n <= 6),
        "7-15": (7 <= n) & (n <= 15),
        "16+": n >= 16,
    }


comp = []
for sample, t, h, cohort in [
    ("first", last, a, first),
    ("last_public", last, a, valid),
    ("previous_public", earlier, b, valid),
]:
    n = t["n"]
    for group, condition in masks(n).items():
        m = cohort & condition
        if not m.any():
            continue
        for method, value in h.items():
            hits = int(value[m].sum())
            base = int(h["frequency"][m].sum())
            comp.append(
                [
                    sample,
                    group,
                    n[m].min(),
                    n[m].max(),
                    m.sum(),
                    method,
                    hits,
                    base,
                    round((hits - base) * 100 / m.sum(), 5),
                ]
            )
save(
    "comparison",
    "target previous_orders min_orders max_orders customers method hits frequency_hits extra_per_100_customers",
    comp,
)

# 고객당 두 주문을 합칠 때만 분모가 15만 건이다.
totals = []
for method in a:
    count1, count2 = int(a[method][valid].sum()), int(b[method][valid].sum())
    ref = int((a["frequency"] + b["frequency"])[valid].sum())
    totals.append(
        [
            method,
            valid.sum() * 2,
            count1,
            count2,
            count1 + count2,
            round((count1 + count2 - ref) / 1500, 5),
        ]
    )
save(
    "policy",
    "method orders last_public previous_public total_hits extra_vs_frequency_per_100_orders",
    totals,
)
assert [r[4] for r in totals if r[0] in ["frequency", "inverse", "exp80", "exp85", "by_history"]] == [
    262119,
    270217,
    275317,
    275748,
    275999,
]


# 한 번이라도 3~15회인 고객만 두 정책에서 목록이 달라질 수 있다.
def eligible(t):
    return (t["n"] >= 3) & (t["n"] <= 15)


can_change = valid & (eligible(last) | eligible(earlier))
d1 = a["by_history"] - a["exp85"]
d2 = b["by_history"] - b["exp85"]
assert (d1[valid].sum(), d2[valid].sum(), can_change.sum()) == (229, 22, 45562)
rows = []
for name, m in [("all", valid), ("eligible", can_change)]:
    delta = (d1 + d2)[m]
    rows.append([name, m.sum(), (delta > 0).sum(), (delta == 0).sum(), (delta < 0).sum(), delta.sum()])
assert [r[3] for r in rows] == [69994, 40556]
save("customers", "group customers more equal fewer extra_hits_vs_exp85", rows)

# 16회 주변에서 전환 기준을 바꿨을 때 전원 85%와의 차이
edges = []
for k in range(14, 19):
    changes = [
        int((h["exp80"] - h["exp85"])[valid & (t["n"] < k)].sum()) for t, h in [(last, a), (earlier, b)]
    ]
    edges.append([k, *changes, sum(changes)])
save("boundary", "switch_at last_public previous_public total_delta_vs_exp85", edges)

# 두 시점 중 가장 최근에 조건을 만족한 주문을 한 고객당 하나만 선택
q = db.execute(
    """
WITH obs AS (
 SELECT o.user_id,o.order_id,o.order_number-1 AS n,o.days_since_prior_order AS days
 FROM orders o JOIN base t USING(user_id)
 WHERE t.sample=1 AND o.order_number IN (t.target,t.target-1)
 AND o.order_number-1 BETWEEN 3 AND 15
 QUALIFY row_number() OVER (PARTITION BY o.user_id ORDER BY o.order_number DESC)=1
), tagged AS (
 SELECT user_id,n,days,max(p.reordered) AS repeat_item FROM obs JOIN prior p USING(order_id)
 GROUP BY user_id,n,days
)
SELECT CASE WHEN grouping(n<=6)=1 THEN '3-15' WHEN n<=6 THEN '3-6' ELSE '7-15' END,
 count(*),median(days),countif(days<=21),countif(days<=28),countif(days>=30),
 countif(days<=21 AND repeat_item=1),countif(days<=28 AND repeat_item=1),
 countif(days BETWEEN 22 AND 28 AND repeat_item=1)
FROM tagged GROUP BY GROUPING SETS ((),(n<=6)) ORDER BY 1
"""
).fetchall()
assert q[0][1] == 45562 and q[0][-1] == 4070 and q[1][2] == 21
save(
    "intervals",
    "previous_orders customers median_days next_by21 next_by28 days30plus next_repeat_by21 next_repeat_by28 next_repeat_days22to28",
    q,
)

# 마지막 공개 주문을 기준으로 역수와 80% 방식이 바꾼 상품을 독립적으로 대조
db.execute(
    """
CREATE OR REPLACE TEMP VIEW hist AS SELECT uid,pid,distance AS gap FROM prior_items;
CREATE OR REPLACE TEMP VIEW validation_truth AS
SELECT user_id,product_id FROM base JOIN prior USING(order_id) WHERE sample=1 AND reordered=1;
"""
)
db.execute(
    """
create temp table diff as
with products as (
 select uid,pid,count(*) as f,min(gap) as last_gap, max(case when gap=2 then 1 else 0 end) as has2,
 max(case when gap=3 then 1 else 0 end) as has3,
 sum(1.0 / gap order by gap desc) as s1,sum(pow(0.80,gap-1) order by gap desc) as s2
 from hist join base on uid=user_id
 where sample=1 and target-1 between 3 and 6 group by uid,pid
), ranks as (
 select *,row_number() over (partition by uid order by s1 desc,last_gap,pid) as r1,
 row_number() over (partition by uid order by s2 desc,last_gap,pid) as r2
 from products
)
select ranks.*, (validation_truth.product_id is not null)::int as hit
from ranks left join validation_truth on ranks.uid=validation_truth.user_id and ranks.pid=validation_truth.product_id
where r1<=5 or r2<=5;
"""
)
totals = db.execute(
    """select count(distinct uid),sum(hit) filter(where r1<=5),sum(hit) filter(where r2<=5) from diff"""
).fetchone()
assert totals == (22319, 36626, 37542), totals
db.execute(
    """
create temp table swaps as
select uid,count(*) filter(where r1<=5) as removed,
 count(*) filter(where r2<=5) as added,
 bool_and(f=1 and last_gap=1) filter(where r1<=5) and bool_and(f>=2 and last_gap>1) filter(where r2<=5) as pattern,
 bool_and(f=1 and last_gap=1) filter(where r1<=5) and bool_and(f=2 and has2=1 and has3=1) filter(where r2<=5) as exact_pair,
 sum(hit) filter(where r1<=5) as old_hits,sum(hit) filter(where r2<=5) as new_hits
 from diff where r1>5 or r2>5 group by uid
"""
)
assert db.execute("select count(*) from swaps where added!=removed").fetchone()[0] == 0
q = db.execute(
    """select removed,pattern,exact_pair,count(*) as customers,sum(old_hits) as inverse_only_hits,
 sum(new_hits) as exp80_only_hits, sum(new_hits-old_hits) as delta
 from swaps group by all order by 1,2,3"""
)
rows = q.fetchall()
assert sum(r[-1] for r in rows) == 916
assert next(r[3:6] for r in rows if r[0] == 1 and r[2]) == (1744, 289, 453)
save("swaps", "removed pattern exact_pair customers inverse_only_hits exp80_only_hits delta", rows)
db.close()
scratch.cleanup()
print("Verified", outdir)
