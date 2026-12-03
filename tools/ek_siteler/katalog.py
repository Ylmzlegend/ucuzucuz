#!/usr/bin/env python3
"""Trendyol kategori taramasından otomatik model kataloğu.

Girdi : ty_kesif.json  {kategori: {groupId: {b, n, c:[contentId], rc, ra, pm}}}
Çıktı : katalog_aday.json  [{kat, marka, model, anahtar, gruplar:[...], c:[...], rc, pm}]

Kurallar:
- Markasız/genel markalar ve tek ilanlık, hiç değerlendirmesi olmayan gruplar alınmaz.
- Ürün adından model adı çıkarılır: kategori kelimesi, ölçü (55 inç, 10000 Pa, 1500 W),
  renk ya da noktalama görülen yerde kesilir.
- Aynı marka + aynı model anahtarındaki gruplar tek modelde birleşir.
"""
import json
import re
import sys

sys.path.insert(0, "/home/claude/ham2")
from esle import norm, DISLA, MODEL  # noqa: E402

GENEL_MARKA = {"genel markalar", "markasiz", "no name", "noname", "oem", "diger", "generic", "universal",
               "muadil", "orijinal", "original", "ithal", "china", "cin"}
RENK = {"beyaz", "siyah", "gri", "gumus", "mavi", "kirmizi", "yesil", "pembe", "mor", "sari", "turuncu",
        "lacivert", "bej", "kahverengi", "altin", "rose", "gold", "silver", "black", "white", "grey", "gray",
        "blue", "red", "green", "pink", "purple", "titanyum", "antrasit", "krem", "inox", "krom", "bakir",
        "lila", "turkuaz", "fume", "bordo", "haki", "petrol", "graphite", "grafit", "midnight", "starlight",
        "space", "uzay", "gece", "yildiz", "isigi", "metalik", "mat", "parlak", "acik", "koyu", "renkli", "cok"}
KAT_KELIME = {
    "robot-supurge": r"robot (supurge|vacuum)|akilli robot|supurge|vacuum|robot",
    "dikey-supurge": r"dikey|dik supurge|sarjli|kablosuz supurge|supurge|vacuum",
    "airfryer": r"airfryer|air fryer|fritoz|sicak hava|yagsiz|fryer",
    "kahve-makinesi": r"turk kahve|espresso|kahve makine|kapsul|filtre kahve|kahve|coffee|barista",
    "televizyon": r"televizyon|tv\b(?! [a-z])|smart|led|qled|oled|uhd|4k|google|android|uydu",
    "akilli-saat": r"akilli saat|akilli bileklik|smart ?watch|saat|bileklik",
    "kulaklik": r"kulaklik|bluetooth|kulak ici|kulak ustu|tws|earbuds|headphone|wireless",
    "e-scooter": r"elektrikli scooter|scooter|e scooter",
    "e-bisiklet": r"elektrikli bisiklet|bisiklet|e bike|ebike",
    "guc-istasyonu": r"tasinabilir|guc istasyonu|guc kaynagi|power ?station|solar|jenerator|guc",
}
OLCU = re.compile(r"\b\d+([.,]\d+)? ?(inc|inch|ekran|cm|pa|w|watt|wh|mah|v|volt|ah|l|lt|litre|mm|hz|gb|tb|kg|km|bar|dk|dakika|fincan|kademe)\b")
GURULTU = {"yeni", "new", "2024", "2025", "orijinal", "garantili", "turkiye", "tr", "resmi", "distributor",
           "ithalatci", "model", "seri", "serisi", "series", "ve", "ile", "icin", "the"}


BIRIM = re.compile(r"^(inc|inch|ekran|cm|pa|w|watt|wh|mah|v|volt|ah|l|lt|litre|mm|hz|gb|tb|kg|km|bar|dk|dakika|fincan|kademe)$")
SAYI_BIRIM = re.compile(r"^\d+([.,]\d+)*(inc|inch|cm|pa|w|watt|wh|mah|v|ah|l|lt|mm|hz|kg|km|bar|dk)$")


KUYRUK = {"elektrikli", "dik", "dikey", "turk", "tam", "otomatik", "kablosuz", "kulak", "akilli", "tasinabilir",
          "sarjli", "bluetooth", "multi", "connect", "wireless", "robot", "kulakici", "kulak ici", "ustu", "uzerine",
          "aktif", "gurultu", "anc", "tws", "smart", "hd", "ultra hd", "uhd", "4k", "qled", "led", "oled", "yagsiz",
          "sicak", "hava", "kahve", "espresso", "makinesi", "makine", "filtre", "kapsullu", "kapsul", "islak", "kuru",
          "katlanabilir", "akulu", "led", "ekranli", "dijital", "the", "ve", "ile", "icin", "yeni"}
