#!/usr/bin/env python3
"""Otomatik kataloğu modeller.json'a ekler ve bütün sitelerin ilanlarını eşleştirip ek_<tarih>.json yazar.

Girdiler (ham2/):
  katalog_aday.json   yeni model adayları (katalog.py)
  ty_detay.json       Trendyol ürün sayfaları: içerik no → {n,b,g,cat,img,r,at,bc,o}
  hb_kat.json         Hepsiburada kategori taraması: kategori → sku → [ad,url,fiyat,eski,satıcı,marka,yorum,çoksatıcı]
  n11_cift.json, mm_cift.json   marka+kategori aramaları
  pt_*.json, tk_*.json, vt_*.json  marka+kategori sayfaları (eski ve yeni tarama)
Çıktılar:
  ucuzucuz/data/kaynak/modeller.json (yeni modeller eklenir, eskiler aynen kalır)
  ucuzucuz/data/kaynak/ham/ek_<tarih>.json
"""
import collections
import json
import re
import sys

sys.path.insert(0, "/home/claude/ham2")
from esle import Model, norm, tl_sayi, MODEL as ESKI_MODEL  # noqa: E402
from ozellik import cikar  # noqa: E402
from ad_temizle import temizle, ayni_urun, kume_anahtar, guclu_kodlar  # noqa: E402

H = "/home/claude/ham2/"
KAYNAK = "/home/claude/ucuzucuz/data/kaynak/"
TARIH = sys.argv[1] if len(sys.argv) > 1 else "2026-12-03"
ALT, UST = 0.6, 1.6  # referans fiyata göre kabul aralığı


def slug(s):
    s = (s or "").replace("İ", "i").replace("I", "ı").lower().translate(str.maketrans("çğıöşüâäéè", "cgiosuaaee"))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


GENEL = {"serisi", "series", "pro", "plus", "max", "ultra", "lite", "mini", "smart", "akilli", "kablosuz", "sarjli",
         "dikey", "robot", "vacuum", "watch", "band", "buds", "air", "fryer", "airfryer", "turbo", "elektrikli"}


def desen_yap(kat, model, anahtar):
    """Model anahtarından başlık deseni: harf/rakam geçişlerinde boşluk serbest.
    Kısa kodlarda (HX1, VB5) modeldeki seri adı da (Triflex) başlıkta aranır."""
    k = anahtar
    parca = re.findall(r"[a-z]+|\d+", k)
    d = r"\b" + " ?".join(re.escape(p) for p in parca) + r"(?!\d)"
    if len(k) <= 4:
        seri = [t for t in norm(model).split() if t.isalpha() and len(t) >= 4 and t not in GENEL and t not in k]
        d = "".join(r"(?=.*\b" + re.escape(t) + r")" for t in seri[:2]) + d
    if kat == "akilli-saat":
        mt = re.search(r"(\d{2}) mm$", model)
        if mt and k.endswith(mt.group(1)):
            govde = re.findall(r"[a-z]+|\d+", k[: -len(mt.group(1))])
            d = r"\b" + " ?".join(re.escape(p) for p in govde) + r"(?!\d)(?=.*\b" + mt.group(1) + r" ?mm)"
    return d


def garanti_ay(at):
    for k, v in at:
        if k and "Garanti Süresi" in k:
            m = re.search(r"(\d+)\s*(yıl|yil|ay)", (v or "").lower())
            if m:
                return int(m.group(1)) * (12 if m.group(2).startswith("y") else 1)
    return None


