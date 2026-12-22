# Günlük Futbol Analizi · v4.0 RC6

**P0, P1 ve P2 tek pakette.** Bu güncelleme RC5 kurulu olan anilaydis2-a11y/tahminler deposu için hazırlanmıştır. Denenen temel sürüm 832f8592580e94c9a4d8dcf13eebfe52a7ada5eb. Package3 günlük tahminleri üretmeye devam eder. RC5 ve RC6 paralel çalışır. Otomatik model değişimi yoktur.

## Hızlı kurulum

1. ZIP’i depo dışında bir dizine çıkarın. Önizleme için ornek/rc6.html dosyasını açın. Yanındaki CSV ve JSON dosyalarını aynı klasörde tutun.
2. Python 3.12 ile kur.py dosyasının bulunduğu dizinde aşağıdaki iki komutu çalıştırın. ../tahminler yerine kendi depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. İlk komut uyumluluğu denetler. İkincisi deponun üst klasörüne rc6-yedek-…zip kaydeder, beş Python dosyası ekler ve .github/workflows/main.yml dosyasını günceller. Değişiklikleri inceleyin ve bu altı dosyayı tek commit ile GitHub’a gönderin. Kurucu gönderim yapmaz.
4. Elle kurulumda yalnızca **dosyalar/** içeriğini aynı yolları koruyarak depo köküne kopyalayın. Gizli **.github/workflows/main.yml** dosyasının da değiştiğini kontrol edin. Çalışma akışında yerel değişiklikleriniz varsa önce karşılaştırın. Kurucu, manifest ve örnek raporlar depoya eklenmez.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow yolunu izleyin. Yeni bir API anahtarı veya ek bağımlılık gerekmez. Takvim korunur. Başarılı çalışmanın çıktısı **v40-rc6-p0-p1-p2**, paneli **docs/rc6.html** olur. Ana sayfada “RC6 seçim ve performans” bağlantısı görünür.

## Kapsam

| Öncelik | Değişiklik | Nerede izlenir |
| --- | --- | --- |
| P0 | Dokuz markete ayrı güven eşiği | rc6-thresholds.csv |
| P0 | Eşik altında veya yeterli örnek yoksa PAS | Günün kayıtları ve sonuç tablosu |
| P0 | Lig ve markete göre olasılık kalibrasyonu | Eşikler bölümünde lig katsayıları |
| P0 | Aynı geçmiş maçlarda Package3, RC5 ve RC6 | Ortak geçmiş ve rc6-results.csv |
| P0 | Beraberlikte Elo güç farkı, son altı maçın puan ortalaması ve form dengesi | Beraberlik ve İY/MS |
| P0 | İlk yarı durumuna göre maç sonucu geçişleri ve yeniden ayarlanmış İY/MS | Beraberlik ve İY/MS |
| P0 | Kornerde son 12 maçlık şut, isabetli şut ve rakibe izin verilen şutlar | Üç korner çizgisi |
| P1 | Modellerin aynı ve farklı ilk tercihlerindeki başarı | rc6-agreement.csv |
| P1 | Yüksek güven grubunda ayrı performans ve kapsam | Her sonuç bloğundaki yüksek güven paneli |
| P1 | Günlük, haftalık ve aylık isabet ve kapsam farkları | rc6-periods.csv |
| P2 | Performans ve kapsam sapması uyarıları | rc6-drift.csv, panel ve Actions uyarıları |

## Deney düzeni

- 14 ligde 2022/23 ve 2023/24 verileriyle 10.756 maçta model eğitilir. 2024/25 sezonunda 1 Aralık öncesi 1.947 maç model ayarına, 1 Aralık–28 Şubat arasındaki 1.695 maç kalibrasyona, 1 Mart ve sonrasındaki 1.620 maç eşik seçimine ayrılır. 2025/26 dönemi 5.227 maçlık geçmiş testtir. Bu sezonun önceki RC5 raporları daha önce incelendiği için bağımsız doğrulama canlı arşivde yapılmalıdır.
- Türkiye saatinde aynı günün karşılaşmaları topluca işlenir. O günün sonuçları ve şutları özelliklere ancak gün tamamlandıktan sonra girer. Eksik şut gözlemleri atlanır ve seyrek takım geçmişi genel ortalamaya yaklaştırılır. Örnekte 23.579 geçmiş maçtan 23.575’inde şut verisi kullanıma uygundu.
- İlk yarı durumuna göre öğrenilen üç geçiş modeli, maç öncesi ilk yarı dağılımı üzerinden birleştirilir. Gerçek devre sonucu tahmine girdi olmaz. 1/X/2 ile İY/MS toplamları, gol ve korner eşiklerinin sırası ve KG Var olasılığının 1,5 Üst ile ilişkisi denetlenir.
- Her marketin sıcaklık katsayısı olasılık kaybıyla seçilir. Lig verisi 40 maçtan azsa genel katsayı kullanılır. Daha büyük örnekte yerel katsayı n/(n+180) ağırlığıyla hesaba katılır. 1’den küçük değerler olasılıkları keskinleştirir. Pozitif kalibrasyon kazancı daha düşük log loss anlamına gelir.
- Her çalışmada aynı sabit ayar döneminden güven dağılımının %25, 35, 45, 55, 65, 75, 85 ve 90 yüzdelikleri sırayla denenir. En az 80 gözlem ve %10 kapsam koşuluyla isabeti en az 2 yüzde puan artıran ilk eşik alınır. Uygun eşik yoksa tüm market PAS olur. Yüksek güven sınırı seçilen grubun 75. yüzdeliğidir. Bu göreli bir sınıftır. Özellikle İY/MS için mutlak olasılık düşük kalabilir.
- Kapsam, seçilenlerin doğrulanmış toplam satırlara oranıdır. Yüksek güven, PAS sonrası grubun alt kümesidir. Karşılaştırma her grupta aynı maç ve marketler üzerinden yapılır. Uyum analizi PAS öncesi en yüksek olasılıklı seçimleri karşılaştırır. Dönemler maç gününe göre, haftalar pazartesi başlangıçlıdır. Sonucu olmayan önceki dönemin farkı boş kalır.
- P2 yalnızca aynı deney sürümündeki doğrulanmış canlı kayıtları izler. Bugün hariç son 7 günün en az 3 gününde 40 tahmin, önceki 28 günün en az 10 gününde 120 tahmin gerekir. Market başına ortalama log loss artışı en az 0,10 veya mutlak kapsam değişimi en az 20 yüzde puan ise uyarı çıkar. Bunlar izleme amaçlı varsayılan eşiklerdir. Veri yetersizken “Veri bekleniyor” görünür. Otomatik yeniden eğitim veya dış bildirim yapılmaz.

## Örnek sonuçlar · 22 Aralık 2026

| 2025/26 testi | Doğru / toplam | İsabet | Kapsam |
| --- | --- | --- | --- |
| RC5 tümü | 26.808 / 47.043 | %56,99 | %100 |
| RC6 tümü | 26.949 / 47.043 | %57,29 | %100 |
| RC6 PAS sonrası | 17.043 / 27.979 | %60,91 | %59,48 |
| RC6 yüksek güven | 4.201 / 6.117 | %68,68 | %13,00 |

Aynı maçtan dokuz satır gelebilir. Bu oranlar seçim filtresi ve farklı marketlerin karışımından etkilenir. Aynı 6.117 yüksek güven satırında RC5 de 4.200 doğru tahmin üretmiştir. Tek doğru farkı model üstünlüğü göstermez.

Package3, 31 Mayıs 2026’ya kadar eğitildiği için 2025/26 tablosuna dahil edilmez. Sonraki 118 ortak maçta Package3 arşivi 634/1.062, yeniden hesaplanan RC5 613/1.062 ve RC6 623/1.062 isabet verdi. Tarihsel CSV düzeltmeleri yeniden hesaplanan değerleri etkileyebilir. Bu örnekte üç maçın 27 tahmini sonuç bekliyor. Örnek dosyaları gerçek canlı arşive kopyalamayın.

Ayrı beraberlik sınıflandırıcısı ayar döneminde sıfır ağırlık aldı. Güç ve form değişkenleri ana modelde de kullanılıyor. Testte 1.383 beraberlik gerçekleşti ancak X hiçbir maçta ilk seçim olmadı. İY/MS geçiş ağırlığı %25 oldu. Seyrek sınıflar zorla seçilmez. Aktif motoru değiştirmek için bu sonuçlar yeterli değildir.

## Kontrol ve geri dönüş

- Paket, RC5 dosyalarını ve mevcut veri arşivlerini değiştirmez. rc6_shadow/ altında yalnızca başlangıçtan önce mevcut Package3 ve RC5 kayıtlarıyla eşleşen ilk RC6 tahmini saklanır. Sonraki çalışmalarda kayıt yenilenmez. Önceki deney protokolüyle yazılmış dosyalar ayrı sayılır. Maç yoksa veya ilk çalışmada canlı sonuç tablosu boş kalabilir.
- Yerel doğrulama için iş akışındaki bağımlılıklar kurulu ortamda depo kökünde `python -m unittest test_rc6 test_rc5_p0` çalıştırılabilir. `python rc6_daily.py` aynı gün üretilmiş RC5, fikstür ve üretim raporlarını gerektirir. Eski tarihli raporla tahmin yazımı durdurulur.
- RC6 başarısız olursa normal raporları kaydetme adımı korunur, iş akışı hatayı bildirir. Yayındaki raporun tarihini kontrol edin. Geçmiş RC6 dosyaları kalabilir.
- Geri almak için güncelleme commit’ini geri alın veya yedekteki iş akışını geri yükleyip yeni-dosyalar.txt listesindeki yeni kod dosyalarını kaldırın. Tahmin arşivlerini saklayın. Gunluk futbol analizi iş akışını yeniden çalıştırın.
