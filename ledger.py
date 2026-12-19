"""Local atomic allocation: repeat signatures cannot credit another invoice."""
import sqlite3,json
from engine import digest,check_checksum

class Ledger:
    def __init__(self,path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS allocations(signature TEXT PRIMARY KEY, invoice TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL, evidence TEXT NOT NULL)")
    def record(self,bundle):
        if not check_checksum(bundle): raise ValueError("Invalid evidence checksum")
        p=bundle["payload"]
        if p["mode"]!="live" or p["verdict"]!="corroborated": return bundle
        exp=p["expectation"]; fp=digest(exp)
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            old=db.execute("SELECT fingerprint,evidence FROM allocations WHERE signature=? OR invoice=?",(exp["signature"],exp["invoice"])).fetchall()
            if old:
                if len(old)==1 and old[0][0]==fp:
                    return json.loads(old[0][1])
                q={**p,"verdict":"allocation_conflict","limitations":p["limitations"]+["This signature or invoice has already been allocated in this local ledger."]}
                return {"payload":q,"sha256":digest(q)}
            db.execute("INSERT INTO allocations VALUES (?,?,?,?)",(exp["signature"],exp["invoice"],fp,json.dumps(bundle)))
        return bundle
    def history(self):
        with sqlite3.connect(self.path) as db:
            return [json.loads(r[0]) for r in db.execute("SELECT evidence FROM allocations ORDER BY rowid DESC LIMIT 100")]
