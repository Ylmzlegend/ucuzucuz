#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ucuzucuz statik site üreticisi.

Kullanım:
  python build.py             yayın için dist/ klasörünü üretir
  python build.py --preview   dosyadan çift tıklayıp açılabilen dist/ üretir
                              (klasör linklerine index.html eklenir)

Veri: data/urunler/<kategori>.csv, data/sellers.csv, data/offers.csv, data/puanlar.csv,
      data/fiyat_gecmisi.csv
Ayarlar ve kategori tanımları: config.json  |  Şablonlar: templates/  |  Stil/JS: static/
"""
import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import statistics
import sys
from urllib.parse import urlparse
from datetime import date, datetime, timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
URUNLER = DATA / "urunler"

TR_MAP = str.maketrans({"ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i",
                        "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u"})
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
         "Eylül", "Ekim", "Kasım", "Aralık"]
AYLAR_KISA = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
OZELLIK_TIPLERI = ("sayi", "evet_hayir", "metin")
TEMEL_SUTUNLAR = ("id", "marka", "model", "gtin", "gorsel", "aciklama")
TEKLIF_SUTUN = ["id", "urun_id", "satici_id", "url", "fiyat_tl", "liste_tl", "kargo_tl", "garanti_tipi",
                "garanti_ay", "stok", "son_kontrol", "not"]
GECMIS_SUTUN = ["urun_id", "tarih", "en_dusuk", "oneri", "tipik", "satici"]
MIN_TIPIK = 4  # "normal fiyat" demek için gereken en az satıcı sayısı


# ---------------------------------------------------------------- yardımcılar
def slugify(s):
    s = s.translate(TR_MAP).lower()
    out, prev_dash = [], True
    for ch in s:
        if ch.isascii() and ch.isalnum():
            out.append(ch)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-")


def ascii_ara(s):
    return s.translate(TR_MAP).lower()


def f_tl(n):
    if n is None:
        return "-"
    return f"{round(n):,}".replace(",", ".") + " TL"


def f_num(n):
    if n is None:
        return "-"
    n = float(n)
    return str(int(n)) if n.is_integer() else f"{n:g}".replace(".", ",")


def f_tarih(d):
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}"


def f_gun_once(n):
    if n <= 0:
        return "bugün kontrol edildi"
    if n == 1:
        return "dün kontrol edildi"
    return f"{n} gün önce kontrol edildi"


def gorsel_url(url, w=400):
    """Mağaza CDN'indeki ürün fotoğrafının istenen genişlikteki kopyası (bant genişliği için)."""
    if not url:
        return ""
    if "cdn.dsmcdn.com/" in url and "/mnresize/" not in url:
        return url.replace("cdn.dsmcdn.com/", f"cdn.dsmcdn.com/mnresize/{w}/-/", 1)
    m = re.match(r"(https://productimages\.hepsiburada\.net/s/\d+/)\d+(/.*)", url)
    if m:
        return f"{m.group(1)}{w}{m.group(2)}"
    return url


def _tr_kucuk(s):
    return s.replace("I", "ı").replace("İ", "i").lower()


def _son_unlu(s):
    for ch in reversed(_tr_kucuk(s)):
        if ch in "aeıioöuü":
            return ch
    return "e"


# harf harf okunan adlar: ek okunuşa göre gelir
EK_ISTISNA = {"pttavm": ("PttAVM'de", "PttAVM'nin")}


def ek_de(ad):
    """Bulunma eki: Trendyol'da, Hepsiburada'da, Teknosa'da, n11'de, PttAVM'de."""
    if _tr_kucuk(ad.strip()) in EK_ISTISNA:
        return EK_ISTISNA[_tr_kucuk(ad.strip())][0]
    w = _tr_kucuk(ad.strip())
    v = _son_unlu(w)
    sert = bool(w) and w[-1] in "fstkçşhp"
    return f"{ad}'{'t' if sert else 'd'}{'a' if v in 'aıou' else 'e'}"


def ek_in(ad):
    """İlgi eki: Trendyol'un, Hepsiburada'nın, n11'in."""
    if _tr_kucuk(ad.strip()) in EK_ISTISNA:
        return EK_ISTISNA[_tr_kucuk(ad.strip())][1]
    w = _tr_kucuk(ad.strip())
    v = _son_unlu(w)
    u = {"a": "ı", "ı": "ı", "e": "i", "i": "i", "o": "u", "u": "u", "ö": "ü", "ü": "ü"}[v]
    return f"{ad}'{'n' if w and w[-1] in 'aeıioöuü' else ''}{u}n"


def f_bin(n):
    return f"{round(n):,}".replace(",", ".")


def f_puan(v):
    return f"{v:.1f}".replace(".", ",") if v else ""


def spec_deger(o, v):
    """Bir özelliği ekranda gösterilecek metne çevir."""
    if v is None or v == "":
        return "-"
    if o["tip"] == "evet_hayir":
        return "Evet" if v else "Hayır"
    if o["tip"] == "metin":
        return str(v)
    s = f_num(v)
    return f"{s} {o['birim']}" if o.get("birim") else s


