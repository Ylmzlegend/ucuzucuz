# ucuzucuz

E-bisiklet, e-scooter, robot ve dikey süpürge, airfryer, Türk kahvesi ve espresso makinesi, televizyon, güç istasyonu, akıllı saat ve kablosuz kulaklık tekliflerini Trendyol, Hepsiburada, n11, MediaMarkt, Teknosa, Vatan ve PttAVM genelinde karşılaştıran statik site (10 kategori, yaklaşık 1.600 model).
Her teklifte toplam tutar, kargo, satıcı puanı ve son kontrol tarihi yazar. Sunucu ve veritabanı gerekmez.

## Klasörler
| Yol | Ne işe yarar |
|---|---|
| `data/kaynak/YYYY-AA-GG.json` | O gün mağaza sayfalarından toplanan ham fiyatlar (kaynak kaydı) |
| `data/urunler/<kategori>.csv` | Ürünler ve özellikleri (Excel'de açılır) |
| `data/offers.csv`, `data/sellers.csv` | Teklifler ve satıcılar |
| `data/fiyat_gecmisi.csv` | Ürünün her kontrol günündeki en düşük fiyatı, önerilen satıcının fiyatı, satıcı sayısı; elle dokunma |
| `data/puanlar.csv` | Ürünü alanların Trendyol ve Hepsiburada'daki puanı ve kişi sayısı |
| `config.json` | Kategoriler, özellikler, filtreler, metinler |
| `build.py` | Siteyi `dist/` klasörüne üretir |
| `tools/` | Veri aktarma ve fiyat güncelleme araçları |
| `.github/workflows/yayinla.yml` | Her güncellemede siteyi otomatik yayınlar |

## Bilgisayarında görmek
Python 3 kur (python.org), sonra proje klasöründe:

    pip install -r requirements.txt
    python build.py --preview

`dist/index.html` dosyasını çift tıkla.

## İnternette yayınlamak (bir kez, yaklaşık 15 dakika)
1. github.com'da hesap aç. Yeni bir depo (repository) oluştur, adı `ucuzucuz`, herkese açık (Public).
2. Depo sayfasında "uploading an existing file"a tıkla, bu klasörün içindekileri sürükle. `dist` klasörünü yükleme. Gizli `.github` klasörünün de yüklendiğini kontrol et. Yüklenmediyse GitHub Desktop uygulamasıyla yükle.
3. Depoda Settings → Pages → Source: "GitHub Actions" seç.
4. Actions sekmesinde "Siteyi yayınla" çalışır, birkaç dakika sonra site `kullaniciadin.github.io/ucuzucuz` adresinde açılır.
5. Alan adı: `config.json` içindeki `base_url` satırını yeni adresle değiştir (sitenin gerçek adresi neyse o yazmalı). Sonra Settings → Pages → Custom domain alanına `ucuzucuz.com` yaz. Alan adını aldığın firmanın DNS panelinde GitHub'ın gösterdiği kayıtları ekle (A kayıtları ve `www` için CNAME). "Enforce HTTPS"i işaretle.

Bundan sonra depoya her yeni dosya yüklediğinde site kendiliğinden yeniden yayınlanır.

## Fiyatları güncel tutmak
Büyük mağazalar sunuculardan gelen otomatik istekleri engelliyor. Bu yüzden fiyatlar bir tarayıcı üzerinden okunuyor:

- **Claude ile (önerilen):** Claude masaüstü uygulaması açıkken Claude'a "ucuzucuz fiyatlarını güncelle" de. Yaptığı iş:
  1. Her mağazanın `/robots.txt` sayfasını tarayıcıda açar, `tools/tarayici/topla.js` dosyasını çalıştırır. Betik `offers.csv` içindeki bütün linkleri sırayla açar; fiyatı, stoku, satıcı puanını, ürün puanını okur, kapanmış linkleri işaretler. Mağaza "dur" derse (403, 429) durur, zorlamaz.
  2. Sonuçları bir klasöre `<site>.json` olarak kaydeder.
  3. `python tools/fiyat_yenile.py KLASOR YYYY-AA-GG` teklifleri, satıcıları, ürün puanlarını ve fiyat geçmişini günceller; ölü linkleri siler.
  4. `python build.py --preview` ile kontrol eder, `data/` değişikliklerini GitHub'a gönderir. Site kendiliğinden güncellenir.

  Yeni model eklemek için eski yol da duruyor: `tools/build_snapshot.py` ve `tools/import_snapshot.py`.
- **Elle, tek teklif:**

      python tools/set_price.py P07-TY-aldimgitti 17199
      python tools/set_price.py P07-TY-aldimgitti --ayni      # fiyat aynı, bugün kontrol ettim
      python tools/set_price.py P07-TY-aldimgitti --stok-yok

  Teklif kimlikleri `data/offers.csv` dosyasının ilk sütununda.

14 günden eski veya stokta olmayan teklif "en ucuz" hesabına girmez. Güncelleme yapılmazsa site eski fiyatı en ucuz diye göstermez.

## Yeni ürün veya kategori eklemek
- **Ürün:** `data/kaynak/modeller.json` dosyasına bir kayıt ekle (ya da Claude'a model adını söyle):
  - `id`, `kategori`, `marka`, `model`, `specs` (kategorinin özellikleri),
  - `ty`: Trendyol ilan yolları (`{"yol": "/marka/...-p-123", "not": ""}`),
  - `hb_ara`: Hepsiburada'da aranacak metin, `hb_desen`: doğru ilanı seçen düzenli ifade (ör. `delta 3(?! ?(plus|max))`, Plus/Max sürümlerini dışarıda bırakır).

  Bir sonraki güncellemede fotoğrafı ve teklifleri kendiliğinden gelir. Hepsiburada'da aynı ürünün farklı renk ilanları ayrı ayrı okunur; set ürünler ve aksesuarlar fiyat kuralıyla elenir.
- **Kategori:** `config.json` → `categories` içine bir blok ekle (`ozellikler`, `filtreler`, isteğe bağlı `deger`), sonra `data/urunler/<anahtar>.csv` dosyasını aynı sütun adlarıyla oluştur. Ürünü olmayan kategori sitede görünmez. Telefon, dizüstü ve konsol tanımları hazır, yalnızca ürün bekliyor.

## Bizi farklı yapan üç şey
- **Önerimiz:** satıcı puanı `guvenilir_puan` (9,0) ve üstü olanlar ile sitelerin kendi satışı içinde kargo dahil en ucuzu. Daha ucuzu varsa puanıyla birlikte ayrıca gösterilir.
- **Etiketteki indirim testi:** ilanda en az %10 indirim yazıyorsa fiyat, aynı ürünü satan diğer satıcıların ortanca fiyatıyla karşılaştırılır (en az 4 satıcı gerekir).
- **Ürün puanı:** yalnızca satın alanların puan verebildiği Trendyol ve Hepsiburada'dan alınır, iki site ayrı ayrı yazılır. Arama motoru verisine (JSON-LD) puan eklenmez; başka sitenin puanını kendi puanımız gibi göstermeyiz.

Sıralama ölçütü, sıralamanın olduğu yerde yazar (Reklam Yönetmeliği 28/A). Para karşılığı üst sıra yok; olursa "reklam" diye etiketlenmesi gerekir.

## Veri kuralları
- Trendyol'da "Kargo Bedava" ilanlarda kargo 0 yazılır. Kargo net değilse alan boş kalır, sitede "+ kargo olabilir" yazar ve toplam tutara eklenmez.
- Hepsiburada'daki sepette indirimli fiyat herkese uygulandığı için o fiyat kullanılır. Premium üyelere özel fiyat kullanılmaz. Hepsiburada ilanında ücretsiz kargo yazmıyorsa kargo "Belirtilmemiş" kalır.
- Hepsiburada'da ürün sayfasındaki diğer satıcılar da alınır (en ucuz 8 tanesi); satıcı bağlantısı `?magaza=` ile o satıcıyı açar.
- Yeni siteler: n11 ve MediaMarkt'ta arama sayfası, Teknosa, Vatan ve PttAVM'de marka + kategori sayfaları okunur (bu sitelerin robots.txt kuralları arama sayfasına izin vermiyor). İlan başlığı modelin desenine uymalı; aksesuar, yedek batarya, set, vitrin ve yenilenmiş ilanlar alınmaz. Teknosa'da barkod tutarsa desene bakılmaz. PttAVM'de satıcı adı ürün sayfasından okunur.
- Amazon eklenmedi: robots.txt dosyası Claude adına yapılan okumayı açıkça yasaklıyor.
- Ham dosyalar farklı günlerde toplanabilir; her teklif kendi kontrol tarihini taşır (`build_snapshot.py` o güne kadarki en yeni `ty_`, `hb_`, `ek_` dosyasını kullanır).
- Satıcı puanı platformun kendi puanıdır (10 üzerinden). Puanı 0 olan ya da 10'dan az değerlendirmesi olan satıcının puanı gösterilmez. "Güvenilir satıcı" eşiği `config.json` → `guvenilir_puan` (şu an 9,0).
- Ürün fotoğrafı ilanın kendi görselinden gelir ve mağazanın sunucusundan küçültülmüş haliyle gösterilir. Kapatmak için `config.json` → `"gorseller": false`.
- Otomatik katalog: `tools/ek_siteler/katalog.py` Trendyol kategori taramasından markalı modelleri çıkarır, `katalog_birlestir.py` adlarını temizler (`ad_temizle.py`), aynı ürünün tekrarlarını birleştirir, özellikleri başlık ve ürün bilgisinden okur (`ozellik.py`) ve bütün sitelerin ilanlarını eşleştirir. Bu modeller `modeller.json` içinde `"otomatik": 1` ile işaretlidir; hiçbir sitede teklifi olmayan model eklenmez.
- Sıfır ürünlerde garanti zaten olduğu için sitede garanti türü gösterilmez. Bunun yerine her satırda en ucuz tekliften farkı yazar.
- Fiyatı en düşük teklifin 1,5 katını aşan ya da ortancanın yarısının altında kalan ilanlar (set ürünler, aksesuarlar, hatalı ilanlar) alınmaz.
- Ehliyet ve plaka notları bilgilendirme amaçlıdır. Yayına almadan önce resmi mevzuattan doğrula.
- Hata gördüğünde `build.py` hangi dosyanın kaçıncı satırında olduğunu yazar ve siteyi üretmez.
