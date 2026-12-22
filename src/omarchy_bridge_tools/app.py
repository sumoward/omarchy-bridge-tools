"""Local offline Bridge tools web app (stdlib only)."""
import json, os, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(os.environ.get("BRIDGE_TOOLS_DATA", Path.home()/".local/share/omarchy-bridge-tools/data.json"))
DEFAULT = {"boards": [], "convention": {
 "partnership":"Brian & Partner","system":"Acol","ntRange":"12-14","majors":"4-card majors",
 "openings":"1NT 12-14; 2C strong; 2D/H/S weak; 2NT 20-22",
 "responses":"Stayman, transfers over 1NT; limit raises; splinters",
 "overcalls":"Natural, 8-16; 1NT 15-18; Michaels; unusual NT",
 "doubles":"Takeout to 4H; negative to 3S; support doubles",
 "slam":"RKCB 1430; cue bids; Gerber over NT",
 "carding":"4th highest leads; attitude; count; Smith vs NT",
 "notes":"Editable — change to your partnership agreements."}}

HTML = r"""<!doctype html><html lang=en><head><meta charset=utf-8><title>Bridge Tools</title>
<style>
body{background:#fff1e5;color:#33302e;font-family:Georgia,serif;font-size:19px;margin:0}
header{background:#990f3d;color:#fff1e5;padding:18px 28px}h1{margin:0;font-size:34px}
nav button,button{background:#0d7680;color:white;border:0;padding:10px 16px;margin:4px;font-size:17px;cursor:pointer;border-radius:4px}
main{max-width:1100px;margin:auto;padding:22px}.card{background:#fff8f0;border:1px solid #d8c3b0;padding:20px;margin:16px 0}
input,select,textarea{font-size:18px;padding:8px;margin:4px;background:white;border:1px solid #999}
label{display:inline-block;margin:6px}table{border-collapse:collapse;width:100%}th,td{border:1px solid #c9b8a6;padding:8px;text-align:left}
.big{font-size:42px;color:#990f3d;font-weight:bold}.hidden{display:none}textarea{width:96%;min-height:56px}
@media print{nav,button{display:none}body{background:white}}
</style></head><body>
<header><h1>♠ Bridge Tools</h1><div>Scorer · Traveller · Convention Card — offline</div></header>
<main>
<nav><button onclick="show('scorer')">Scorer</button><button onclick="show('traveller')">Traveller</button><button onclick="show('card')">Convention Card</button></nav>

<section id=scorer class=card><h2>Duplicate Scorer</h2>
<label>Level <select id=level>1 2 3 4 5 6 7</select></label>
<label>Suit <select id=suit><option>C</option><option>D</option><option selected>H</option><option>S</option><option>NT</option></select></label>
<label>Declarer <select id=decl><option>N</option><option>S</option><option>E</option><option>W</option></select></label>
<label>Double <select id=dbl><option value=0>Undoubled</option><option value=1>Doubled</option><option value=2>Redoubled</option></select></label>
<label>Vuln <select id=vul><option value=0>Non-vul</option><option value=1>Vulnerable</option></select></label>
<label>Tricks taken <input id=tricks type=number min=0 max=13 value=10></label>
<label>Par / datum <input id=par type=number placeholder="optional"></label>
<div class=big id=result></div><div id=detail></div>
<button onclick="addToTraveller()">Add to traveller</button></section>

<section id=traveller class="card hidden"><h2>Traveller</h2>
<label>Board <input id=bnum type=number value=1 min=1></label>
<label>NS pair <input id=nsp size=5></label><label>EW pair <input id=ewp size=5></label>
<label>Lead <input id=lead size=4 placeholder="♠K"></label>
<p>Use Scorer then “Add to traveller”, or entries appear below. Matchpoints calculated per board.</p>
<div id=boards></div>
<button onclick="exportCSV()">Export CSV</button><button onclick="exportJSON()">Export JSON</button>
<button onclick="if(confirm('Clear traveller?')){state.boards=[];save();render()}">Clear</button></section>

<section id=card class="card hidden"><h2>Convention Card</h2><div id=conv></div>
<button onclick="save()">Save card</button><button onclick="window.print()">Print</button>
<button onclick="exportCard()">Export text</button></section>
</main>
<script>
let state={boards:[],convention:{}};
const $=id=>document.getElementById(id);
// fill levels
$('level').innerHTML=[1,2,3,4,5,6,7].map(i=>`<option ${i==4?'selected':''}>${i}</option>`).join('');
function show(id){['scorer','traveller','card'].forEach(x=>$(x).classList.toggle('hidden',x!=id))}
function score(level,suit,dbl,vul,tricks){
 let res=tricks-(6+level);
 if(res<0){let u=-res;if(!dbl)return -u*(vul?100:50);
  let pen=vul?([200,500,800][Math.min(u,3)-1]+Math.max(0,u-3)*300):([100,300,500,800][Math.min(u,4)-1]+Math.max(0,u-4)*300);
  return -pen*(dbl==2?2:1)}
 let base=suit=='NT'?40+30*(level-1):({C:20,D:20,H:30,S:30}[suit]*level);
 let trick=base*[1,2,4][dbl],s=trick+(trick>=100?(vul?500:300):50);
 if(level==6)s+=vul?750:500; if(level==7)s+=vul?1500:1000;
 if(dbl)s+=dbl==1?50:100;
 if(res>0)s+=res*(!dbl?(('HSNT'.includes(suit))?30:20):dbl==1?(vul?200:100):(vul?400:200));
 return s}
function imps(d){let b=[20,50,90,130,170,220,270,320,370,430,500,600,750,900,1100,1300,1500,1750,2000,2250,2500,3000,3500,4000];
 return Math.sign(d)*b.filter(x=>Math.abs(d)>=x).length}
function calc(){let l=+$('level').value,suit=$('suit').value,d=+$('dbl').value,v=+$('vul').value,t=+$('tricks').value;
 let s=score(l,suit,d,v,t),ns='NS'.includes($('decl').value)?s:-s;
 $('result').textContent=(s>=0?'+':'')+s+' to declaring side';
 let res=t-(6+l);$('detail').textContent=`${l}${suit}${d==1?'x':d==2?'xx':''} by ${$('decl').value}, ${res==0?'made exactly':res>0?'+'+res:res} · NS ${ns>=0?'+':''}${ns} / EW ${-ns>=0?'+':''}${-ns}`+($('par').value?` · vs par ${imps(ns-+$('par').value)} IMPs`:'');
 return{level:l,suit,dbl:d,vul:!!v,tricks:t,declarer:$('decl').value,score:s,ns}}
document.querySelectorAll('#scorer input,#scorer select').forEach(e=>e.oninput=calc);
function addToTraveller(){let c=calc();state.boards.push({board:+$('bnum').value,nsPair:$('nsp').value,ewPair:$('ewp').value,lead:$('lead').value,...c});save();render();show('traveller')}
function render(){let by={};state.boards.forEach(b=>{(by[b.board]=by[b.board]||[]).push(b)});
 let totals={};
 $('boards').innerHTML=Object.keys(by).sort((a,b)=>a-b).map(bn=>{let rows=by[bn];
  return `<h3>Board ${bn}</h3><table><tr><th>NS</th><th>EW</th><th>Contract</th><th>By</th><th>Lead</th><th>NS score</th><th>MP</th><th>%</th></tr>`+
  rows.map(r=>{let mp=rows.reduce((a,o)=>a+(r.ns>o.ns?2:r.ns==o.ns?1:0),0)-1;
   let pct=rows.length>1?(100*mp/(2*(rows.length-1))).toFixed(1):'100.0';
   totals[r.nsPair]=(totals[r.nsPair]||0)+mp;totals[r.ewPair]=(totals[r.ewPair]||0)+((2*(rows.length-1))-mp);
   return `<tr><td>${r.nsPair}</td><td>${r.ewPair}</td><td>${r.level}${r.suit}${r.dbl==1?'x':r.dbl==2?'xx':''}</td><td>${r.declarer}</td><td>${r.lead||''}</td><td>${r.ns}</td><td>${mp}</td><td>${pct}</td></tr>`}).join('')+'</table>'}).join('')
  +'<h3>Running matchpoint totals</h3>'+Object.entries(totals).map(([k,v])=>`Pair ${k}: ${v}`).join('<br>')}
function renderConv(){$('conv').innerHTML=Object.entries(state.convention).map(([k,v])=>
 `<label style="display:block">${k}<br><textarea data-k="${k}">${v}</textarea></label>`).join('');
 document.querySelectorAll('#conv textarea').forEach(t=>t.oninput=()=>state.convention[t.dataset.k]=t.value)}
async function load(){state=await(await fetch('/api/data')).json();calc();render();renderConv()}
async function save(){await fetch('/api/data',{method:'POST',body:JSON.stringify(state)});alert('Saved locally')}
function download(name,text){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text]));a.download=name;a.click()}
function exportCSV(){download('traveller.csv','board,nsPair,ewPair,contract,declarer,lead,nsScore\n'+state.boards.map(b=>[b.board,b.nsPair,b.ewPair,b.level+b.suit,b.declarer,b.lead,b.ns].join(',')).join('\n'))}
function exportJSON(){download('bridge-tools.json',JSON.stringify(state,null,2))}
function exportCard(){download('convention-card.txt',Object.entries(state.convention).map(([k,v])=>k+': '+v).join('\n'))}
load();
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path=="/api/data":
            data=DEFAULT
            if DATA.exists():
                try: data=json.loads(DATA.read_text())
                except Exception: pass
            body=json.dumps(data).encode(); ct="application/json"
        else:
            body=HTML.encode(); ct="text/html; charset=utf-8"
        self.send_response(200); self.send_header("Content-Type",ct); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        n=int(self.headers.get("Content-Length",0)); data=json.loads(self.rfile.read(n) or b"{}")
        DATA.parent.mkdir(parents=True,exist_ok=True); DATA.write_text(json.dumps(data,indent=2))
        body=b'{"ok":true}'; self.send_response(200); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(body))); self.end_headers(); self.wfile.write(body)

def main():
    port=int(os.environ.get("BRIDGE_TOOLS_PORT","8795"))
    srv=ThreadingHTTPServer(("127.0.0.1",port),H)
    print(f"Bridge Tools http://127.0.0.1:{port}/",flush=True)
    if os.environ.get("BRIDGE_TOOLS_NO_BROWSER")!="1":
        webbrowser.open(f"http://127.0.0.1:{port}/")
    srv.serve_forever()
if __name__=="__main__": main()
