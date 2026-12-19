"""Offline checksum check. Does not authenticate the provider or payment."""
import argparse,json
from engine import check_checksum
p=argparse.ArgumentParser(description=__doc__);p.add_argument("path");a=p.parse_args()
try:
    with open(a.path,"rb") as f: raw=f.read(1_000_001)
    if len(raw)>1_000_000: raise ValueError("File too large")
    b=json.loads(raw)
    valid=check_checksum(b)
    print("Checksum matches (integrity only)." if valid else "Checksum mismatch.")
    if valid:
        print("Mode:",b["payload"].get("mode"),"| Reported verdict:",b["payload"].get("verdict"))
        print("Re-query independent RPCs before relying on a payment claim.")
    raise SystemExit(0 if valid else 1)
except (ValueError,OSError,TypeError,KeyError) as e:
    print("Cannot read evidence:",e);raise SystemExit(2)
