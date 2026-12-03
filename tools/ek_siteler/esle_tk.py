import json, collections
from esle import *
ref = json.load(open("ref.json"))
d = json.load(open("tk_ham.json"))["R"]
es = collections.defaultdict(list); say = collections.Counter()
for key, items in d.items():
    kisa, slug, _ = key.split("|")
    adaylar = kategori_modelleri(kisa, slug)
    for name, url, price, liste, shop, ean, stok, free, brand in items:
        uy = [x for x in adaylar if x.uyar(name, marka_alani=brand or "", gtin=ean, marka_kesin=True)]
        if len(uy) != 1:
            say["coklu" if uy else "yok"] += 1
            continue
        x = uy[0]; r = ref.get(x.id)
        say["desen"] += 1
        if stok != "Y":
            say["stok_yok"] += 1; continue
        if r and not (0.6 * r[0] <= price <= 1.6 * r[0]):
            say["fiyat_disi"] += 1; continue
        satici = "Teknosa" if (shop or "").strip().upper() == "TEKNOSA" else (shop or "").strip()
        es[x.id].append([satici, liste if liste and liste > price else None, price, 0 if free == "Y" else None,
                         url.split("?")[0], 1, None, "", name])
ek = {k: v for k, v in es.items()}
json.dump(ek, open("ek_tk.json", "w"), ensure_ascii=False)
say["model"] = len(ek); say["ilan"] = sum(len(v) for v in ek.values())
print(dict(say))
import random; random.seed(4)
for mid in random.sample(sorted(ek), min(20, len(ek))):
    o = ek[mid][0]; print(mid, MODEL[mid].m["marka"], MODEL[mid].m["model"], "=>", o[8][:70], o[0], o[2], ref.get(mid, [None])[0])
