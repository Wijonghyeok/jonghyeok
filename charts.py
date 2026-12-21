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
    (ROOT / path).write_text("\n".join(svg) + "\n", encoding="utf-8", newline="\n" if path.startswith("instacart/") else None)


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
    methods = {"inverse": "주문 순서의 역수", "exp80": "전원 80%", "exp85": "전원 85%", "by_history": "주문 횟수별 80%·85%"}
    data = {v["method"]: v for v in rows("instacart/results/policy.csv")}
    items = []
    for i, (key, name) in enumerate(methods.items()):
        delta = float(data[key]["extra_vs_frequency_per_100_orders"])
        y = 68 + 38*i
        items += [label(28, y+14, name, 17, True), bar(234, y, 480, "#d9ddd2"),
                  bar(234, y, 48*delta, "#89a627" if key == "by_history" else "#242621"),
                  label(808, y+14, f"{delta:+.2f}개", 18, True, "end")]
    items.append(label(28, 242, "75,000명의 마지막 두 공개 주문  ·  주문당 최대 5개 추천  ·  막대 범위 0~10개", 16))
    save("instacart/results/hits.svg", "구매 빈도 기준보다 더 맞힌 상품 수  ·  주문 100건당", items)


if __name__ == "__main__":
    delivery()
    hits()
