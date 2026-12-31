#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tarayıcı taramasının sonucunu (tools/tarayici/topla.js) sitenin verisine işler.

Kullanım:
  python tools/fiyat_yenile.py KLASOR 2026-12-31
  KLASOR içinde site başına bir dosya: trendyol.com.json, hepsiburada.com.json, ...
  Dosya biçimi: { ürün yolu: {d: http durumu, u: yönlendiği yol, t: başlık, g: görsel, p: [ürün puanı, adet],
                              m: 1 ise yalnızca mağazada satılıyor,
                              o: [[satıcı, liste fiyatı, ödenecek fiyat, kargo, stok, satıcı puanı, satıcı kimliği, yol]]} }

Ne yapar:
  - offers.csv'deki her linki taramadaki sonuçla eşler: fiyat, stok, kargo, satıcı puanı ve yeni satıcılar güncellenir.
  - link_kurallari.csv: adı benzeyen farklı modellerin linklerini ayırır (taşır ya da atlar).
  - Kapanmış ya da başka ürüne dönmüş linkin teklifi silinir. Okunamayan sayfanın eski teklifi eski tarihiyle kalır
    (14 günden eskiyse site onu "en ucuz" hesabına katmaz).
  - puanlar.csv: ürünü satın alanların Trendyol ve Hepsiburada'daki puanı (iki sitede de yalnızca alanlar puan verebiliyor).
  - fiyat_gecmisi.csv: ürünün o günkü en düşük fiyatı, önerilen satıcının fiyatı, ortalama satıcı fiyatı ve satıcı sayısı.
