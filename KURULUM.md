# Günlük Futbol Analizi · v4.0 RC4 P0

Bu tek paket RC3 günlük sürümünün üstüne kurulur. Denenen depo anilaydis2-a11y/tahminler, sürüm 41ef4d85eecf981b43d7b5582ff52ac7f8082c85. Ana motor Package3 olarak kalır. Depodaki ayrı RC4 araştırma çalışması devam edebilir.

## Kurulum

1. ZIP'i depo dışında bir klasöre açın. Güncel RC3 deposunun yerel kopyasını hazırlayın. Örneği görmek için ornek/rc4.html dosyasını açın.
2. Terminali kur.py dosyasının bulunduğu klasörde açın. Aşağıdaki komutlardaki ../tahminler bölümünü depo yolunuzla değiştirin. Python 3.12 kullanın. Windows'ta python yerine py -3.12 yazabilirsiniz.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

İlk komut değişiklik yapmadan dosyaları karşılaştırır. İkinci komut beş dosyayı günceller, dört yeni dosya ekler ve deponun üst klasörüne yedek ZIP kaydeder. Kurucu dosya özetlerini kontrol eder. Uyuşmazlıkta işlemi durdurur. Bu durumda dosyaları zorla değiştirmeyin. GitHub'a otomatik gönderim yapılmaz.

3. Depoda değişiklikleri inceleyin. Güncellenen dosyaları ve dört yeni Python dosyasını GitHub'a aynı commit içinde gönderin. Gizli .github/workflows/main.yml dosyasını da dahil edin. Kurucu, yedekler, manifest ve örnek rapor depo dışındadır. GitHub üzerinden elle kurulumda yalnızca dosyalar/ içeriğini, alt klasör yapısını koruyarak depo köküne yerleştirin.
4. Ana dalda Actions → Gunluk futbol analizi → Run workflow seçeneğini kullanın. Bu iş akışı raporları depoya kaydeder. Ek API anahtarı gerekmez.
5. Ana sayfada RC4 analizi bağlantısı ve çalıştırma çıktılarında v40-rc4-p0 görünür. RC3 denetimi aynı pakette korunur.

## Dört P0 değişikliği

- Beraberlik olasılığı, ilk ve ikinci sıra, gerçekleşme, Brier ve 10 puanlık olasılık dilimleri ayrı izlenir. Aralıklar soldan dahildir, son aralık %100'ü kapsar.
- Dokuz İY/MS sonucu, hiç seçilmese de rapora girer. İsabet, doğru seçim sayısının o sınıfın seçim sayısına oranıdır. Yakalama, doğru seçim sayısının o sınıfın gerçekleşme sayısına oranıdır. Sıfır paydalarda oran gösterilmez.
- Dokuz market için en sık seçimin olasılık aralığı, seçim sıklığı, gerçekleşme sıklığı, ilk iki olasılığın farkı ve sabit seçimle isabet farkı ölçülür. En yüksek olasılık ilk seçimdir. %95 ve üzeri yoğunluk rapor uyarısıdır. Bu eşik tahmin değiştirmez. Bu ölçümler seçimin hangi olasılıklarla oluştuğunu açıklar. Eğitim özelliklerinin nedensel etkisini ölçmez.
- Korner kontrolü, eşleşen önbellek ve tarihsel CSV kayıtlarını karşılaştırır. Eski okuyucunun tam sayı değerindeki CSV ondalıklarını atlayabildiği durumlar ayrıca denetlenir. Üç maçın ESPN tam zamanlı istatistikleri 22 Aralık 2026 tarihinde maç ve takım kimlikleriyle doğrulandı. İki kaynağın aynı ev/deplasman çiftini vermesi aranır. Yeni farklılıklarda doğrulanmış üçüncü kaynak yoksa ilgili kornerler incelemeye ayrılır. Kimliği, skoru veya saati farklı karşılaşmaya karar taşınmaz.

## Korner kararları

| Maç | PitchAPI | Football-Data | ESPN | Rapor |
|---|---|---|---|---|
| RAAL La Louviere – Antwerp | 4–6 | 4–5 | [4–6](https://site.api.espn.com/apis/site/v2/sports/soccer/bel.1/summary?event=401878922) | 10 |
| FC Köln – RB Leipzig | 4–14 | 4–13 | [4–13](https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/summary?event=401884703) | 17 |
| Preston – Middlesbrough | 11–4 | 10–4 | [10–4](https://site.api.espn.com/apis/site/v2/sports/soccer/eng.2/summary?event=401880094) | 14 |

Günlük rapor, doğrulama ve öneri performansı uzlaşılan sayıları kullanır. Arşivler, ham sonuçlar, eğitim verileri ve dondurulmuş araştırma modülleri korunur. RC3 ham kaynak farkını göstermeye devam eder. ESPN doğrulaması pakette kayıtlıdır. Her günlük çalıştırmada yeni bir dış sorgu yapılmaz. Güncel ESPN değerlerini tekrar kontrol etmek için depo kökünde python rc4_corners.py çalıştırın. Değişiklik varsa kontrol hata verir, kayıtları otomatik değiştirmez.

## Çıktılar ve doğrulama

docs/rc4.html paneli çevrimdışı açılır. rc4-matches.csv her maç için X ve dokuz İY/MS olasılığını içerir. rc4-categories.csv, rc4-draw-bins.csv ve rc4-directions.csv hem lig hem genel sonuçları verir. rc4-corners.json ham çiftleri ve kararı, rc4-status.json toplu raporu içerir. Örnekler 22 Aralık 2026 verisini yansıtır.

Yerel doğrulama için güncel RC3 raporları ve günlük iş akışı bağımlılıkları bulunan depoda çalıştırın.

```sh
python -m unittest test_rc4_p0 test_rc3_daily
python rc4_daily.py
```

Temiz RC3 kopyasında 14 yeni test dahil 48 test geçti. Önceden kapalı bir V5 testi atlandı. Yeniden kurulum ve raporun iki kez üretimi denendi. 121 maçın 118'i sonuçlanmıştı. Aktif rapordaki 1.089 kayıt RC3 ile birebir eşleşti. İstatistikler başarı artışı garantisi vermez.

## Geri alma

Güncelleme commit'ini geri alın veya yedekteki dosyaları özgün yollarına geri koyup yeni-dosyalar.txt listesindeki paket dosyalarını ayırın. Raporları tekrar üretin. Daha yeni maç verilerini eski yedeklerle değiştirmeyin.
