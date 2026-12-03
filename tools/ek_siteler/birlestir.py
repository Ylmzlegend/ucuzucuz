import json
ek = {kod: json.load(open(f"ek_{ad}.json")) for kod, ad in
      [("N11", "n11"), ("MM", "mm"), ("TK", "tk"), ("VT", "vt"), ("PT", "pt")]}
json.dump(ek, open("/home/claude/ucuzucuz/data/kaynak/ham/ek_2026-12-03.json", "w"), ensure_ascii=False, indent=0)
for k, v in ek.items():
    print(k, "model", len(v), "ilan", sum(len(x) for x in v.values()))
