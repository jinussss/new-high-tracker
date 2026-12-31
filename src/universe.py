"""시장별 전 종목 목록(야후 티커, 종목명, 섹터, 시총)을 만듦.

각 함수는 DataFrame[ticker, code, name, sector, mcap(현지 통화, 없으면 NaN)]을 돌려줌.
소스가 막히면 예외를 던지고, 호출부가 로그에 남긴 뒤 직전 목록(data/universe/*.csv)으로 대체함.
"""
from __future__ import annotations

import io
import time

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Accept": "application/json,text/csv,text/html,*/*", "Accept-Language": "en-US,en;q=0.9"}
COLS = ["ticker", "code", "name", "sector", "mcap"]


def get(url: str, tries: int = 3, timeout: int = 60, **kw) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=UA, timeout=timeout, **kw)
            r.raise_for_status()
            return r
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (2 ** i))
    raise RuntimeError(f"{type(last).__name__}: {str(last)[:200]}")


def _out(df: pd.DataFrame) -> pd.DataFrame:
    df = df[COLS].copy()
    df["sector"] = df["sector"].fillna("").astype(str).str.strip().replace({"": "기타", "-": "기타", "nan": "기타"})
    df["name"] = df["name"].astype(str).str.strip()
    return df.dropna(subset=["ticker"]).drop_duplicates("ticker").reset_index(drop=True)


# ── 국내 ─────────────────────────────────────────────
def kr() -> pd.DataFrame:
    try:
        from pykrx import stock
        day = stock.get_nearest_business_day_in_a_week()
        parts = []
        for mkt, suf in (("KOSPI", ".KS"), ("KOSDAQ", ".KQ")):
            d = stock.get_market_sector_classifications(day, mkt).reset_index()
            d.columns = [str(c) for c in d.columns]
            code_col = d.columns[0]
            parts.append(pd.DataFrame({
                "code": d[code_col].astype(str).str.zfill(6), "name": d["종목명"],
                "sector": d["업종명"], "mcap": pd.to_numeric(d["시가총액"], errors="coerce"),
                "ticker": d[code_col].astype(str).str.zfill(6) + suf}))
        df = pd.concat(parts)
        if len(df) < 1500:
            raise RuntimeError(f"pykrx rows={len(df)}")
        return _out(df)
    except Exception:  # noqa: BLE001  KRX 차단 시 KIND 상장법인 목록으로 대체(시총 없음)
        parts = []
        for mt, suf in (("stockMkt", ".KS"), ("kosdaqMkt", ".KQ")):
            r = get(f"https://kind.krx.co.kr/corpgeneral/corpList.do?method=download&marketType={mt}")
            d = pd.read_html(io.StringIO(r.content.decode("euc-kr", "ignore")), header=0)[0]
            code = d["종목코드"].astype(str).str.zfill(6)
            parts.append(pd.DataFrame({"code": code, "name": d["회사명"], "sector": d["업종"],
                                       "mcap": float("nan"), "ticker": code + suf}))
        return _out(pd.concat(parts))


# ── 미국 ─────────────────────────────────────────────
US_SECTOR = {"Technology": "기술", "Health Care": "헬스케어", "Finance": "금융", "Consumer Discretionary": "경기소비재",
             "Consumer Staples": "필수소비재", "Industrials": "산업재", "Energy": "에너지", "Utilities": "유틸리티",
             "Real Estate": "부동산", "Basic Materials": "소재", "Telecommunications": "통신", "Miscellaneous": "기타"}


def us() -> pd.DataFrame:
    rows = []
    for ex in ("nasdaq", "nyse", "amex"):
        j = get(f"https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=25&offset=0&download=true&exchange={ex}").json()
        rows += j["data"]["rows"]
    d = pd.DataFrame(rows)
    d = d[~d["symbol"].str.contains(r"\^", na=True)]
    d["symbol"] = d["symbol"].str.strip()
    # 워런트, 유닛, 권리, 우선주 표기는 제외함
    d = d[~d["name"].str.contains(r"Warrant|Units?\b|Rights?\b|Preferred|Depositary Shares each|Notes due|Debentures", case=False, na=False)]
    df = pd.DataFrame({"code": d["symbol"], "name": d["name"].str.replace(r"\s+(Common Stock|Ordinary Shares|Class A.*|American Depositary.*)$", "", regex=True),
                       "sector": d["sector"].map(lambda s: US_SECTOR.get(s, s)),
                       "mcap": pd.to_numeric(d["marketCap"], errors="coerce"),
                       "ticker": d["symbol"].str.replace("/", "-", regex=False)})
    df = df[df["mcap"].fillna(0) > 0]
    return _out(df)


# ── 일본 ─────────────────────────────────────────────
JP_SECTOR = {"Fishery, Agriculture & Forestry": "수산·농림", "Mining": "광업", "Construction": "건설", "Foods": "식료품",
             "Textiles & Apparels": "섬유", "Pulp & Paper": "펄프·종이", "Chemicals": "화학", "Pharmaceutical": "의약품",
             "Oil & Coal Products": "석유·석탄", "Rubber Products": "고무", "Glass & Ceramics Products": "유리·토석",
             "Iron & Steel": "철강", "Nonferrous Metals": "비철금속", "Metal Products": "금속제품", "Machinery": "기계",
             "Electric Appliances": "전기기기", "Transportation Equipment": "수송용 기기", "Precision Instruments": "정밀기기",
             "Other Products": "기타 제품", "Electric Power & Gas": "전력·가스", "Land Transportation": "육운",
             "Marine Transportation": "해운", "Air Transportation": "공운", "Warehousing & Harbor Transportation Services": "창고·운수",
             "Information & Communication": "정보·통신", "Wholesale Trade": "도매", "Retail Trade": "소매", "Banks": "은행",
             "Securities & Commodity Futures": "증권·선물", "Insurance": "보험", "Other Financing Business": "기타 금융",
             "Real Estate": "부동산", "Services": "서비스"}


def jp() -> pd.DataFrame:
    r = get("https://www.jpx.co.jp/english/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_e.xls")
    d = pd.read_excel(io.BytesIO(r.content))
    d.columns = [str(c).strip() for c in d.columns]
    sec = next(c for c in d.columns if c.startswith("33 Sector") and "name" in c.lower())
    name = next(c for c in d.columns if c.lower().startswith("name"))
    d = d[d[sec].astype(str).str.strip() != "-"]
    code = d["Local Code"].astype(str).str.strip()
    return _out(pd.DataFrame({"code": code, "name": d[name], "sector": d[sec].astype(str).str.strip().map(lambda s: JP_SECTOR.get(s, s)),
                              "mcap": float("nan"), "ticker": code + ".T"}))


# ── 대만 ─────────────────────────────────────────────
TW_SECTOR = {"01": "시멘트", "02": "식품", "03": "플라스틱", "04": "섬유", "05": "전기기계", "06": "전선·케이블", "08": "유리·세라믹",
             "09": "제지", "10": "철강", "11": "고무", "12": "자동차", "14": "건설", "15": "해운·운송", "16": "관광", "17": "금융·보험",
             "18": "무역·백화점", "19": "종합", "20": "기타", "21": "화학", "22": "바이오·의료", "23": "석유·전기·가스", "24": "반도체",
             "25": "컴퓨터·주변기기", "26": "광전", "27": "통신·네트워크", "28": "전자부품", "29": "전자 유통", "30": "정보 서비스",
             "31": "기타 전자", "32": "문화·창의", "33": "농업 기술", "34": "전자상거래", "35": "친환경 에너지", "36": "디지털·클라우드",
             "37": "스포츠·레저", "38": "생활용품"}


def tw() -> pd.DataFrame:
    a = pd.DataFrame(get("https://openapi.twse.com.tw/v1/opendata/t187ap03_L").json())
    p1 = pd.DataFrame({"code": a["公司代號"].astype(str).str.strip(), "name": a["公司簡稱"],
                       "sector": a["產業別"].astype(str).str.zfill(2).map(lambda s: TW_SECTOR.get(s, s))})
    p1["ticker"] = p1["code"] + ".TW"
    parts = [p1]
    try:
        b = pd.DataFrame(get("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O").json())
        p2 = pd.DataFrame({"code": b["SecuritiesCompanyCode"].astype(str).str.strip(), "name": b["CompanyAbbreviation"],
                           "sector": b["SecuritiesIndustryCode"].astype(str).str.zfill(2).map(lambda s: TW_SECTOR.get(s, s))})
        p2["ticker"] = p2["code"] + ".TWO"
        parts.append(p2)
    except Exception:  # noqa: BLE001  OTC 목록 실패 시 상장 종목만 사용
        pass
    df = pd.concat(parts)
    df["mcap"] = float("nan")
    return _out(df)


# ── 중국(상하이, 선전 A주) ────────────────────────────
def cn() -> pd.DataFrame:
    rows, pn = [], 1
    while True:
        j = get("https://push2.eastmoney.com/api/qt/clist/get", params={
            "pn": pn, "pz": 100, "po": 1, "np": 1, "fltt": 2, "invt": 2, "fid": "f20",
            "fs": "m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23", "fields": "f12,f14,f20,f100"}).json()
        diff = (j.get("data") or {}).get("diff") or []
        rows += diff
        if not diff or len(rows) >= (j["data"].get("total") or 0) or pn > 80:
            break
        pn += 1
        time.sleep(0.3)
    d = pd.DataFrame(rows)
    code = d["f12"].astype(str).str.zfill(6)
    suf = code.str[0].map(lambda c: ".SS" if c in "69" else ".SZ")
    return _out(pd.DataFrame({"code": code, "name": d["f14"], "sector": d["f100"].replace("-", "기타"),
                              "mcap": pd.to_numeric(d["f20"], errors="coerce"), "ticker": code + suf}))


# ── 유럽(STOXX Europe 600 구성 종목) ──────────────────
EU_SUFFIX = {"xetra": ".DE", "deutsche": ".DE", "euronext paris": ".PA", "paris": ".PA", "amsterdam": ".AS", "brussels": ".BR",
             "lisbon": ".LS", "dublin": ".IR", "irish": ".IR", "london": ".L", "six swiss": ".SW", "swiss": ".SW",
             "milan": ".MI", "italiana": ".MI", "madrid": ".MC", "bolsa de madrid": ".MC", "stockholm": ".ST", "copenhagen": ".CO",
             "helsinki": ".HE", "oslo": ".OL", "vienna": ".VI", "wiener": ".VI", "warsaw": ".WA"}
EU_SECTOR = {"Information Technology": "기술", "Health Care": "헬스케어", "Financials": "금융", "Consumer Discretionary": "경기소비재",
             "Consumer Staples": "필수소비재", "Industrials": "산업재", "Energy": "에너지", "Utilities": "유틸리티",
             "Real Estate": "부동산", "Materials": "소재", "Communication": "통신", "Communication Services": "통신"}


def eu() -> pd.DataFrame:
    url = ("https://www.ishares.com/uk/individual/en/products/251931/ishares-stoxx-europe-600-ucits-etf-de-fund/"
           "1506575576011.ajax?fileType=csv&fileName=EXSA_holdings&dataType=fund")
    text = get(url).content.decode("utf-8-sig", "ignore")
    lines = text.splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.startswith("Ticker") or ln.startswith('"Ticker'))
    d = pd.read_csv(io.StringIO("\n".join(lines[start:])))
    d = d[d["Asset Class"].astype(str).str.contains("Equity", na=False)]

    def yahoo(row) -> str | None:
        ex = str(row["Exchange"]).lower()
        suf = next((v for k, v in EU_SUFFIX.items() if k in ex), None)
        if suf is None:
            return None
        t = str(row["Ticker"]).strip().rstrip(".")
        if suf == ".L":
            t = t.replace(".", "")
        elif suf in (".ST", ".CO", ".HE", ".OL"):
            t = t.replace(" ", "-")
        else:
            t = t.replace(" ", "")
        return t + suf

    d["ticker"] = d.apply(yahoo, axis=1)
    return _out(pd.DataFrame({"code": d["Ticker"], "name": d["Name"].astype(str).str.title(),
                              "sector": d["Sector"].map(lambda s: EU_SECTOR.get(s, s)), "mcap": float("nan"), "ticker": d["ticker"]}))


BUILDERS = {"KR": kr, "US": us, "JP": jp, "TW": tw, "CN": cn, "EU": eu}
