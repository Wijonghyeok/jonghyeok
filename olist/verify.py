"""주문 단위 저평점과 미수령 키워드 후보 재집계. python verify.py <CSV 폴더>"""
import sys
import unicodedata
from pathlib import Path

import pandas as pd

# 포르투갈어 수령·도착 표현. 답장이나 연락을 못 받았다는 일부 표현 제외
rx=(r"\b(?:nao|nunca|nem|n)\b.{0,35}\b(?:receb\w*|cheg\w*|entreg\w*)\b"
    r"(?!\s+(?:resposta|retorno|contato|email|mensagem)\b)"
    r"|\b(?:aguard\w*|esper\w*)\b.{0,45}\b(?:cheg\w*|entreg\w*|receb\w*)\b"
    r"|\b(?:ate agora|ainda|faz tempo)\b.{0,30}\bnada\b"
    r"|\bcade\b.{0,35}\b(?:pedido|produto|mercadoria|aparelho|compra)\b")


def normalize(value):
    chars = unicodedata.normalize("NFKD", value.lower())
    return " ".join("".join(c for c in chars if not unicodedata.combining(c)).split())


def compare(source):
    orders = pd.read_csv(source / "olist_orders_dataset.csv", parse_dates=[
        "order_delivered_customer_date", "order_estimated_delivery_date"])
    reviews = pd.read_csv(source / "olist_order_reviews_dataset.csv",
                          parse_dates=["review_answer_timestamp"])
    assert orders.order_id.is_unique and reviews.order_id.isin(orders.order_id).all()
    scores = reviews.groupby("order_id").review_score.nunique()
    # 평점이 서로 다른 주문은 제외. 같은 점수면 첫 응답만 사용
    first = (reviews.loc[reviews.order_id.isin(scores[scores == 1].index)]
             .sort_values(["review_answer_timestamp", "review_id"])
             .drop_duplicates("order_id"))
    data = first.merge(orders, on="order_id", validate="one_to_one")
    assert len(data) == len(first) == (scores == 1).sum()
    print("All / no review / conflicting / usable:",
          len(orders), len(orders) - len(scores), (scores > 1).sum(), len(data))

    # 예정일 자정 이후에 도착해도 같은 날짜면 정시
    delivered = data.order_delivered_customer_date
    promised = data.order_estimated_delivery_date
    valid = data.order_status.eq("delivered") & delivered.notna() & promised.notna()
    on_time = delivered.dt.normalize().le(promised.dt.normalize())
    low = data.review_score.isin([1, 2])
    delivery = []
    for label, mask in [("late", valid & ~on_time), ("on_time", valid & on_time)]:
        n, numerator = int(mask.sum()), int((mask & low).sum())
        delivery.append((label, n, numerator, round(100 * numerator / n, 2)))
    assert sum(row[1] for row in delivery) == valid.sum()

    # 키워드 검색은 정시·지연을 가르기 전의 모든 저평점 댓글에서 시작
    title = data.review_comment_title.fillna("").str.strip()
    message = data.review_comment_message.fillna("").str.strip()
    comments = (title + " | " + message).str.strip(" |")
    written = low & comments.ne("")
    hit = pd.Series(False, index=data.index)
    hit.loc[written] = comments[written].map(normalize).str.contains(rx)
    elapsed = data.review_answer_timestamp - delivered
    print("Low / written / keyword / 24h before status filter:",
          low.sum(), written.sum(), hit.sum(), (hit & elapsed.ge(pd.Timedelta(hours=24))).sum())
    sensitivity = []
    for hours in [12, 24, 48]:
        eligible = written & valid & elapsed.ge(pd.Timedelta(hours=hours))
        for kind, mask in [("keyword", hit), ("other", ~hit)]:
            n = int((eligible & mask).sum())
            count = int((eligible & mask & on_time).sum())
            sensitivity.append((hours, kind, n, count, round(100 * count / n, 2)))

    results = Path(__file__).resolve().parent / "results"
    results.mkdir(exist_ok=True)
    pd.DataFrame(delivery, columns=["timing", "orders", "low_orders", "low_pct"]).to_csv(
        results / "delivery.csv", index=False)
    pd.DataFrame(sensitivity, columns=["min_hours", "comments", "orders", "on_time", "on_time_pct"]).to_csv(
        results / "timing.csv", index=False)


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
