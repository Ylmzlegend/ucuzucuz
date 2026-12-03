import json, collections
from esle import *
ref = json.load(open("ref.json"))
d = json.load(open("n11_ham.json"))["R"]
ek = {}; say = collections.Counter(); ornek = []
for mid, items in d.items():
    x = MODEL[mid]; r = ref.get(mid)
    out = []
    for t, price, old, seller, free, url, stock, off, brand, img in items:
        if not x.uyar(t, marka_alani=brand or ""):
            continue
        say["desen"] += 1
        if r and not (0.6 * r[0] <= price <= 1.6 * r[0]):
            say["fiyat_disi"] += 1
            continue
        liste = tl_sayi(old)
        out.append([seller, liste if liste and liste > price else None, price, 0 if free else None, url,
                    1 if (stock or 0) > 0 else 0, None, img or "", t])
    if out:
        ek[mid] = out; say["model"] += 1; say["ilan"] += len(out)
        ornek.append((mid, x.m["marka"] + " " + x.m["model"], out[0][8][:80], out[0][2], r[0] if r else None))
json.dump(ek, open("ek_n11.json", "w"), ensure_ascii=False)
print(dict(say))
import random; random.seed(2)
for o in random.sample(ornek, 25): print(o)
