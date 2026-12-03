#!/usr/bin/env python3
"""İlan başlığı ve Trendyol ürün özelliklerinden (attributes) kategori özelliklerini çıkarır.
Bulunamayan özellik boş kalır; tahmin yapılmaz."""
import re
import sys

sys.path.insert(0, "/home/claude/ham2")
from esle import norm  # noqa: E402


def normn(s):
    """Sayılardaki nokta/virgülü ve km/s'deki eğik çizgiyi koruyan sade metin."""
    s = (s or "").replace("İ", "i").replace("I", "ı").lower()
    s = s.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    s = re.sub(r"(?<=\d)[.,](?=\d)", lambda m: "\x00" if m.group(0) == "." else "\x01", s)
    s = re.sub(r"[^a-z0-9/\x00\x01]+", " ", s)
    s = s.replace("\x00", ".").replace("\x01", ",").replace(" / ", "/")
    return re.sub(r"\s+", " ", s).strip()


def sayi(s):
    s = s.replace(".", "").replace(",", ".") if re.match(r"^\d{1,3}(\.\d{3})+$", s) else s.replace(",", ".")
    try:
        v = float(s)
        return int(v) if v.is_integer() else v
    except ValueError:
        return None


def ilk(rx, t, aralik=None):
    for m in re.finditer(rx, t):
        v = sayi(m.group(1))
        if v is not None and (not aralik or aralik[0] <= v <= aralik[1]):
            return v
    return None


def ozellik_al(attr, k, default=None):
    """attr: {özellik adı (norm): değer (norm)}; k: ad içinde aranacak parça."""
    for ad, deger in attr.items():
        if re.search(k, ad):
            return deger
    return default