def spec_ozet(specs, kat):
    """Liste satırındaki kısa özellik özeti: '256 GB, 8 GB RAM, 6,7 inç ekran'."""
    parts = []
    for o in kat["ozellikler"]:
        if not o.get("ozet"):
            continue
        v = specs.get(o["key"])
        if v is None or v == "":
            continue
        if o["tip"] == "evet_hayir":
            if v:
                parts.append(o.get("ozet_ek") or o["ad"])
            continue
        if o["tip"] == "metin":
            parts.append(str(v))
            continue
        s = spec_deger(o, v)
        if o.get("ozet_ek"):
            s += " " + o["ozet_ek"]
        parts.append(s)
    return ", ".join(parts)


class DataError(Exception):
    pass


def read_table(path):
    """CSV oku. Türkçe Excel'in noktalı virgüllü CSV'sini de otomatik tanır."""
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    if not lines:
        return [], [], ","
    head = lines[0]
    delim = ";" if head.count(";") > head.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    rows = []
    for r in reader:
        row = {(k or "").strip(): (v or "").strip() for k, v in r.items() if k}
        if any(row.values()):
            rows.append(row)
    return [c.strip() for c in reader.fieldnames], rows, delim


def write_table(path, fieldnames, rows, delim=","):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames, delimiter=delim, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def parse_num(raw, key, where, errors):
    try:
        return float(raw.replace(",", "."))
    except ValueError:
        errors.append(f"{where}: '{key}' sayı olmalı, bulunan: '{raw}'")
        return None


def guvenilir_mi(puan, ad, platform, esik):
    """Puanı eşiğin üstünde olan satıcı ya da sitenin kendi satışı (Trendyol, Vatan, Teknosa...)."""
    return (puan or 0) >= esik or slugify(ad) == slugify(platform)


def tipik_fiyat(toplamlar):
    """Satıcıların ortanca fiyatı: ürünün piyasadaki normal fiyatı."""
    return statistics.median(toplamlar) if len(toplamlar) >= MIN_TIPIK else None


def gecmise_yaz(tarih):
    """offers.csv'deki o günün tekliflerinden ürün başına bir satır: en düşük, önerilen, normal fiyat, satıcı sayısı."""
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    _, offers, _ = read_table(DATA / "offers.csv")
    _, sellers, _ = read_table(DATA / "sellers.csv")
    st = {r["id"]: r for r in sellers}
    urun = {}
    for o in offers:
        if o["son_kontrol"] == tarih and o["stok"] != "0":
            r = st[o["satici_id"]]
            t = float(o["fiyat_tl"]) + float(o.get("kargo_tl") or 0)
            urun.setdefault(o["urun_id"], []).append(
                (t, guvenilir_mi(float(r["puan"] or 0), r["ad"], r["platform"], cfg["guvenilir_puan"])))
    path = DATA / "fiyat_gecmisi.csv"
    rows = [r for r in (read_table(path)[1] if path.exists() else []) if r["tarih"] != tarih]
    for pid, ts in sorted(urun.items()):
        guv = [t for t, g in ts if g]
        tip = tipik_fiyat([t for t, _ in ts])
        rows.append({"urun_id": pid, "tarih": tarih, "en_dusuk": f"{min(t for t, _ in ts):.0f}",
                     "oneri": f"{min(guv):.0f}" if guv else "", "tipik": f"{tip:.0f}" if tip else "", "satici": len(ts)})
    write_table(path, GECMIS_SUTUN, rows)


# ---------------------------------------------------------------- ayar kontrolü
def check_config(cfg):
    errors = []
    for key, kat in cfg["categories"].items():
        if slugify(key) != key:
            errors.append(f"config.json: kategori anahtarı '{key}' yalnızca küçük harf, rakam ve tire içermeli")
        keys = set()
        for o in kat.get("ozellikler", []):
            if o.get("tip") not in OZELLIK_TIPLERI:
                errors.append(f"config.json → {key}: '{o.get('key')}' için tip {OZELLIK_TIPLERI} olmalı")
            if o.get("key") in TEMEL_SUTUNLAR or o.get("key") in keys:
                errors.append(f"config.json → {key}: özellik anahtarı '{o.get('key')}' tekrar ediyor veya ayrılmış")
            keys.add(o.get("key"))
        for ref in [kat.get("deger"), kat.get("yasal")] + kat.get("filtreler", []):
            if ref and ref.get("key") not in keys:
                errors.append(f"config.json → {key}: '{ref.get('key')}' özelliği tanımlı değil")
        for f in kat.get("filtreler", []):
            if f.get("op") not in ("eq", "lte", "gte"):
                errors.append(f"config.json → {key}: filtre '{f.get('ad')}' için op eq, lte veya gte olmalı")
        kat.setdefault("ozellikler", [])
        kat.setdefault("filtreler", [])
    if errors:
        raise DataError("\n".join(errors))