def main():
    aday = json.load(open(H + "katalog_aday.json"))
    det = json.load(open(H + "ty_detay.json"))
    mjs = json.load(open(KAYNAK + "modeller.json"))
    eski = [m for m in mjs["modeller"] if not m.get("otomatik")]
    eski_id = {m["id"] for m in eski}

    yeni_modeller, ek = [], collections.defaultdict(lambda: collections.defaultdict(list))
    # sabahki model başı aramalar (eski 245 model için n11, MediaMarkt, Teknosa, Vatan, PttAVM) korunur
    for kod, d in json.load(open(H + "ek_sabah.json")).items():
        for pid, v in d.items():
            ek[kod][pid] += v
    rapor = collections.Counter()
    # 1) adayları topla, adlarını temizle
    girdiler = []
    for a in aday:
        if a.get("mevcut") or "yid" not in a:
            continue
        ciftler = [(c, det[str(c)]) for c in a.get("secilen", []) if str(c) in det] \
            or [(c, det[str(c)]) for c in a.get("c", []) if str(c) in det]
        if not ciftler:
            rapor["detay_yok"] += 1
            continue
        marka = re.split(r"\s+-", a["marka"])[0].strip()
        ad = temizle(marka, a["model"], a["kat"])
        if not ad:
            rapor["ad_bozuk"] += 1
            continue
        girdiler.append({"a": a, "marka": marka, "ad": ad, "ciftler": ciftler})
    # 2) aynı ürünün tekrarlarını birleştir (aynı kategori ve marka içinde)
    gruplar = collections.defaultdict(list)
    for g in girdiler:
        gruplar[(g["a"]["kat"], norm(g["marka"]))].append(g)
    kumeler = []
    for gs in gruplar.values():
        yerel = []
        for g in gs:
            for k in yerel:
                if any(ayni_urun(g["ad"], h["ad"]) for h in k):
                    k.append(g)
                    break
            else:
                yerel.append([g])
        kumeler += yerel
    rapor["tekrar_birlesen"] = len(girdiler) - len(kumeler)
    # 3) modelleri yaz (sitede aynı adresi üretecek ad tekrarları alınmaz)
    adres = {slug(f"{m['marka']} {m['model']}") for m in eski}
    eski_kod = collections.defaultdict(set)
    for m in eski:
        eski_kod[(m["kategori"], norm(m["marka"]))] |= guclu_kodlar(m["model"])
    no = 1001
    for k in kumeler:
        bas0 = max(k, key=lambda g: (len(kume_anahtar(g["ad"])), g["a"].get("rc") or 0))
        sl = slug(f"{bas0['marka']} {bas0['ad']}")
        if sl in adres:
            rapor["adres_tekrari"] += 1
            continue
        if guclu_kodlar(bas0["ad"]) & eski_kod[(bas0["a"]["kat"], norm(bas0["marka"]))]:
            rapor["eski_tekrar"] += 1
            continue
        adres.add(sl)
        bas = max(k, key=lambda g: (len(kume_anahtar(g["ad"])), g["a"].get("rc") or 0))
        a = bas["a"]
        ciftler, gor = [], set()
        for g in sorted(k, key=lambda g: -(g["a"].get("rc") or 0)):
            for c, d in g["ciftler"]:
                if c not in gor:
                    gor.add(c)
                    ciftler.append((c, d))
        detaylar = [d for _, d in ciftler]
        while f"P{no}" in eski_id:
            no += 1
        pid = f"P{no}"
        no += 1
        d0 = max(detaylar, key=lambda d: (d.get("r") or [0, 0])[1])
        at = d0.get("at") or []
        specs = cikar(a["kat"], d0.get("n", "") + " " + a["ornek"], at)
        gtin = next((b for d in detaylar for b in d.get("bc", []) if re.fullmatch(r"\d{8,14}", b or "")), "")
        desenler = list(dict.fromkeys(desen_yap(g["a"]["kat"], g["ad"], g["a"]["anahtar"]) for g in k))
        m = {"id": pid, "kategori": a["kat"], "marka": bas["marka"], "model": bas["ad"], "gtin": gtin, "aciklama": "",
             "specs": specs, "garanti_ay": garanti_ay(at) or 24, "ty": [],
             "hb_ara": f"{bas['marka']} {bas['ad']}",
             "hb_desen": desenler[0] if len(desenler) == 1 else "(?:" + "|".join(desenler) + ")",
             "otomatik": 1}
        yeni_modeller.append(m)
        # Trendyol teklifleri (ek dosyası, bugünün tarihiyle); aynı satıcı aynı fiyatı iki kez göstermesin
        gorulen = set()
        for cid, d in ciftler:
            yol = f"/{slug(bas['marka'])}/{slug(d.get('n', ''))[:80]}-p-{cid}"
            for ad, fiyat, stok, bedava, mid, puan in d.get("o", []):
                if not fiyat or (ad, fiyat) in gorulen:
                    continue
                gorulen.add((ad, fiyat))
                ek["TY"][pid].append([ad, None, fiyat, 0 if bedava else None, yol + (f"?merchantId={mid}" if mid else ""),
                                      1 if stok else 0, puan, d.get("img", ""), d.get("n", "")])
        rapor["yeni"] += 1

    # eşleştirme için bütün modeller
    hepsi = {m["id"]: Model(m) for m in eski + yeni_modeller}
    by_km = collections.defaultdict(list)
    for x in hepsi.values():
        by_km[(x.kat, norm(x.m["marka"]))].append(x)
        for t in x.markalar:
            if t != norm(x.m["marka"]):
                by_km[(x.kat, t)].append(x)

    # referans fiyat: yeni modellerde Trendyol tekliflerinin en düşüğü, eskilerde son anlık görüntü
    ref = json.load(open(H + "ref.json"))
    for pid, offs in ek["TY"].items():
        st = [o[2] for o in offs if o[5]]
        if st:
            ref[pid] = [min(st)]

    def aday_modeller(kat, marka_metni, baslik):
        mk = norm(marka_metni or "")
        c = list(by_km.get((kat, mk), []))
        if not c:
            b = norm(baslik)
            for (k2, mk2), xs in by_km.items():
                if k2 == kat and mk2 and re.search(r"\b" + re.escape(mk2) + r"\b", b):
                    c += xs
        return c

    def tek_esle(kat, baslik, marka="", gtin="", marka_kesin=False):
        uy = [x for x in aday_modeller(kat, marka, baslik) if x.uyar(baslik, marka_alani=marka, gtin=gtin, marka_kesin=marka_kesin)]
        uy = list({x.id: x for x in uy}.values())
        return uy[0] if len(uy) == 1 else None

    def ekle(kod, x, satir):
        r = ref.get(x.id)
        f = satir[2]
        if r and not (ALT * r[0] <= f <= UST * r[0]):
            rapor[kod + "_fiyat_disi"] += 1
            return
        ek[kod][x.id].append(satir)
        rapor[kod] += 1

    # Hepsiburada kategori taraması
    hb = json.load(open(H + "hb_kat.json"))
    for kat, items in hb.items():
        for sku, (ad, url, fiyat, eskif, satici, marka, yorum, coklu) in items.items():
            if not fiyat:
                continue
            x = tek_esle(kat, ad, marka)
            if x:
                ekle("HB", x, [satici or "Hepsiburada", eskif if eskif and eskif > fiyat else None, fiyat, None, url, 1, None, "", ad])

    # n11 ve MediaMarkt marka+kategori aramaları
    KAT_KW = {"robot süpürge": "robot-supurge", "dikey süpürge": "dikey-supurge", "airfryer": "airfryer",
              "kahve makinesi": "kahve-makinesi", "televizyon": "televizyon", "akıllı saat": "akilli-saat",
              "bluetooth kulaklık": "kulaklik", "elektrikli scooter": "e-scooter", "elektrikli bisiklet": "e-bisiklet",
              "taşınabilir güç istasyonu": "guc-istasyonu"}

    def kat_bul(q):
        for kw, k in KAT_KW.items():
            if q.endswith(kw):
                return k, q[: -len(kw)].strip()
        return None, None

    n11 = json.load(open(H + "n11_cift.json"))["R"]
    for key, items in n11.items():
        kat, mq = kat_bul(key.split("|")[0])
        if not kat:
            continue
        for t, price, old, seller, free, url, stock, brand in items:
            if not price:
                continue
            x = tek_esle(kat, t, brand or "")
            if x:
                liste = tl_sayi(old)
                ekle("N11", x, [seller, liste if liste and liste > price else None, price, 0 if free else None, url,
                                1 if (stock or 0) > 0 else 0, None, "", t])
    mm = json.load(open(H + "mm_cift.json"))["R"]
    for key, items in mm.items():
        kat, mq = kat_bul(key.split("|")[0])
        if not kat:
            continue
        for t, price, seller, rating, ship, url, stock in items:
            if not price or not stock:
                continue
            x = tek_esle(kat, t)
            if x:
                ekle("MM", x, [seller or "MediaMarkt", None, price, ship, url, 1, None, "", t])

    # Teknosa, Vatan, PttAVM marka+kategori sayfaları (eski + yeni tarama)
    KISA = {"air": "airfryer", "aki": "akilli-saat", "dik": "dikey-supurge", "e-b": "e-bisiklet", "e-s": "e-scooter",
            "kah": "kahve-makinesi", "kul": "kulaklik", "rob": "robot-supurge", "tel": "televizyon", "guc": "guc-istasyonu"}
    for f in ("tk_ham.json", "tk2_ham.json"):
        try:
            d = json.load(open(H + f))["R"]
        except FileNotFoundError:
            continue
        for key, items in d.items():
            kat = KISA[key.split("|")[0]]
            for name, url, price, liste, shop, ean, stok, free, brand in items:
                if stok != "Y" or not price:
                    continue
                x = tek_esle(kat, name, brand or "", ean or "", marka_kesin=True)
                if x:
                    satici = "Teknosa" if (shop or "").strip().upper() == "TEKNOSA" else (shop or "").strip()
                    ekle("TK", x, [satici, liste if liste and liste > price else None, price, 0 if free == "Y" else None,
                                   url.split("?")[0], 1, None, "", name])
    for f in ("vt_ham.json", "vt2_ham.json"):
        try:
            d = json.load(open(H + f))["R"]
        except FileNotFoundError:
            continue
        for key, items in d.items():
            kat = KISA[key.split("|")[0]]
            for name, url, price, sepet, eskif, kod, stok in items:
                fiyat = min(v for v in (price, sepet) if v) if (price or sepet) else None
                if not fiyat or not stok:
                    continue
                x = tek_esle(kat, f"{name} {kod}")
                if x:
                    liste = max(v for v in (price, eskif) if v)
                    ekle("VT", x, ["Vatan", liste if liste > fiyat + 0.5 else None, fiyat, None, url, 1, None, "", name])
    # PttAVM: satıcı adı ürün sayfasından geldiği için yalnız önceki taramadaki eşleşmeler (ek_pt) + yeni taramada
    # listeden gelen fiyat ("PttAVM satıcısı") kullanılmaz; yeni tarama için ürün sayfası okunacak listeyi yaz
    pt_hedef = []
    for f in ("pt_liste.json", "pt2_liste.json"):
        try:
            d = json.load(open(H + f))["R"]
        except FileNotFoundError:
            continue
        for key, items in d.items():
            kisa, sl = key.split("|")
            kat = KISA[kisa]
            for name, url, price, stok in items:
                if not price:
                    continue
                x = tek_esle(kat, name, marka_kesin=False)
                r = ref.get(x.id) if x else None
                if x and (not r or ALT * r[0] <= price <= UST * r[0]):
                    pt_hedef.append([x.id, name, url, price])
    json.dump(pt_hedef, open(H + "pt_hedef.json", "w"), ensure_ascii=False)
    try:
        ptd = json.load(open(H + "pt_detay_hepsi.json"))
    except FileNotFoundError:
        ptd = {}
    for mid, name, url, price in pt_hedef:
        dd = ptd.get(url.rsplit("-p-", 1)[1])
        if not dd:
            continue
        ad, fiyat, yuksek, satici, kargo, stokta, img = dd
        if fiyat and satici and stokta and hepsi[mid].uyar(ad or name, marka_kesin=True):
            ekle("PT", hepsi[mid], [satici.strip(), yuksek if yuksek and yuksek > fiyat + 0.5 else None, float(fiyat),
                                     0 if kargo == 0 else None, url, 1, None, img or "", ad or name])

    # yeni modellerden hiç teklifi olmayanları alma
    teklifli = {pid for kod in ek for pid, v in ek[kod].items() if any(o[5] for o in v)}
    son_yeni = [m for m in yeni_modeller if m["id"] in teklifli]
    rapor["teklifsiz_yeni"] = len(yeni_modeller) - len(son_yeni)
    gecerli = {m["id"] for m in eski} | {m["id"] for m in son_yeni}
    ek_out = {kod: {pid: v for pid, v in d.items() if pid in gecerli} for kod, d in ek.items()}

    mjs["modeller"] = eski + son_yeni
    json.dump(mjs, open(KAYNAK + "modeller.json", "w"), ensure_ascii=False, indent=1)
    json.dump(ek_out, open(KAYNAK + f"ham/ek_{TARIH}.json", "w"), ensure_ascii=False, indent=0)
    print(dict(rapor))
    print("model:", len(mjs["modeller"]), "yeni:", len(son_yeni), "PT hedef:", len(pt_hedef))
    for kod, d in ek_out.items():
        print(kod, "model", len(d), "ilan", sum(len(v) for v in d.values()))


if __name__ == "__main__":
    main()
