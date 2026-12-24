# Günlük futbol analizi · v4.0 RC13

RC12 yüklü günlük analiz deposu için gölge test güncellemesi. Package3 üretimde kalır. Kurucu GitHub’a bağlanmaz. Mevcut Python 3.12 ortamına yeni bağımlılık eklenmez.

## Hızlı kurulum

1. ZIP’i deponun dışına açın. Örnek ekran için `ornek/rc13.html` dosyasını açabilirsiniz.
2. Paket klasöründe aşağıdaki komutları çalıştırın. `../tahminler` yerine RC12 deponuzun yolunu kullanın. Windows’ta `python` yerine `py -3.12` kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu 35 önkoşulun ve paketteki yedi dosyanın özetlerini denetler. Çakışma varsa durur. Deponun üst klasöründe `rc13-yedek-*.zip` oluşturur. Yeni altı Python dosyasını ve güncellenen iş akışını tek commit ile GitHub’a gönderin.
4. Elle yüklemek için yalnızca `dosyalar/` içeriğini depo köküne aktarın. Gizli `.github/workflows/main.yml` mutlaka aynı yola gitmeli. Özel bir iş akışı kullanıyorsanız değişiklikleri karşılaştırıp RC13 adımlarını birleştirin. Kurucu, manifestler ve örnek rapor depo dışında kalır.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow. RC12 başarılı olduğunda RC13 aşaması 33 testi ve günlük hesabı çalıştırır. Zamanlama korunur. İş akışının GitHub’a yazma yetkisi önceki sürümle aynıdır.
6. `v40-rc13-p0-p1-p2` çıktısında `docs/rc13.html`, `docs/rc13-status.json` ve sekiz CSV bulunur. Panel ana sayfadaki RC13 maç analizi bağlantısından da açılır. Geçerli maç yoksa günlük tablolar boş kalır. Paket içindeki örnek 23 Aralık 2026 çalışmasının yerel tekrarından alınmıştır.
7. Geri dönüş için kurulum commit’ini geri alın veya yedekteki iş akışını geri yükleyip `yeni-dosyalar.txt` içindeki kurulum dosyalarını kaldırın. Geçmiş arşivleri ve `rc13_shadow/` klasörünü koruyun. İş akışını yeniden çalıştırın.

## Kapsam ve uygulama

| Öncelik | Öneri | RC13 uygulaması |
|---|---|---|
| P0 | 1 | Ayrı ikili beraberlik modeli ve doğrulanmazsa RC12 sinyaline dönüş |
| P0 | 2–3 | Dokuz sonuçlu İY/MS modeli ve üç olası devre durumuna göre maç sonu modeli. Ortak dağılım maç sonucu olasılıklarıyla uyumlu hale getirilir. |
| P0 | 4–5 | Market eşiği, eşit seçimlerde RC10 ve RC12 net doğruları, sonuçlanan filtreli denemelerde 30 günlük durdurma kontrolü |
| P0 | 6–7 | Her market için ayrı aday karşılaştırması ve günlük listede maç başına en fazla bir seçim |
| P0 | 8 | Eski kayıtları değiştirmeyen tutarlılık denetimi, uygun gruplarda yeniden örnekleme ve yeni kayıtlarda girdi arşivi doğrulaması. Eski eksik girdiler geri getirilemedi. |
| P1 | 9 | Lig örneklemine göre ağırlıklandırılan beraberlik düzeltmesi |
| P1 | 10–13 | Devre bazında atılan ve yenilen goller, öne geçtiğinde kazanma, geriden puan alma, saha ve rakip gücüne göre performans |
| P1 | 14–15 | 2,5 gol ve 10,5 korner dahil tüm marketlerde eşik taraması ve haftalık eşleştirilmiş güven aralıkları |
| P1 | 16 | Mevcut ilk 11, sakat, cezalı ve kadro dışı bildirimlerinin kaynak ve zaman kontrolleri |
| P2 | 17–21 | Günlük sıralama, yön dağılımı, PAS gerekçeleri, X adayları ve günlük İY/MS matrisi |
| P2 | 22–24 | RC10–RC13 aynı maç karşılaştırması, 7/30/90 günlük sonuçlar, canlı ve geçmiş test ayrımı |

## Ölçüm ve sınırlar