# ---------------------------------------------------------------- veri yükleme
def load_catalog(cfg, today):
    errors, warns = [], []
    cats = cfg["categories"]

    _, srow, _ = read_table(DATA / "sellers.csv")
    _, orow, _ = read_table(DATA / "offers.csv")
    hpath, ppath = DATA / "fiyat_gecmisi.csv", DATA / "puanlar.csv"
    _, hrow, _ = read_table(hpath) if hpath.exists() else ([], [], ",")
    _, prow, _ = read_table(ppath) if ppath.exists() else ([], [], ",")

    sellers = {}
    for i, r in enumerate(srow, start=2):
        w = f"sellers.csv satır {i}"
        sid = r.get("id", "")
        if not sid:
            errors.append(f"{w}: id boş")
            continue
        if sid in sellers:
            errors.append(f"{w}: '{sid}' iki kez tanımlı")
        tip = r.get("tip", "magaza")
        if tip not in cfg["satici_tipleri"]:
            errors.append(f"{w}: tip '{tip}' geçersiz (pazaryeri, magaza, uretici)")
        praw = (r.get("puan") or "").replace(",", ".")
        try:
            puan = float(praw) if praw else None
        except ValueError:
            errors.append(f"{w}: puan sayı olmalı (10 üzerinden, örn. 9.4)")
            puan = None
        sellers[sid] = {"id": sid, "ad": r.get("ad", sid), "tip": tip, "web": r.get("web", ""),
                        "platform": r.get("platform", ""), "puan": puan or None}

    if URUNLER.exists():
        for f in URUNLER.glob("*.csv"):
            if f.stem not in cats:
                warns.append(f"urunler/{f.name}: '{f.stem}' config.json'da kategori olarak tanımlı değil, atlandı")

    products, slugs = {}, set()
    for kat_key, kat in cats.items():
        path = URUNLER / f"{kat_key}.csv"
        if not path.exists():
            continue
        cols, rows, _ = read_table(path)
        ozk = {o["key"]: o for o in kat["ozellikler"]}
        for c in cols:
            if c and c not in TEMEL_SUTUNLAR and c not in ozk:
                warns.append(f"urunler/{kat_key}.csv: '{c}' sütunu config.json'da tanımlı değil, gösterilmeyecek")
        for i, r in enumerate(rows, start=2):
            w = f"urunler/{kat_key}.csv satır {i}"
            pid = r.get("id", "")
            if not pid:
                errors.append(f"{w}: id boş")
                continue
            if not (pid.isascii() and pid.isalnum()):
                errors.append(f"{w}: id '{pid}' yalnızca harf ve rakam içermeli (örn. P01)")
            if pid in products:
                errors.append(f"{w}: id '{pid}' başka bir ürün dosyasında da var; id'ler tüm dosyalarda tek olmalı")
                continue
            ad = f"{r.get('marka', '')} {r.get('model', '')}".strip()
            if not ad:
                errors.append(f"{w}: marka ve model boş")
                continue
            slug = slugify(ad)
            if slug in slugs:
                errors.append(f"{w}: '{ad}' adı başka bir ürünle aynı adresi üretiyor; modeli ayırt edecek şekilde yaz")
            slugs.add(slug)
            specs = {}
            for o in kat["ozellikler"]:
                raw = (r.get(o["key"]) or "").strip()
                if raw == "":
                    specs[o["key"]] = None
                elif o["tip"] == "sayi":
                    specs[o["key"]] = parse_num(raw, o["key"], w, errors)
                elif o["tip"] == "evet_hayir":
                    if raw not in ("0", "1"):
                        errors.append(f"{w}: '{o['key']}' 0 veya 1 olmalı")
                    specs[o["key"]] = raw == "1"
                else:
                    specs[o["key"]] = raw
            products[pid] = {
                "id": pid, "kategori": kat_key, "marka": r.get("marka", ""), "model": r.get("model", ""),
                "ad": ad, "slug": slug, "path": f"urun/{slug}/", "ara": ascii_ara(ad),
                "specs": specs, "ozet": spec_ozet(specs, kat),
                "gtin": r.get("gtin", ""), "aciklama": r.get("aciklama", ""),
                "gorsel": r.get("gorsel", "") if cfg.get("gorseller", True) else "",
            }

    offers = []
    for i, r in enumerate(orow, start=2):
        w = f"offers.csv satır {i}"
        oid, pid, sid = r.get("id", ""), r.get("urun_id", ""), r.get("satici_id", "")
        if not oid:
            errors.append(f"{w}: id boş")
            continue
        if pid not in products:
            errors.append(f"{w}: urun_id '{pid}' hiçbir ürün dosyasında yok")
            continue
        if sid not in sellers:
            errors.append(f"{w}: satici_id '{sid}' sellers.csv içinde yok")
            continue
        fraw = (r.get("fiyat_tl") or "").strip()
        if not fraw:
            errors.append(f"{w}: fiyat_tl boş olamaz")
            continue
        fiyat = parse_num(fraw, "fiyat_tl", w, errors)
        kraw = (r.get("kargo_tl") or "").strip()
        kargo = parse_num(kraw, "kargo_tl", w, errors) if kraw else None  # boş = bilinmiyor
        if fiyat is None or (kraw and kargo is None):
            continue
        if fiyat < 100:
            warns.append(f"{w}: fiyat {fiyat:g} çok düşük; nokta/virgül karışmış olabilir (26990 gibi yaz)")
        gt = r.get("garanti_tipi") or "belirsiz"
        if gt not in cfg["garanti_tipleri"]:
            errors.append(f"{w}: garanti_tipi '{gt}' geçersiz ({', '.join(cfg['garanti_tipleri'])})")
            continue
        stok = r.get("stok", "1") or "1"
        if stok not in ("0", "1"):
            errors.append(f"{w}: stok 0 veya 1 olmalı")
            continue
        try:
            d = datetime.strptime(r.get("son_kontrol", ""), "%Y-%m-%d").date()
        except ValueError:
            errors.append(f"{w}: son_kontrol YYYY-AA-GG biçiminde olmalı (örn. 2026-11-26)")
            continue
        gun = (today - d).days
        if gun < 0:
            warns.append(f"{w}: son_kontrol gelecekte görünüyor")
            gun = 0
        araw = (r.get("garanti_ay") or "").strip()
        ay = parse_num(araw, "garanti_ay", w, errors) if araw else None
        o = {
            "id": oid, "urun_id": pid, "satici": sellers[sid], "url": r.get("url", ""),
            "fiyat": fiyat, "liste": float(r["liste_tl"]) if r.get("liste_tl") else None,
            "kargo": kargo, "kargo_bilinmiyor": kargo is None,
            "toplam": fiyat + (kargo or 0.0),
            "garanti_tipi": gt, "garanti_ay": int(ay) if ay else None,
            "stok": stok == "1", "son_kontrol": d, "gun": gun, "not": r.get("not", ""),
        }
        o["renk"] = next((x.split(":", 1)[1].strip().lower() for x in o["not"].split(". ")
                          if x.startswith("Renk:")), "")
        o["eski"] = gun > cfg["stale_days_exclude"]
        o["gecerli"] = o["stok"] and not o["eski"]
        if gun <= cfg["fresh_days"]:
            o["kontrol_sinifi"] = "taze"
        elif gun <= cfg["stale_days_warn"]:
            o["kontrol_sinifi"] = "orta"
        elif gun <= cfg["stale_days_exclude"]:
            o["kontrol_sinifi"] = "uyari"
        else:
            o["kontrol_sinifi"] = "eski"
        offers.append(o)

    hist, hist_satici = {}, {}
    for i, r in enumerate(hrow, start=2):
        try:
            d = datetime.strptime(r.get("tarih", ""), "%Y-%m-%d").date()
            v = float(r["en_dusuk"])
        except (ValueError, KeyError):
            errors.append(f"fiyat_gecmisi.csv satır {i}: tarih (YYYY-AA-GG) veya en_dusuk hatalı")
            continue
        hist.setdefault(r["urun_id"], []).append((d, v))
        hist_satici[(r["urun_id"], d)] = int(r.get("satici") or 0)
    for k in hist:
        hist[k].sort()
    for r in prow:
        if r["urun_id"] in products:
            products[r["urun_id"]].setdefault("puanlar", []).append(
                {"platform": r["platform"], "puan": float(r["puan"]), "adet": int(r["adet"])})

    if errors:
        raise DataError("\n".join(errors))
    linkli = {o["urun_id"] for o in offers}
    products = {k: p for k, p in products.items() if k in linkli}  # hiç linki kalmayan model gösterilmez
    for p in products.values():
        p["hist_satici"] = {}
    for (pid, d), n in hist_satici.items():
        if pid in products:
            products[pid]["hist_satici"][d] = n
    return products, sellers, offers, hist, warns


