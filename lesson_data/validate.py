import json, re, sys
from pathlib import Path
req = ["lesson","title","grammar_topics","target_structures","vocabulary","sample_dialogues","source_files","coverage_notes"]
raw = Path("raw"); bad = 0
def norm(s): return re.sub(r"[^\wáéíóúñü ]","",s.lower())
for n in range(1,12):
    d = json.load(open(f"lessons/lesson_{n:02d}.json"))
    miss=[k for k in req if k not in d or d[k] in ("",[],None)]
    assert d["lesson"]==n
    empty=[v for v in d["vocabulary"] if not all(isinstance(v.get(k),str) and v[k].strip() for k in ("es","en","theme"))]
    text = norm(" ".join(p.read_text() for p in (raw/f"lesson_{n:02d}").glob("*.txt") if not p.name.endswith("answerkey.txt")))
    text = re.sub(r"\s+"," ",text)
    notfound=[]
    for v in d["vocabulary"]:
        core = re.sub(r"^(el|la|los|las|un|una) ","",norm(re.split(r"[/(+]",v["es"])[0]).strip())
        if core and core not in text: notfound.append(v["es"])
    print(n, "missing:",miss, "empty:",len(empty), "vocab:",len(d["vocabulary"]), "not-verbatim:",len(notfound), notfound[:8])
    bad += len(miss)+len(empty)
sys.exit(1 if bad else 0)
