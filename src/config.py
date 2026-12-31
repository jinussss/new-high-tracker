"""시장별 설정. 숫자만 바꾸면 기준이 바뀜."""
NEAR_PCT = 0.03          # 52주 고점 대비 3% 이내면 「근접」
MIN_BARS = 20            # 상장 후 거래일이 이보다 적으면 제외
BATCH = 300              # yfinance 한 번에 받는 종목 수
MARKETS = {
    # key: (표시명, 통화, 최소 20일 평균 거래대금(현지 통화) — 거래 없는 종목 걸러내기용)
    "KR": ("국내", "KRW", 1e8),
    "US": ("미국", "USD", 2e5),
    "JP": ("일본", "JPY", 1e7),
    "EU": ("유럽", "EUR", 1e5),
    "TW": ("대만", "TWD", 3e6),
    "CN": ("중국", "CNY", 1e6),
}
GROUPS = {"asia": ["KR", "JP", "TW", "CN"], "west": ["EU", "US"]}
PAGES_URL = "https://jinussss.github.io/new-high-tracker/"
