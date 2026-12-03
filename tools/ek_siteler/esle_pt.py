import json, collections
from esle import *
d = json.load(open("pt_liste.json"))["R"]
es = collections.defaultdict(list); coklu = 0
for key, items in d.items():
    kisa, slug = key.split("|")
    adaylar = kategori_modelleri(kisa, slug)
    for name, url, price, stok in items:
        uy = [x for x in adaylar if x.uyar(name, marka_kesin=True)]
        if len(uy) == 1:
            es[uy[0].id].append([name, url, price, stok])
        elif len(uy) > 1:
            coklu += 1
json.dump(es, open("pt_esles.json", "w"), ensure_ascii=False)
print("model:", len(es), "ilan:", sum(len(v) for v in es.values()), "çoklu:", coklu)
