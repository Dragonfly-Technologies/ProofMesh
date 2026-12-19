from pathlib import Path
import json
from demo import run_demo
w=Path("web");html=(w/"index.html").read_text()
html=html.replace('<link rel="stylesheet" href="/style.css"><script src="/app.js" defer></script>','<style>'+ (w/"style.css").read_text()+'</style>')
html=html.replace('<button class="tab" data-view="live">Live verification</button>','').replace('<button class="tab" data-view="history">Allocations</button>','')
html=html.replace('Local service</span>','Offline synthetic demo</span>')
html=html.replace('Awaiting a check','Awaiting a synthetic check').replace('Run a synthetic case or enter a public transaction.','Choose a scenario and run the check.')
html=html.replace('Experimental local build · Not security audited','Offline preview · Synthetic evidence only')
fixtures={k:run_demo(k) for k in ("sol","spl","wrong_amount","pending","failed","disagree","outage")}
js=(w/"app.js").read_text()
a=js.index('async function api(');b=js.index('function showError',a)
js=js[:a]+'const fixtures='+json.dumps(fixtures,separators=(",",":"))+';async function api(path,body){if(path==="/api/demo")return fixtures[body.case];if(path==="/api/health")return {rpc_configured:0};throw Error("Offline synthetic demo only.");}\n'+js[b:]
js=js.replace('h.rpc_configured===2?"2 RPC configured":"1 RPC configured"','"Offline demo · no RPC"')
html=html.replace('</body>','<script>'+js+'</script></body>')
Path("Dragonfly-ProofMesh-Demo.html").write_text(html)