"""
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build import DATA, TEKLIF_SUTUN, gecmise_yaz, read_table, slugify, write_table  # noqa: E402

SITE = {
    "trendyol.com": ("TY", "Trendyol"), "hepsiburada.com": ("HB", "Hepsiburada"), "n11.com": ("N11", "n11"),
    "mediamarkt.com.tr": ("MM", "MediaMarkt"), "teknosa.com": ("TK", "Teknosa"),
    "vatanbilgisayar.com": ("VT", "Vatan"), "pttavm.com": ("PT", "PttAVM"),
}
AKSESUAR = re.compile(r"yedek parça|filtre seti|yenilenmiş|teşhir|outlet|ikinci el", re.I)
PAHALI_ORAN, UCUZ_ORAN = 1.5, 0.5
PUAN_SITE = {"TY", "HB"}  # yalnızca satın alanların puan verebildiği siteler
TR = str.maketrans("çğıöşüâîû", "cgiosuaiu")


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.replace("İ", "i").replace("I", "ı").lower().translate(TR)).strip()


def benzer(eski_yol, yeni_baslik, yeni_yol=""):
    """Link başka sayfaya döndüyse: eski adresteki rakamlı model kodlarının yarısı yeni sayfada da geçmeli.
    "hd928596" ile "HD9285/96" aynı sayılsın diye boşluksuz hâline de bakılır."""
    def ad(yol):
        son = yol.split("?")[0].rsplit("/", 1)[-1].removesuffix(".html").strip("_")
        return norm(re.sub(r"(-pm?-[A-Za-z0-9]+|-\d{6,})$", "", son))
    yeni = norm(yeni_baslik) + " " + ad(yeni_yol)
    b, bitisik = yeni.split(), yeni.replace(" ", "")
    eski = ad(eski_yol).split()
    kod = [t for t in eski if re.search(r"\d", t)] or eski
    if any(len(t) >= 6 and re.search(r"[a-z]", t) and re.search(r"\d", t) and t in bitisik for t in eski):
        return True
    if len(set(norm(yeni_baslik).split())) >= 3 and set(norm(yeni_baslik).split()) <= set(eski):
        return True  # yalnızca adres kısalmış ("ayna ve çanta hediyeli" kalkmış)
    return bool(kod) and sum(t in b or (len(t) >= 5 and t in bitisik) for t in kod) >= len(kod) / 2


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    klasor, tarih = Path(sys.argv[1]), sys.argv[2]
    tarama = {}
    for host in SITE:
        f = klasor / f"{host}.json"
        tarama[host] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    _, eski, _ = read_table(DATA / "offers.csv")
    _, saticilar, _ = read_table(DATA / "sellers.csv")
    satici = {s["id"]: s for s in saticilar}
    basliklar = defaultdict(list)  # ürün → fiyatı okunan ilan başlıkları (rapor için)
    rapor, sayac = [], Counter()

    # aynı ada sahip farklı modelleri ayıran kurallar: link başka ürüne taşınır ya da atlanır
    kurallar = defaultdict(list)
    if (DATA / "link_kurallari.csv").exists():
        for k in read_table(DATA / "link_kurallari.csv")[1]:
            kurallar[k["urun_id"]].append((re.compile(k["desen"]), k["hedef"]))
    urunler = {r["id"] for f in (DATA / "urunler").glob("*.csv") for r in read_table(f)[1]}

    # ürün → (site, yol) listesi
    linkler = defaultdict(dict)
    for o in eski:
        u = urlparse(o["url"])
        host = u.netloc.removeprefix("www.")
        yol = u.path + (f"?{u.query}" if u.query and host == "n11.com" else "")
        pid = o["urun_id"]
        r = tarama.get(host, {}).get(yol) or {}
        metin = norm(r.get("t") or "") + " " + norm(yol)
        for desen, hedef in kurallar[pid]:
            if desen.search(metin):
                sayac["başka modele ait link: " + ("taşındı" if hedef else "silindi")] += 1
                pid = hedef
                break
        if pid not in urunler:
            continue
        linkler[pid].setdefault((host, yol), []).append({**o, "urun_id": pid, "id": f"{pid}-{o['satici_id']}"})

    teklifler, puanlar = defaultdict(dict), {}
    for pid, ls in linkler.items():
        for (host, yol), eskiler in ls.items():
            kod, ad = SITE[host]
            r = tarama[host].get(yol)
            if r is None or r.get("d") in (0, 500, 502, 503, 504):
                sayac["okunamadı"] += 1
                for o in eskiler:  # eski tarihiyle kalsın
                    teklifler[pid].setdefault((kod, o["satici_id"]), o)
                continue
            if not r.get("o"):
                sayac[f"{ad}: kapanmış link"] += 1
                continue
            yeni_yol = r.get("u") or yol
            if r.get("u") and r["u"].split("?")[0] != yol.split("?")[0] and not benzer(yol, r.get("t") or "", r["u"]):
                sayac[f"{ad}: başka ürüne dönmüş link"] += 1
                rapor.append(f"{pid} {ad}: {yol} → {r['u']} ({r.get('t')})")
                continue
            if AKSESUAR.search(r.get("t") or ""):
                sayac[f"{ad}: aksesuar/yenilenmiş"] += 1
                rapor.append(f"{pid} {ad}: alınmadı, {r.get('t')}")
                continue
            sayac[f"{ad}: çalışan link"] += 1
            basliklar[pid].append(r.get("t") or "")
            taban = yeni_yol.split("?")[0]
            if kod in PUAN_SITE and r.get("p") and r["p"][0] and r["p"][1]:
                k = (pid, ad)
                if k not in puanlar or puanlar[k][1] < r["p"][1]:
                    puanlar[k] = (float(r["p"][0]), int(r["p"][1]))
            for i, (sad, liste, fiyat, kargo, stok, puan, skim, syol) in enumerate(r["o"]):
                sad = (sad or ad).strip()
                if not fiyat or fiyat < 100:
                    continue
                sid = f"{kod}-{slugify(sad)}"
                puan = round(float(puan), 1) if puan and float(puan) > 0 else None
                s = satici.setdefault(sid, {"id": sid, "ad": sad, "tip": "magaza", "platform": ad, "puan": "", "web": ""})
                s["ad"] = sad if kod != "TK" or sad != sad.upper() else sad
                if slugify(sad) == slugify(ad):
                    s["ad"], s["tip"], puan = ad, "pazaryeri", puan
                s["puan"] = f"{puan:g}" if puan else ("" if kod in ("TY", "PT", "N11") else s.get("puan", ""))
                if kod == "TY":
                    y = taban + (f"?merchantId={skim}" if skim else "")
                elif kod == "HB":
                    y = taban if i == 0 else f"{taban}?magaza={quote(sad)}"
                elif kod in ("N11", "MM"):
                    y = syol or yeni_yol
                else:
                    y = taban
                notu = "Yalnızca mağazada satılıyor" if r.get("m") else ""
                t = {"id": f"{pid}-{sid}", "urun_id": pid, "satici_id": sid, "url": f"https://www.{host}{y}",
                     "fiyat_tl": f"{round(fiyat, 2):g}" if fiyat < 1e6 else str(round(fiyat)),
                     "liste_tl": f"{round(liste, 2):g}" if liste and liste > fiyat * 1.01 else "",
                     "kargo_tl": "" if kargo is None else f"{float(kargo):g}",
                     "garanti_tipi": "belirsiz", "garanti_ay": "", "stok": "1" if stok else "0",
                     "son_kontrol": tarih, "not": notu}
                k = (kod, sid)
                v = teklifler[pid].get(k)
                if (v is None or v["son_kontrol"] != tarih
                        or (t["stok"], -float(t["fiyat_tl"])) > (v["stok"], -float(v["fiyat_tl"]))):
                    teklifler[pid][k] = t

    # aynı modelin fiyatlarına uymayan ilanlar (set, aksesuar, yanlış eşleşme)
    cikti = []
    for pid, ts in teklifler.items():
        liste = sorted(ts.values(), key=lambda t: float(t["fiyat_tl"]))
        taze = [float(t["fiyat_tl"]) for t in liste if t["son_kontrol"] == tarih and t["stok"] == "1"]
        if taze:
            taban = statistics.median(taze) * UCUZ_ORAN
            atilan = [t for t in liste if float(t["fiyat_tl"]) < taban]
            liste = [t for t in liste if float(t["fiyat_tl"]) >= taban]
            tavan = min(x for x in taze if x >= taban) * PAHALI_ORAN
            atilan += [t for t in liste if float(t["fiyat_tl"]) > tavan]
            liste = [t for t in liste if float(t["fiyat_tl"]) <= tavan]
            sayac["fiyatı uymayan ilan"] += len(atilan)
        # 14 günden eski ve bu taramada da okunamayanları taşımaya devam etme
        cikti += liste

    kullanilan = {t["satici_id"] for t in cikti}
    write_table(DATA / "offers.csv", TEKLIF_SUTUN, cikti)
    write_table(DATA / "sellers.csv", ["id", "ad", "tip", "platform", "puan", "web"],
                [s for s in satici.values() if s["id"] in kullanilan])
    if puanlar:
        write_table(DATA / "puanlar.csv", ["urun_id", "platform", "puan", "adet"],
                    [{"urun_id": k[0], "platform": k[1], "puan": f"{v[0]:.2f}", "adet": v[1]}
                     for k, v in sorted(puanlar.items())])
    gecmise_yaz(tarih)

    taze = sum(t["son_kontrol"] == tarih for t in cikti)
    print(f"{len(teklifler)} model, {len(cikti)} teklif ({taze} tanesi {tarih} tarihli), {len(kullanilan)} satıcı, "
          f"{len(puanlar)} ürün puanı")
    for k, v in sorted(sayac.items()):
        print(f"  {k}: {v}")
    (klasor / "rapor.txt").write_text("\n".join(rapor), encoding="utf-8")


if __name__ == "__main__":
    main()
