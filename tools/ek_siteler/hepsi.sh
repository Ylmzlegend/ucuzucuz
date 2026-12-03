set -e
cd /home/claude/ham2
python3 esle_n11.py >/dev/null; python3 esle_mm.py >/dev/null; python3 esle_tk.py >/dev/null; python3 esle_vt.py >/dev/null
python3 esle_pt.py >/dev/null; python3 esle_pt2.py
python3 - <<'PY'
import json
from esle import *
ref = json.load(open("ref.json")); det = json.loads(open("parcalar/vtd.0").read())
hedef = json.load(open("vt_sm_hedef.json")); ek = json.load(open("ek_vt.json"))
for mid, slugs in hedef.items():
    x = MODEL[mid]; r = ref.get(mid)
    for s in slugs:
        ad, fiyat, stok = det.get(s, ["", None, 0])[:3]
        if fiyat and stok and x.uyar(ad) and (not r or 0.6 * r[0] <= fiyat <= 1.6 * r[0]):
            ek.setdefault(mid, []).append(["Vatan", None, fiyat, None, "/" + s, 1, None, "", ad])
json.dump(ek, open("ek_vt.json", "w"), ensure_ascii=False)
PY
python3 birlestir.py
