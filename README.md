# 위종혁 · 이커머스 데이터 분석

[포트폴리오 웹](https://jonghyeok-portfolio-review.jonghyeokwi.chatgpt.site/)에서 두 프로젝트를 볼 수 있습니다. 아래 프로젝트 이름을 누르면 분석 과정과 수치를 계산한 코드를 함께 볼 수 있습니다.

## [Olist 저평점 리뷰 분석](olist/)

배송이 늦은 주문에서 저평점 비율이 높았습니다. 그런데 **1\~2점을 받은 주문 12,216건 중 8,241건은 정시 배송으로 기록**돼 있었습니다. 어떤 불만이 있었는지 리뷰를 읽고, 상품을 못 받았다는 주문의 배송 기록을 따로 살펴봤습니다.

[분석 보기](https://jonghyeok-portfolio-review.jonghyeokwi.chatgpt.site/olist.html) · [제출용 PDF](https://jonghyeok-portfolio-review.jonghyeokwi.chatgpt.site/data/olist.pdf) · [노트북](olist/analysis.ipynb) · [검산 코드](olist/verify.py) · [집계표](olist/results/)

## [Instacart 재구매 상품 추천 방식 비교](instacart/)

자주 산 상품과 최근에 산 상품 중 무엇을 먼저 추천할지 비교했습니다. 고객의 주문 횟수에 따라 추천 기준을 나눴을 때 **주문 15만 건에서 251개를 더 맞혔습니다.** 이 차이가 실제 재구매로 이어지는지 확인할 실험을 설계했습니다.

[분석 보기](https://jonghyeok-portfolio-review.jonghyeokwi.chatgpt.site/instacart.html) · [제출용 PDF](https://jonghyeok-portfolio-review.jonghyeokwi.chatgpt.site/data/instacart.pdf) · [분석 코드](instacart/instacart-analysis.py) · [집계표](instacart/results/)

---

두 분석 모두 공개 데이터를 이용한 개인 프로젝트입니다. 원자료는 각 배포처에서 내려받을 수 있습니다. 저장소 최상단에 있는 이전 노트북들은 별도 주제를 다룹니다.
