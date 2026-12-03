#!/usr/bin/env python3
"""Yeni sitelerden toplanan ilanları takip edilen modellerle eşleştirir.

Kural: başlıkta modelin desenine uyan, markası tutan, aksesuar/yenilenmiş olmayan ve
desenin hemen ardından modelde olmayan bir varyant kelimesi (pro, plus, ultra...) gelmeyen ilan eşleşir.
Teknosa gibi barkod veren sitelerde barkod tutuyorsa desen aranmaz.
"""
import json
import re
import unicodedata

MODELLER = json.load(open("/home/claude/ucuzucuz/data/kaynak/modeller.json"))["modeller"]

# ilk eklenen modellerde desen yoktu
EK_DESEN = {
    "P01": r"rs ?(3|iii) ?pro ?x", "P02": r"bn ?5 ?pro", "P03": r"nitro ?pro", "P04": r"robusto ?premium",
    "P05": r"gt ?(iii|3) ?pro", "P06": r"mandrill ?ultra", "P07": r"q8 ?max ?pro", "P08": r"s8 ?pro",
    "P09": r"l10s ?pro ?(gen ?2|2 ?nesil)", "P10": r"\bh40\b", "P11": r"(vacuum|robot supurge) ?5(?![0-9])",
    "P12": r"\ba ?pro\b(?=.*\b55\b)(?=.*2026)", "P13": r"\btv a\b(?! ?pro)(?=.*\b55\b)(?=.*2026)",
    "P14": r"\btv a\b(?! ?pro)(?=.*\b65\b)(?=.*2026)", "P15": r"55 ?vq ?90", "P16": r"55 ?qg ?7 ?c ?14",
    "P17": r"55 ?ug ?5 ?c ?14", "P18": r"65 ?gq ?800 ?a", "P19": r"43 ?u ?8000 ?h",
    "P20": r"scooter 4 pro(?=.*(2 ?nesil|2nd|gen ?2))", "P21": r"scooter 6 lite", "P22": r"scooter 6(?![0-9])",
    "P23": r"f3 ?pro", "P24": r"e2 ?plus ?(ii|2)", "P25": r"max ?g3",
}
MARKA_TAKMA = {"xiaomi": ["xiaomi", "redmi", "mi"], "schafer": ["schafer"], "arcelik": ["arcelik"],
               "ape ryder": ["ape ryder", "aperyder"], "goboenergy": ["goboenergy", "gobo"],
               "segway": ["segway", "ninebot"], "iffalcon": ["iffalcon"], "realme": ["realme"]}
VARYANT = {"pro", "plus", "max", "ultra", "lite", "mini", "active", "neo", "prime", "slim", "se", "air", "fe",
           "classic", "sport", "kids", "compact", "turbo", "x", "s", "c", "l", "e", "t", "flex", "duo", "dual",
           "twin", "xl", "xxl", "xxxl", "ae", "ce"}
DISLA = re.compile(
    r"\b(uyumlu|kumanda|yedek|filtre|filtresi|aparat|aparati|aski|kilif|kilifi|koruyucu|kordon|kordonu|kayis|"
    r"kablo|kablosu|ekran koruyucu|film|firca|fircasi|torba|torbasi|mop|hepa|aksesuar|stand|canta|kapak|"
    r"silikon|tutucu|tablet|kirec|temizleme|temizleyici|kapsul|cekirdek kahve|kahve cekirdegi|yenilenmis|"
    r"tesir|teshir|ikinci el|2 el|outlet|refurbished|yenilenmis urun|lastik|ic lastik|sele|gidon|kask|pedal|zil|sehpa|unitesi|"
    r"kulak ucu|kulaklik ucu|ear ?tips?|sunger|yastik|sarj aleti|sarj istasyonu kablosu|dock|cam|vitrin|kutusuz|"
    r"seti|set|pil|bataryasi|cellular|ellular|submarine|steam|jant motor|teker motor|tekerli motor|kit|kiti|"
    r"genisletme|montaj|ikili set|ikili paket)\b"
    r"|\b(ekstra|ek|harici|yedek|ilave|yuksek kapasite|maksimum kapasite) batarya|(supurge|scooter) batarya\b"
    r"|^(?!.*(istasyon|guc kaynagi)).*\bbatarya$|\bbatarya \d+ ?(v|ah|mah)\b|\d+ ?mah \d+ ?\d* ?v (dikey supurge )?batarya")