# ---------------------------------------------------------------- hesaplar
def chart_svg(pts, W=640, H=200):
    """Kontrol günlerindeki en düşük fiyat. Her nokta bir kontrol; aradaki günler için tahmin yürütülmez."""
    if len(pts) < 2 or (pts[-1][0] - pts[0][0]).days < 7:
        return None
    padL, padR, padT, padB = 116, 18, 22, 36
    x0, x1 = pts[0][0], pts[-1][0]
    span = max((x1 - x0).days, 1)
    vals = [v for _, v in pts]
    vmin, vmax = min(vals), max(vals)
    lo, hi = vmin, vmax
    if lo == hi:
        lo, hi = lo - max(lo * 0.02, 50), hi + max(hi * 0.02, 50)
    pad = (hi - lo) * 0.14
    lo, hi = lo - pad, hi + pad

    def X(d):
        return padL + (d - x0).days / span * (W - padL - padR)

    def Y(v):
        return padT + (hi - v) / (hi - lo) * (H - padT - padB)

    path = "M" + " L".join(f"{X(d):.1f} {Y(v):.1f}" for d, v in pts)
    grid = []
    for v in sorted({vmin, vmax}):
        y = Y(v)
        grid.append(f'<line class="g" x1="{padL}" x2="{W - padR}" y1="{y:.1f}" y2="{y:.1f}"/>')
        grid.append(f'<text class="t" x="{padL - 10}" y="{y + 4:.1f}" text-anchor="end">{f_tl(v)}</text>')
    yb = H - 8
    lab = (f'<text class="t" x="{padL}" y="{yb}" text-anchor="start">{x0.day} {AYLAR_KISA[x0.month - 1]}</text>'
           f'<text class="t" x="{W - padR}" y="{yb}" text-anchor="end">{x1.day} {AYLAR_KISA[x1.month - 1]}</text>')
    label = (f"{f_tarih(x0)} ile {f_tarih(x1)} arasında {len(pts)} kontrolde en düşük fiyat {f_tl(vmin)} ile "
             f"{f_tl(vmax)} arasındaydı, son kontrolde {f_tl(pts[-1][1])}.")
    nokta = "".join(f'<circle class="ara-nokta" cx="{X(d):.1f}" cy="{Y(v):.1f}" r="3"/>' for d, v in pts[:-1])
    svg = (f'<svg class="grafik" viewBox="0 0 {W} {H}" role="img" aria-label="{label}">'
           f'{"".join(grid)}<path class="cizgi" d="{path}"/>{nokta}'
           f'<circle class="nokta" cx="{X(x1):.1f}" cy="{Y(pts[-1][1]):.1f}" r="4.5"/>{lab}</svg>')
    return Markup(svg)


