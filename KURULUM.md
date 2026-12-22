# Günlük Futbol Analizi · RC5 P0

Bu paket RC4 P0 üzerindeki günlük iş akışına altı deney ekler. Aktif model Package3 olarak kalır. GitHub deposu anilaydis2-a11y/tahminler, uyumluluk denemesi 29142d81071240c2634f12053968875a0197624b sürümünde yapıldı.

## Kurulum

1. ZIP’i deponun dışında bir klasöre çıkarın. Örnek rapor için ornek/rc5.html dosyasını açın. Güncel RC4 depo kopyanızı hazırlayın.
2. Terminalde kur.py dosyasının bulunduğu dizine geçin. Aşağıdaki komutlarda ../tahminler yerine depo yolunuzu kullanın. Windows’ta python yerine py -3.12 yazabilirsiniz.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu SHA-256 karşılaştırması yapar ve beş Python dosyası ekleyip .github/workflows/main.yml dosyasını günceller. Uyumsuz değişiklik varsa durur. Yedek ZIP, depo klasörünün üstünde oluşturulur. Güncellemeleri inceleyip altı dosyayı aynı commit içinde GitHub’a gönderin. Kurucu GitHub’a gönderim yapmaz.
4. GitHub üzerinden elle kurulum tercih ederseniz yalnızca dosyalar/ içeriğini aynı yollarla depo köküne yerleştirin. Gizli .github/workflows/main.yml dosyasının güncellendiğini kontrol edin. ornek/, kur.py ve manifest.json dosyalarını depo köküne eklemeyin.
5. Ana dalda Actions → Gunluk futbol analizi → Run workflow seçin. Mevcut zamanlama ve API anahtarları korunur. Çalışma çıktısı v40-rc5-p0, panel docs/rc5.html olur. İlave API anahtarı gerekmez.

## Altı çalışma

1. **Beraberlik** — Ayrı lojistik sınıflandırıcı X olasılığı üretir. Maç sonucu seçimi en yüksek 1/X/2 olasılığıyla yapılır. Zorunlu beraberlik kotası yoktur.
2. **Dixon–Coles** — Ev ve deplasman Poisson yoğunluklarından üretilen 0–0, 0–1, 1–0 ve 1–1 hücreleri eğitim verisinde kestirilen ρ ile düzeltilir. Bağımsız Poisson sonuçları ayrı raporlanır.
3. **Koşullu devreler** — İlk yarı skor dağılımı ile her olası ilk yarı durumuna göre öğrenilen ikinci yarı dağılımları birleştirilir. Maç öncesi tahmin gerçek ilk yarı skorunu kullanmaz.
4. **Dokuz İY/MS sınıfı** — Çok sınıflı lojistik model ve koşullu devre modeli birleştirilir. Ağırlık ve sıcaklık 2024/25 log loss ölçütüyle belirlenir. Her maç sonucu sütunu 1/X/2 marjinaline uyarlanır. İlk sıralar seyrek sonuçları içermeyebilir.
5. **Düşük skor** — Toplam 0–1 gol sınıflandırıcısı skor tablosunun ilgili hücrelerini yeniden ağırlıklandırır. Ardından X düzeltmesi uygulanır. 1/X/2, KG ve üç gol eşiği aynı son tablodan türetilir. Düşük skor ile 1,5 alt aynı olaydır.
6. **Korner varyansı** — İki takım ve lig geçmişinde toplam kornerin birinci ve ikinci momentleriyle negatif binom saçılımı kestirilir. Aşırı saçılım yoksa Poisson kullanılır. Dağılım karışımı üç korner eşiğinin ortak kaybıyla ayarlanır.

## Deneyin kapsamı

14 lig, Türkiye saatine göre maç günü blokları. 2022/23 ve 2023/24 döneminde 10.756 maçla katsayılar öğrenildi. 2024/25 dönemindeki 5.262 maç ayar için ayrıldı. 2025/26 dönemindeki 5.227 maç son testte kullanıldı. 2026/27 dönemi günlük takım geçmişine katkı verir. Bu çalışmada eksik veya geçersiz 34 geçmiş satır dışarıda bırakıldı. Eş zamanlı ve aynı günkü maçlar birbirlerinin özelliklerine katılmadı. Son 30 takım, 6 yakın dönem, 18 saha ve 380 lig maçı için küçültülmüş ortalamalar kullanılır. Her günlük çalışma aynı dönemlerden katsayıları yeniden hesaplar.

Örnek rapor 22 Aralık 2026 arşivinin yerel kopyasından üretildi. Örnekler gerçek paralel sonuç arşivine aktarılmaz. Tarihsel veriler sonradan düzeltilebildiği için kronolojik test yine de simülasyondur. RC5 tarihsel sonuçları Poisson referansına göredir. Package3 karşılaştırması kurulumdan sonraki ortak maçları bekler. 2.000 haftalık blok çekilişinden elde edilen aralıklar keşif amaçlıdır. Çoklu karşılaştırma düzeltmesi uygulanmadı.

**Sınırlar.** Test sezonunda RC5 için maç sonucu log loss 1,01806, Poisson için 1,01916 çıktı. 2,5 golde az miktarda kötüleşme görüldü. Birleşik modelin X olasılığı en fazla yaklaşık %31,84 oldu. Hiçbir maçta X ilk seçim olmadı. İY/MS tarafında ilk seçimler 1/1, X/X ve 2/2 ile sınırlı kaldı. Bu sonuçlar otomatik model değişikliğine dayanak oluşturmaz.

## Çalışma ve denetim

- rc5_shadow/ her maçın ilk maç öncesi tahminini saklar. Eski kayıtlar üzerine yazılmaz. Karşılaştırma, karşılaşma ve saat bilgileri ile Package3 kayıt zamanı eşleşen, sonuçlanmış satırları içerir. Önceki deney sürümleri ayrı sayılır. İlk çalışmada sonuç tablosunun boş olması normaldir.
- docs/rc5.html günlük olasılıkları, karşılaştırmayı ve tarihsel testi gösterir. rc5-status.json model ayarlarını ve ayrıntıları içerir. rc5-backtest.csv, rc5-draw.csv ve rc5-htft.csv ölçümleri, rc5-inputs.json veri özetlerini saklar. Dosyalar GitHub Actions çıktısına girer.
- Paralel adım başarısız olursa günlük RC4 kayıt adımı çalışabilir. RC5 çıktı yükleme adımı atlanır ve iş akışı hata bildirir. Eski raporu güncel sanmamak için rapor tarihini kontrol edin.
- Yerel çalıştırma için Python 3.12 ve main.yml içindeki bağımlılık sürümlerini kullanın. python -m unittest test_rc5_p0 komutu 17 test çalıştırır. python rc5_daily.py aynı tarihli güncel RC4 raporları gerektirir.
- Geri almak için kurulum commit’ini geri alın veya yedek ZIP içindeki dosyaları geri yükleyip yeni-dosyalar.txt listesindeki paket dosyalarını ayırın. Daha yeni maç kayıtlarını koruyun. Sonraki günlük çalışma ana sayfayı tekrar oluşturur.
