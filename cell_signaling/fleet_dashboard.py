"""Export a read-only, offline HTML snapshot of a synthetic ownership fleet."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def snapshot(path):
    """Use one SQLite read transaction. Never copy raw evidence or signal payloads."""
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute('BEGIN')
        assets = db.execute("""
            SELECT subject, org, outcome, status, cycle, due, expires, at, revision, escalated
            FROM assets ORDER BY status NOT IN ('open','pending','verified'),
            escalated DESC, org, subject
        """).fetchall()
        signals = db.execute("""
            SELECT subject, org, kind, status, source, destination, at, attempts,
                   correlation, signal_id, parent
            FROM fleet_outbox ORDER BY utc DESC, rowid DESC LIMIT 500
        """).fetchall()
        routes = db.execute("""
            SELECT source, destination, status, COUNT(*)
            FROM fleet_outbox GROUP BY source, destination, status
        """).fetchall()
        view = dict(assets=assets, signals=signals, routes=routes)
        # Count full case histories even when the detailed trace is windowed.
        events = db.execute("""
            SELECT subject, kind, utc, json_extract(payload, '$.cycle') AS cycle
            FROM fleet_outbox WHERE kind IN ('assigned','report','verified','closed')
            AND json_valid(payload) ORDER BY utc,rowid
        """)
        cases = {}
        for subject, kind, when, cycle in events:
            if cycle is None:
                continue
            case = cases.setdefault((subject, cycle), {})
            if kind == 'assigned':
                case.setdefault('assigned', when)
                case.pop('verified', None)
                case.pop('report', None)
            else:
                case[kind] = when
        if cases:
            from datetime import datetime
            def mean_hours(first, last):
                values = [(datetime.fromisoformat(c[last]) - datetime.fromisoformat(c[first]))
                          .total_seconds() / 3600 for c in cases.values() if last in c and first in c]
                return round(sum(values) / len(values), 2) if values else None
            view['cycles'] = [len(cases), sum('closed' in c for c in cases.values()),
                              sum(cycle > 1 for subject, cycle in cases),
                              mean_hours('assigned', 'verified'), mean_hours('report', 'verified')]
        return view


def write(path, output):
    data = json.dumps(snapshot(path), separators=(',', ':'), allow_nan=False)
    # HTML parses script end tags even in inert JSON. Render all values via textContent.
    html = PAGE.replace('@@DATA@@', data.replace('<', r'\u003c'))
    with Path(output).open('x', encoding='utf-8') as file:
        file.write(html)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Cell Signaling GRC · Ownership assurance</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#173039;background:#f2f5f5;font:15px/1.5 system-ui,sans-serif;
font-variant-numeric:tabular-nums}header{background:#10323b;color:white}
.wrap,main{width:min(1240px,94%);margin:auto}.wrap{padding:26px 0}
header small{color:#a6dfce;letter-spacing:.14em;font-weight:700}
h1{font-size:clamp(25px,4vw,39px);margin:5px 0;letter-spacing:-.035em}
h2{font-size:18px;margin:0 0 12px}section{background:white;margin:18px 0;border:1px solid #d7e1e3;
border-radius:12px;padding:20px;min-width:0}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}
.grid section{margin:0}.row,.controls{display:flex;flex-wrap:wrap;align-items:center;gap:9px}
.row{justify-content:space-between}.controls{margin:12px 0}
#metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:9px}
#metrics button{text-align:left;padding:12px 15px;border-top:4px solid var(--c);background:#f4f8f8}
strong{display:block;font-size:28px}button,select,input{font:inherit;color:inherit;background:white;
padding:7px 12px;border:1px solid #c6d4d7;border-radius:7px;max-width:100%}
button,select{cursor:pointer}button:hover:not(:disabled),button[aria-pressed=true]{background:#daf2ec;
box-shadow:0 0 0 1px #137467}button:disabled{opacity:.5;cursor:auto}
.scroll{overflow:auto}table{width:100%;border-collapse:collapse;white-space:nowrap;font-size:14px}
td,th{text-align:left;padding:9px 11px;border-bottom:1px solid #e5ebed}
th{background:#f2f6f7;color:#455e68;font-size:12px}tr:hover{background:#f5fafa}
td:first-child{font-weight:600}.chip{display:inline-block;padding:2px 9px;border-radius:5px;
background:#e7eff4;color:#284a63}.gap{background:#fce5e1;color:#a42d22}
.supported{background:#ddf4e9;color:#136051}.needs_review,.not_established{background:#fff0cd;color:#714305}
footer,#caption{color:#546b73;font-size:13px}footer{margin-bottom:30px}
@media(max-width:850px){.grid{grid-template-columns:1fr}section{padding:14px}input{width:100%}}
</style></head><body>
<header><div class="wrap"><small>CELL SIGNALING GRC &nbsp; / &nbsp; LOCAL SNAPSHOT</small>
<h1>Ownership assurance</h1><div id="summary"></div></div></header>
<main><noscript>Enable JavaScript to explore this offline report.</noscript>
<section><h2>Assessment outcomes</h2><div id="metrics"></div></section>
<div class="grid"><section><h2>Work and recovery</h2><div class="scroll"><table>
<thead><tr><th>Current state</th><th>Assets</th><th>Escalated and open</th></tr></thead>
<tbody id="work"></tbody></table></div></section>
<section><h2>Cell traffic</h2><div class="scroll"><table>
<thead><tr><th>Destination</th><th>Sent</th><th>Delivered here</th><th>Other inbound</th></tr></thead>
<tbody id="cells"></tbody></table></div></section></div>
<section id="history" hidden><h2>Recovery history</h2><div class="scroll"><table>
<thead><tr><th>Cycles</th><th>Closed</th><th>Repeat cycles</th><th>Mean assignment to verification (h)</th>
<th>Mean final report to verification (h)</th></tr></thead><tbody id="cycles"></tbody>
</table></div></section>
<section id="explore"><div class="row"><h2>Explore records</h2>
<div><button id="asset">Assets</button> <button id="signal">Signal trace</button></div></div>
<div class="controls"><input id="query" type="search" aria-label="Search records" placeholder="Search asset or organization">
<select aria-label="Filter by state" id="state"></select><select aria-label="Filter by outcome" id="result"></select>
<button id="reset">Clear filters</button></div><p id="caption"></p>
<div class="scroll"><table><thead id="headers"></thead><tbody id="rows"></tbody></table></div>
<div class="row controls"><span aria-live="polite" id="count"></span><div>
<button id="prev">Previous</button> <button id="next">Next</button></div></div></section>
<footer>Read-only synthetic snapshot · Counts describe recorded assessments, not enterprise compliance.
Regenerate this file to see changes. Signal traffic includes every recorded route.</footer></main>
<script type="application/json" id="data">@@DATA@@</script>
<script>
'use strict';
const el=id=>document.getElementById(id), fmt=n=>n.toLocaleString('en-US');
const {assets,signals,routes,cycles}=JSON.parse(el('data').textContent);
const pageSize=15, totals=new Map(), work=new Map();
let last=NaN, trace=false, offset=0;
function recordTime(value){const t=Date.parse(value);if(!isNaN(t)&&(isNaN(last)||last<t))last=t}
for(const a of assets){
  totals.set(a[2],(totals.get(a[2])||0)+1);
  const w=work.get(a[3])||[0,0]; w[0]++; if(a[3]==='open'&&a[9])w[1]++; work.set(a[3],w);
  recordTime(a[7]);
}
for(const s of signals)recordTime(s[6]);
const n=routes.reduce((sum,r)=>sum+r[3],0);
el('summary').textContent=fmt(assets.length)+' monitored asset'+(assets.length===1?'':'s')+
  ' · '+fmt(n)+' signal'+(n===1?'':'s')+
  (isNaN(last)?'':' · Latest activity '+new Date(last).toISOString().slice(0,16).replace('T',' ')+' UTC');
const label=s=>s.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
function row(target,values,head=false){
  const tr=el(target).insertRow();
  for(const [i,v] of values.entries()){
    const cell=document.createElement(head?'th':'td');tr.append(cell);
    const span=document.createElement('span');cell.append(span);
    if(i===2&&target==='rows'&&!trace)span.className='chip '+v;
    span.textContent=target==='rows'&&(i===2||i===3)?label(v):(v??'—');
  }
}
if(cycles){el('history').hidden=false;row('cycles',cycles.map(v=>v===null?'—':fmt(v)))}
for(const s of ['monitoring','open','pending','verified','closed',...work.keys()]){
  if(!work.has(s))continue;
  const w=work.get(s);row('work',[label(s),fmt(w[0]),s==='open'?fmt(w[1]):'—']);work.delete(s);
}
['Enterprise Governance','Asset Management','Identity Operations','Business Ownership',
 'Security Assurance','Technology Risk'].forEach((name,i)=>{
  const id='CELL-00'+(i+1);let sent=0,delivered=0,other=0;
  for(const [src,dst,status,k] of routes){
    if(src===id)sent+=k;
    if(dst===id){if(status==='delivered')delivered+=k;else other+=k}
  }
  row('cells',[id.slice(-2)+' · '+name,fmt(sent),fmt(delivered),fmt(other)]);
});
function options(id,title,values){
  el(id).replaceChildren(new Option(title,''));
  for(const s of new Set(values))el(id).add(new Option(label(s),s));
}
const outcomes=['supported','gap','not_established','needs_review'];
options('result','All outcomes',outcomes);
['',...outcomes].forEach((s,i)=>{
  const b=document.createElement('button'),big=document.createElement('strong');
  big.textContent=fmt(s?totals.get(s)||0:assets.length);
  b.style.setProperty('--c',['#284a63','#167766','#c54b43','#da9830','#7352a0'][i]);
  b.append(big,s?label(s):'All assets');el('metrics').append(b);
  b.onclick=()=>{mode(false,s);el('explore').scrollIntoView()};
});
function render(){
  const q=el('query').value.toLowerCase().trim(), state=el('state').value, outcome=el('result').value;
  const records=(trace?signals:assets).filter(r=>(!state||r[3]===state)&&(!outcome||r[2]===outcome)&&
    (!q||r.some(v=>typeof v==='string'&&v.toLowerCase().includes(q))));
  el('rows').replaceChildren();
  for(const r of records.slice(offset,offset+pageSize)){
    const values=r.slice();
    if(!trace)values[9]=r[3]==='open'&&r[9]?'Yes':'—';
    row('rows',values);
  }
  el('prev').disabled=offset===0;el('next').disabled=offset+pageSize>=records.length;
  el('count').textContent=records.length?fmt(offset+1)+'–'+fmt(Math.min(offset+pageSize,records.length))+
    ' of '+fmt(records.length):'No matching records';
}
function mode(useTrace,filter=''){
  trace=useTrace;offset=0;el('query').value='';
  el('query').placeholder=trace?'Search ID or correlation':'Search asset or organization';
  el('asset').setAttribute('aria-pressed',!trace);el('signal').setAttribute('aria-pressed',trace);
  el('result').hidden=trace;el('result').value=filter;
  options('state','All states',(trace?signals:assets).map(r=>r[3]));
  el('caption').textContent=trace?'Latest '+fmt(signals.length)+' of '+fmt(n)+' signals. Search a correlation ID to follow a chain within this window.':
    'Active work appears first. Scroll across to inspect deadlines and evidence review times.';
  el('headers').replaceChildren();
  row('headers',trace?['Subject','Organization','Signal','State','From','To','Time','Attempts','Correlation','ID','Parent']:
    ['Asset','Organization','Outcome','State','Cycle','Deadline','Next evidence check','Updated','Revision','Escalated'],true);
  render();
}
el('prev').onclick=()=>{offset-=pageSize;render()};el('next').onclick=()=>{offset+=pageSize;render()};
el('asset').onclick=()=>mode(false);el('signal').onclick=()=>mode(true);el('reset').onclick=()=>mode(trace);
for(const id of ['query','state','result'])el(id).oninput=()=>{offset=0;render()};
mode(false);
</script></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        write(args.database, args.output)
    except (sqlite3.Error, OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
