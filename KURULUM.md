# Günlük Futbol Analizi · RC7

P0, P1 ve P2 kapsamındaki 17 geliştirme RC6 üzerine kurulur. Denenen depo anilaydis2-a11y/tahminler, sürüm 60153ed6663f6209fb262ee5a3a6f2d292b20e93. Package3 aktif kalır. RC7 ayrı bir panelde öneri üretir. Otomatik geçiş yapılmaz.

## Kurulum

1. ZIP dosyasını depo dışında bir klasöre çıkarın. Örnek raporu görmek için ornek/rc7.html dosyasını açın.
2. RC6 kurulu depo kopyanız güncel olsun. kur.py dosyasının bulunduğu klasörde Python 3.12 ile aşağıdaki komutları çalıştırın. ../tahminler yerine kendi depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu dosyaları SHA-256 ile kontrol eder ve yerel değişiklikle karşılaşırsa durur. Üst klasörde rc7-yedek-…zip oluşur. Beş Python dosyası eklenir ve .github/workflows/main.yml güncellenir. Bu altı dosyayı inceleyip birlikte GitHub’a gönderin. Kurucu gönderim yapmaz.
4. Elle kurulum için yalnızca **dosyalar/** klasörünün içindekileri aynı dizin yapısıyla depo köküne kopyalayın. Gizli **.github/workflows/main.yml** dosyasını mutlaka dahil edin. Önceki iş akışındaki yerel değişikliklerinizi koruyun. ornek/ içeriğini, kurucuyu veya manifestleri GitHub’a yüklemeyin.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow. Zamanlama, API anahtarları ve bağımlılıklar korunur. Beklenen çıktı **v40-rc7-p0-p1-p2**. Ana sayfadan **RC7 seçim ve izleme** bağlantısını açın. Rapor docs/rc7.html dosyasıdır.
6. Başarı kontrolünde RC7 için 18 testin geçtiğini, logs bölümünde promotion=False satırını ve rc7-status.json içindeki example alanının false olduğunu doğrulayın. Yalnızca o günün maç öncesi kayıtları eklenir. Maç yoksa veya maçlar başlamışsa boş tablo normaldir.

## P0 · Seçim motoru

1. **Package3 filtresi.** Eski Package3 tahminlerinin tarih ve market bazında doğrulanmış sonuçlarından bağımsız seçim ve PAS kararı üretir. Üretim sayfasını değiştirmez.
2. **Market bazlı hibrit.** Package3, RC6 ve Form7 aynı maçlarda değerlendirilir. En az 120 sonuç ve 10 farklı maç gününden sonra ortalama log loss değeri Package3’ten 0,01’den fazla düşük olan en iyi aday kullanılır. Başlangıç tercihi Package3’tür. Marketler birleştirilirken İY/MS sütunları, gol ve korner sırası ile KG Var sınırı korunur.
3. **Beraberlik.** İkili lojistik regresyonun çıktısı ayrı dönemde kalibre edilir. En az 60 sinyal ve taban orana kıyasla en az iki puan isabet artışı veren aday eşikler arasında en yüksek F1 seçilir. Yetersiz kanıtta sinyal kapalıdır. X sinyali 1/X/2 tercihinden ayrı gösterilir.
4. **İY/MS.** Dokuz sınıfın gözlenen ve beklenen sayıları 50 gözlemle yumuşatılır. 0,75–1,30 aralığında düzeltme uygulanır. Maç sonucu toplamları yeniden eşitlenir. Önceki ve sonraki log loss raporlanır.
5. **Ayrışma.** Adayların ilk tercihleri farklıysa ayrışılan maçlarda 60 sonuç ve 8 maç günü aranır. Seçim eşiği 4 yüzde puan artar. Bu geçmiş yeterli olana kadar Package3 temel alınır.
6. **Lig ve market eşiği.** Market tabanları 1/X/2 için %43, İY/MS için %28, KG için %55, gol çizgilerinde sırasıyla %70, %55, %67 ve kornerde %60, %56, %60’tır. En az 40 sonuçta beş yüzdelik eşik denenir. En az 20 kayıt, %15 kapsam ve iki puan isabet artışı aranır. Lig tahmini n/(n+80) ağırlığıyla genel eşiğe katılır. RC7 bu ayarı kendi ortak canlı kayıtlarıyla yapar.
7. **Yüksek güven.** Aynı marketin 10 puanlık olasılık dilimindeki gerçek isabet 30 tahminlik ön ağırlıkla ham güvene yaklaştırılır. Yüksek güven için en az 40 benzer sonuç, %70 düzeltilmiş güven ve %95 Wilson aralığında en az %55 alt sınır aranır. Bu sınıfın canlı başarı garantisi yoktur.
8. **Eski İY/MS.** Eski challenger modelinde bağımsız hesaplanan İY/MS sütunları kaynak maç sonucu olasılıklarına orantılanır. rc7-legacy.csv her kaynak dosyanın özetini, ilk ve son farkı ve dokuz düzeltilmiş olasılığı taşır. Dondurulmuş deneyler ve orijinal arşiv korunur. Eski denetim uyarılarının devam etmesi beklenir.

## P1 · Form ve performans

1. Form7 son 5, 10 ve 15 maçta puan ve gol ortalamalarını maç başına 0,88 azalan ağırlıkla hesaplar. Aynı günün verileri ancak günün tüm maçları işlendikten sonra güncellenir.
2. İç saha ve deplasman verileri ayrı 15 maçlık pencerelerde tutulur.
3. Şut, isabetli şut, korner, rakibin izin verdiği şutlar ve isabetsiz şutlar hücum baskısı ile savunma yoğunluğu için dolaylı göstergelerdir. Eksik şutlar için genel ön değerler kullanılır.
4. Model bazlı isabette %95 Wilson aralığı verilir. Package3 ile isabet farkında en az 100 eşleşme ve 8 ISO haftası varsa 4.000 haftalık blok örneklemesi ile %95 aralık ve 9.999 haftalık işaret değişimiyle çift yönlü p değeri hesaplanır. Aynı maçtaki dokuz satır ilişkili olabilir.
5. Günün yüksek güvenli seçimleri panelin başında ayrı gösterilir. Eşikler, model kaynağı ve PAS nedeni maç detaylarında bulunur.

## P2 · Otomasyon

1. **Sapma.** Bugün hariç son 7 gün önceki 28 günle karşılaştırılır. Market başına en az 40 ve 120 sonuç, sırasıyla 3 ve 10 farklı maç günü gerekir.
2. **Geçici PAS.** RC7 isabeti 8 puan düşerse veya ortalama log loss 0,10 artarsa ilgili markette RC7 seçimi durur. Ham tahminler arşivlenir. Her çalışmada kayan pencere yeniden kontrol edilir. Aktif düşüş koşulu ortadan kalkınca geçici engel kalkar. Veri yetersizliği ayrıca gösterilir.
3. **Model önerisi.** En az 300 eşleşme ve 8 hafta, pozitif fark alt sınırı, p < 0,05/27, daha iyi log loss ve normal sapma durumu gerekir. Rapor ve Actions yalnızca inceleme önerisi verir. Tekrarlanan günlük değerlendirmeler nedeniyle bulgular keşif amaçlıdır.
4. **Haftalık rapor.** Pazartesi başlangıçlı haftalar otomatik güncellenir. Tamamlanan ve devam eden dönemler ayrılır. Actions özetinde son iki hafta, rc7-weekly.csv içinde tüm haftalar bulunur.

Bu eşikler başlangıç ayarlarıdır. Model değişimi için bağımsız ileri dönem takibi gerekir.

## Örnek sonuçlar ve sınırlar

22 Aralık 2026 fikstüründen oluşturulmuş örnek üç maç içerir. Bu rapor sonradan hesaplanmıştır ve gerçek RC7 canlı tahmini sayılmaz. Eski 139 İY/MS tutarsızlığının tamamı türetilen tabloda giderildi.

Package3 filtresinin tarih sıralı denemesinde önceki günlerin sonuçları kullanıldı. 118 maçtaki 1.062 tahminin 634’ü doğru çıktı. Filtre 493 tahmin seçti ve 322 doğru verdi. İsabet %65,31, kapsam %46,42 oldu. Yüksek güven grubunda sadece 5 tahmin vardı. Sonuçların kesin yayımlanma saatleri ve eski eğitim girdilerinin tüm anlık kopyaları bulunmadığı için bu bir simülasyondur.

Form7 katsayıları 2022/23 ve 2023/24 sezonlarından öğrenilir. 2024/25 dönemi model ayarı, kalibrasyon ve eşik seçimi için üçe ayrılır. 2025/26 sezonundaki 5.227 maçta X sinyalinin 2.747 tahmininden 802’si doğru çıktı. İY/MS log loss 1,90397’den 1,90450’ye çıktı. Bu küçük gerileme ve düşük beraberlik isabeti nedeniyle aday bağımsız izlenir. Yüksek güven koşullarının canlı performansı henüz bilinmiyor.

## Dosyalar ve geri dönüş

- rc7-picks.csv günün kararlarını, rc7-policy.csv model tercihlerini ve sapmayı, rc7-models.csv karşılaştırmaları, rc7-status.json tüm raporu içerir.
- rc7_shadow/ ilk maç öncesi kararları saklar. Package3 ve RC6 kaydıyla eşleştirilir. Başlamış maçlara kayıt eklenmez. Eski deney protokolleri ayrı sayılır. RC7 hata verirse aktif raporun kaydetme adımı korunur, hata iş akışında bildirilir.
- Yerel test için bağımlılıkların kurulu olduğu depo kökünde `python -m unittest test_rc7 test_rc6` çalıştırılabilir. Günlük işlem aynı günün RC6 ve üretim raporlarını gerektirir.
- Geri almak için kurulum commit’ini geri alın veya yedek iş akışını geri yükleyip yeni-dosyalar.txt listesindeki yeni kodları kaldırın. Maç arşivlerini koruyun ve günlük iş akışını yeniden çalıştırın.
