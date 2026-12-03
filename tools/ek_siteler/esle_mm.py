import json, collections
from esle import *
ref = json.load(open("ref.json"))
d = json.load(open("mm_ham.json"))["R"]
ek = {}; say = collections.Counter(); ornek = []
for mid, items in d.items():
    x = MODEL[mid]; r = ref.get(mid)
    out = []
    for t, price, seller, rating, ship, url, stock, status, assort, pid, img in items:
        if not price or not x.uyar(t):
            continue
        say["desen"] += 1
        if not stock:
            say["stok_yok"] += 1
            continue
        if r and not (0.6 * r[0] <= price <= 1.6 * r[0]):
            say["fiyat_disi"] += 1
            continue
        out.append([seller or "MediaMarkt", None, price, ship if ship is not None else None, url, 1, None, img or "", t])
    if out:
        ek[mid] = out; say["model"] += 1; say["ilan"] += len(out)
        ornek.append((mid, x.m["marka"] + " " + x.m["model"], out[0][8][:70], out[0][0], out[0][2], r[0] if r else None))
json.dump(ek, open("ek_mm.json", "w"), ensure_ascii=False)
print(dict(say))
import random; random.seed(3)
for o in random.sample(ornek, min(25, len(ornek))): print(o)
