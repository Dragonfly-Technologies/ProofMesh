"""Conservative, read-only Solana payment evidence engine. Python 3.11+."""
import hashlib, json, re, time
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.parse import urlsplit

VERSION = "0.1.0"
GENESIS = "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d"
SYSTEM = "11111111111111111111111111111111"
TOKEN = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
U64 = 2**64-1

def b58_bytes(s):
    if not isinstance(s,str) or not 1<=len(s)<=100 or any(c not in B58 for c in s):
        raise ValueError("Invalid base58 identifier")
    n=0
    for c in s: n=n*58+B58.index(c)
    return b"\0"*(len(s)-len(s.lstrip("1"))) + n.to_bytes((n.bit_length()+7)//8,"big")

def key(s,n=32):
    if len(b58_bytes(s))!=n: raise ValueError(f"Expected a {n}-byte base58 identifier")
    return s

def encode58(b):
    n=int.from_bytes(b,"big"); out=""
    while n: n,r=divmod(n,58); out=B58[r]+out
    return "1"*(len(b)-len(b.lstrip(b"\0")))+out

def integer(x):
    if type(x) is int: n=x
    elif isinstance(x,str) and re.fullmatch(r"[0-9]{1,20}",x): n=int(x)
    else: raise ValueError("Invalid unsigned integer")
    if not 0<=n<=U64: raise ValueError("Integer out of range")
    return n

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()

def digest(obj): return hashlib.sha256(canonical(obj)).hexdigest()

def expectation(data):
    if not isinstance(data,dict): raise ValueError("Expected an object")
    if set(data)-{"invoice","signature","sender","recipient","asset","mint","decimals","amount"}:
        raise ValueError("Unexpected fields")
    invoice=data.get("invoice","")
    if not isinstance(invoice,str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}",invoice):
        raise ValueError("Use 1–64 letters, numbers, dots, underscores or hyphens for invoice ID.")
    asset=data.get("asset")
    if asset not in ("SOL","SPL"): raise ValueError("Choose SOL or SPL")
    decimals=9 if asset=="SOL" else integer(data.get("decimals"))
    if decimals>18: raise ValueError("Supported decimal precision: 0–18")
    mint=key(data.get("mint")) if asset=="SPL" else None
    amt=data.get("amount","")
    if not isinstance(amt,str) or not re.fullmatch(r"[0-9]{1,20}(\.[0-9]{1,18})?",amt):
        raise ValueError("Use a positive plain decimal amount, not scientific notation.")
    a,_,b=amt.partition(".")
    if len(b)>decimals: raise ValueError("Too many decimal places")
    units=integer(int(a)*10**decimals+int(b.ljust(decimals,"0") or "0"))
    if not units: raise ValueError("Amount must be greater than zero")
    source=key(data.get("sender")); dest=key(data.get("recipient"))
    if source==dest: raise ValueError("Sender and recipient must differ")
    return {"invoice":invoice,"signature":key(data.get("signature"),64),"sender":source,
        "recipient":dest,"asset":asset,"mint":mint,"decimals":decimals,"units":str(units)}

def finding(code,reason,**facts): return {"code":code,"reason":reason,"facts":facts}

def token_rows(rows,keys):
    if not isinstance(rows,list): raise ValueError("Token balance records unavailable")
    result={}
    for row in rows:
        i=integer(row["accountIndex"])
        if i>=len(keys) or i in result: raise ValueError("Invalid duplicate token index")
        raw=row["uiTokenAmount"]
        result[i]={"owner":key(row["owner"]),"mint":key(row["mint"]),
                   "decimals":integer(raw["decimals"]),"amount":integer(raw["amount"])}
    return result

def analyze(exp,status,tx):
    """Fail closed. Only direct System and legacy SPL token transfers are supported."""
    try:
        if status is None: return finding("not_found","Signature absent from this provider's history.")
        if "err" not in status: return finding("unverifiable","Status lacks execution result.")
        if status["err"] is not None: return finding("failed","On-chain execution failed.")
        if status.get("confirmationStatus")!="finalized": return finding("pending","Not finalized.")
        if tx is None: return finding("unverifiable","Finalized status but transaction unavailable.")
        if integer(status["slot"])!=integer(tx["slot"]):
            return finding("unverifiable","Status and transaction slots differ.")
        m=tx["meta"]
        if "err" not in m or m["err"] is not None:
            return finding("unverifiable","Execution metadata missing or inconsistent.")
        t=tx["transaction"]
        if t["signatures"][0]!=exp["signature"]: return finding("unverifiable","Returned signature differs.")
        msg=t["message"]
        keys=[key(k["pubkey"] if isinstance(k,dict) else k) for k in msg["accountKeys"]]
        if len(keys)!=len(set(keys)): raise ValueError("Duplicate account keys")
        ix=msg["instructions"]
        if not isinstance(ix,list): raise ValueError("Missing instructions")
        expected=int(exp["units"]); matches=[]
        if exp["asset"]=="SOL":
            if exp["recipient"] not in keys or exp["sender"] not in keys:
                return finding("mismatch","Sender or recipient absent.")
            pre=m["preBalances"]; post=m["postBalances"]
            if len(pre)!=len(keys) or len(post)!=len(keys): raise ValueError("Balance length mismatch")
            si=keys.index(exp["sender"]); di=keys.index(exp["recipient"])
            delta=integer(post[di])-integer(pre[di]); debit=integer(pre[si])-integer(post[si])
            for i in ix:
                p=i.get("parsed",{}); a=p.get("info",{}) if isinstance(p,dict) else {}
                if i.get("programId")==SYSTEM and isinstance(p,dict) and p.get("type")=="transfer" and a.get("source")==exp["sender"] and a.get("destination")==exp["recipient"]:
                    matches.append(integer(a.get("lamports")))
            if matches!=[expected] or delta!=expected or debit<expected:
                return finding("mismatch","Exact direct transfer and net receiver credit not established.",credit_units=str(delta),direct_transfers=[str(v) for v in matches])
            return finding("match","Exact finalized direct SOL transfer and net recipient credit observed.",
                slot=tx["slot"],credit_units=str(delta),debit_units=str(debit),program=SYSTEM)
        pre=token_rows(m["preTokenBalances"],keys); post=token_rows(m["postTokenBalances"],keys)
        for i in ix:
            p=i.get("parsed",{})
            if not isinstance(p,dict) or i.get("programId")!=TOKEN or p.get("type") not in ("transfer","transferChecked"): continue
            a=p["info"]
            if a.get("source") not in keys or a.get("destination") not in keys: continue
            s=keys.index(a["source"]); d=keys.index(a["destination"])
            if s==d or not all(j in rows for j in (s,d) for rows in (pre,post)): continue
            s0,s1,d0,d1=pre[s],post[s],pre[d],post[d]
            if any(x["mint"]!=exp["mint"] or x["decimals"]!=exp["decimals"] for x in (s0,s1,d0,d1)): continue
            if any(x["owner"]!=exp["sender"] for x in (s0,s1)) or any(x["owner"]!=exp["recipient"] for x in (d0,d1)): continue
            if p["type"]=="transferChecked":
                if a["mint"]!=exp["mint"] or integer(a["tokenAmount"]["decimals"])!=exp["decimals"]: continue
                amt=integer(a["tokenAmount"]["amount"])
            else: amt=integer(a["amount"])
            matches.append((amt,d1["amount"]-d0["amount"],s0["amount"]-s1["amount"],keys[s],keys[d]))
        if len(matches)!=1 or matches[0][:3]!=(expected,expected,expected):
            return finding("mismatch","Exact direct legacy SPL transfer, mint, owners and token balance deltas not established.")
        # Whole-wallet net amount must also equal the expected amount among reported balances.
        # Any new/closed matching token account is deliberately unsupported.
        relevant={j for j,row in list(pre.items())+list(post.items()) if row["mint"]==exp["mint"] and row["owner"] in (exp["sender"],exp["recipient"])}
        if any(j not in pre or j not in post for j in relevant):
            return finding("unverifiable","Newly created or closed relevant token account is unsupported.")
        if any((pre[j]["owner"],pre[j]["mint"],pre[j]["decimals"])!=(post[j]["owner"],post[j]["mint"],post[j]["decimals"]) for j in relevant):
            return finding("unverifiable","Token account identity changed during the transaction.")
        net=lambda owner:sum(post[j]["amount"]-pre[j]["amount"] for j in relevant if pre[j]["owner"]==owner)
        if net(exp["recipient"])!=expected or net(exp["sender"])!=-expected:
            return finding("mismatch","Reported aggregate wallet token changes differ.")
        return finding("match","Exact finalized legacy SPL transfer and reported token balance changes observed.",
            slot=tx["slot"],credit_units=str(expected),debit_units=str(expected),program=TOKEN,source_token=matches[0][3],destination_token=matches[0][4])
    except (KeyError,TypeError,ValueError,IndexError,AttributeError,OverflowError):
        return finding("unverifiable","Malformed or unsupported transaction evidence.")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def rpc(endpoint,method,params):
    u=urlsplit(endpoint)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.fragment:
        raise ValueError("Use an operator-configured HTTPS endpoint.")
    if method not in ("getGenesisHash","getSignatureStatuses","getTransaction"): raise ValueError("Read-only method required.")
    req=Request(endpoint,canonical({"jsonrpc":"2.0","id":1,"method":method,"params":params}),headers={"Content-Type":"application/json","User-Agent":"Dragonfly-ProofMesh/0.1"})
    with build_opener(NoRedirect()).open(req,timeout=8) as f:
        raw=f.read(4_000_001)
        if len(raw)>4_000_000: raise ValueError("RPC body too large")
    obj=json.loads(raw)
    if obj.get("id")!=1 or obj.get("jsonrpc")!="2.0" or "error" in obj or "result" not in obj: raise ValueError("RPC error")
    return obj["result"]

def observe(exp,endpoint,call=rpc):
    try:
        if call(endpoint,"getGenesisHash",[])!=GENESIS:
            return finding("wrong_network","Provider did not identify Solana mainnet.")
        sig=exp["signature"]
        st=call(endpoint,"getSignatureStatuses",[[sig],{"searchTransactionHistory":True}])["value"][0]
        tx=call(endpoint,"getTransaction",[sig,{"encoding":"jsonParsed","commitment":"finalized","maxSupportedTransactionVersion":0}]) if st and st.get("confirmationStatus")=="finalized" and st.get("err") is None else None
        return analyze(exp,st,tx)
    except Exception:
        return finding("unavailable","RPC timed out, rejected the request, or returned unusable data.")

def combine(exp,observations,mode="live"):
    # This is a trust-tier decision, not a cryptographic proof.
    findings=[o["finding"] for o in observations]
    if len(findings)==2 and findings[0]==findings[1] and findings[0]["code"]=="match":
        verdict="corroborated"
    elif findings and all(f["code"]=="match" for f in findings) and len(findings)==1:
        verdict="single_source"
    elif len(findings)==2 and findings[0]!=findings[1]:
        verdict="inconclusive"
    elif findings:
        verdict=findings[0]["code"]
    else: verdict="unavailable"
    payload={"schema":"dragonfly.proofmesh.evidence.v1","software":VERSION,"mode":mode,
             "network":"solana-mainnet" if mode=="live" else "synthetic",
             "created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
             "verdict":verdict,"expectation":exp,"observations":observations,
             "limitations":["Provider observations are not cryptographic consensus proofs.",
             "Matching a transfer does not prove identity, legal ownership, invoice intent, or recover funds.",
             "Invoice allocation is local; prior transfers and reuse in other ledgers are not excluded.",
             "This checksum detects content changes only; it is not a signature."]}
    return {"payload":payload,"sha256":digest(payload)}

def check_live(data,endpoints):
    exp=expectation(data)
    endpoints=list(dict.fromkeys(endpoints))[:2]
    # Separate hosts required for two-source tier; operators must ensure independent ownership.
    if len(endpoints)==2 and urlsplit(endpoints[0]).hostname==urlsplit(endpoints[1]).hostname: endpoints=endpoints[:1]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda e:observe(exp,e),endpoints))
    return combine(exp,[{"provider":f"RPC-{i+1} ({urlsplit(endpoints[i]).hostname or 'unknown'})","finding":f} for i,f in enumerate(results)])

def check_checksum(bundle):
    return isinstance(bundle,dict) and "payload" in bundle and bundle.get("sha256")==digest(bundle["payload"])