def cikar(kat, baslik, attrs):
    """attrs: [(ad, değer)] Trendyol özellikleri. Dönüş: {key: değer}"""
    A = {normn(a): normn(v) for a, v in attrs}
    T = normn(baslik)
    TA = T + " | " + " | ".join(f"{a} {v}" for a, v in A.items())
    o = {}
    if kat in ("e-bisiklet", "e-scooter"):
        o["motor_w"] = ilk(r"\b(\d{3,4}) ?(w|watt)\b", T, (150, 6000)) or ilk(r"motor gucu[^|]*?(\d{3,4})", TA, (150, 6000))
        wh = ilk(r"\b(\d{3,4}) ?wh\b", TA, (100, 3000))
        if not wh:
            m = re.search(r"\b(\d{2}) ?v\b[^|]{0,12}?\b(\d{1,2}(?:[.,]\d)?) ?ah\b", TA)
            if m:
                wh = round(sayi(m.group(1)) * sayi(m.group(2)))
        o["batarya_wh"] = wh
        o["menzil_km"] = ilk(r"\b(\d{2,3}) ?km(?! ?/ ?(s|h|saat))\b(?! hiz)", TA, (10, 250)) or \
            ilk(r"menzil[^|]*?(\d{2,3})", TA, (10, 250))
        o["hiz_kmh"] = ilk(r"\b(\d{2}) ?km ?/ ?(s|h|saat)\b", TA, (10, 80)) or ilk(r"maksimum hiz[^|]*?(\d{2})", TA, (10, 80))
        o["agirlik_kg"] = ilk(r"\b(\d{1,2}(?:[.,]\d)?) ?kg\b", TA, (5, 60))
        o["jant_inc"] = ilk(r"\b(\d{1,2}(?:[.,]5)?) ?(inc|inch|jant)\b", TA, (6, 29)) or ilk(r"jant[^|]*?(\d{1,2}(?:[.,]5)?)", TA, (6, 29))
        o["katlanabilir"] = 1 if re.search(r"katlan", TA) else None
    elif kat == "robot-supurge":
        o["emis_pa"] = ilk(r"\b(\d{1,2}[.]?\d{3}) ?pa\b", T, (500, 40000)) or ilk(r"emis gucu[^|]*?(\d{1,2}[.]?\d{3})", TA, (500, 40000))
        o["calisma_dk"] = ilk(r"\b(\d{2,3}) ?(dk|dakika)\b", TA, (30, 400))
        hm = ozellik_al(A, r"haritalan|navigasyon")
        if (hm and re.search(r"lidar|lazer", hm)) or re.search(r"lidar|lazer", T):
            o["haritalama"] = "Lidar"
        elif (hm and re.search(r"kamera|vslam|gorsel", hm)) or re.search(r"vslam|kamera", T):
            o["haritalama"] = "Kamera"
        elif hm and re.search(r"jiroskop|gyro", hm):
            o["haritalama"] = "Jiroskop"
        o["paspas"] = 1 if re.search(r"\bmop|paspas|silme ozelligi var|yer silme var|islak", TA) else None
        o["istasyon"] = 1 if re.search(r"istasyon|cop toplama|otomatik bosaltma|toz toplama unite|cop kutulu", T) else None
    elif kat == "dikey-supurge":
        o["calisma_dk"] = ilk(r"\b(\d{2,3}) ?(dk|dakika)\b", TA, (10, 200))
        o["emis_aw"] = ilk(r"\b(\d{2,3}) ?aw\b", TA, (20, 400))
        o["islak"] = 1 if re.search(r"islak|aqua|wet|mop|paspas", T) else None
    elif kat == "airfryer":
        o["kapasite_l"] = ilk(r"\b(\d{1,2}(?:[.,]\d{1,2})?) ?(l|lt|litre)\b", T, (1, 20)) or \
            ilk(r"(?:kapasite|hacim)[^|]*?(\d{1,2}(?:[.,]\d)?)", TA, (1, 20))
        o["guc_w"] = ilk(r"\b(\d{3,4}) ?(w|watt)\b", TA, (500, 3500))
        o["cift_hazne"] = 1 if re.search(r"cift hazne|cift sepet|dual|duo|2 hazne|iki hazne|double", T) else None
    elif kat == "kahve-makinesi":
        o["turk_kahvesi"] = 1 if re.search(r"turk kahve", T) else None
        o["tam_otomatik"] = 1 if re.search(r"tam otomatik", T) else None
        o["kapsullu"] = 1 if re.search(r"kapsul", T) else None
        o["sut"] = 1 if re.search(r"\bsut|latte|cappuccino|kopurt|lattego|milk", T) else None
    elif kat == "televizyon":
        inc = ilk(r"\b(\d{2,3}) ?(inc|inch|inç)\b", T, (19, 100)) or ilk(r"\b(\d{2,3}) ?(?:ekran)\b", T, (19, 100))
        if not inc:
            m = re.search(r"\b(\d{2})(?=[a-z]{1,4}\d)", T)
            if m and 24 <= int(m.group(1)) <= 98:
                inc = int(m.group(1))
        o["ekran_inc"] = inc
        o["cozunurluk"] = "8K" if re.search(r"\b8k\b", T) else "4K UHD" if re.search(r"\b4k\b|uhd|ultra hd", T) else \
            "Full HD" if re.search(r"full hd|fhd|1080", T) else "HD" if re.search(r"\bhd\b|hd ready", T) else None
        o["panel"] = "OLED" if re.search(r"\boled\b", T) else "QNED" if "qned" in T else "Mini LED" if re.search(r"mini ?led", T) \
            else "QLED" if "qled" in T else "LED" if re.search(r"\bled\b", T) else None
        o["yenileme_hz"] = ilk(r"\b(\d{2,3}) ?hz\b", TA, (50, 240))
        o["smart"] = 1 if re.search(r"smart|android|google tv|webos|tizen|vidaa|akilli", T) else None
    elif kat == "guc-istasyonu":
        o["kapasite_wh"] = ilk(r"\b(\d{3,5}) ?wh\b", TA, (100, 30000))
        o["cikis_w"] = ilk(r"\b(\d{3,4}) ?w\b(?!h)", T, (100, 8000)) or ilk(r"cikis gucu[^|]*?(\d{3,4})", TA, (100, 8000))
        o["lifepo4"] = 1 if re.search(r"lifepo4|lfp", TA) else None
    elif kat == "akilli-saat":
        o["kasa_mm"] = ilk(r"\b(\d{2}) ?mm\b", T, (20, 55)) or ilk(r"kasa[^|]*?(\d{2}) ?mm", TA, (20, 55))
    elif kat == "kulaklik":
        o["anc"] = 1 if re.search(r"\banc\b|aktif gurultu|gurultu engelle|gurultu onle|noise cancel", TA) else None
    return {k: v for k, v in o.items() if v is not None}