- Eğitim 2022/23–2024/25 sezonlarını kapsar. Gün bazlı özellikler hesaplandıktan sonra aynı günün sonuçları eklenir. 2025/26 sezonunda ilk 1.439 maç kalibrasyon, sonraki 1.655 maç eşik seçimi, kalan 2.133 maç doğrulama için kullanılır. 2026/27 sonuçları günlük kodda eşik veya model seçiminde kullanılmaz. Bu dönem geliştirme sırasında incelendiği için gelecek canlı performansın bağımsız kanıtı sayılmaz.
- Her iki kontrol döneminde de en az 40 seçim ve aynı maçlarda hem RC10 hem RC12 karşısında negatif olmayan net doğru farkı aranır. En sık sonuca göre en az iki ek doğru tercih edilir. İkili marketlerde aynı maçlarda geri kalmayan, Wilson alt sınırı dönem genelindeki sabit yön isabetini en az bir puandan fazla aşan gruplar da değerlendirilebilir. Bu gruplar yalnızca tek yön içerebilir. Yön kotası yoktur.
- Adayların logaritmik kayıpları RC12 tabanına göre denetlenir. İkili marketlerde kötüleşme kabul edilmez. Çok sınıflı marketlerde dönem başına en fazla 0,002 tolerans vardır. İY/MS karşılaştırmasında tüm adaylar önce seçilen maç sonucu dağılımına uyarlanır. Net doğru koşulu filtreden geçen maçlara uygulanır.
- Filtre ve liste ayrı sayılır. Günlük sıralama puanı doğrulama alt sınırının %60’ı ve tahmin olasılığının %40’ı toplamından sabit yön isabeti çıkarılarak hesaplanır. Negatif puanlar listeye girmez. Aynı maçın diğer seçimleri karar tablosunda görünür. Son 30 tamamlanmış takvim gününde en az 30 sonuçlanan filtre denemesi bulunan market RC10 karşısında geriye düşerse seçimleri askıya alınır. Yeni ham denemeler izlenir.
- Haftalık %95 isabet farkı aralıkları 4.000, genel olasılık kaybı aralıkları 2.000 örneklem kullanır. Sekiz haftadan az veride aralık gösterilmez. Çoklu test düzeltmesi uygulanmadı.
- Eski arşivde 139 uyumsuzluk saptandı. Yalnızca tanısal kopyada İY/MS toplamları maç sonucu dağılımına eşitlendi. Özgün kayıtlar ve dondurulmuş protokoller korunur. Eski eğitim anlık görüntüleri eksik. Yeniden hesaplanabilecek eski istatistik grubu henüz yok. Bu uyarılar önceki raporda görünmeye devam eder.
- `rc12_lineups.json` ve `player_absences.json` isteğe bağlı mevcut kaynaklardır. İlk 11 için son altı saatte gözlenmiş, HTTPS kaynağı ve 11 farklı adı olan doğrulanmış takım kaydı gerekir. Eksikler için geçerli süreli doğrulanmış bildirim gerekir. Sıfır kayıt, eksik oyuncu bulunmadığını kanıtlamaz. Veri yoksa çıkarım yapılmaz. Olasılıklar bu verilerle değiştirilmez.
- Canlı ölçüm ilk maç öncesi kaydı kullanır. Sonraki çalıştırmalar kaydı değiştirmez. Aynı gün yapılan ikinci çalıştırmada kadro ve tahmin verileri ilk kayıttaki haliyle kalır. Ayrı protokollerin sonuçları birleştirilmez. Veriler güncellendikçe rapor değişir.

## Yerel kontrol sonuçları

23 Aralık RC12 çıktısı, eşleşen veri özetleri ve yerel RC12 koduyla 2.334 maç yeniden hesaplandı. Yüklenen gün için canlı RC13 kaydı yok. Ayrı testte bir yapay maç kaydı, dokuz sonuç ve tekrar kayıt engeli kontrol edildi. Yapay veriler pakete eklenmedi.

| Kapsam | Tahmin | RC10 | RC11 | RC12 | RC13 |
|---|---:|---:|---:|---:|---:|
| Tüm marketler | 21.006 | 12.042 | 12.070 | 12.078 | 12.077 |
| Aynı RC13 filtresi | 8.548 | 5.106 | 5.098 | 5.119 | 5.119 |
| Maç başına tek seçim | 2.334 | 1.444 | 1.446 | 1.444 | 1.444 |

Sekiz market filtreyi geçti. 3,5 gol PAS kaldı. Filtreli maç sonucu 198/259 (%76,45), İY/MS 74/123 (%60,16). Kapsamalar %11,10 ve %5,27 ile %15 hedefinin altında. Aynı maçlarda RC12 de bu iki filtrede aynı sayıda doğru üretti. Genel İY/MS isabeti 11 azaldı ve logaritmik kayıp kötüleşti. Ana maç sonucu modelinde yedi X tahmininin biri doğru çıktı. Yeni X sinyali doğrulama koşulunu geçemedi. RC12 sinyali 299/998 (%29,96) ile korundu. Canlı sonuçlar birikene kadar Package3 ana model olarak kalır.
