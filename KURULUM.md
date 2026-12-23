# Günlük Futbol Analizi · RC12

Bu güncelleme RC11 üzerine kurulur. Denenen sürüm 45dc7ff69bbe0b3a7049bf91a7754da07f77090b. Package3 üretimde kalır. RC12 kendi tahminlerini kaydeder ve otomatik üretim geçişi yapmaz. Paket yeni bir API anahtarı veya Python bağımlılığı gerektirmez.

## Kurulum

1. ZIP’i deponun dışına çıkarın. Örnek rapor için ornek/rc12.html dosyasını açın. CSV ve JSON dosyalarını yanında tutun.
2. Kurucunun bulunduğu klasörde Python 3.12 ile aşağıdaki iki komutu çalıştırın. ../tahminler yerine güncel RC11 depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu uyumluluk ve dosya bütünlüğünü denetler. Yerel değişiklik algılarsa durur. Üst klasörde rc12-yedek-…zip oluşturur ve yedi dosyayı yerleştirir. Değişiklikleri inceleyip tek commit ile GitHub’a gönderin. Kurucu gönderim yapmaz.
4. **Elle yükleme** için yalnızca dosyalar/ klasörünün içeriğini depo köküne kopyalayın. Altı Python dosyasını ve gizli .github/workflows/main.yml dosyasını aynı yollarla yükleyin. Özel iş akışınız varsa farkları inceleyin. kur.py, ornek/ ve paket manifestlerini depoya kopyalamayın.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow. RC12 aşamasında 32 test, ardından v40-rc12-p0-p1-p2 çıktısı beklenir. Günlük saatler korunur. Sürümler aynı verilerle yeniden hesaplandığından süre uzayabilir.
6. Ana sayfadaki RC12 günlük seçimler bağlantısı docs/rc12.html sayfasını açar. Maç kalmadığında seçim tablosunun boş olması normaldir. Panel oluşturulma anını gösterir. Bir sonraki çalıştırmada başlayan maçlar sıralamadan çıkar.
7. Kurulumu geri almak için commit’i geri alın veya yedek ZIP içindeki iş akışını geri yükleyin ve yeni-dosyalar.txt içindeki yeni kodları kaldırın. rc12_shadow/ ile önceki tahmin arşivlerini saklayın. İş akışını yeniden çalıştırın.

## Dönemler ve değerlendirme

Temel eğitim için 2022/23, 2023/24 ve 2024/25 maçları kullanılır. RC12’nin uzman modelleri 2025/26 sezonunun ilk bölümünde ayarlanır. Maçlar İstanbul tarihine göre gruplanır. Özellikler aynı günün sonuçları eklenmeden önce hesaplanır. Yeniden oynatmada skor alanı boş kopyalar kullanılır. Zamanı doğrulanamayan piyasa ve kadro verileri model girdilerine girmez.

| Aşama | Dönem | Maç |
|---|---|---:|
| Ayar | 1 Ağustos – 31 Ekim 2025 | 1.439 |
| Kontrol 1 | 1 Kasım 2025 – 31 Ocak 2026 | 1.655 |
| Kontrol 2 | 1 Şubat – 31 Mayıs 2026 | 2.133 |
| Ayrı tarihsel test | 7 Ağustos – 21 Aralık 2026 | 2.334 |

Bu test 2026/27 döneminin mevcut kısmını kullanır. İlk RC11 raporundaki 5.227 maç 2025/26 sezonuna aittir. Doğrudan karşılaştırma için RC12 raporunda aynı maçlarda yeniden hesaplanan RC9, RC10 ve RC11 satırları bulunur. Güncel arşivler geçmişte yapılmış düzeltmeleri içerebilir. Canlı sonuçlar yalnızca RC12 kurulumu sonrası maç öncesi arşivlerden gelir.

## P0 · Kararlar ve seçim filtresi

1. Dokuz marketin her biri için RC9, RC10, RC11 ve uygun olduğunda uzman model karşılaştırılır. RC10 referanstır. Her iki kontrol bloğunu geçen adaylar arasından toplam log loss kazancı en yüksek olan seçilir.
2. Her blokta log loss kazancı 0,0000001 üzerinde olmalı, Brier skoru ve isabet kötüleşmemelidir.
3. Önceki 30 takvim gününde en az 30 karşılaştırılabilir canlı market sonucu birikirse adayın RC10 karşısında net doğrusu kontrol edilir. Negatifse ilgili market RC10’a döner ve seçim PAS olur. Asıl aday ayrıca izlenir. İzleme aralığı düzeldiğinde yeniden değerlendirilir. Bu işlem yalnızca RC12 deneyinde uygulanır.
4. İki doğrulama bloğu ayrıdır. Sonraki test sonuçları karar eşiği seçmek için kullanılmaz.
5. Günlük sıralamaya yalnızca kayıt anında başlamamış, kaynakları eşleşmiş karşılaşmaların onaylı seçimleri girer. Bir maç birden fazla markette görünebilir.
6. Seçim eşiği, isabetin %95 Wilson alt sınırı ile kapsamın karekökünün 0,055 katının toplamını artıracak şekilde ilk kontrol döneminde seçilir. En az 40 seçim ve sabit tercihe göre iki ek doğru gerekir. İkinci kontrolde en az 30 seçim ve iki ek doğru aranır.
7. Ayrı X modeli, uzman ve sürüm olasılıklarının birleşimini lojistik kalibrasyondan geçirir. Sinyal bağımsız izlenir.
8. İlk yarı beraberliği için ayrı olasılık ve eşik vardır. İki sinyal için de ikinci kontrolde en az 30 sinyal, %20 yakalama ve taban oranın en az bir puan üzerinde isabet gerekir.
9. X/1, X/X, X/2 için ilk yarının berabere bittiği geçmiş maçlardan koşullu model öğrenilir. Karışım ağırlığı ayar döneminde seçilir. Örnekte uzman ağırlığı sıfırdır. İY/MS toplamları seçili maç sonucu dağılımına uyarlanır.
10. Yön bazında en az 20 örnek ve eğitim sıklığından yüksek isabet aranır. Her yön için tercih, doğru, seçim, gözlenen sayı ve alt sınır raporlanır. Çelişen gol veya korner çizgileri maç bazında referansa döner.