def norm(s):
    s = (s or "").replace("İ", "i").replace("I", "ı").lower()
    s = s.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.replace("+", " plus ")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class Model:
    def __init__(self, m):
        self.m = m
        self.id = m["id"]
        self.kat = m["kategori"]
        d = EK_DESEN.get(m["id"]) or m.get("hb_desen") or re.escape(norm(m["model"]))
        # desenler ham başlık için yazılmıştı; normalize başlıkta da çalışsın
        d = re.sub(r"\[([^\]]*)\]", lambda mm: "[" + mm.group(1).replace("-", "\x00") + "]", d)  # karakter sınıfı aralıklarını koru
        d = d.replace(r"\+", " ?plus").replace("-?", " ?").replace("-", " ").replace("\x00", "-")
        d = d.translate(str.maketrans("çğıöşüâîû", "cgiosuaiu"))
        self.desen = re.compile(d)
        self.gtin = m.get("gtin") or ""
        mk = norm(m["marka"])
        self.markalar = MARKA_TAKMA.get(mk, [mk])
        self.tokenler = set(norm(m["model"]).split())
        # model kodları (harf önekli: et13450, hd9650, ep2220): başlıkta aynı önekli başka kod varsa başka modeldir
        self.kodlar = [t for t in self.tokenler if re.match(r"^[a-z]{2,}\d{3,}", t)]
        self.kisa_kodlar = [t for t in self.tokenler if re.match(r"^[a-z]{1,3}\d{2,}$", t)]

    def marka_var(self, baslik_n, marka_alani=""):
        mf = norm(marka_alani)
        if mf and any(mf == a or mf.startswith(a + " ") for a in self.markalar):
            return True
        return any(re.search(r"\b" + re.escape(a) + r"\b", baslik_n) for a in self.markalar)

    def uyar(self, baslik, marka_alani="", gtin="", marka_kesin=False):
        b = norm(baslik)
        if DISLA.search(b):
            return False
        if self.gtin and gtin and str(gtin).strip() == self.gtin:
            return True
        if not (marka_kesin or self.marka_var(b, marka_alani)):
            return False
        mt = self.desen.search(b)
        if not mt:
            return False
        # aynı rakamlı, farklı harfli kod (D30 / C30 gibi) başka üreticinin sürümüdür
        for k in self.kisa_kodlar:
            hk, rk = re.match(r"^([a-z]+)(\d+)", k).groups()
            for t in b.split():
                mt2 = re.match(r"^([a-z]+)(\d+)$", t)
                if mt2 and mt2.group(2) == rk and mt2.group(1) != hk:
                    return False
        for k in self.kodlar:
            on = re.match(r"^[a-z]+", k).group(0)
            for t in b.split():
                if t.startswith(on) and re.match(r"^[a-z]+\d", t) and re.match(r"^[a-z]+", t).group(0) == on \
                        and not (t.startswith(k) or k.startswith(t)):
                    return False
        sonra = b[mt.end():].split() if b[mt.end():mt.end() + 1] in ("", " ") else []
        if sonra and sonra[0] in VARYANT and sonra[0] not in self.tokenler:
            return False
        return True


MODEL = {m["id"]: Model(m) for m in MODELLER}
KAT_KISA = {"air": "airfryer", "aki": "akilli-saat", "dik": "dikey-supurge", "e-b": "e-bisiklet",
            "e-s": "e-scooter", "kah": "kahve-makinesi", "kul": "kulaklik", "rob": "robot-supurge",
            "tel": "televizyon", "guc": "guc-istasyonu"}


def marka_slug(s):
    s = s.lower().translate(str.maketrans("çğıöşüâä", "cgiosuaa"))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def kategori_modelleri(kisa, slug):
    kat = KAT_KISA[kisa]
    return [x for x in MODEL.values() if x.kat == kat and marka_slug(x.m["marka"]) == slug]


def tl_sayi(s):
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    m = re.search(r"[\d.]+(,\d+)?", s.replace(" ", ""))
    return float(m.group(0).replace(".", "").replace(",", ".")) if m else None
