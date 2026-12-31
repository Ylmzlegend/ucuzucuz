/* ucuzucuz: arama, takip listesi, teklif süzgeci, filtre/sıralama, karşılaştırma. Bağımlılık yok. */
(function () {
  'use strict';
  var html = document.documentElement;
  var ROOT = html.getAttribute('data-root') || './';
  var EXPL = html.getAttribute('data-explicit') === '1';
  var D = window.UCUZ || { products: [], categories: {} };     // tam veri (karşılaştırma ve takip sayfalarında)
  var MAX_CMP = 3;

  function href(path) { return ROOT + path + (EXPL && /\/$/.test(path) ? 'index.html' : ''); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function norm(s) {
    var m = { 'ç': 'c', 'ğ': 'g', 'ı': 'i', 'İ': 'i', 'ö': 'o', 'ş': 's', 'ü': 'u', 'Ç': 'c', 'Ğ': 'g', 'Ö': 'o', 'Ş': 's', 'Ü': 'u' };
    return String(s).replace(/[çğıİöşüÇĞÖŞÜ]/g, function (c) { return m[c]; }).toLowerCase();
  }
  var nf0 = new Intl.NumberFormat('tr-TR');
  var nf1 = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 });
  function tl(n) { return n == null ? '-' : nf0.format(Math.round(n)) + ' TL'; }
  function byId(id) { for (var i = 0; i < D.products.length; i++) if (D.products[i].id === id) return D.products[i]; return null; }
  function all(sel, el) { return [].slice.call((el || document).querySelectorAll(sel)); }
  function foto(p, ikon) {
    var c = D.categories[p.kategori];
    ikon = ikon || (c && c.ikon);
    return '<span class="foto">' + (ikon ? '<svg class="ikon" aria-hidden="true"><use href="#ic-' + esc(ikon) + '"/></svg>' : '') + (p.img ? '<img src="' + esc(p.img) + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' : '') + '</span>';
  }

  /* kategori şeridi: telefonda seçili kategoriyi görünür yere kaydır */
  (function () {
    var serit = document.querySelector('.kat-serit-ic');
    var secili = serit && serit.querySelector('a[aria-current]');
    if (secili && serit.scrollWidth > serit.clientWidth) {
      serit.scrollLeft = Math.max(0, secili.offsetLeft - serit.offsetLeft - 16);
    }
  })();

  /* tarayıcı belleği: bazı ortamlarda kapalı olabilir, o zaman sessizce boş döner */
  var store = {
    get: function (k) { try { return JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } }
  };
  var TKEY = 'ucuzucuz-takip';

  /* arama: model listesi (ara.js) yalnızca arama kutusuna dokununca iner; Türkçe karakter duyarsız */
  var bekleyen = null;
  function araListesi(sonra) {
    if (window.ARA) { sonra(window.ARA); return; }
    if (bekleyen) { bekleyen.push(sonra); return; }
    bekleyen = [sonra];
    var el = document.createElement('script');
    el.src = document.documentElement.getAttribute('data-ara-js') || href('assets/ara.js');
    el.onload = function () { bekleyen.forEach(function (f) { f(window.ARA); }); bekleyen = null; };
    el.onerror = function () { bekleyen = null; };
    document.head.appendChild(el);
  }
  all('[data-ara]').forEach(function (araForm) {
    var araIn = araForm.querySelector('input');
    var araList = araForm.querySelector('[role=listbox]');
    var araSec = -1, araSonuc = [];
    var index = null;
    var hazirla = function () {
      araListesi(function (A) {
        index = index || A.u.map(function (x) {
          var k = A.kat[x[1]];
          var p = { ad: x[0], kat: k, path: x[2], best: x[3], img: x[4], pop: x[5] };
          return { p: p, t: norm(p.ad + ' ' + (k ? k[0] : '')) };
        });
        if (document.activeElement === araIn && araIn.value) ara();
      });
    };
    var kapat = function () { araList.hidden = true; araIn.setAttribute('aria-expanded', 'false'); araIn.removeAttribute('aria-activedescendant'); araSec = -1; };
    var isaretle = function (i) {
      all('[role=option]', araList).forEach(function (li, j) { li.setAttribute('aria-selected', j === i ? 'true' : 'false'); });
      araSec = i;
      if (i >= 0) araIn.setAttribute('aria-activedescendant', araIn.id + '-s-' + i); else araIn.removeAttribute('aria-activedescendant');
    };
    var ara = function () {
      var q = norm(araIn.value).trim();
      if (q.length < 2) { kapat(); return; }
      if (!index) { hazirla(); return; }
      var kel = q.split(/\s+/);
      araSonuc = index.filter(function (x) { return kel.every(function (k) { return x.t.indexOf(k) >= 0; }); })
        .map(function (x) { return x.p; })
        .sort(function (a, b) { return (b.best ? 1 : 0) - (a.best ? 1 : 0) || b.pop - a.pop; }).slice(0, 8);
      if (!araSonuc.length) {
        araList.innerHTML = '<li class="ara-yok" role="option" aria-disabled="true">"' + esc(araIn.value) + '" için model bulunamadı</li>';
      } else {
        araList.innerHTML = araSonuc.map(function (p, i) {
          return '<li role="option" id="' + araIn.id + '-s-' + i + '" aria-selected="false" data-i="' + i + '">' + foto(p, p.kat && p.kat[1]) +
            '<span class="ara-ad">' + esc(p.ad) + '<span class="sat-tip">' + esc(p.kat ? p.kat[0] : '') + '</span></span>' +
            '<span class="ara-fiyat">' + (p.best ? esc(tl(p.best)) : 'Stokta yok') + '</span></li>';
        }).join('');
      }
      araList.hidden = false;
      araIn.setAttribute('aria-expanded', 'true');
      araSec = -1;
    };
    var git = function (i) { var p = araSonuc[i]; if (p) location.href = href(p.path); };
    araIn.addEventListener('input', ara);
    araIn.addEventListener('focus', function () { if (index) { if (araIn.value) ara(); } else hazirla(); });
    araIn.addEventListener('keydown', function (e) {
      if (araList.hidden) return;
      if (e.key === 'ArrowDown') { e.preventDefault(); isaretle(Math.min(araSec + 1, araSonuc.length - 1)); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); isaretle(Math.max(araSec - 1, 0)); }
      else if (e.key === 'Enter') { e.preventDefault(); git(araSec >= 0 ? araSec : 0); }
      else if (e.key === 'Escape') { kapat(); }
    });
    araList.addEventListener('mousedown', function (e) {
      var li = e.target.closest('[data-i]');
      if (li) { e.preventDefault(); git(+li.getAttribute('data-i')); }
    });
    araIn.addEventListener('blur', function () { setTimeout(kapat, 120); });
  });

  /* takip listesi: { id: { f: eklendiğindeki fiyat, t: tarih } } */
  var takip = store.get(TKEY) || {};
  var sayiEl = document.querySelector('[data-takip-sayi]');
  var sayiGuncelle = function () {
    var n = Object.keys(takip).length;
    if (!sayiEl) return;
    sayiEl.hidden = n === 0;
    sayiEl.textContent = n;
  };
  sayiGuncelle();
  all('[data-takip-btn]').forEach(function (b) {
    var id = b.getAttribute('data-id');
    var ciz = function () {
      var on = !!takip[id];
      b.textContent = on ? 'Takipten çıkar' : 'Fiyatını takip et';
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    };
    b.addEventListener('click', function () {
      if (takip[id]) delete takip[id];
      else takip[id] = { f: +b.getAttribute('data-fiyat'), t: new Date().toISOString().slice(0, 10) };
      store.set(TKEY, takip);
      ciz(); sayiGuncelle();
    });
    ciz();
  });
  var takipHost = document.querySelector('[data-takip]');
  if (takipHost) {
    var takipCiz = function () {
      var ids = Object.keys(takip).filter(byId);
      if (!ids.length) {
        takipHost.innerHTML = '<p class="bos">Listen boş. Bir ürün sayfasında "Fiyatını takip et" düğmesine bas; buraya döndüğünde fiyatın ne kadar değiştiğini görürsün.</p>';
        return;
      }
      var h = '<ul class="takip-liste">';
      ids.forEach(function (id) {
        var p = byId(id), k = takip[id];
        var fark = p.best != null && k.f ? p.best - k.f : null;
        var d = k.t ? k.t.split('-') : null;
        var tarih = d ? (+d[2]) + '.' + (+d[1]) + '.' + d[0] : '';
        var durum = fark == null ? 'Şu an güncel fiyat yok' :
          (Math.abs(fark) < 1 ? 'Eklediğinden beri değişmedi' :
            (fark < 0 ? tl(-fark) + ' ucuzladı' : tl(fark) + ' pahalandı'));
        h += '<li class="takip-satir"><a class="takip-link" href="' + esc(href(p.path)) + '">' + foto(p) +
          '<span class="takip-ad">' + esc(p.ad) + '<span class="sat-tip">' + tarih + ' tarihinde ' + esc(tl(k.f)) + ' idi</span></span></a>' +
          '<span class="takip-fiyat"><strong>' + (p.best != null ? esc(tl(p.best)) : '-') + '</strong>' +
          '<span class="takip-durum ' + (fark < -0.5 ? 'degisim-dus' : (fark > 0.5 ? 'degisim-art' : '')) + '">' + esc(durum) + '</span></span>' +
          '<button type="button" class="kaldir" data-cikar="' + esc(id) + '">Listeden çıkar</button></li>';
      });
      takipHost.innerHTML = h + '</ul>';
      all('[data-cikar]', takipHost).forEach(function (b) {
        b.addEventListener('click', function () { delete takip[b.getAttribute('data-cikar')]; store.set(TKEY, takip); takipCiz(); sayiGuncelle(); });
      });
    };
    takipCiz();
  }

  /* ürün sayfası: teklif süzgeci ve uzun listeyi kısaltma */
  var tform = document.querySelector('[data-tfiltre]');
  var ttablo = document.querySelector('[data-ttablo]');
  if (tform && ttablo) {
    var rows = all('tbody tr', ttablo);
    var tsay = document.querySelector('[data-tsayac]');
    var tbos = document.querySelector('[data-tbos]');
    var tumu = document.querySelector('[data-ttumu]');
    var KISA = 10, acik = false;
    var tuygula = function () {
      var pu = tform.puan.checked, kg = tform.kargo.checked;
      var plats = all('input[name=plat]:checked', tform).map(function (x) { return x.value; });
      var eslesen = rows.filter(function (tr) {
        if (pu && tr.getAttribute('data-guv') !== '1') return false;
        if (kg && tr.getAttribute('data-kargo') !== '0') return false;
        if (plats.length && plats.indexOf(tr.getAttribute('data-plat')) < 0) return false;
        return true;
      });
      var suz = pu || kg || plats.length;
      rows.forEach(function (tr) { tr.hidden = true; });
      eslesen.forEach(function (tr, i) { tr.hidden = !(acik || suz || i < KISA); });
      tsay.textContent = suz ? rows.length + ' satıcıdan ' + eslesen.length + ' tanesi gösteriliyor' : '';
      tbos.hidden = eslesen.length > 0;
      var gizli = !suz && !acik && eslesen.length > KISA;
      tumu.hidden = !gizli;
      if (gizli) tumu.textContent = 'Hepsini göster (' + eslesen.length + ')';
    };
    tform.addEventListener('change', tuygula);
    tumu.addEventListener('click', function () { acik = true; tuygula(); });
    tuygula();
  }

  /* karşılaştırma seçimi: yalnızca aynı kategoriden, en fazla 3 */
  var selected = [], selKategori = null;
  var bar = document.querySelector('[data-cmpbar]');
  var boxes = all('[data-cmp]');
  function selKat() { return selected.length ? selKategori : null; }
  function updateBar() {
    var k = selKat();
    boxes.forEach(function (cb) {
      var other = k && cb.getAttribute('data-kat') !== k;
      var full = selected.length >= MAX_CMP && !cb.checked;
      cb.disabled = !!(other || full);
      cb.parentNode.title = other ? 'Yalnızca aynı kategoriden modeller karşılaştırılabilir' : (full ? 'En fazla 3 model seçilebilir' : '');
    });
    if (!bar) return;
    bar.hidden = selected.length === 0;
    var t = bar.querySelector('[data-cmptext]');
    var a = bar.querySelector('[data-cmplink]');
    t.textContent = selected.length + ' model seçildi' + (selected.length < 2 ? ', en az 2 gerekli' : '');
    a.href = href('karsilastir/') + '#' + selected.join('-');
    a.classList.toggle('btn-pasif', selected.length < 2);
    a.classList.toggle('btn-ana', selected.length >= 2);
    a.setAttribute('aria-disabled', selected.length < 2 ? 'true' : 'false');
  }
  boxes.forEach(function (cb) {
    cb.addEventListener('change', function () {
      var id = cb.value;
      if (cb.checked) {
        if (selected.length >= MAX_CMP || (selKat() && cb.getAttribute('data-kat') !== selKat())) { cb.checked = false; return; }
        selKategori = cb.getAttribute('data-kat');
        selected.push(id);
      } else {
        selected = selected.filter(function (x) { return x !== id; });
      }
      all('[data-cmp][value="' + id + '"]').forEach(function (o) { o.checked = cb.checked; });
      updateBar();
    });
  });

  /* kategori listesi: filtre + sıralama */
  var list = document.querySelector('[data-list]');
  var form = document.querySelector('[data-filters]');
  if (list && form) {
    var items = all('[data-item]', list);
    var fboxes = all('[data-fkey]', form);
    var countEl = document.querySelector('[data-count]');
    var emptyEl = document.querySelector('[data-empty]');
    var val = function (li, k) { var v = parseFloat(li.getAttribute('data-' + k)); return isNaN(v) ? null : v; };
    var sortKey = function () {
      var v = form.sort.value;
      if (v === 'deger') return ['deger', 1];
      if (v === 'pahali') return ['price', -1];
      if (v === 'fark') return ['spread', -1];
      if (v === 'satici') return ['sellers', -1];
      if (v === 'fiyat') return ['price', 1];
      if (v === 'pop') return ['pop', -1];
      if (v === 'ucuzluk') return ['ucuzluk', -1];
      if (v.indexOf('sp:') === 0) { var s = v.split(':'); return ['spec-' + s[1], s[2] === 'max' ? -1 : 1]; }
      return ['price', 1];
    };
    var SAYFA = 48, limit = SAYFA;
    var moreWrap = document.querySelector('[data-more-wrap]');
    var moreBtn = document.querySelector('[data-more]');
    var temizle = form.querySelector('[data-temizle]');
    var apply = function (e) {
      if (!e || e.type !== 'more') limit = SAYFA;
      var q = norm(form.q.value || '').trim();
      var guv = form.guv && form.guv.checked;
      var marka = form.marka ? form.marka.value : '';
      var enaz = parseFloat(form.enaz && form.enaz.value) || 0, encok = parseFloat(form.encok && form.encok.value) || 0;
      var vis = 0;
      items.forEach(function (li) {
        var ok = true;
        if (q && li.getAttribute('data-name').indexOf(q) < 0) ok = false;
        if (marka && li.getAttribute('data-marka') !== marka) ok = false;
        if (ok && (enaz || encok)) {
          var f = val(li, 'price');
          if (f == null || f < enaz || (encok && f > encok)) ok = false;
        }
        if (guv && li.getAttribute('data-guv') !== '1') ok = false;
        fboxes.forEach(function (cb) {
          if (!ok || !cb.checked) return;
          var v = val(li, 'spec-' + cb.getAttribute('data-fkey'));
          var t = parseFloat(cb.getAttribute('data-val'));
          var op = cb.getAttribute('data-op');
          if (v == null || (op === 'eq' && v !== t) || (op === 'lte' && v > t) || (op === 'gte' && v < t)) ok = false;
        });
        li.hidden = !ok;
        if (ok) vis++;
      });
      var kk = sortKey();
      items.slice().sort(function (a, b) {
        var av = val(a, kk[0]), bv = val(b, kk[0]);
        if (av == null && bv == null) return 0;
        if (av == null) return 1;
        if (bv == null) return -1;
        return (av - bv) * kk[1];
      }).forEach(function (li) { list.appendChild(li); });
      // uzun listede ilk sayfa, kalanı "daha fazla göster" ile
      var sira = 0;
      all('[data-item]', list).forEach(function (li) {
        if (li.hidden) return;
        sira++;
        if (sira > limit) li.hidden = true;
      });
      if (moreWrap) {
        var kalan = vis - Math.min(vis, limit);
        moreWrap.hidden = kalan <= 0;
        if (moreBtn) moreBtn.textContent = 'Daha fazla göster (' + kalan + ' model daha)';
      }
      if (temizle) temizle.hidden = !(q || marka || enaz || encok || guv || fboxes.some(function (cb) { return cb.checked; }));
      if (countEl) countEl.textContent = vis + ' model';
      if (emptyEl) emptyEl.hidden = vis !== 0;
    };
    if (moreBtn) moreBtn.addEventListener('click', function () { limit += SAYFA; apply({type: 'more'}); });
    if (temizle) temizle.addEventListener('click', function () {
      var sirala = form.sort.value;
      form.reset();
      form.sort.value = sirala;
      apply();
    });
    form.addEventListener('input', apply);
    form.addEventListener('change', apply);
    apply();
  }

  /* karşılaştırma sayfası */
  var host = document.querySelector('[data-compare]');
  var picker = document.querySelector('[data-cmp-add]');
  if (host && picker) {
    var raw = location.hash.replace(/^#/, '') || (new URLSearchParams(location.search).get('ids') || '').replace(/,/g, '-');
    var ids = [];
    raw.split('-').forEach(function (x) {
      var p = byId(x);
      if (!p || ids.length >= MAX_CMP || ids.indexOf(x) >= 0) return;
      if (ids.length && byId(ids[0]).kategori !== p.kategori) return;
      ids.push(x);
    });
    var fmt = function (v, o) {
      if (v == null || v === '') return '-';
      if (o.tip === 'evet_hayir') return v ? 'Evet' : 'Hayır';
      if (o.tip === 'metin') return String(v);
      return nf1.format(v) + (o.birim ? ' ' + o.birim : '');
    };
    var render = function () {
      var ps = ids.map(byId);
      var kat = ps.length ? ps[0].kategori : null;
      var opts = '<option value="">Model seç</option>';
      Object.keys(D.categories).forEach(function (k) {
        if (kat && k !== kat) return;
        var items = D.products.filter(function (p) { return p.kategori === k && ids.indexOf(p.id) < 0; });
        if (!items.length) return;
        opts += '<optgroup label="' + esc(D.categories[k].ad) + '">' + items.map(function (p) {
          return '<option value="' + esc(p.id) + '">' + esc(p.ad) + '</option>';
        }).join('') + '</optgroup>';
      });
      picker.innerHTML = opts;
      picker.disabled = ids.length >= MAX_CMP;
      if (!ps.length) {
        host.innerHTML = '<p class="bos">Karşılaştırmak için yukarıdan bir model ekle. Kategori sayfalarındaki "Karşılaştır" kutularını da kullanabilirsin.</p>';
        return;
      }
      var C = D.categories[kat];
      var rows = [
        { ad: 'Önerimiz (puanı yüksek satıcı)', get: function (p) { return p.oneri; }, f: tl, iyi: 'min' },
        { ad: 'En ucuz satıcı', get: function (p) { return p.best; }, f: tl, iyi: 'min' },
        { ad: 'Alanların puanı (5 üzerinden)', get: function (p) { return p.puan; }, f: function (v) { return v == null ? '-' : nf1.format(v); }, iyi: 'max' },
        { ad: 'Satıcı sayısı', get: function (p) { return p.sellers; }, f: function (v) { return v == null ? '-' : String(v); } }
      ];
      (D.platforms || []).forEach(function (pl) {
        if (!ps.some(function (p) { return p.plat[pl.ad] != null; })) return;
        rows.splice(rows.length - 1, 0, { ad: pl.etiket, get: function (p) { return p.plat[pl.ad]; }, f: tl, iyi: 'min' });
      });
      if (C.deger) rows.push({ ad: 'TL (' + C.deger.etiket + ')', get: function (p) { return p.deger; }, f: function (v) { return v == null ? '-' : nf1.format(v) + ' TL'; }, iyi: 'min' });
      C.ozellikler.forEach(function (o) {
        rows.push({
          ad: o.ad,
          get: function (p) { return p.specs[o.key]; },
          f: function (v) { return fmt(v, o); },
          iyi: o.tip === 'sayi' ? o.iyi : null
        });
      });
      var h = '<p class="kars-kat">' + esc(C.ad) + ' karşılaştırması</p><div class="kars-sar"><table class="kars"><thead><tr><th scope="col"><span class="sr">Özellik</span></th>';
      ps.forEach(function (p) {
        h += '<th scope="col">' + foto(p) + '<a href="' + esc(href(p.path)) + '">' + esc(p.ad) + '</a><button type="button" class="kaldir" data-del="' + esc(p.id) + '">Çıkar</button></th>';
      });
      h += '</tr></thead><tbody>';
      rows.forEach(function (r) {
        var vals = ps.map(r.get);
        if (vals.every(function (v) { return v == null || v === ''; })) return;
        var best = null;
        var nums = vals.filter(function (v) { return typeof v === 'number'; });
        if (r.iyi && nums.length >= 2) {
          best = r.iyi === 'min' ? Math.min.apply(null, nums) : Math.max.apply(null, nums);
          if (nums.every(function (v) { return v === best; })) best = null;
        }
        h += '<tr><th scope="row">' + esc(r.ad) + '</th>';
        vals.forEach(function (v) { h += '<td' + (best != null && v === best ? ' class="iyi"' : '') + '>' + esc(r.f(v)) + '</td>'; });
        h += '</tr>';
      });
      h += '</tbody></table></div>';
      host.innerHTML = h;
      all('[data-del]', host).forEach(function (b) {
        b.addEventListener('click', function () { ids = ids.filter(function (x) { return x !== b.getAttribute('data-del'); }); sync(); });
      });
    };
    var sync = function () {
      render();
      try { history.replaceState(null, '', location.pathname + (ids.length ? '#' + ids.join('-') : '')); } catch (e) { /* önemsiz */ }
    };
    picker.addEventListener('change', function () {
      if (picker.value && ids.length < MAX_CMP) { ids.push(picker.value); sync(); }
    });
    render();
  }
})();
