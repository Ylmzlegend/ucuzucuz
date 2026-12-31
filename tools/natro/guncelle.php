<?php
// ucuzucuz.com güncelleyici.
// GitHub'da derlenmiş site paketini (yayin dalı) indirip bu klasöre açar.
// Dışarıdan hiçbir bilgi almaz, yalnızca aşağıdaki sabit adresten okur; .php ve web.config dosyalarına dokunmaz.
header('Content-Type: text/plain; charset=utf-8');
header('Cache-Control: no-store');
header('X-Robots-Tag: noindex');
@set_time_limit(300);
ignore_user_abort(true);

const KAYNAK = 'https://raw.githubusercontent.com/Ylmzlegend/ucuzucuz/yayin/';
const UZANTI = ['html', 'css', 'js', 'svg', 'txt', 'xml', 'woff2', 'png', 'ico', 'webmanifest'];
const BEKLE = 45; // iki deneme arasında en az bu kadar saniye

$kok = __DIR__;
$veri = $kok . DIRECTORY_SEPARATOR . 'App_Data'; // IIS bu klasörü dışarıya kapatır
if (!is_dir($veri)) mkdir($veri);

function bitir($kod, $mesaj) { http_response_code($kod); echo $mesaj, "\n"; exit; }

function indir($ad, $veri) {
    $c = curl_init(KAYNAK . $ad);
    $ayar = [CURLOPT_RETURNTRANSFER => true, CURLOPT_FAILONERROR => true, CURLOPT_TIMEOUT => 120,
             CURLOPT_CONNECTTIMEOUT => 15, CURLOPT_USERAGENT => 'ucuzucuz-guncelle', CURLOPT_SSL_VERIFYPEER => true];
    if (is_file("$veri/cacert.pem")) $ayar[CURLOPT_CAINFO] = "$veri/cacert.pem";
    curl_setopt_array($c, $ayar);
    $g = curl_exec($c);
    $h = curl_error($c);
    curl_close($c);
    if ($g === false) bitir(502, "indirilemedi: $ad ($h)");
    return $g;
}

$kilit = fopen("$veri/kilit", 'c');
if (!flock($kilit, LOCK_EX | LOCK_NB)) bitir(200, 'başka bir güncelleme sürüyor');
$son = "$veri/son.txt";
clearstatcache();
if (is_file($son) && time() - filemtime($son) < BEKLE) bitir(200, 'az önce bakıldı, bekle');
touch($son);

$eski = is_file("$veri/surum.txt") ? trim(file_get_contents("$veri/surum.txt")) : '';
$yeni = trim(indir('surum.txt', $veri));
if (!preg_match('/^[0-9a-f]{7,40}$/', $yeni)) bitir(502, 'sürüm bilgisi okunamadı');
if ($yeni === $eski) bitir(200, "güncel: $eski");

$paket = "$veri/site.zip";
file_put_contents($paket, indir('site.zip', $veri));
$zip = new ZipArchive();
if ($zip->open($paket) !== true) bitir(502, 'paket açılamadı');
if (trim((string)$zip->getFromName('surum.txt')) !== $yeni) bitir(200, 'paket henüz hazır değil, sonra dene');
if ($zip->numFiles < 100 || $zip->locateName('index.html') === false) bitir(500, 'paket eksik görünüyor');

$liste = [];
$yazilan = 0;
for ($i = 0; $i < $zip->numFiles; $i++) {
    $s = $zip->statIndex($i);
    $ad = $s['name'];
    if (substr($ad, -1) === '/') continue;
    if (!preg_match('#^[A-Za-z0-9_\-./]+$#', $ad) || strpos($ad, '..') !== false || $ad[0] === '/') continue;
    if (!in_array(strtolower(pathinfo($ad, PATHINFO_EXTENSION)), UZANTI, true)) continue;
    $liste[$ad] = true;
    $yol = "$kok/$ad";
    if (is_file($yol) && filesize($yol) === $s['size'] && hash_file('crc32b', $yol) === sprintf('%08x', $s['crc'] & 0xffffffff)) continue;
    if (!is_dir(dirname($yol))) mkdir(dirname($yol), 0755, true);
    if (file_put_contents($yol, $zip->getFromIndex($i), LOCK_EX) === false) bitir(500, "yazılamadı: $ad");
    $yazilan++;
}
$zip->close();
unlink($paket);

// yeni pakette olmayan eski sayfalar silinir (yalnızca bu betiğin daha önce yazdıkları)
$silinen = 0;
$onceki = is_file("$veri/liste.json") ? json_decode(file_get_contents("$veri/liste.json"), true) : [];
foreach ((array)$onceki as $ad) {
    if (isset($liste[$ad]) || strpos($ad, '..') !== false) continue;
    if (is_file("$kok/$ad") && unlink("$kok/$ad")) { $silinen++; @rmdir(dirname("$kok/$ad")); }
}
file_put_contents("$veri/liste.json", json_encode(array_keys($liste)));
file_put_contents("$veri/surum.txt", $yeni);
bitir(200, "güncellendi: $yeni, yazılan $yazilan, silinen $silinen");