VARYANT_EK = {"pro", "max", "plus", "ultra", "lite", "mini", "active", "s", "x", "se", "neo", "prime", "air", "fe",
              "ii", "iii", "2", "3", "gen", "gen2", "classic", "sport", "duo", "dual", "xl", "xxl", "xxxl", "+", "e", "c",
              "t", "l", "slim", "turbo", "evo", "elite"}
ACIKLAMA = {"yuksek", "kaliteli", "hazneli", "cift", "new", "shop", "premium", "orijinal", "ozel", "edition", "black",
            "white", "renk", "kompakt", "guclu", "sessiz", "hafif", "mini", "buyuk", "genis", "litre", "l"}
ZAYIF = {"air", "fryer", "smart", "pro", "max", "plus", "new", "neo", "watch", "buds", "band", "tv", "fit", "ultra"}
TR_KELIME = {"makinesi", "makinasi", "ev", "tipi", "geleneksel", "kumda", "teknolojisi", "tasarim", "icecek", "baslik",
             "programlari", "ekran", "guc", "seviyesi", "sistemi", "kompakt", "kopurtme", "lt", "litre", "katlanir", "katlanabilir", "hidrolik", "disk", "fren", "vites", "jant", "sehir", "fat", "bike", "ebike",
             "elektirikli", "islak", "kuru", "temizlik", "robotu", "otomatik", "akilli", "kablosuz", "sarjli", "dikey", "tam", "yari",
             "cok", "amacli", "pisirici", "dijital", "dokunmatik", "ekranli", "sesli", "gorusme", "ozellikli", "spor",
             "su", "gecirmez", "yeni", "nesil", "uyumlu", "kulak", "ici", "ustu", "gercek", "buharli", "sicak", "hava"}
KOD_DEGIL = {"4k", "8k", "2k", "3d", "5g", "4g", "bt5", "usb3", "a1", "ip68", "ip67", "ip65", "ip54", "x1", "wifi6", "hd1",
             "h1", "5g", "lte", "2026", "2025", "2024", "1080p", "720p", "4k60", "120hz", "60hz", "144hz", "100hz"}


def kod_mu(t):
    if "'" in t or "’" in t:
        return False
    n = norm(t).replace(" ", "")
    if re.match(r"^(ipx?\d+|spo2|bt\d+(\d)?|wifi\d?|usb\d?|v\d(\d)?|\d+g|\d+in1|\d+x\d+|\d+(j|volt|ah|v|w|inc|jant|kpa|nesil|li|lu|lü)|di2|\d+x\d+v|ce|ae|\d{3,4}h|\d+wh)$", n):
        return False
    if n in KOD_DEGIL or SAYI_BIRIM.match(n) or len(n) < 2 or len(n) > 16:
        return False
    if not (re.search(r"\d", n) and re.search(r"[a-z]", n)):
        return False
    if re.match(r"^\d+(x|gb|tb|v|w|mah|ah|pa|wh|mm|cm|l|lt|hz|kg|km|bar|dk|inc|k|p|g)$", n):
        return False
    return True


