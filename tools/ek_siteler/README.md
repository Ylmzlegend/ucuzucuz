# Diğer siteler (n11, MediaMarkt, Teknosa, Vatan, PttAVM)

Tarayıcıda toplanan ham ilanları `modeller.json` ile eşleştirip `data/kaynak/ham/ek_<tarih>.json` dosyasını üretir.

- `esle.py`: ortak eşleştirme kuralları (desen, marka, aksesuar/yedek batarya/set/vitrin ayıklama, varyant ve model kodu kontrolü).
- `esle_<site>.py`: her sitenin ham dosyasını okur, `ek_<site>.json` yazar. Referans fiyatın 0,6 ile 1,6 katı dışındaki ilanlar alınmaz.
- `birlestir.py`: siteleri tek `ek_<tarih>.json` dosyasında birleştirir. `hepsi.sh` hepsini sırayla çalıştırır.

Okunan sayfalar (robots.txt'e uygun): n11 `/arama?q=`, MediaMarkt `/tr/search.html?query=` (Claude-User'a açık),
Teknosa `/<marka>-<kategori>-bc-<kod>`, Vatan `/<marka>/<kategori>/` ve `sitemap.axd`, PttAVM `/<marka>/<kategori>-c-<id>` ve ürün sayfası.
Amazon robots.txt'i Claude-User'ı yasakladığı için okunmaz.
