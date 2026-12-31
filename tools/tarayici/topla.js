/* ucuzucuz fiyat toplayıcı: mağazanın kendi sekmesinde (ör. https://www.trendyol.com/robots.txt) çalışır.
   data/offers.csv içindeki o mağazaya ait her ürün sayfasını sırayla açar; link sağlam mı, fiyat ve stok ne, yazar.
   Sonuç localStorage'da birikir, sekme yenilense de kaldığı yerden sürer.
   İnsan kontrolü ya da engel çıkarsa (403/429) durur, zorlamaz.

   ucuzTopla.baslat({dal:'main', tarih:'2026-12-31'})  → taramayı başlatır
   ucuzTopla.durum()                                    → ilerleme
   ucuzTopla.parca(i)                                   → sonucun i. parçası (180.000 karakter)

   Kayıt: yol → {d: http durumu, u: yönlendiği yol (değiştiyse), t: başlık, g: görsel, p: [ürün puanı, adet],
                 o: [[satıcı, liste fiyatı, ödenecek fiyat, kargo (0/null/tutar), stok 1/0, satıcı puanı, satıcı kimliği, yol]]} */
window.ucuzTopla = (() => {
  const host = location.hostname.replace(/^www\./, '');
  const SITE = {
    'trendyol.com': { isci: 2, bekle: 350 }, 'hepsiburada.com': { isci: 1, bekle: 450 },
    'n11.com': { isci: 1, bekle: 450 }, 'pttavm.com': { isci: 1, bekle: 900 },
    'mediamarkt.com.tr': { isci: 1, bekle: 500 }, 'teknosa.com': { isci: 1, bekle: 600 },
    'vatanbilgisayar.com': { isci: 1, bekle: 800 },
  }[host];
  const S = { D: {}, liste: [], k: 0, hata: 0, dur: '', bitti: false, anahtar: '' };
  const uyku = ms => new Promise(r => setTimeout(r, ms));
  const sayi = s => { const m = String(s ?? '').replace(/[^\d.,]/g, ''); return m ? parseFloat(m.replace(/\./g, '').replace(',', '.')) : null; };
  const kisa = (s, n) => String(s || '').replace(/\s+/g, ' ').trim().slice(0, n);

  // "anahtar = {...}" biçimindeki gömülü veriyi parantez sayarak çıkarır
  const gomulu = (h, anahtar) => {
    const i = h.indexOf(anahtar); if (i < 0) return null;
    const b = h.indexOf('{', i); let d = 0, q = false, e = false, j = b;
    for (; j < h.length; j++) {
      const c = h[j];
      if (q) { if (e) e = false; else if (c === '\\') e = true; else if (c === '"') q = false; }
      else if (c === '"') q = true; else if (c === '{') d++; else if (c === '}' && !--d) break;
    }
    try { return JSON.parse(h.slice(b, j + 1)); } catch (x) { return null; }
  };
  const ld = d => [...d.querySelectorAll('script[type="application/ld+json"]')].flatMap(s => {
    try { const x = JSON.parse(s.textContent); return Array.isArray(x) ? x : [x]; } catch (e) { return []; }
  });

  const OKU = {
    'trendyol.com'(h) {
      const p = (gomulu(h, '__envoy__SHARED_PROPS') || {}).product; if (!p) return null;
      const ml = p.merchantListing || {}, o = [];
      const ekle = (m, v, ana) => {
        if (!m || !v || !v.price) return;
        const f = v.price.discountedPrice?.value, l = v.price.originalPrice?.value;
        if (f) o.push([m.name, l && l > f ? l : null, f, (v.freeCargo ?? m.freeCargo) ? 0 : null,
          v.inStock === false || v.sellable === false || (ana && p.inStock === false) ? 0 : 1,
          m.sellerScore?.value || null, String(m.id || ''), '']);
      };
      ekle(ml.merchant, ml.winnerVariant, true);
      (ml.otherMerchants || []).forEach(m => ekle(m, (m.variants || [])[0]));
      const r = p.ratingScore || {};
      return { t: kisa(p.name, 110), g: (p.images || [])[0] || '', p: r.totalCount || r.totalRatingCount ? [r.averageRating, r.totalCount || r.totalRatingCount] : null,
        o: [o[0], ...o.slice(1).sort((a, b) => a[2] - b[2])].filter(Boolean).slice(0, 20) };
    },
    'hepsiburada.com'(h, d) {
      const el = d.querySelector('#reduxStore'); if (!el) return null;
      const ps = JSON.parse(el.textContent).productState, p = ps && ps.product; if (!p || !p.name) return null;
      const son = x => { const v = (x || []).map(y => y.value).filter(Boolean); return v.length ? [Math.max(...v), Math.min(...v)] : [null, null]; };
      const o = [], puan = r => r && r.ratingQuantity >= 10 ? r.lifetimeRating : null;
      const [l0, f0] = son(p.prices);
      if (f0) o.push([p.merchantName, l0 > f0 ? l0 : null, f0, p.shipmentInformation?.freeShipping ? 0 : null, p.isInStock ? 1 : 0, puan(p.merchant), p.merchantId || '', '']);
      (p.listings || []).forEach(x => { const [l, f] = son(x.prices); if (f) o.push([x.merchantName, l > f ? l : null, f, x.freeShipping ? 0 : null, x.isSalable === false ? 0 : 1, puan(x.ratingSummary), x.merchantId || '', '']); });
      const ag = ps.seoInformation?.productStructuredData?.['@graph']?.[0]?.aggregateRating;
      const g = p.media && p.media[0] && (p.media[0].notFormattedUrl || p.media[0].url);
      return { t: kisa(p.name, 110), g: String(g || '').replace('{size}', '424'), p: ag && ag.ratingCount ? [+ag.ratingValue, +ag.ratingCount] : null, o };
    },
    'n11.com'(h) {
      const m = gomulu(h, 'window.model'), p = m && m.product; if (!p) return null;
      const f = sayi(p.price) || p.displayPriceFloat, l = p.displayPriceFloat, o = [];
      const kargo = s => /ücretsiz/i.test(s || '') ? 0 : null;
      if (f) o.push([p.seller?.nickName || '', l > f ? l : null, f, kargo(p.shipmentCondition), p.outOfStock ? 0 : 1, p.sellerGrade ? p.sellerGrade / 10 : null, String(p.seller?.id || ''), '']);
      ((m.unificationInfo || {}).otherSellersProducts || []).forEach(x => {
        const y = sayi(x.finalPrice || x.price);
        if (y) o.push([x.sellerNickName, null, y, x.isFreeShipment ? 0 : null, 1, x.sellerGrade ? x.sellerGrade / 10 : null, String(x.sellerId || ''), String(x.url || '').replace(/^https?:\/\/[^/]+/, '')]);
      });
      return { t: kisa(p.title, 110), g: String((p.images || [])[0]?.path || '').replace('{0}', '640'), p: null, o };
    },
    'pttavm.com'(h, d) {
      const p = ld(d).find(x => x['@type'] === 'Product'); if (!p) return null;
      const a = p.offers || {}, r = a.shippingDetails?.shippingRate?.value;
      const s = h.match(/merchantRating[^>]*>\s*([\d.,]+)\s*</);
      return { t: kisa(p.name, 110), g: Array.isArray(p.image) ? p.image[0] : p.image || '', p: p.aggregateRating?.reviewCount ? [+p.aggregateRating.ratingValue, +p.aggregateRating.reviewCount] : null,
        o: a.price ? [[a.seller?.name || '', a.highPrice > a.price ? a.highPrice : null, a.price, r === 0 ? 0 : r ?? null, /InStock/.test(a.availability || '') ? 1 : 0, s ? +s[1].replace(',', '.') : null, '', '']] : [] };
    },
    'mediamarkt.com.tr'(h, d) {
      const x = ld(d).map(y => y.object || y).find(y => /Product/.test(y['@type'] || '') && y.offers); if (!x) return null;
      return { t: kisa(x.name, 110), g: (x.image || [])[0] || '', p: x.aggregateRating ? [+x.aggregateRating.ratingValue, +(x.aggregateRating.reviewCount || x.aggregateRating.ratingCount || 0)] : null,
        o: [].concat(x.offers).filter(a => a.price).map(a => [a.seller?.name || 'MediaMarkt', null, a.price, a.shippingDetails?.shippingRate?.value ?? null, /InStock/.test(a.availability || '') ? 1 : 0, null, a.seller?.id || '', (a.url || '').replace(/^https?:\/\/[^/]+/, '')]) };
    },
    'teknosa.com'(h, d) {
      const l = ld(d).map(y => y['@graph'] || y).find(y => y && y['@type'] === 'Product');
      const ham = l ? '' : [...d.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent).join(' ');
      const f = l ? +l.offers?.price : +(ham.match(/"price":\s*"([\d.]+)"/) || [])[1];
      if (!f) return null;
      const liste = sayi(d.querySelector('.prc-first')?.textContent), dv = k => (h.match(new RegExp(`data-${k}="([^"]*)"`)) || [])[1] || '';
      return { t: kisa(dv('product-name') || d.title, 110).replace(/&#0?34;/g, '"'), g: (ham.match(/"image":\s*\[\s*"([^"]+)"/) || [])[1] || (l && [].concat(l.image)[0]) || '', p: null,
        o: [[dv('shop-name') || kisa(d.querySelector('.pdp-seller-info b')?.textContent, 60) || 'Teknosa', liste > f ? liste : null, f, dv('product-free-shipping') === 'Y' ? 0 : null, dv('product-stock') === 'N' ? 0 : 1, null, dv('shop-id'), '']] };
    },
    'vatanbilgisayar.com'(h, d) {
      const p = ld(d).find(x => x['@type'] === 'Product'); if (!p || !p.offers) return null;
      const a = p.offers, av = a.availability || '';
      // InStoreOnly: yalnızca mağazada satılıyor, internetten alınamıyor
      return { t: kisa(p.name, 110), g: [].concat(p.image)[0] || '', p: p.aggregateRating ? [+p.aggregateRating.ratingValue, +(p.aggregateRating.reviewCount || p.aggregateRating.ratingCount || 0)] : null,
        m: /InStoreOnly/.test(av) ? 1 : 0, o: +a.price ? [['Vatan', null, +a.price, null, /InStock|LimitedAvailability|OnlineOnly/.test(av) ? 1 : 0, null, '', '']] : [] };
    },
  }[host];

  const kaydet = () => { try { localStorage.setItem(S.anahtar, JSON.stringify(S.D)); } catch (e) { S.dur = 'kayıt alanı dolu'; } };

  async function isci() {
    while (S.k < S.liste.length && !S.dur) {
      const yol = S.liste[S.k++]; if (S.D[yol]) continue;
      try {
        const r = await fetch(yol, { credentials: 'include' });
        if (r.status === 403 || r.status === 429) { S.dur = `site durdurdu (${r.status}): ${yol}`; break; }
        const h = await r.text(), d = new DOMParser().parseFromString(h, 'text/html');
        const v = r.ok ? OKU(h, d) : null;
        const u = r.url.replace(/^https?:\/\/[^/]+/, '');
        S.D[yol] = { d: r.status, ...(u.split('?')[0] !== yol.split('?')[0] ? { u } : {}), ...(v || { o: null }) };
        S.hata = 0;
      } catch (e) { if (++S.hata > 8) { S.dur = 'art arda hata: ' + e; } }
      if (S.k % 20 === 0) kaydet();
      await uyku(SITE.bekle + Math.random() * 250);
    }
  }

  return {
    async baslat({ dal = 'main', tarih, sinir = 0, yollar = null }) {
      S.anahtar = '__ucuz_' + tarih; S.dur = ''; S.bitti = false; S.k = 0;
      try { S.D = JSON.parse(localStorage.getItem(S.anahtar) || '{}'); } catch (e) { S.D = {}; }
      if (!yollar) { // Teknosa dış adrese istek attırmıyor; orada yollar elle verilir
        const csv = await (await fetch(`https://raw.githubusercontent.com/Ylmzlegend/ucuzucuz/${dal}/data/offers.csv`)).text();
        yollar = csv.split('\n').map(l => (l.match(/https:\/\/www\.([a-z0-9.]+)(\/[^,"\r]*)/) || [])).filter(m => m[1] === host).map(m => m[2]);
      }
      // n11'de adresteki ?magaza= hangi satıcının ilanı olduğunu belirler; diğerlerinde sayfa tektir
      S.liste = [...new Set(yollar.map(y => host === 'n11.com' ? y : y.split('?')[0]))];
      if (sinir) S.liste = S.liste.slice(0, sinir);
      Promise.all(Array.from({ length: SITE.isci }, isci)).then(() => { kaydet(); S.bitti = true; });
      return `${host}: ${S.liste.length} sayfa, ${Object.keys(S.D).length} hazır`;
    },
    durum() {
      const v = Object.values(S.D);
      return { host, toplam: S.liste.length, okunan: v.length, fiyatli: v.filter(x => x.o && x.o.length).length, bos: v.filter(x => !x.o).length, yonlenen: v.filter(x => x.u).length, bitti: S.bitti, dur: S.dur };
    },
    ornek(n = 2) { return Object.entries(S.D).slice(-n); },
    parca(i) {
      if (i === 0 || !S.metin) S.metin = JSON.stringify(S.D);
      const b = 180000, p = S.metin.slice(i * b, (i + 1) * b);
      return `${host}|${i}|${Math.ceil(S.metin.length / b)}|§§§` + p + '§§§' + 'x'.repeat(Math.max(0, 115000 - p.length));
    },
  };
})();
'hazır: ' + location.hostname;