def model_adi(kat, ad, marka):
    """Ürün adından (model adı, anahtar). Model kodu varsa anahtar kod + varyant ekleridir."""
    s = re.sub(r"\s+", " ", (ad or "").replace('"', " inç ").replace("''", " inç ")).strip()
    s = re.sub(r"^" + re.escape(marka.strip()) + r"\b[\s\-:]*", "", s, flags=re.I)
    w = [x.strip(",;:()[]") for x in re.split(r"\s+", s) if x.strip(",;:()[]")]
    # 1) önek: kategori kelimesi, renk, ölçü veya noktalamaya kadar
    out = []
    for i, t in enumerate(w):
        n = norm(t)
        if not n:
            if out:
                break
            continue
        if out and n in RENK:
            break
        if out and re.search(r"(^| )(" + KAT_KELIME[kat] + r")$", norm(" ".join(out + [t]))):
            break
        sonraki = norm(w[i + 1]) if i + 1 < len(w) else ""
        if re.match(r"^\d+([.,]\d+)*$", t) and BIRIM.match(sonraki):
            break
        if SAYI_BIRIM.match(n.replace(" ", "")):
            break
        out.append(t)
        if len(out) >= 6:
            break
    while out and (norm(out[-1]) in KUYRUK or (norm(out[-1]) in GURULTU and norm(out[-1]) not in ("serisi", "series"))
                   or norm(out[-1]) in RENK):
        out.pop()
    # 2) model kodu
    ki = next((i for i, t in enumerate(w[:14]) if kod_mu(t)), None)
    if ki is not None:
        kod = re.split(r"[/]", w[ki])[0]
        ek = []
        for t in w[ki + 1:ki + 3]:
            if norm(t) in VARYANT_EK:
                ek.append(t)
            else:
                break
        if ki <= 2:
            model = w[:ki] + [kod] + ek
            model = [x for x in model if (norm(x) not in KUYRUK | TR_KELIME | ACIKLAMA and not re.search(KAT_KELIME[kat], norm(x)))
                     or x == kod]
        else:
            model = [kod] + ek
        anahtar_ = norm(kod + " " + " ".join(ek)).replace(" ", "")
        if kat == "televizyon":
            boy = next((norm(x) for x in w[:ki] if re.match(r"^\d{2}$", norm(x)) and 24 <= int(norm(x)) <= 98), "")
            if boy and not norm(kod).startswith(boy):
                anahtar_ = boy + anahtar_
                if boy not in " ".join(model):
                    model = [boy] + model
        return boyut_ekle(kat, ad, " ".join(model).strip(" -–,"), anahtar_)
    temiz = [x for x in out if norm(x) not in TR_KELIME | KUYRUK | ACIKLAMA]
    temiz = [x[0] + x[1:].lower() if (x.isalpha() and x.isupper() and len(x) > 3) else x for x in (temiz or out)]
    model = " ".join(temiz).strip(" -–,")
    return boyut_ekle(kat, ad, model, anahtar(model))


def boyut_ekle(kat, ad, model, k):
    """Akıllı saatte kasa boyu ayrı modeldir (40 mm / 44 mm)."""
    if kat == "akilli-saat":
        mt = re.search(r"\b(\d{2}) ?mm\b", norm(ad))
        if mt and mt.group(1) not in k:
            return f"{model} {mt.group(1)} mm", k + mt.group(1)
    return model, k


KISALTMA = {"jbl", "tcl", "lg", "rks", "ola", "qcy", "aeg", "hp", "sjcam", "aiwa", "jvc", "nec", "ttec", "akg"}


def marka_yaz(m):
    """Büyük harfli marka adlarını düzelt: TEFAL -> Tefal, JBL kalır."""
    from esle import MODEL as _M
    for x in _M.values():
        if norm(x.m["marka"]) == norm(m):
            return x.m["marka"]
    if m.isupper() and norm(m) not in KISALTMA and len(m) > 3:
        return m[0] + m[1:].lower().replace("i̇", "i")
    return m


def anahtar(model):
    n = norm(model)
    n = " ".join(t for t in n.split() if t not in GURULTU)
    return n.replace(" ", "")


KAT_GEREK = {
    "airfryer": (r"airfryer|air fryer|fritoz|sicak hava|yagsiz|fryer|airfry", r"yagli fritoz|cooker|tencere|multi ?cooker|izgara"),
    "kahve-makinesi": (r"makine|machine|espresso|maker|barista|kahvekolik", r"cezve|degirmen|ogutucu|fincan|kapsul paket|kahve cekirdeg"),
    "e-bisiklet": (r"bisiklet|bike", r"scooter|cocuk"),
    "e-scooter": (r"scooter", r"cocuk|bisiklet|kick ?board"),
    "guc-istasyonu": (r"guc|power|station|istasyon|kaynak|jenerator|\bwh\b|\d+ ?wh", r"lamba|aydinlatma|powerbank|power bank"),
    "kulaklik": (r"kulaklik|earbuds|buds|headphone|airpods|tws|headset|earphone", r"hoparlor|kablolu|speaker"),
    "televizyon": (r"tv|televizyon|ekran|inc|inch|led|qled|oled", r"monitor|projeksiyon|projektor|aski|sehpa"),
    "robot-supurge": (r"robot|vacuum|supurge|bot", r"cam silme|cam temizleme|havuz"),
    "dikey-supurge": (r"supurge|vacuum|cleaner|dik|stick|aqua", r"cam silme|havuz"),
    "akilli-saat": (r"saat|watch|bileklik|band|fit", r"kol saati(?!.*akilli)|duvar saati|masa saati"),
}
PAHALI = {"guc-istasyonu", "e-bisiklet", "e-scooter"}
MIN_FIYAT = {"robot-supurge": 2000, "dikey-supurge": 1000, "airfryer": 900, "kahve-makinesi": 700, "televizyon": 4000,
             "akilli-saat": 600, "kulaklik": 250, "e-scooter": 5000, "e-bisiklet": 9000, "guc-istasyonu": 2500}


