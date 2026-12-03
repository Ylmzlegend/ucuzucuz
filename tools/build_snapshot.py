#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tarayıcıdan toplanan ham veriyi (data/kaynak/ham/) tek bir anlık görüntüye çevirir.

Kullanım:
  python tools/build_snapshot.py 2026-12-01
  → data/kaynak/2026-12-01.json  (sonra: python tools/import_snapshot.py data/kaynak/2026-12-01.json)

Girdiler:
  data/kaynak/modeller.json           takip edilen modeller, özellikleri ve Trendyol ilan yolları
  data/kaynak/ham/ty_<tarih>.json     Trendyol ilanları: ilan no → {img, gt, ga, o:[[satıcı, fiyat, stok, kargo_bedava, merchantId, puan]]}
  data/kaynak/ham/hb_<tarih>.json     Hepsiburada: model id → [{h, t, img, main, r, rq, fs, st,
                                      ls:[[satıcı, ekrandaki fiyat, herkese uygulanan sepet fiyatı, sıra]]}]
  data/kaynak/ham/ek_<tarih>.json     diğer siteler (n11, MediaMarkt, Teknosa, Vatan, PttAVM), eşleştirilmiş:
                                      platform kodu → model id → [[satıcı, liste fiyatı, ödenecek fiyat,
                                      kargo (0 ücretsiz, null bilinmiyor), adres, stok (1/0), puan (10 üzerinden
                                      ya da null), görsel, ilan başlığı]]

