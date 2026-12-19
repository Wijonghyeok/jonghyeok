"""README 그래프 두 장을 집계 CSV에서 다시 그린다. Python 표준 라이브러리만 사용."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def rows(path):
    with (ROOT / path).open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def label(x, y, value, size=17, bold=False, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{700 if bold else 400}">{value}</text>')


def bar(x, y, width, color="#242621"):
    return f'<rect x="{x:.1f}" y="{y}" width="{width:.1f}" height="16" fill="{color}"/>'


def save(path, title, items):
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="840" height="266" viewBox="0 0 840 266">',
           f'<title>{title}</title>', '<rect width="840" height="266" fill="#f3f4ee"/>',
           '<g font-family="Pretendard,Malgun Gothic,Apple SD Gothic Neo,sans-serif" fill="#22241f">',
           label(28, 40, title, 23, True), *items, '</g>', '</svg>']
    (ROOT / path).write_text("\n".join(svg) + "\n", encoding="utf-8")


def delivery():
    items = [label(28, 82, "배송 완료일"), label(200, 82, "저평점 비율  ·  0~100%"),
             label(520, 82, "저평점 주문 수  ·  0~10,000건")]
    for i, row in enumerate(rows("olist/results/delivery.csv")):
        y = 106 + 54 * i
        count = int(row["low_orders"])
        rate = 100 * count / int(row["orders"])
        name = {"late": "예정일 이후", "on_time": "예정일 이내"}[row["timing"]]
        items += [label(28, y + 14, name, 18, True),
                  bar(200, y, 190, "#d9ddd2"), bar(200, y, 190 * rate / 100),
                  label(478, y + 14, f"{rate:.2f}%", 18, True, "end"),
                  bar(520, y, 190, "#d9ddd2"), bar(520, y, 190 * count / 10000),
                  label(808, y + 14, f"{count:,}건", 18, True, "end")]
    items.append(label(28, 234, "배송 완료 주문 95,635건  ·  주문당 평점 1개  ·  1~2점을 저평점으로 분류", 16))
    save("olist/results/delivery.svg", "어디서 저평점이 자주 나오고, 어디에 더 많이 쌓였을까?", items)


def hits():
    groups = [r for r in rows("instacart/results/comparison.csv") if r["scope"] == "group"]
    items = [label(28, 78, "이전 주문 수"), label(272, 78, "0", 15, True, "middle"),
             label(724, 78, "+20개", 15, False, "end"),
             '<path d="M272 85V207" stroke="#828878"/>']
    for i, row in enumerate(groups):
        y = 94 + i * 39
        diff = round(float(row["extra_hits_per_100_customers"]), 1)
        width = abs(diff) * 22.6
        name = {"4-6": "4~6회", "7-15": "7~15회", "16_plus": "16회 이상"}[row["earlier_orders"]]
        items += [label(28, y + 14, name, 18, True),
                  bar(272 - width if diff < 0 else 272, y, width, "#666b61" if diff < 0 else "#242621"),
                  label(808, y + 14, f"{diff:+.1f}개", 18, True, "end")]
    items.append(label(28, 238, "별도 검증 고객 59,163명  ·  고객당 최대 5개 추천  ·  최근 구매 가중 적중 수 − 구매 빈도 기준 적중 수", 15))
    save("instacart/results/hits.svg", "최근 구매에 무게를 뒀을 때 달라진 적중 수  ·  고객 100명당", items)


if __name__ == "__main__":
    delivery()
    hits()
