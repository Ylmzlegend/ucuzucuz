import json, collections
from esle import *
ref = json.load(open("ref.json"))
aday = json.load(open("pt_aday.json"))
det = json.load(open("pt_detay.json"))["D"]
ek = collections.defaultdict(list); say = collections.Counter()
for mid, items in aday.items():
    x = MODEL[mid]; r = ref.get(mid)
    for name, url, price, stok in items:
        pid = url.rsplit("-p-", 1)[1]
        dd = det.get(pid)
        if not dd:
            say["detay_yok"] += 1; continue
        ad, fiyat, yuksek, satici, kargo, stokta, img = dd
        if not fiyat or not satici:
            say["eksik"] += 1; continue
        if not x.uyar(ad or name, marka_kesin=True):
            say["sayfa_uymadi"] += 1; continue
        if not stokta:
            say["stok_yok"] += 1; continue
        if r and not (0.6 * r[0] <= fiyat <= 1.6 * r[0]):
            say["fiyat_disi"] += 1; continue
        ek[mid].append([satici.strip(), yuksek if yuksek and yuksek > fiyat + 0.5 else None, float(fiyat),
                        0 if kargo == 0 else None, url, 1, None, img or "", ad or name])
json.dump(ek, open("ek_pt.json", "w"), ensure_ascii=False)
say["model"] = len(ek); say["ilan"] = sum(len(v) for v in ek.values())
print(dict(say))