def enrich(cfg, products, offers, hist, today):
    cats = cfg["categories"]
    by_prod = {}
    for o in offers:
        by_prod.setdefault(o["urun_id"], []).append(o)

    win = cfg["history_window_days"]

    for p in products.values():
        kat = cats[p["kategori"]]
        offs = by_prod.get(p["id"], [])
        gec = sorted([o for o in offs if o["gecerli"]],
                     key=lambda o: (o["toplam"], 1 if o["kargo_bilinmiyor"] else 0,
                                    0 if o["garanti_tipi"] == "resmi_uretici" else 1, o["gun"]))
        pas = sorted([o for o in offs if not o["gecerli"]], key=lambda o: o["toplam"])
        p["teklifler"] = gec + pas
        p["gecerli_teklifler"] = gec
        p["best"] = gec[0] if gec else None
        resmi = [o for o in gec if o["garanti_tipi"] == "resmi_uretici"]
        p["best_resmi"] = resmi[0] if resmi else None
        p["resmi_var"] = bool(resmi)
        p["etiket_en_dusuk"] = min(gec, key=lambda o: (o["fiyat"], o["toplam"])) if gec else None
        p["satici_sayisi"] = len(gec)
        p["fark_tl"] = p["fark_pct"] = None
        if len(gec) >= 2:
            p["fark_tl"] = gec[-1]["toplam"] - gec[0]["toplam"]
            p["fark_pct"] = p["fark_tl"] / gec[0]["toplam"] * 100
        p["resmi_fark"] = None
        if p["best"] and p["best_resmi"] and p["best_resmi"]["id"] != p["best"]["id"]:
            p["resmi_fark"] = p["best_resmi"]["toplam"] - p["best"]["toplam"]
        p["etiket_farki"] = None
        p["platformlar"] = sorted({o["satici"]["platform"] for o in gec if o["satici"]["platform"]})
        if (p["best"] and p["etiket_en_dusuk"] and p["etiket_en_dusuk"]["id"] != p["best"]["id"]
                and not p["etiket_en_dusuk"]["kargo_bilinmiyor"]):
            p["etiket_farki"] = p["etiket_en_dusuk"]["toplam"] - p["best"]["toplam"]

        # öneri: puanı yüksek satıcılar (ya da sitenin kendi satışı) içinde en ucuz olan
        esik = cfg.get("guvenilir_puan", 9.0)
        for o in offs:
            o["guvenilir"] = guvenilir_mi(o["satici"]["puan"], o["satici"]["ad"], o["satici"]["platform"], esik)
            o["kendi"] = slugify(o["satici"]["ad"]) == slugify(o["satici"]["platform"])
        guv = [o for o in gec if o["guvenilir"]]
        p["oneri"] = p["best_guvenilir"] = guv[0] if guv else None
        # en ucuzla aynı fiyattaysa öneriyi en ucuz say (0 TL fark yazmayalım)
        if p["oneri"] and p["oneri"]["toplam"] - p["best"]["toplam"] < 1:
            p["best"] = p["oneri"]
        p["oneri_farki"] = p["oneri"]["toplam"] - p["best"]["toplam"] if p["oneri"] else None

        # normal fiyat: satıcıların ortancası. "Piyasadan ne kadar ucuz" ve "etiketteki indirim gerçek mi" buna göre
        p["tipik"] = tipik_fiyat([o["toplam"] for o in gec])
        p["ucuzluk"] = None
        for o in gec:
            o["etiket"] = round((1 - o["fiyat"] / o["liste"]) * 100) if o["liste"] else None
            o["gercek"] = None
            if p["tipik"]:
                digerleri = [x["toplam"] for x in gec if x is not o]
                o["gercek"] = (1 - o["toplam"] / statistics.median(digerleri)) * 100
        if p["tipik"] and p["oneri"]:
            p["ucuzluk"] = p["oneri"]["gercek"]
            p["diger_tipik"] = statistics.median([x["toplam"] for x in gec if x is not p["oneri"]])
        p["iddialar"] = [o for o in gec if (o["etiket"] or 0) >= 10 and o["gercek"] is not None]

        # ürünü alanların puanı (yalnızca satın alanların puan verebildiği siteler)
        pu = p.get("puanlar") or []
        p["puan_adet"] = sum(x["adet"] for x in pu)
        p["puan"] = sum(x["puan"] * x["adet"] for x in pu) / p["puan_adet"] if p["puan_adet"] >= 5 else None

        # platform kıyası: her platformun en düşük geçerli teklifi
        pl = {}
        for o in gec:
            k = o["satici"]["platform"]
            if k and k not in pl:
                pl[k] = o
        p["platform_en"] = pl
        p["platform_kiyas"] = None
        if len(pl) >= 2:
            sira = sorted(pl.items(), key=lambda kv: kv[1]["toplam"])
            say = {k: sum(1 for o in gec if o["satici"]["platform"] == k) for k in pl}
            p["platform_kiyas"] = {
                "ucuz": sira[0][0], "pahali": sira[-1][0],
                "fark": sira[1][1]["toplam"] - sira[0][1]["toplam"],  # en yakın rakip siteye göre
                "satirlar": [{"platform": k, "o": o, "sayi": say[k]} for k, o in sira],
                "kargo_belirsiz": any(o["kargo_bilinmiyor"] for _, o in sira),
            }

        # değer metriği (örn. TL/Wh, TL/inç)
        dg = kat.get("deger")
        dv = p["specs"].get(dg["key"]) if dg else None
        p["deger"] = (p["best"]["toplam"] / dv) if (dg and p["best"] and dv) else None

        # yasal / kullanım notu
        p["yasal_not"] = p["yasal_kisa"] = ""
        y = kat.get("yasal")
        yv = p["specs"].get(y["key"]) if y else None
        if y and yv is not None and yv > y["esik"]:
            p["yasal_not"] = y["not"].replace("{v}", f_num(yv))
            p["yasal_kisa"] = y.get("kisa", "")
        elif kat.get("genel_not"):
            p["yasal_not"] = kat["genel_not"]

        # fiyat geçmişi: her kontrolde görülen en düşük fiyat
        h = [(d, v) for d, v in hist.get(p["id"], []) if d >= today - timedelta(days=win)]
        p["grafik"] = chart_svg(h)
        p["degisim"] = p["dip"] = None
        if p["best"]:
            onceki = [x for x in h if x[0] < p["best"]["son_kontrol"]]
            if onceki:
                ot, ov = onceki[-1]
                fark = p["best"]["toplam"] - ov
                p["degisim"] = {"tarih": ot, "onceki": ov, "fark": fark, "pct": fark / ov * 100,
                                "satici": p["hist_satici"].get(ot, 0)}
            if len(h) >= 3 and (h[-1][0] - h[0][0]).days >= 21 and p["best"]["toplam"] < min(v for _, v in onceki) - 1:
                p["dip"] = h[0][0]  # bu tarihten beri gördüğümüz en düşük fiyat
    return products


