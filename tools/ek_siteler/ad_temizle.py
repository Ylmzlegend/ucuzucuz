"""Otomatik eklenen model adlarını temizler ve aynı ürünün tekrarlarını bulur.

temizle(marka, model, kat) -> temiz ad ya da None (ad kullanılamayacak kadar bozuksa)
kume_anahtar(model)       -> eşleştirme için normalize token kümesi
"""
import re

KATLAMA = str.maketrans("çğıöşüâîû", "cgiosuaiu")

# Bu kelimelerden itibaren başlığın geri kalanı açıklamadır, kesilir (katlanmış yazımla).
KES = set("""
kahvesi kahve turk sut kopurtuculu toz torbasiz sistemli baslikli filtreli ayarli programli program farkli on
arada erkek kadin unisex dag e-dag bisikleti bisiklet bisikletler islak kuru istasyonlu istasyon cop bosaltim
bosaltma ikili tekli manuel az yag yagli yagsiz fritozu fritoz wifi wi-fi baglantili haritalama arama makarali
titresimli magsafe sarj kablosuz cantali lcd gostergeli aksesuarli lisansli kisilik aile kapasiteli pencereli
ergonomik metal celik secenekli zamanlayicili heissluftfriteuse heibluftfriteuse einfache espresso cappuccino
makinesi makine supurge supurgesi velo batarya strap dikey pratik karbon katlanir zamanlayici dijital
yil gizli kadro titresim moplu konusan visne wi
cleaner cleanner vacuum
dokunmatik ekranli led renkli siyah beyaz gri kirmizi mavi pembe yesil mor lacivert violet rosie inox gold
gumus silver black white
""".split())
# Başta duruyorsa atılan açıklama kelimeleri.
BAS_AT = KES | {"ekran", "tasarim", "airfryer", "fritoz", "robot", "akilli", "saat"}
RENK = {"siyah", "beyaz", "gri", "kirmizi", "mavi", "pembe", "yesil", "mor", "lacivert", "violet", "rosie",
        "inox", "gold", "gumus", "silver", "black", "white"}
# Bisiklette motor/parça markaları ad değil
KES_KAT = {"e-bisiklet": {"bosch", "shimano", "bafang"}}
# Başlığa göre tamamen atılanlar (aksesuar ya da yanlış kategori)
COP = re.compile(r"\b(tamper|ghg|yedek|kılıf|kilif|klips|çengeli|cengeli)\b", re.I)
SAYIM = {"farkli", "on", "filtreli", "programli", "program", "kisilik", "secenekli", "ayarli", "yil"}
TEK_AT = {"aqua", "okka", "tkm", "in1", "6in1", "motor"}
HEP_BUYUK = {"tkm", "tcm", "bkk", "sdi", "vrt", "vrw", "vrr", "vcp", "vcr", "vcw", "ceg", "cep", "tem", "fra", "lcd", "sd"}
VARYANT = {"pro", "plus", "max", "ultra", "lite", "mini", "s", "x", "se", "neo", "air", "go", "fe", "promax",
           "classic", "sport", "active", "dual", "duo", "xl", "xxl", "plus+", "evo", "slim", "milk", "master"}
TR_I = ("hatır", "yıl", "kırmızı", "katlanır", "taşım", "kahvaltı", "kıvam")
KUCUK_KELIME = {"in", "mod", "pro", "max", "air", "go", "one", "fry", "eco", "neo", "jet", "art", "pet", "dk", "mm",
                "cm", "kw", "joy", "our", "mag", "rim", "fit", "top", "hot", "big", "mix", "eko", "duo", "fe", "plus"}


def katla(s):
    s = s.replace("̇", "").replace("İ", "i").replace("I", "ı").lower()
    return s.translate(KATLAMA)


def _tok_katla(t):
    return re.sub(r"[^a-z0-9&+\-/'.]", "", katla(t))


def _kes_mi(t, kat):
    k = _tok_katla(t)
    parcalar = [p for p in re.split(r"[&+/'.\-]", k) if p]
    for p in parcalar:
        if p in KES or p in KES_KAT.get(kat, ()):
            return True
        if re.fullmatch(r"\d+(ah|wh)", p):
            return True
    return False


def _i_duzelt(t):
    """Türkçe küçük harfe çevrilirken bozulan Latin kelimeler: Magıc -> Magic, Rs-Iıı -> RS-III."""
    tl = t.lower()
    if "ı" not in t or tl.startswith(TR_I) or any(c in t for c in "çğöşüÇĞÖŞÜ"):
        return t
    if len(tl) >= 4 and re.search(r"[^aeiouıIi]ı$", tl) and not re.fullmatch(r"[\w-]*i[ıi]+", tl):
        return t
    t = re.sub(r"(?<![A-Za-zı])I[ıi]{1,2}(?![A-Za-zı])", lambda m: m.group(0).upper().replace("ı", "I"), t)
    return t.replace("ı", "i")


def _harf_duzelt(t, onceki_sayi, sonraki_sayi):
    tl = t.lower()
    if re.search(r"\d", t) and re.search(r"[a-zA-Z]", t):
        harf = re.match(r"^([A-Za-z]*)", t).group(1)
        if harf.lower() in KUCUK_KELIME or harf.lower() in VARYANT:
            return t
        if re.fullmatch(r"[a-z]?\d+i", t):
            return t[0].upper() + t[1:]
        if t == tl or (re.match(r"^[A-Z][a-z]{1,2}\d", t)) or re.match(r"^[A-Z][a-z]+\d+[a-z]", t):
            return t.upper()
        return t
    if t.isalpha() and t.isascii():
        if tl in HEP_BUYUK:
            return t.upper()
        if tl not in KUCUK_KELIME and tl not in VARYANT:
            if 2 <= len(t) <= 3 and sonraki_sayi:
                return t.upper()
            if onceki_sayi and (len(t) <= 2 or (len(t) == 3 and not re.search(r"[aeiou]", tl))):
                return t.upper()
    if t.isalpha() and t == tl and len(t) >= 4:
        return t[0].upper() + t[1:]
    return t