## P1 · Veri ve kaynaklar

11. Geçmiş CSV dosyalarında Avg, B365 ve PS 1-X-2 oranlarının varlığı denetlenir. Kapanış oranları kullanılmaz. Zamanı doğrulanamayan tarihsel oranlar eğitim ve seçimden çıkarılır.
12. Günlük data/fixtures.csv oranları, indirme başarılıysa ve en fazla altı saat önce kaydedilmişse, takım adları, lig, tarih ve saat birebir eşleştiğinde maç öncesi kayda eklenir. Tekrarlı ya da skoru bulunan satır reddedilir. 1/oran değerleri toplamlarına bölünür. Doğrulanan zaman dosyanın uygulamada gözlendiği andır.
13. Panel model ve marjı çıkarılmış piyasa olasılığı farkını yüzde puanla gösterir. Bu fark yatırım getirisi tahmini değildir. Veri eksikse olasılıklar değişmez.
14. Geçmiş gol/şut ve gol/isabetli şut oranları küçük örneklerde başlangıç değerleriyle dengelenir.
15. Rakibe göre beklenen Elo sonucu ile gerçekleşen sonuç arasındaki fark form göstergesine eklenir.
16. Ligin son 380 maçına kadar gol, beraberlik ve devre beraberliği eğilimleri hesaplanır.
17. Son dört karşılaşmanın düzeltilmiş formu önceki 16 karşılaşmayla karşılaştırılır.
18. player_absences.json içindeki geçerli, kaynaklı, onaylı ve süresi dolmamış bildirimler sayılır. İsteğe bağlı rc12_lineups.json bir JSON dizisidir. Kaydın date, time, league_code, home, away, team, confirmed, observed_at, source ve players alanlarını içermesi gerekir. confirmed true olmalı, kaynak HTTPS, saat zaman dilimli ve en fazla altı saat önce olmalıdır. players listesinde 11 farklı isim aranır. Kadro bilgisi yoksa bilinmiyor kabul edilir. Kişi adları RC12 raporuna aktarılmaz. Girdi dosyaları herkese açık depoya konursa içerikleri görünür. Eksik oyuncu veya kadro etkisi için doğrulanmış katsayı bulunmadığından bunlar yalnızca izlenir.

## P2 · Panel ve dosyalar

19. Günün seçimleri rc12-picks.csv ve HTML panelinde sıralanır.
20. Model olasılığı, yön bazlı isabet alt sınırı ve doğrulama alt sınırının en küçüğü kullanılır. Yüksek en az %60, orta en az %40, düşük %40 altıdır. Bu etiketler kesinlik belirtmez.
21. Her seçimin modeli, eşik ve eğitim sıklığına göre farkı veya PAS gerekçesi gösterilir.
22. En düşük geçmiş test kaybına sahip model ve eşitlikler rc12-leaders.csv içindedir. Test lideri otomatik model değişimi yapmaz.
23. rc12-recent.csv sadece ortak ve sonuçlanmış maçlarda 7, 14 ve 30 günlük ilk tercih performansını gösterir. Bugün bu pencerelere dahildir.
24. rc12-curve.csv ve grafiklerde tüm maçlar modelin kendi olasılık sırasıyla %10–100 kapsamda incelenir. rc12-equal.csv ise RC12’nin aynı maç listelerini tüm sürümlere uygular.
25. rc12-delta.csv kazanılan, kaybedilen ve net doğru sayılarını gösterir. rc12-audit.csv haftalık yeniden örnekleme kontrolüdür.
26. Kaynak panelinde son maç tarihi, indirme durumu, şut kapsamı, oran, kadro ve eksik oyuncu sayıları yer alır. rc12-status.json tüm deney kaydını, rc12-checks.csv iki kontrol dönemindeki katkıları içerir.

## İlk testin sınırları

RC12, 2,5 gol için RC9’u ve 10,5 korner için RC11’i kullandı. RC10’a göre bu marketlerde sırasıyla 14 ve 22 ek doğru elde edildi. Bu fark ilk tercihlerin toplamıdır. Her iki markette de seçim filtresi PAS kaldı. Diğer yedi markette RC10 korundu.

Maç sonucu seçimlerinde 288 maçın 213’ü (%73,96), İY/MS seçimlerinde 292 maçın 158’i (%54,11) doğru çıktı. Kapsam sırasıyla %12,34 ve %12,51 oldu. Aynı seçilmiş karşılaşmalarda önceki üç sürüm de aynı sayıda doğru üretti. X sinyali 998 maçta 299 doğru (%29,96), devre beraberliği sinyali 584 maçta 242 doğru (%41,44) verdi. Maç sonucunda ilk tercih olarak X çıkmadı.

23 Aralık 2026 örneğinde henüz canlı RC12 sonucu yoktur. Teknik provada kullanılan tek maç bu örneğe eklenmedi. Sonuçlar gelecek performansı garanti etmez.