# ---------------------------------------------------------------- çıktı
def make_link(depth, explicit):
    root = "../" * depth if depth else "./"

    def link(path=""):
        if path == "" or path.endswith("/"):
            return root + path + ("index.html" if explicit else "")
        return root + path
    return root, link


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true", help="dosyadan açılabilir çıktı (index.html linkleri)")
    ap.add_argument("--today", help="YYYY-AA-GG (test için)")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--adres", help="sitenin adresi (config.json base_url yerine)")
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    if args.adres:
        cfg["base_url"] = args.adres
    today = datetime.strptime(args.today, "%Y-%m-%d").date() if args.today else date.today()
    try:
        check_config(cfg)
        products, sellers, offers, hist, warns = load_catalog(cfg, today)
    except DataError as e:
        print("VERİ HATASI, site üretilmedi:\n" + str(e), file=sys.stderr)
        sys.exit(1)
    for w in warns:
        print("uyarı:", w)
    enrich(cfg, products, offers, hist, today)
    cats = cfg["categories"]

    out = ROOT / args.out
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    for f in (ROOT / "static").iterdir():
        if f.is_dir():
            shutil.copytree(f, out / "assets" / f.name)
        else:
            shutil.copy(f, out / "assets" / f.name)
    # tarayıcı eski dosyayı kullanmasın: içerik değişince adres de değişir
    surum = hashlib.md5(b"".join((ROOT / "static" / n).read_bytes() for n in ("app.js", "style.css"))
                        + (DATA / "offers.csv").read_bytes()).hexdigest()[:8]

    plist = sorted(products.values(), key=lambda p: (p["best"]["toplam"] if p["best"] else 1e12, p["ad"]))

    # yalnızca ürünü olan kategoriler sitede görünür
    aktif = []
    for key, kat in cats.items():
        lst = [p for p in plist if p["kategori"] == key]
        if not lst:
            continue
        mk = {}
        for p in lst:
            mk[p["marka"]] = mk.get(p["marka"], 0) + 1
        aktif.append({"key": key, "kat": kat, "urunler": lst, "sayi": len(lst),
                      "markalar": sorted(mk.items(), key=lambda x: slugify(x[0]))})

    env = Environment(loader=FileSystemLoader(ROOT / "templates"),
                      autoescape=select_autoescape(["html", "xml"]),
                      trim_blocks=True, lstrip_blocks=True)
    env.filters.update(tl=f_tl, num=f_num, tarih=f_tarih, gun_once=f_gun_once, img=gorsel_url, puan=f_puan, bin=f_bin,
                       de=ek_de, in_=ek_in)
    # fiyat alınan siteler, teklif sayısına göre (metinlerde ve karşılaştırmada kullanılır)
    plat_say = {}
    for p in plist:
        for o in p["gecerli_teklifler"]:
            if o["satici"]["platform"]:
                plat_say[o["satici"]["platform"]] = plat_say.get(o["satici"]["platform"], 0) + 1
    platformlar = sorted(plat_say, key=lambda k: -plat_say[k])
    site_listesi = (", ".join(platformlar[:-1]) + " ve " + platformlar[-1]) if len(platformlar) > 1 else "".join(platformlar)
    env.globals.update(cfg=cfg, demo=cfg["demo"], today=today, year=today.year,
                       explicit=args.preview, aktif=aktif, spec_deger=spec_deger,
                       platformlar=platformlar, site_listesi=site_listesi, min_tipik=MIN_TIPIK,
                       son_kontrol=max((o["son_kontrol"] for p in plist for o in p["gecerli_teklifler"]), default=today),
                       surum=surum)

    pages = []  # sitemap için

    def render(tpl, rel_dir, **ctx):
        depth = 0 if rel_dir == "" else len(Path(rel_dir).parts)
        root, link = make_link(depth, args.preview)
        if tpl == "404.html" and not args.preview:  # 404 her yoldan açılabilir: mutlak yol
            kok = urlparse(cfg["base_url"]).path.rstrip("/") + "/"
            root, link = kok, (lambda path="": kok + path)
        html = env.get_template(tpl).render(root=root, link=link, **ctx)
        target = out / rel_dir / "index.html" if tpl != "404.html" else out / "404.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
        if tpl != "404.html" and not ctx.get("noindex"):
            pages.append(rel_dir + ("/" if rel_dir else ""))

    # ana sayfa
    def cesitli(liste, n, kat_basi=2):
        """Listenin başından n ürün; aynı kategoriden en çok kat_basi tane."""
        say, cikti = {}, []
        for p in liste:
            if say.get(p["kategori"], 0) < kat_basi:
                say[p["kategori"]] = say.get(p["kategori"], 0) + 1
                cikti.append(p)
        return cikti[:n]

    # vitrindeki fiş: en ucuz satıcının puanı düşük, az farkla puanı yüksek satıcı var
    adaylar = [p for p in plist if p["oneri"] and p["satici_sayisi"] >= 6 and p["best"]["satici"]["puan"]
               and p["best"]["satici"]["puan"] < 8.5 and p["oneri"]["satici"]["puan"]
               and 0.002 <= p["oneri_farki"] / p["best"]["toplam"] <= 0.03]
    fis = max(adaylar, key=lambda p: p["puan_adet"], default=None)
    # gerçekten ucuz: puanı yüksek satıcıda, diğer satıcıların normal fiyatının en az %10 altında
    ucuzlar = sorted([p for p in plist if p["ucuzluk"] and p["ucuzluk"] >= 10 and p["satici_sayisi"] >= 5],
                     key=lambda p: -p["ucuzluk"] * min(p["puan_adet"], 400) ** 0.25)
    ucuzlar = cesitli(ucuzlar, 10)
    # etiketteki indirim testi: "%10 ve üstü indirim" yazan ilanlar diğer satıcılardan gerçekten ucuz mu
    iddia = [(p, o) for p in plist for o in p["iddialar"]]
    bos_iddia = [(p, o) for p, o in iddia if o["gercek"] < 1]
    test = {"sayi": len(iddia), "bos": len(bos_iddia),
            "ornek": cesitli([p | {"iddia": o} for p, o in sorted(
                [x for x in bos_iddia if x[0]["satici_sayisi"] >= 6 and x[0]["puan_adet"] >= 50],
                key=lambda x: -(x[1]["etiket"] - x[1]["gercek"]))], 4, 1)}
    # son kontrole göre ucuzlayanlar
    # önceki kontrolde tek satıcı görülmüşse "düştü" demek yanıltıcı olur: iki kontrolde de en az 3 satıcı ara
    ucuzlayan = cesitli(sorted([p for p in plist if p["degisim"] and -45 <= p["degisim"]["pct"] <= -cfg["drop_min_pct"]
                                and p["degisim"]["satici"] >= 3
                                and p["satici_sayisi"] >= 3 and p["oneri"]],
                               key=lambda p: p["degisim"]["pct"] * min(p["puan_adet"], 400) ** 0.25), 5, 1)
    # platform skor tablosu
    kiyas = [p for p in plist if p["platform_kiyas"]]
    skor = {}
    for p in kiyas:
        k = p["platform_kiyas"]
        skor.setdefault(k["ucuz"], []).append(k["fark"])
    skor = sorted(({"platform": k, "sayi": len(v), "ort": sum(v) / len(v)} for k, v in skor.items()),
                  key=lambda x: -x["sayi"])
    tum_gecerli = [o for p in plist for o in p["gecerli_teklifler"]]
    istatistik = {
        "model": len(plist), "teklif": len(tum_gecerli),
        "satici": len({o["satici"]["id"] for o in tum_gecerli}),
        "son": max((o["son_kontrol"] for o in tum_gecerli), default=today),
        "kiyas": len(kiyas), "skor": skor,
        "onceki": max((p["degisim"]["tarih"] for p in ucuzlayan), default=None),
    }
    render("home.html", "", title=None, description=cfg["tagline"], fis=fis, ucuzlar=ucuzlar, test=test,
           ucuzlayan=ucuzlayan, ist=istatistik, canonical=cfg["base_url"] + "/")

    # kategori sayfaları
    for a in aktif:
        render("category.html", a["key"], title=a["kat"]["baslik"], description=a["kat"]["aciklama"],
               kat=a["kat"], kat_key=a["key"], markalar=a["markalar"],
               urunler=sorted(a["urunler"], key=lambda p: (not p["best"], -p["puan_adet"], -p["satici_sayisi"])),
               canonical=f'{cfg["base_url"]}/{a["key"]}/')

    # ürün sayfaları
    for p in plist:
        kat = cats[p["kategori"]]
        benzer = [q for q in plist if q["kategori"] == p["kategori"] and q["id"] != p["id"] and q["best"]]
        if p["best"]:
            benzer.sort(key=lambda q: abs(q["best"]["toplam"] - p["best"]["toplam"]))
        ld = None
        if p["best"]:
            gec = p["gecerli_teklifler"]
            ld = json.dumps({
                "@context": "https://schema.org", "@type": "Product", "name": p["ad"],
                "brand": {"@type": "Brand", "name": p["marka"]},
                **({"gtin": p["gtin"]} if p["gtin"] else {}),
                "offers": {"@type": "AggregateOffer", "priceCurrency": "TRY",
                           "lowPrice": round(gec[0]["toplam"]), "highPrice": round(gec[-1]["toplam"]),
                           "offerCount": len(gec)},
                **({"image": p["gorsel"]} if p["gorsel"] else {}),
            }, ensure_ascii=False).replace("</", "<\\/")
        if p["best"]:
            desc = f'{p["ad"]} fiyatı {p["satici_sayisi"]} satıcıda karşılaştırıldı. Kargo dahil en ucuzu {f_tl(p["best"]["toplam"])}'
            desc += f', puanı yüksek satıcıda {f_tl(p["oneri"]["toplam"])}.' if p["oneri"] and p["oneri_farki"] >= 1 else "."
        else:
            desc = f'{p["ad"]} şu an stokta yok.'
        render("product.html", p["path"].rstrip("/"), title=f'{p["ad"]} fiyatı', description=desc, p=p,
               kat=kat, kat_key=p["kategori"], benzer=benzer[:3],
               ld=Markup(ld) if ld else None, canonical=f'{cfg["base_url"]}/{p["path"]}')

    render("compare.html", "karsilastir", title="Modelleri karşılaştır",
           description="Aynı kategoriden seçtiğin modelleri özellik ve toplam fiyat olarak yan yana koy.",
           canonical=cfg["base_url"] + "/karsilastir/")
    render("takip.html", "takip", title="Takip listem",
           description="Takibe aldığın modellerin fiyatı, eklediğin günden bu yana nasıl değişti.",
           canonical=cfg["base_url"] + "/takip/", noindex=True)
    render("about.html", "nasil-calisiyoruz", title="Nasıl çalışıyoruz",
           description="Önerimizi nasıl seçiyoruz, indirim testini nasıl yapıyoruz, fiyatlar nereden geliyor.",
           canonical=cfg["base_url"] + "/nasil-calisiyoruz/")
    render("404.html", "", title="Sayfa bulunamadı", description="")

    # karşılaştırma verisi
    js = {
        "platforms": [{"ad": k, "etiket": ek_de(k) + " en düşük"} for k in platformlar],
        "categories": {a["key"]: {
            "ad": a["kat"]["ad"], "ikon": a["kat"]["ikon"],
            "deger": a["kat"].get("deger"),
            "ozellikler": [{k: o.get(k) for k in ("key", "ad", "birim", "tip", "iyi", "iddia")}
                           for o in a["kat"]["ozellikler"]],
        } for a in aktif},
        "products": [{
            "id": p["id"], "ad": p["ad"], "marka": p["marka"], "kategori": p["kategori"], "path": p["path"],
            "specs": p["specs"], "img": gorsel_url(p["gorsel"], 160),
            "best": round(p["best"]["toplam"]) if p["best"] else None,
            "oneri": round(p["oneri"]["toplam"]) if p["oneri"] else None,
            "plat": {k: round(o["toplam"]) for k, o in p["platform_en"].items()},
            "sellers": p["satici_sayisi"],
            "puan": round(p["puan"], 1) if p["puan"] else None, "adet": p["puan_adet"],
            "deger": round(p["deger"], 1) if p["deger"] else None,
        } for p in plist],
    }
    sikis = {"ensure_ascii": False, "separators": (",", ":")}
    (out / "assets" / "data.js").write_text("window.UCUZ=" + json.dumps(js, **sikis) + ";", encoding="utf-8")
    ara = {"kat": {a["key"]: [a["kat"]["ad"], a["kat"]["ikon"]] for a in aktif},
           "u": [[p["ad"], p["kategori"], p["path"], round(p["best"]["toplam"]) if p["best"] else 0,
                  gorsel_url(p["gorsel"], 80), p["puan_adet"]] for p in plist]}
    (out / "assets" / "ara.js").write_text("window.ARA=" + json.dumps(ara, **sikis) + ";", encoding="utf-8")

    # sitemap + robots
    base = cfg["base_url"].rstrip("/")
    urls = "".join(f"<url><loc>{base}/{p}</loc><lastmod>{today.isoformat()}</lastmod></url>" for p in pages)
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>', encoding="utf-8")
    robots = ("User-agent: *\nDisallow: /\n" if cfg["demo"]
              else f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")
    (out / "robots.txt").write_text(robots, encoding="utf-8")
    if not args.preview and not cfg["demo"] and not urlparse(base).hostname.endswith("github.io"):  # GitHub Pages özel alan adı
        (out / "CNAME").write_text(urlparse(base).hostname + "\n", encoding="utf-8")

    n_best = sum(1 for p in plist if p["best"])
    bos = [k for k in cats if k not in {a["key"] for a in aktif}]
    print(f"Tamam: {len(aktif)} kategori, {len(plist)} ürün ({n_best} tanesinin güncel fiyatı var), "
          f"{len(offers)} teklif, {len(pages)} sayfa → {out}")
    if bos:
        print("Ürünü olmadığı için gizlenen kategoriler:", ", ".join(bos))


if __name__ == "__main__":
    main()