def temizle(marka, model, kat):
    if not model or COP.search(model):
        return None
    s = model.replace("̇", "")
    s = re.sub(r"[®™“”\"]", "", s).replace("’", "'").replace("‘", "'")
    s = re.sub(r"\(.*?\)|\(", " ", s)
    s = re.sub(r"[(),]", " ", s)
    s = re.sub(r"(?i)\bkulakl[ıi]k-", "", s)
    # "2'si 1 arada", "3'ü 1", "5 in 1", "3in1" çıkarılır (kesilmez; ardından gelen kod korunur)
    s = re.sub(r"\b\d+\s*'\s*(si|sı|ü|u|i)\s*1(\s*arada)?\b", " ", s, flags=re.I)
    s = re.sub(r"\b\d\s*in\s*1\b|\b\d\s+in\b(?!\s*\d)", " ", s, flags=re.I)
    # marka adını modelden çıkar (Black+Decker, -Bosch, ONVO ...)
    mk = re.sub(r"[&+]", "[&+]", re.escape(katla(marka)).replace(r"\&", "&").replace(r"\+", "+"))
    mk_parca = {p for p in re.split(r"[\s&+]+", katla(marka)) if len(p) >= 4}
    toks = s.split()
    yeni = []
    for t in toks:
        tk = katla(t)
        if re.fullmatch(mk, tk) or tk in mk_parca:
            continue
        t = re.sub(r"-" + re.escape(marka) + r"$", "", t, flags=re.I)
        yeni.append(t)
    toks = yeni
    # TV / LG kodlarında ".apdz", ".bbbqltk" gibi küçük harf ekleri at
    toks = [re.sub(r"(?<=\w)\.[a-z]{4,}$", "", t) for t in toks]
    # baştaki yıl, "6 kişilik" gibi sayı ve açıklama kelimeleri
    while toks:
        k = _tok_katla(toks[0])
        if re.fullmatch(r"20[12]\d", k) and len(toks) > 1:
            toks.pop(0)
        elif re.fullmatch(r"\d{1,2}", k) and len(toks) > 1 and _kes_mi(toks[1], kat):
            toks.pop(0)
        elif k in BAS_AT or (_kes_mi(toks[0], kat) and len(toks) > 1):
            toks.pop(0)
        else:
            break
    # ilk açıklama kelimesinden kes; hemen önceki küçük sayı ("8 farklı", "10 ön") da gider
    for i, t in enumerate(toks):
        if i > 0 and _kes_mi(t, kat):
            toks = toks[:i]
            if toks and re.fullmatch(r"\d{1,2}", toks[-1]) and len(toks) > 1 and _tok_katla(t).split("-")[0] in SAYIM:
                toks.pop()
            break
    # sondaki renkler ve noktalama
    while toks and (_tok_katla(toks[-1]) in RENK or re.fullmatch(r"[\W_]+", toks[-1])):
        toks.pop()
    toks = [t.strip(".,;:-'") if not re.search(r"\d", t[-1:] or "") else t.rstrip(".,;:'") for t in toks]
    toks = [t for t in toks if t]
    if not toks:
        return None
    toks = [_i_duzelt(t) for t in toks]
    sayi = [bool(re.search(r"\d", t)) for t in toks]
    toks = [_harf_duzelt(t, i > 0 and sayi[i - 1], i + 1 < len(toks) and sayi[i + 1]) for i, t in enumerate(toks)]
    ad = re.sub(r"\s+", " ", " ".join(toks)).strip()
    # kullanılabilirlik: rakamlı bir kod ya da en az iki kelime ya da 5+ harfli tek kelime
    kel = [t for t in toks if re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", t)]
    if ad.lower() in TEK_AT or (len(toks) == 1 and katla(toks[0]) in TEK_AT):
        return None
    if not kel:
        return ad if len(toks) == 1 and re.fullmatch(r"\d{4,}", toks[0]) else None
    if not any(re.search(r"\d", t) for t in toks) and len(kel) == 1 and len(kel[0]) < 4:
        return None
    return ad


def kume_anahtar(ad):
    return frozenset(re.sub(r"[^a-z0-9]", "", katla(t)) for t in ad.split()) - {""}


def ayni_urun(a, b):
    """İki temiz adın aynı ürünü gösterip göstermediği (aynı marka ve kategori içinde)."""
    ka, kb = kume_anahtar(a), kume_anahtar(b)
    if ka == kb:
        return True
    if any(w in ka | kb for w in ("seri", "serisi", "series")):
        return False
    kucuk, buyuk = (ka, kb) if len(ka) <= len(kb) else (kb, ka)
    if not kucuk < buyuk:
        return False
    guclu = any(re.fullmatch(r"\d{4,}", t) or (re.search(r"\d", t) and re.search(r"[a-z]", t) and len(t) >= 5) for t in kucuk)
    fazla = buyuk - kucuk
    return guclu and all(t.isalpha() and len(t) >= 3 and t not in VARYANT for t in fazla)


def guclu_kodlar(ad):
    """Harf ve rakam içeren 5+ karakterli model kodları (hda150, ep5544, 55du7000)."""
    return {t for t in kume_anahtar(ad) if len(t) >= 5 and re.search(r"\d", t) and re.search(r"[a-z]", t)}