Kurallar (README'deki veri kurallarıyla aynı):
  - Trendyol "Kargo Bedava" ise kargo 0, değilse bilinmiyor (boş).
  - Hepsiburada ilanında ücretsiz kargo yazıyorsa 0, değilse bilinmiyor.
  - Hepsiburada'da herkese uygulanan sepet indirimi fiyata yansır; Premium'a özel indirim yansımaz.
  - Garanti türü yalnızca ilanda yazıyorsa "resmi" olur.
  - Aynı modelin en düşük teklifinin 1,5 katından pahalı ilanlar (set, yanlış eşleşme) alınmaz.
  - Ortancanın yarısından ucuz ilan (aksesuar, yanlış eşleşme) da alınmaz.
  - Puanı olmayan (0) veya 10'dan az değerlendirmeli satıcı puanı gösterilmez.
"""
import json
import re
import statistics
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
KAYNAK = ROOT / "data" / "kaynak"
RESMI_TY = re.compile(r"resmi|tr garantili|türkiye garantili", re.I)
RESMI_BASLIK = re.compile(r"t[uü]rkiye[- ]garantili|resmi distrib[uü]t[oö]r|tr garantili", re.I)
AKSESUAR = re.compile(r"uyumlu|kumanda|yedek parça|filtre seti", re.I)
PAHALI_ORAN = 1.5
UCUZ_ORAN = 0.5
MIN_PUAN_ADET = 10
HB_SATICI = 8


def tl(n):
    return f"{round(n):,}".replace(",", ".") + " TL"


def son_ham(onek, tarih):
    """O günün ham dosyası, yoksa o günden önceki en yenisi. Teklifler kendi kontrol tarihini taşır."""
    adaylar = sorted(p for p in (KAYNAK / "ham").glob(f"{onek}_*.json") if p.stem.split("_", 1)[1] <= tarih)
    if not adaylar:
        return {}, tarih
    p = adaylar[-1]
    return json.loads(p.read_text(encoding="utf-8")), p.stem.split("_", 1)[1]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    tarih = sys.argv[1]
    modeller = json.loads((KAYNAK / "modeller.json").read_text(encoding="utf-8"))["modeller"]
    ty, ty_t = son_ham("ty", tarih)
    hb, hb_t = son_ham("hb", tarih)
    ek, ek_t = son_ham("ek", tarih)

    urunler, rapor = [], []
    for m in modeller:
        teklifler = {}  # (platform, satıcı) → teklif; aynı satıcının en ucuz ilanı kalır
        gorsel = ""

        def ekle(t):
            k = (t[0], t[1].strip().lower())
            if k not in teklifler or (t[9], -t[2]) > (teklifler[k][9], -teklifler[k][2]):
                teklifler[k] = t

        for ilan in m.get("ty", []):
            no = ilan["yol"].split("-p-")[-1]
            r = ty.get(no)
            if not r:
                rapor.append(f"{m['id']}: Trendyol ilanı {no} bu taramada yok")
                continue
            gorsel = gorsel or r.get("img", "")
            resmi = bool(RESMI_TY.search(r.get("gt", ""))) or bool(RESMI_BASLIK.search(ilan["yol"]))
            for ad, fiyat, stok, bedava, mid, puan in r["o"]:
                if not fiyat:
                    continue
                yol = ilan["yol"] + (f"?merchantId={mid}" if mid else "")
                notlar = [ilan.get("not", "")]
                if resmi and not RESMI_TY.search(r.get("gt", "")):
                    notlar.append("İlan başlığında Türkiye garantili yazıyor")
                ekle(["TY", ad.strip(), round(fiyat, 2), 0 if bedava else None,
                      "resmi_uretici" if resmi else "belirsiz", r.get("ga") or m.get("garanti_ay"),
                      yol, ". ".join(n for n in notlar if n), puan or None, 1 if stok else 0, ty_t])

        for c in hb.get(m["id"], []):
            if AKSESUAR.search(c.get("t", "")):
                continue
            gorsel = gorsel or c.get("img", "")
            resmi = bool(RESMI_BASLIK.search(c.get("t", "")))
            # ürün sayfasındaki tüm satıcılar: [satıcı, ekranda yazan fiyat, herkese uygulanan sepet fiyatı, sıra]
            for ad, liste_f, sepet_f, _sira in sorted(c["ls"], key=lambda x: x[2])[:HB_SATICI]:
                ana = ad == c.get("main")
                notlar = []
                if sepet_f < liste_f - 0.5:
                    notlar.append(f"Sepette %{round((1 - sepet_f / liste_f) * 100)} indirimli fiyat "
                                  f"(liste fiyatı {tl(liste_f)})")
                if resmi:
                    notlar.append("İlanda Türkiye garantili yazıyor")
                puan = c.get("r") if ana and (c.get("rq") or 0) >= MIN_PUAN_ADET else None
                yol = c["h"] if ana else f'{c["h"]}?magaza={quote(ad)}'
                ekle(["HB", ad.strip(), round(sepet_f, 2), 0 if (ana and c.get("fs")) else None,
                      "resmi_uretici" if resmi else "belirsiz", None, yol, ". ".join(notlar), puan,
                      1 if (c.get("st", 1) or not ana) else 0, hb_t])

        for kod, ilanlar in ek.items():
            for ad, liste_f, fiyat, kargo, yol, stok, puan, img, baslik in ilanlar.get(m["id"], []):
                if not fiyat or AKSESUAR.search(baslik or ""):
                    continue
                gorsel = gorsel or img or ""
                resmi = bool(RESMI_BASLIK.search(baslik or ""))
                notlar = []
                if liste_f and fiyat < liste_f - 0.5:
                    notlar.append(f"İndirimli fiyat (liste fiyatı {tl(liste_f)})")
                if resmi:
                    notlar.append("İlanda Türkiye garantili yazıyor")
                ekle([kod, ad.strip(), round(fiyat, 2), kargo, "resmi_uretici" if resmi else "belirsiz", None,
                      yol, ". ".join(notlar), puan, 1 if stok else 0, ek_t])

        liste = sorted(teklifler.values(), key=lambda t: (-t[9], t[2]))
        stokta = [t[2] for t in liste if t[9]]
        if stokta:
            taban = statistics.median(stokta) * UCUZ_ORAN
            for t in [t for t in liste if t[2] < taban]:
                rapor.append(f"{m['id']}: {t[0]} {t[1]} {tl(t[2])} ortancanın çok altında (yanlış ürün olabilir), alınmadı")
            liste = [t for t in liste if t[2] >= taban]
            tavan = min(t[2] for t in liste if t[9]) * PAHALI_ORAN
            for t in [t for t in liste if t[2] > tavan]:
                rapor.append(f"{m['id']}: {t[0]} {t[1]} {tl(t[2])} en düşüğün 1,5 katından pahalı, alınmadı")
            liste = [t for t in liste if t[2] <= tavan]
        if not liste:
            rapor.append(f"{m['id']} {m['model']}: hiç teklif yok")
        urunler.append({k: m[k] for k in ("id", "kategori", "marka", "model", "gtin", "specs", "aciklama")}
                       | {"gorsel": gorsel, "teklifler": liste})

    snap = {
        "tarih": tarih,
        "aciklama": ("Trendyol, Hepsiburada, n11, MediaMarkt, Teknosa, Vatan ve PttAVM sayfalarından tarayıcıyla okunan fiyatlar. Teklif: "
                     "[platform, satıcı, fiyat, kargo (0 ücretsiz, null bilinmiyor), garanti_tipi, garanti_ay, yol, "
                     "not, satıcı puanı (10 üzerinden, null yok), stok (1/0), kontrol tarihi]. gorsel: ilanın ürün fotoğrafı."),
        "urunler": urunler,
    }
    out = KAYNAK / f"{tarih}.json"
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(u["teklifler"]) for u in urunler)
    print(f"{out.relative_to(ROOT)}: {len(urunler)} model, {n} teklif")
    for r in rapor:
        print("  -", r)


if __name__ == "__main__":
    main()
