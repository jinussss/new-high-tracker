# new-high-tracker

국내, 미국, 일본, 유럽, 대만, 중국 주식의 52주 신고가, 역사적 신고가, 신고가 근접 종목을 섹터별로 집계하는 트래커.
GitHub Actions가 평일 장 마감 후 수집해 대시보드(`docs/index.html`)를 갱신하고 텔레그램 채널로 요약을 보냄.

## 구조

```
src/config.py     기준값(근접 3%, 최소 거래대금), 시장 묶음
src/universe.py   시장별 전 종목 목록과 섹터
src/track.py      일봉 수집 → 신고가 판정 → data/latest/{시장}.json
src/render.py     대시보드 HTML 생성 → docs/index.html
src/notify.py     텔레그램 요약 전송
```

## 판정 기준

| 구분 | 기준 |
|---|---|
| 52주 신고가 | 당일 고가가 직전 252거래일 고가 최댓값 이상 |
| 역사적 신고가 | 당일 고가가 상장 이후 고가 최댓값 이상 (액면분할 반영) |
| 근접 | 신고가는 아니지만 종가가 52주 고점 대비 3% 이내 |

## 설정

Settings → Secrets and variables → Actions에 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` 등록.
Settings → Pages에서 Branch `main`, 폴더 `/docs` 선택.
