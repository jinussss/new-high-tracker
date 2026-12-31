"""신고가 집계기.

시장별로 전 종목 일봉(1년)을 받아 52주 신고가, 역사적 신고가, 신고가 근접 종목을 가려내고
data/latest/{시장}.json, data/history/{날짜}_{시장}.json, data/state/{시장}.csv(역사적 고점)를 갱신함.

  python src/track.py --markets KR,JP          # 지정 시장만
  python src/track.py --group asia             # 묶음(asia, west)
  python src/track.py --group west --refresh-ath   # 역사적 고점 전체 재계산(액면분할 보정용, 주 1회)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import config as C  # noqa: E402
import universe as U  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FX_TICKERS = {"KRW": "KRW=X", "JPY": "JPY=X", "TWD": "TWD=X", "CNY": "CNY=X", "EUR": "EUR=X", "GBP": "GBP=X",
              "CHF": "CHF=X", "SEK": "SEK=X", "DKK": "DKK=X", "NOK": "NOK=X", "PLN": "PLN=X"}


# ── 계산(네트워크 없음, 테스트 가능) ───────────────────
def compute(high: pd.DataFrame, close: pd.DataFrame, vol: pd.DataFrame, ath_prior: pd.Series,
            min_turnover: float, near_pct: float = C.NEAR_PCT, min_bars: int = C.MIN_BARS) -> tuple[pd.DataFrame, str]:
    """일봉 표(행=날짜, 열=티커)와 직전까지의 역사적 고점으로 신고가 판정을 냄."""
    high, close, vol = high.sort_index(), close.sort_index(), vol.sort_index()
    live = close.dropna(how="all")
    ref = live.index[-1]                       # 시장의 최신 거래일
    high, close, vol = high.loc[:ref], close.loc[:ref], vol.loc[:ref]
    last_h, last_c = high.iloc[-1], close.iloc[-1]
    prev_c = close.iloc[:-1].ffill().iloc[-1] if len(close) > 1 else last_c
    prior = high.iloc[:-1].tail(252)
    prior_max = prior.max()
    bars = close.notna().sum()
    turnover = (close * vol).tail(20).mean()
    ath_before = pd.concat([ath_prior.reindex(high.columns), high.iloc[:-1].max()], axis=1).max(axis=1)

    ok = last_c.notna() & last_h.notna() & (bars >= min_bars) & (turnover.fillna(0) >= min_turnover) & prior_max.notna()
    ok &= last_c <= last_h * 1.005          # 종가가 고가보다 높은 행은 시세 오류라 제외함
    h52 = ok & (last_h >= prior_max)
    ath = ok & (last_h >= ath_before)
    top52 = np.maximum(prior_max, last_h)
    near = ok & ~h52 & (last_c >= (1 - near_pct) * top52)
    df = pd.DataFrame({
        "close": last_c, "chg": (last_c / prev_c - 1) * 100, "high52": top52,
        "gap": (last_c / top52 - 1) * 100, "ath": np.maximum(ath_before, last_h),
        "turnover": turnover, "h52": h52, "is_ath": ath, "near": near, "ok": ok})
    return df, pd.Timestamp(ref).strftime("%Y-%m-%d")


# ── 수집 ─────────────────────────────────────────────
def download(tickers: list[str], **kw) -> pd.DataFrame:
    import yfinance as yf
    for i in range(3):
        try:
            df = yf.download(tickers, progress=False, auto_adjust=False, threads=True, group_by="column", **kw)
            if isinstance(df.columns, pd.MultiIndex) and len(df):
                return df
            if len(df) and len(tickers) == 1:
                df.columns = pd.MultiIndex.from_product([df.columns, tickers])
                return df
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5 * (i + 1))
    return pd.DataFrame()


def chunks(xs: list, n: int):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def daily(tickers: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, list[str]]:
    hs, cs, vs, failed = [], [], [], []
    for part in chunks(tickers, C.BATCH):
        df = download(part, period="1y", interval="1d")
        if df.empty:
            failed += part
            continue
        got = [t for t in part if t in df["Close"].columns and df["Close"][t].notna().any()]
        failed += [t for t in part if t not in got]
        hs.append(df["High"][got]); cs.append(df["Close"][got]); vs.append(df["Volume"][got])
        time.sleep(1)
    if not cs:
        raise RuntimeError("일봉을 하나도 받지 못함")
    return pd.concat(hs, axis=1), pd.concat(cs, axis=1), pd.concat(vs, axis=1), failed


def monthly_ath(tickers: list[str], before: pd.Timestamp) -> pd.Series:
    """이번 달 이전 월봉 고가의 최댓값(이번 달은 일봉이 채움)."""
    out = {}
    for part in chunks(tickers, C.BATCH):
        df = download(part, period="max", interval="1mo")
        if df.empty:
            continue
        h = df["High"]
        h = h[h.index < before.replace(day=1)]
        out.update(h.max().dropna().to_dict())
        time.sleep(1)
    return pd.Series(out, dtype=float)


def fx_rates() -> dict[str, float]:
    """1달러당 현지 통화. 실패한 통화는 빠짐."""
    df = download(list(FX_TICKERS.values()), period="5d", interval="1d")
    out = {"USD": 1.0}
    if not df.empty:
        last = df["Close"].ffill().iloc[-1]
        for cur, t in FX_TICKERS.items():
            if t in last and pd.notna(last[t]):
                out[cur] = float(last[t])
    return out


def hit_mcap(tickers: list[str]) -> dict[str, tuple[float, str]]:
    """시총이 목록에 없는 시장은 해당 종목만 야후에서 조회함."""
    import yfinance as yf

    def one(t):
        try:
            fi = yf.Ticker(t).fast_info
            return t, (float(fi["market_cap"]), str(fi["currency"]))
        except Exception:  # noqa: BLE001
            return t, None
    with ThreadPoolExecutor(8) as ex:
        return {t: v for t, v in ex.map(one, tickers) if v and v[0] == v[0]}


def load_universe(mkt: str, log: dict) -> pd.DataFrame:
    path = DATA / "universe" / f"{mkt}.csv"
    try:
        df = U.BUILDERS[mkt]()
        if len(df) < 50:
            raise RuntimeError(f"rows={len(df)}")
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
        log["universe"] = f"ok {len(df)}"
    except Exception as e:  # noqa: BLE001
        log["universe"] = f"FAIL {type(e).__name__}: {str(e)[:200]}"
        if not path.exists():
            raise
        df = pd.read_csv(path, dtype={"code": str})
        log["universe"] += f" → 직전 목록 {len(df)} 사용"
    return df


def run_market(mkt: str, refresh_ath: bool, fx: dict) -> dict:
    label, cur, min_to = C.MARKETS[mkt]
    log: dict = {"market": mkt}
    uni = load_universe(mkt, log).set_index("ticker")
    high, close, vol, failed = daily(list(uni.index))
    log["prices"] = f"{close.shape[1]}/{len(uni)} 수신"
    log["failed_sample"] = failed[:15]

    spath = DATA / "state" / f"{mkt}.csv"
    state = pd.read_csv(spath, index_col=0)["ath"] if spath.exists() and not refresh_ath else pd.Series(dtype=float)
    ref_ts = close.dropna(how="all").index[-1]
    need = [t for t in close.columns if t not in state.index]
    if need:
        state = pd.concat([state, monthly_ath(need, pd.Timestamp(ref_ts))])
        log["ath_init"] = len(need)

    res, asof = compute(high, close, vol, state, min_to)
    spath.parent.mkdir(parents=True, exist_ok=True)
    res["ath"].dropna().rename("ath").to_csv(spath)

    hits = res[res["ok"] & (res["h52"] | res["is_ath"] | res["near"])].join(uni, how="left")
    need_cap = [t for t in hits.index if not (hits.at[t, "mcap"] == hits.at[t, "mcap"])]
    caps = hit_mcap(need_cap) if need_cap else {}

    prev_path = DATA / "latest" / f"{mkt}.json"
    prev = json.loads(prev_path.read_text(encoding="utf-8")) if prev_path.exists() else {}
    if prev.get("asof") == asof:          # 같은 거래일 재실행이면 그 전날 목록과 비교함
        prev_hits = set(prev.get("prev_hits", []))
    else:
        prev_hits = {r["t"] for r in prev.get("rows", []) if r["h52"] or r["ath"]}

    rows = []
    for t, r in hits.iterrows():
        if r["mcap"] == r["mcap"]:
            cap_usd = r["mcap"] / fx.get(cur, float("nan"))
        elif t in caps:
            v, c = caps[t]
            div = 100 if c in ("GBp", "GBX", "ZAc", "ILA") else 1
            cap_usd = v / div / fx.get(c.upper() if div == 100 else c, float("nan")) if (c.upper() if div == 100 else c) in fx else float("nan")
        else:
            cap_usd = float("nan")
        rows.append({"t": t, "code": str(r["code"]), "n": r["name"], "s": r["sector"],
                     "c": round(float(r["close"]), 4), "chg": round(float(r["chg"]), 2), "gap": round(float(r["gap"]), 2),
                     "h52": bool(r["h52"]), "ath": bool(r["is_ath"]), "near": bool(r["near"]),
                     "cap": None if cap_usd != cap_usd else round(cap_usd / 1e8, 2),   # 억 달러
                     "new": bool((r["h52"] or r["is_ath"]) and t not in prev_hits)})
    rows.sort(key=lambda x: -(x["cap"] or 0))
    out = {"market": mkt, "label": label, "currency": cur, "asof": asof,
           "updated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
           "universe": int(res["ok"].sum()), "fx": fx.get(cur),
           "counts": {"ath": sum(r["ath"] for r in rows), "h52": sum(r["h52"] for r in rows), "near": sum(r["near"] for r in rows)},
           "prev_hits": sorted(prev_hits), "rows": rows}
    prev_path.parent.mkdir(parents=True, exist_ok=True)
    prev_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    hist = {k: out[k] for k in ("market", "asof", "universe", "counts")}
    hist["ath"] = [r["t"] for r in rows if r["ath"]]
    hist["h52"] = [r["t"] for r in rows if r["h52"]]
    hp = DATA / "history" / f"{asof}_{mkt}.json"
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps(hist, ensure_ascii=False), encoding="utf-8")
    log.update(asof=asof, counts=out["counts"], status="ok")
    return log


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--markets", default="")
    ap.add_argument("--group", default="")
    ap.add_argument("--refresh-ath", action="store_true")
    a = ap.parse_args()
    mkts = [m for m in a.markets.split(",") if m] or C.GROUPS.get(a.group) or list(C.MARKETS)
    fx = fx_rates()
    logs = []
    for m in mkts:
        try:
            logs.append(run_market(m, a.refresh_ath, fx))
        except Exception as e:  # noqa: BLE001  한 시장이 실패해도 나머지는 계속함
            logs.append({"market": m, "status": "FAIL", "error": f"{type(e).__name__}: {str(e)[:300]}",
                         "trace": traceback.format_exc()[-800:]})
        print(json.dumps(logs[-1], ensure_ascii=False)[:600])
    (DATA / "run_log.json").write_text(json.dumps(
        {"ran": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "markets": mkts, "fx": fx, "logs": logs},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "last_run_markets.txt").write_text(",".join(l["market"] for l in logs if l.get("status") == "ok"))


if __name__ == "__main__":
    main()
