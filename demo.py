"""Explicitly synthetic transactions. Never use as payment receipts."""
from engine import *
SENDER=encode58(bytes([7])*32); RECIPIENT=encode58(bytes([8])*32); SIG=encode58(bytes([9])*64)
MINT=encode58(bytes([10])*32); STOKEN=encode58(bytes([11])*32); DTOKEN=encode58(bytes([12])*32)
def fixture(asset="SOL"):
    data={"invoice":"DEMO-001","sender":SENDER,"recipient":RECIPIENT,"signature":SIG,"asset":asset,"amount":"2.5","mint":MINT,"decimals":"6"}
    exp=expectation(data)
    status={"slot":123456,"confirmationStatus":"finalized","err":None}
    if asset=="SOL":
        ix={"programId":SYSTEM,"parsed":{"type":"transfer","info":{"source":SENDER,"destination":RECIPIENT,"lamports":2500000000}}}
        tx={"slot":123456,"transaction":{"signatures":[SIG],"message":{"accountKeys":[SENDER,RECIPIENT,SYSTEM],"instructions":[ix]}},"meta":{"err":None,"preBalances":[3000010000,100,1],"postBalances":[500005000,2500000100,1]}}
    else:
        def row(i,owner,amt):
            return {"accountIndex":i,"owner":owner,"mint":MINT,"uiTokenAmount":{"amount":str(amt),"decimals":6}}
        ix={"programId":TOKEN,"parsed":{"type":"transferChecked","info":{"source":STOKEN,"destination":DTOKEN,"mint":MINT,"tokenAmount":{"amount":"2500000","decimals":6}}}}
        tx={"slot":123456,"transaction":{"signatures":[SIG],"message":{"accountKeys":[STOKEN,DTOKEN,TOKEN],"instructions":[ix]}},"meta":{"err":None,"preTokenBalances":[row(0,SENDER,5000000),row(1,RECIPIENT,0)],"postTokenBalances":[row(0,SENDER,2500000),row(1,RECIPIENT,2500000)]}}
    return data,exp,status,tx

def run_demo(case):
    asset="SPL" if case=="spl" else "SOL"
    data,exp,st,tx=fixture(asset)
    if case=="wrong_amount": exp=expectation({**data,"amount":"3"})
    if case=="pending": st["confirmationStatus"]="confirmed"
    if case=="failed": st["err"]={"InstructionError":[0,"Custom"]}
    if case not in ("sol","spl","wrong_amount","pending","failed","disagree","outage"):
        raise ValueError("Unknown scenario")
    a=analyze(exp,st,tx); b=a
    if case=="disagree": b=finding("not_found","Signature absent from this provider's history.")
    if case=="outage": b=finding("unavailable","Synthetic provider outage.")
    return combine(exp,[{"provider":"Fixture A","finding":a},{"provider":"Fixture B","finding":b}],"demo")
