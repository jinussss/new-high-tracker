"""data/latest/*.json을 한 파일짜리 대시보드(docs/index.html)로 만듦. 데이터가 파일 안에 들어 있어 내려받아도 그대로 열림."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import config as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

TEMPLATE = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>신고가 트래커</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--line:#e3e6ea;--ink:#1c2430;--sub:#6b7684;--accent:#2f5d8a;--hl:#fff3b8;--sky:#dcefff;--gray:#eceff2;--up:#c0392b;--dn:#1f6fb2}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",Dotum,sans-serif;font-size:14px;line-height:1.5}
header{padding:16px 16px 8px}h1{font-size:20px;margin:0 0 4px}.sub{color:var(--sub);font-size:12px}
.tabs{display:flex;gap:6px;overflow-x:auto;padding:8px 16px;position:sticky;top:0;background:var(--bg);z-index:5;border-bottom:1px solid var(--line)}
.tab,.chip{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:6px 14px;white-space:nowrap;cursor:pointer;font:inherit;color:var(--ink)}
.tab.on{background:var(--accent);color:#fff;border-color:var(--accent);font-weight:700}.chip.on{background:var(--sky);border-color:#9cc4ea;font-weight:700}
main{padding:12px 16px 40px;max-width:1200px;margin:0 auto}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:10px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center}.card b{display:block;font-size:22px}.card span{color:var(--sub);font-size:12px}
.bar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:10px 0}
input[type=search]{flex:1;min-width:160px;border:1px solid var(--line);border-radius:999px;padding:7px 14px;font:inherit}
.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:12px;margin-bottom:12px}
table{width:100%;border-collapse:collapse}th,td{padding:7px 10px;text-align:center;border-bottom:1px solid var(--line);white-space:nowrap}
th{background:var(--gray);font-weight:700;cursor:pointer;position:sticky;top:0}td.n{font-weight:600}tr:last-child td{border-bottom:0}
.up{color:var(--up)}.dn{color:var(--dn)}.tag{display:inline-block;border-radius:6px;padding:1px 7px;font-size:12px;margin:0 2px}
.t-ath{background:var(--hl);font-weight:700}.t-52{background:var(--sky)}.t-near{background:var(--gray)}.t-new{border:1px solid #d8b84a;font-weight:700}
details{margin-bottom:8px}summary{cursor:pointer;padding:8px 12px;background:var(--card);border:1px solid var(--line);border-radius:10px;font-weight:700}
summary small{color:var(--sub);font-weight:400;margin-left:6px}details[open] summary{border-radius:10px 10px 0 0}details .wrap{border-radius:0 0 12px 12px;border-top:0}
.note{color:var(--sub);font-size:12px;margin:8px 0}
</style></head><body>
<header><h1>신고가 트래커</h1><div class="sub" id="stamp"></div></header>
<div class="tabs" id="tabs"></div><main id="main"></main>
<script>
const DATA=__DATA__, ORDER=__ORDER__;
const CATS=[["ath","역사적 신고가"],["h52","52주 신고가"],["near","신고가 근접"]];
let cur="ALL", cat="ath", view="sector", q="", sortKey="cap", sortDir=-1;
const $=s=>document.querySelector(s), esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fmtCap=(v,m)=>{if(v==null)return"-";if(m==="KR"&&DATA.KR&&DATA.KR.fx){const w=v*DATA.KR.fx;return w>=1e4?(Math.floor(w/1e4)+"조 "+Math.round(w%1e4).toLocaleString()+"억 원"):Math.round(w).toLocaleString()+"억 원"}return v>=1e4?(v/1e4).toFixed(2)+"조 달러":v.toLocaleString(undefined,{maximumFractionDigits:1})+"억 달러"};
const pct=v=>`<span class="${v>0?"up":v<0?"dn":""}">${v>0?"+":""}${v.toFixed(2)}%</span>`;
const tags=r=>(r.ath?'<span class="tag t-ath">역사적</span>':"")+(r.h52?'<span class="tag t-52">52주</span>':"")+(r.near?'<span class="tag t-near">근접</span>':"")+(r.new?'<span class="tag t-new">신규</span>':"");
function tabs(){$("#tabs").innerHTML=[["ALL","전체 요약"],...ORDER.filter(m=>DATA[m]).map(m=>[m,DATA[m].label])].map(([k,l])=>`<button class="tab ${k===cur?"on":""}" data-k="${k}">${l}</button>`).join("");
 document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{cur=b.dataset.k;q="";draw()})}
function table(rows,m){const cols=[["n","종목"],["code","티커"],["s","섹터"],["c","종가"],["chg","등락률"],["gap","52주 고점 대비"],["cap","시가총액"],["tag","구분"]];
 const rs=[...rows].sort((a,b)=>{const x=a[sortKey]??-1e18,y=b[sortKey]??-1e18;return (x>y?1:x<y?-1:0)*sortDir});
 return `<div class="wrap"><table><thead><tr>${cols.map(([k,l])=>`<th data-k="${k}">${l}</th>`).join("")}</tr></thead><tbody>${rs.map(r=>`<tr><td class="n">${esc(r.n)}</td><td>${esc(r.code)}</td><td>${esc(r.s)}</td><td>${r.c.toLocaleString()}</td><td>${pct(r.chg)}</td><td>${r.gap.toFixed(2)}%</td><td>${fmtCap(r.cap,m)}</td><td>${tags(r)}</td></tr>`).join("")||'<tr><td colspan="8">해당 종목 없음</td></tr>'}</tbody></table></div>`}
function bind(){document.querySelectorAll("th[data-k]").forEach(h=>h.onclick=()=>{const k=h.dataset.k;if(k==="tag")return;sortDir=(sortKey===k)?-sortDir:(k==="n"||k==="s"||k==="code"?1:-1);sortKey=k;draw()});
 document.querySelectorAll(".chip[data-c]").forEach(b=>b.onclick=()=>{cat=b.dataset.c;draw()});
 document.querySelectorAll(".chip[data-v]").forEach(b=>b.onclick=()=>{view=b.dataset.v;draw()});
 const s=$("#q");if(s){s.oninput=()=>{q=s.value;draw();const n=$("#q");n.focus();n.setSelectionRange(q.length,q.length)}}}
function summary(){const ms=ORDER.filter(m=>DATA[m]);let h=`<div class="wrap"><table><thead><tr><th>시장</th><th>기준일</th><th>집계 종목</th><th>역사적 신고가</th><th>52주 신고가</th><th>근접</th><th>52주 신고가 비율</th></tr></thead><tbody>`;
 h+=ms.map(m=>{const d=DATA[m];return `<tr><td class="n">${d.label}</td><td>${d.asof}</td><td>${d.universe.toLocaleString()}</td><td><span class="tag t-ath">${d.counts.ath}</span></td><td><span class="tag t-52">${d.counts.h52}</span></td><td>${d.counts.near}</td><td>${(d.counts.h52/Math.max(d.universe,1)*100).toFixed(1)}%</td></tr>`}).join("")+"</tbody></table></div>";
 h+='<p class="note">시장별 역사적 신고가 시총 상위 10개임.</p>';
 for(const m of ms){const top=DATA[m].rows.filter(r=>r.ath).slice(0,10);h+=`<details open><summary>${DATA[m].label}<small>역사적 신고가 ${DATA[m].counts.ath}개</small></summary>${table(top,m)}</details>`}
 return h}
function market(m){const d=DATA[m];let rows=d.rows.filter(r=>r[cat]);if(q){const k=q.toLowerCase();rows=rows.filter(r=>(r.n+" "+r.code+" "+r.s).toLowerCase().includes(k))}
 let h=`<div class="cards">${CATS.map(([k,l])=>`<div class="card"><b>${d.counts[k]}</b><span>${l}</span></div>`).join("")}<div class="card"><b>${d.universe.toLocaleString()}</b><span>집계 종목</span></div></div>`;
 h+=`<div class="bar">${CATS.map(([k,l])=>`<button class="chip ${k===cat?"on":""}" data-c="${k}">${l}</button>`).join("")}<span style="width:8px"></span><button class="chip ${view==="sector"?"on":""}" data-v="sector">섹터별</button><button class="chip ${view==="all"?"on":""}" data-v="all">전체 목록</button><input type="search" id="q" placeholder="종목, 티커, 섹터 검색" value="${esc(q)}"></div>`;
 if(view==="all")h+=table(rows,m);else{const g={};rows.forEach(r=>(g[r.s]=g[r.s]||[]).push(r));
  h+=Object.entries(g).sort((a,b)=>b[1].length-a[1].length).map(([s,rs],i)=>`<details ${i<3||q?"open":""}><summary>${esc(s)}<small>${rs.length}개</small></summary>${table(rs,m)}</details>`).join("")||'<p class="note">해당 종목 없음.</p>'}
 return h+`<p class="note">기준일 ${d.asof}, 시가총액은 ${m==="KR"?"원화":"달러"} 환산 기준이며 「신규」는 직전 거래일에는 신고가가 아니었던 종목임.</p>`}
function draw(){tabs();$("#main").innerHTML=cur==="ALL"?summary():market(cur);bind()}
$("#stamp").textContent="갱신 "+Object.values(DATA).map(d=>d.label+" "+d.asof).join(" · ");draw();
</script></body></html>"""


def main() -> None:
    data = {}
    for m in C.MARKETS:
        p = ROOT / "data" / "latest" / f"{m}.json"
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            d.pop("prev_hits", None)
            data[m] = d
    html = (TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/"))
            .replace("__ORDER__", json.dumps(list(C.MARKETS))))
    out = ROOT / "docs" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"docs/index.html {len(html) / 1024:.0f} KB, 시장 {list(data)}")


if __name__ == "__main__":
    main()