def main():
    kesif = json.load(open("/home/claude/ham2/ty_kesif.json"))
    aday = {}
    atilan = {"genel": 0, "ilgisiz": 0, "bos": 0}
    for kat, gruplar in kesif.items():
        for g, o in gruplar.items():
            marka = (o["b"] or "").strip()
            if not marka or norm(marka) in GENEL_MARKA:
                atilan["genel"] += 1
                continue
            if o["rc"] < 1 and kat not in PAHALI:
                atilan["bos"] += 1
                continue
            gerek, yasak = KAT_GEREK[kat]
            nn = norm(o["n"])
            if DISLA.search(nn) or o["pm"] < MIN_FIYAT[kat] or not re.search(gerek, nn) or re.search(yasak, nn):
                atilan["ilgisiz"] += 1
                continue
            m, k = model_adi(kat, o["n"], marka)
            if len(k) < 2:
                atilan["ilgisiz"] += 1
                continue
            anlamli = [t for t in norm(m).split() if len(t) >= 3 and t not in TR_KELIME | KUYRUK | ACIKLAMA | GURULTU | ZAYIF
                       and not norm(marka).startswith(t) and not re.search(r"(^| )(" + KAT_KELIME[kat] + r")( |$)", t)]
            if (not re.search(r"\d", m) and o["rc"] < 10) or (not anlamli and not re.search(r"[a-z]+\d|\d+[a-z]", norm(m))):
                atilan["adsiz"] = atilan.get("adsiz", 0) + 1
                continue
            key = (kat, norm(marka), k)
            a = aday.setdefault(key, {"kat": kat, "marka": marka_yaz(marka), "model": m, "anahtar": k, "gruplar": [], "c": [],
                                      "rc": 0, "pm": 1e12, "ornek": o["n"]})
            a["gruplar"].append(g)
            a["c"] += [c for c in o["c"] if c not in a["c"]]
            if o["rc"] > a["rc"]:
                a["rc"], a["ornek"] = o["rc"], o["n"]
            a["pm"] = min(a["pm"], o["pm"])
    marka_rc, marka_say = {}, {}
    for a in aday.values():
        mk = (a["kat"], norm(a["marka"]))
        marka_rc[mk] = marka_rc.get(mk, 0) + a["rc"]
        marka_say[mk] = marka_say.get(mk, 0) + 1
    bilinen = {norm(x.m["marka"]) for x in MODEL.values()}
    for key in list(aday):
        a = aday[key]
        mk = (a["kat"], norm(a["marka"]))
        guclu = norm(a["marka"]) in bilinen or marka_rc[mk] >= 150 or (marka_say[mk] >= 3 and marka_rc[mk] >= 40) \
            or (a["kat"] in PAHALI and marka_say[mk] >= 3)
        if not guclu or (a["rc"] < 3 and norm(a["marka"]) not in bilinen and a["kat"] not in PAHALI):
            atilan["zayif_marka"] = atilan.get("zayif_marka", 0) + 1
            del aday[key]
    for a in aday.values():
        a["mevcut"] = next((x.id for x in MODEL.values() if x.kat == a["kat"] and x.uyar(a["marka"] + " " + a["ornek"])), None)
    liste = sorted(aday.values(), key=lambda a: (a["kat"], -a["rc"]))
    n = 0
    for a in liste:
        if not a["mevcut"]:
            n += 1
            a["yid"] = n
        # en çok değerlendirilen grubun ilk içeriği + ikinci grubun ilki (Trendyol ürün sayfası okunacak)
        gs = sorted(a["gruplar"], key=lambda g: -kesif[a["kat"]][g]["rc"])
        a["secilen"] = [kesif[a["kat"]][g]["c"][0] for g in gs[:2] if kesif[a["kat"]][g]["c"]]
    json.dump(liste, open("/home/claude/ham2/katalog_aday.json", "w"), ensure_ascii=False, indent=0)
    from collections import Counter
    print("model:", len(liste), "atılan:", atilan)
    print(Counter(a["kat"] for a in liste))
    print("mevcutla eşleşen:", sum(1 for a in liste if a["mevcut"]), "yeni:", sum(1 for a in liste if not a["mevcut"]))


if __name__ == "__main__":
    main()
