# Günlük Futbol Analizi · v4.0 RC3 Daily

Bu güncelleme anilaydis2-a11y/tahminler deposunun 7f6795c34af1d80a6e7863bb017cc8a048074984 sürümünde denendi. Mevcut matematik araştırması ayrı çalışır. Üretimde Package3 korunur.

## Kurulum

1. ZIP’i deponun dışında bir klasöre çıkarın. Depoyu güncelleyin. İlk deneme için ayrı bir dal açmanız önerilir.
2. Terminali kur.py dosyasının bulunduğu klasörde açın. Aşağıdaki komutlarda ../tahminler yerine kendi depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

İlk komut uyumluluk kontrolüdür. İkinci komut dört mevcut dosyayı günceller, altı dosya ekler. Her değişiklikten önce RC2 ve paket özetleri kontrol edilir. Satır sonu farkları yok sayılır. Beklenmeyen yerel değişiklik varsa kurulum durur. Yedek ZIP, deponun üst klasörüne kaydedilir. Kurucu sonuç verilerine dokunmaz ve GitHub’a gönderim yapmaz.

3. Değişiklikleri inceleyip GitHub’a gönderin. Sadece dosyalar/ içeriği depo köküne karşılık gelir. Gizli .github/workflows/main.yml dosyasının da gönderildiğini kontrol edin. Örnek raporu, kurucuyu ve yedeği depoya eklemeyin.
4. Ana dala aldıktan sonra GitHub Actions → Gunluk futbol analizi → Run workflow üzerinden çalıştırın veya sıradaki zamanlanmış çalışmayı bekleyin. Mevcut iş akışı raporları çalıştığı dala kaydeder. Yeni bir anahtar gerekmez. ESPN herkese açık bir uç noktadır ve kesintiye uğrayabilir.
5. Ana sayfadaki RC3 denetimi bağlantısını veya docs/rc3.html dosyasını açın. Çalışma çıktısı v40-rc3-daily adını taşır. ZIP içindeki ornek/rc3.html kurulum öncesinde de açılabilir.

## Çalışma ve sınırlar

- İlk çalıştırmada rc3_results.py, 22 Aralık 2026'da doğrulanan üç kayıt için kuralları uygular. Kimlik, tarih, saat, mevcut maç sonucu ve durum kontrol edilir. Yinelenen veya çelişkili kayıtlar incelemeye ayrılır. Bu kurallar diğer maçlara genellenmez.
- [Crewe – Salford](https://www.football-data.co.uk/mmz4281/2627/E3.csv) ilk yarı 0–1 ve [RAAL La Louviere – Antwerp](https://www.football-data.co.uk/mmz4281/2627/B1.csv) ilk yarı 1–0. Kaynak dosyaların SHA-256 değerleri kodda tutulur. Sezon dosyaları güncellendikçe özetleri değişebilir. Antwerp maçının kornerleri önbellekte 4–6, CSV’de 4–5. RC3 mevcut değeri korur ve uyuşmazlığı gösterir.
- [Stranraer – Forfar](https://stranraerfc.org/stranraer-v-forfar-athletic-10/) 16 Ocak 2027’ye ertelendi. Dokuz eski tahmin başarı hesabına alınmaz. Yeni tarihe skor veya tahmin taşınmaz. Eski arşiv sayfalarında bu kayıtlar sonuçlanmamış görünebilir.
- ESPN karşılaştırması 14 lig için Türkiye saatiyle fikstür raporu anından sonraki aynı gün maçlarını arşivle karşılaştırır. Maç eklemez. İki tarih için lig başına iki istek yapar. İsim, saat, kaynak veya eksik veri farkları inceleme gerektirir. RC2’nin kendi dış doğrulama alanı aynen kalır. RC3 durumu docs/rc3-fixtures.json içindedir.
- rc3-markets.csv seçim dağılımını, tüm örneklemdeki en sık gerçek sonucun payını (hindsight) ve önceki maç günleri referansını kaydeder. Eşitlikte alfabetik sıra kullanılır. İlk gün dışarıda kalır. Sonuçların sisteme giriş zamanı bilinmediğinden bu karşılaştırma geriye dönüktür. Brier, log loss ve 10 aralıklı ECE aktif modelin mevcut kalibrasyon raporundan alınır. Genel isabet aynı maçın farklı marketlerini içerir.
- rc3-pairs.csv, Package4 arşivindeki tahminleri SHA-256 üzerinden Package3 üst kayıtlarıyla eşler ve ortak sonuçların log loss farkını hesaplar. Ayrı çalışan deneyler güncellenene kadar son eşleşen kayıtlar görünür. Otomatik geçiş yoktur.
- rc3-inputs.json güncel girdi özetlerini saklar. Günlük çıktı ZIP’leri eski özetlerin korunmasına yardımcı olur. Geçmiş eğitim kopyaları geri getirilemez. Haftalık bootstrap yeniden hesaplaması yalnızca istatistiksel koşulları sağlayan gruplarda çalışır. Eski uyarılar gizlenmez.

## Test ve geri dönüş

Depo kökünde günlük iş akışındaki Python 3.12 bağımlılıklarıyla aşağıdaki komutu çalıştırabilirsiniz.

```sh
python -m unittest test_rc3_daily test_result423 test_result_repair42 test_production401
```

Yerel doğrulamada 34 test geçti. Önceden kapalı V5 testi atlandı. Gerçek ESPN sorgusu 3/3 eşleşti. Sonuç taraması 310 tamamlanan maç ve 1 erteleme bildirdi. Aktif raporda 634/1062 doğru ve 27 bekleyen tahmin korundu. Yerel testlerde özel API anahtarları, canlı eğitim, GitHub’a gönderim veya yayınlama kullanılmadı.

Geri dönüş için güncelleme commit’ini geri alın. Git kullanmıyorsanız yedekteki dosyaları eski yollarına geri yükleyin ve yeni-dosyalar.txt listesindeki yalnızca bu paketle eklenen dosyaları ayırın. Çalışma sonrası results/ ve docs/ değişiklikleri ayrı rapor commit’inde yer alır. Gerekiyorsa ilgili iki günlük sonuç dosyasının değişikliklerini ayrıca inceleyin. Sonraki maç verilerini topluca geri almayın.
