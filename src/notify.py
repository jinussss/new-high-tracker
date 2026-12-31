"""이번 실행에서 갱신된 시장의 신고가 요약을 텔레그램 채널로 보냄.

환경변수 TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID가 없으면 메시지를 출력만 하고 끝냄.
"""
from __future__ import annotations

import html
import json
import os
import sys
from collections import Counter
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import config as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TOP = 10


def cap_txt(r: dict, d: dict) -> str:
    v = r.get("cap")
    if v is None:
        return ""
    if d["market"] == "KR" and d.get("fx"):
        w = v * d["fx"]
        return f" · {int(w // 1e4)}조 {w % 1e4:,.0f}억 원" if w >= 1e4 else f" · {w:,.0f}억 원"
    return f" · {v / 1e4:.2f}조 달러" if v >= 1e4 else f" · {v:,.0f}억 달러"


def line(r: dict, d: dict) -> str:
    mark = " 🆕" if r.get("new") else ""
    return f"• <b>{html.escape(str(r['n']))}</b> ({html.escape(str(r['code']))}) {r['chg']:+.1f}%{cap_txt(r, d)}{mark}"


def message(d: dict) -> str:
    rows, c = d["rows"], d["counts"]
    ath = [r for r in rows if r["ath"]]
    h52 = [r for r in rows if r["h52"] and not r["ath"]]
    new = sum(1 for r in rows if r.get("new"))
    out = [f"📈 <b>{d['label']} 신고가</b> ({d['asof']})",
           f"역사적 {c['ath']} · 52주 {c['h52']} · 근접 {c['near']} · 신규 진입 {new} (집계 {d['universe']:,}종목)"]
    sec = Counter(r["s"] for r in rows if r["h52"]).most_common(6)
    if sec:
        out += ["", "<b>52주 신고가 섹터</b>", " / ".join(f"{html.escape(str(s))} {n}" for s, n in sec)]
    if ath:
        out += ["", f"<b>역사적 신고가 시총 상위 {min(TOP, len(ath))}</b>"] + [line(r, d) for r in ath[:TOP]]
    if h52:
        out += ["", f"<b>52주 신고가 시총 상위 {min(TOP, len(h52))}</b>"] + [line(r, d) for r in h52[:TOP]]
    out += ["", f'<a href="{C.PAGES_URL}">대시보드에서 전체 목록 보기</a>']
    return "\n".join(out)


def main() -> None:
    p = ROOT / "data" / "last_run_markets.txt"
    mkts = [m for m in (p.read_text().strip().split(",") if p.exists() else []) if m]
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    api = f"https://api.telegram.org/bot{token}"
    # 진단 기록(비밀값은 남기지 않음): data/notify_log.json
    diag = {"token_present": bool(token), "chat_present": bool(chat),
            "chat_format": ("숫자" if (chat or "").lstrip("-").isdigit() else "@주소" if (chat or "").startswith("@") else "형식 이상") if chat else None,
            "chat_has_space": bool(chat) and chat != chat.strip(), "token_has_space": bool(token) and token != token.strip(),
            "markets": mkts, "results": []}
    token, chat = (token or "").strip(), (chat or "").strip()
    api = f"https://api.telegram.org/bot{token}"
    if token:
        try:
            g = requests.get(f"{api}/getMe", timeout=30).json()
            diag["bot"] = {"ok": g.get("ok"), "username": (g.get("result") or {}).get("username"), "error": g.get("description")}
        except Exception as e:  # noqa: BLE001
            diag["bot"] = {"ok": False, "error": type(e).__name__}
    for m in mkts:
        d = json.loads((ROOT / "data" / "latest" / f"{m}.json").read_text(encoding="utf-8"))
        text = message(d)[:4000]
        if not (token and chat):
            print(text, "\n---")
            continue
        r = requests.post(f"{api}/sendMessage", timeout=30, data={
            "chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"})
        print(m, r.status_code, r.text[:200] if r.status_code != 200 else "sent")
        diag["results"].append({"market": m, "status": r.status_code,
                                "error": None if r.status_code == 200 else r.json().get("description")})
    if token and chat and mkts and os.environ.get("SEND_HTML", "1") == "1":
        with open(ROOT / "docs" / "index.html", "rb") as f:
            r = requests.post(f"{api}/sendDocument", timeout=120, data={"chat_id": chat, "caption": "신고가 트래커 대시보드 파일"},
                              files={"document": ("신고가_트래커.html", f, "text/html")})
        print("doc", r.status_code)
        diag["results"].append({"document": r.status_code})
    (ROOT / "data" / "notify_log.json").write_text(json.dumps(diag, ensure_ascii=False, indent=1), encoding="utf-8")
    if token and chat and any(x.get("status", 200) != 200 for x in diag["results"]):
        sys.exit("텔레그램 전송 실패 — data/notify_log.json 확인")


if __name__ == "__main__":
    main()
