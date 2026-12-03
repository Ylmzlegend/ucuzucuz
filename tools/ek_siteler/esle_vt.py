import json, collections
from esle import *
ref = json.load(open("ref.json"))
d = json.load(open("vt_ham.json"))["R"]
es = collections.defaultdict(dict); say = collections.Counter()
for key, items in d.items():
    kisa, slug, _ = key.split("|")
    adaylar = kategori_modelleri(kisa, slug)
    for name, url, price, sepet, eski, kod, stok in items:
        baslik = f"{name} {kod}"
        uy = [x for x in adaylar if x.uyar(baslik)]
        if len(uy) != 1:
            say["coklu" if uy else "yok"] += 1; continue
        x = uy[0]; r = ref.get(x.id)
        fiyat = min(v for v in (price, sepet) if v) if (price or sepet) else None
        if not fiyat: continue
        say["desen"] += 1
        if not stok:
            say["stok_yok"] += 1; continue
        if r and not (0.6 * r[0] <= fiyat <= 1.6 * r[0]):
            say["fiyat_disi"] += 1; continue
        liste = max(v for v in (price, eski) if v)
        es[x.id][url] = ["Vatan", liste if liste > fiyat + 0.5 else None, fiyat, None, url, 1, None, "", name]
ek = {k: list(v.values()) for k, v in es.items()}
json.dump(ek, open("ek_vt.json", "w"), ensure_ascii=False)
say["model"] = len(ek); say["ilan"] = sum(len(v) for v in ek.values())
print(dict(say))
import random; random.seed(5)
for mid in random.sample(sorted(ek), min(20, len(ek))):
    o = ek[mid][0]; print(mid, MODEL[mid].m["marka"], MODEL[mid].m["model"], "=>", o[8][:70], o[2], o[1], ref.get(mid, [None])[0])
