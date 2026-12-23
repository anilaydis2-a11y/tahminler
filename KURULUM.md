# Günlük Futbol Analizi · v4.0 RC8

Tek paket RC7 üzerine 18 geliştirme ekler. Denenen depo anilaydis2-a11y/tahminler, kaynak sürümü fdd1f69b9b82291427ea18c50f24178f600d5ed8. Package3 üretimde kalır. RC8 ayrı tahmin arşivi ve performans paneli oluşturur. Otomatik üretim değişikliği kapalıdır.

## Kurulum

1. ZIP dosyasını depo dışında bir klasöre çıkarın. Örnek rapor için ornek/rc8.html dosyasını açın. Bağlantıların çalışması için yanındaki JSON ve CSV dosyalarını aynı klasörde tutun.
2. RC7 kurulu depo kopyanız güncel olsun. kur.py dosyasının bulunduğu dizinde Python 3.12 ile şu komutları çalıştırın. ../tahminler yerine depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu yerel değişiklikleri SHA-256 ile kontrol eder. Uyumlu kurulumda üst klasöre rc8-yedek-…zip kaydeder, altı Python dosyası ekler ve .github/workflows/main.yml dosyasını günceller. Yedi dosyayı birlikte inceleyip aynı commit ile GitHub’a gönderin. Kurucu kendiliğinden gönderim yapmaz.
4. Elle kurulumda **dosyalar/** klasörünün içeriğini depo köküne yerleştirin. Gizli **.github/workflows/main.yml** dosyasını da güncelleyin. Kendi iş akışınızda değişiklikler varsa önce karşılaştırın. ornek/ klasörü, kurucu ve manifestler depoya eklenmez.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow yolunu izleyin. Mevcut zamanlama korunur. Ek anahtar veya Python bağımlılığı gerekmez. ESPN bilgileri internet üzerinden alınır.
6. Beklenen çıktı **v40-rc8-p0-p1-p2**, panel **docs/rc8.html** olur. Ana sayfadan “RC8 performans ve veri kontrolü” bağlantısını açın. Çalışma kaydında iki RC8 adımının da geçtiğini ve promotion=False yazdığını kontrol edin.

## P0 · Model ve seçim iyileştirmeleri

1. **İlk yarı sonucu.** Yerel ve mevcut API kontrollerinden sonra ESPN fikstürü ve maç özeti sorgulanır. Portekiz takımları için açık isim eşlemeleri eklenmiştir. Yalnızca tekil eşleşme, aynı lig, aynı ev sahibi ve deplasman takımı, Türkiye saatinde aynı başlama dakikası, bitmiş karşılaşma ve aynı nihai skor kabul edilir. İki devrenin toplamı maç sonucunu vermelidir. Var olan devre skoru korunur.
2. **10,5 korner.** Ayrı lojistik sınıflandırıcı şut, savunma, form ve saha geçmişini kullanır. Güven eşiği ayrı dönemde belirlenir. Geçmiş sezon testinin seçim eşiği ile dinamik eşikten yüksek olan uygulanır. İki eşikten biri belirlenemiyorsa seçim PAS kalır.
3. **Zararlı filtre denetimi.** Bir markette son 90 günde en az 60 sonuç ve 20 aday seçim oluştuğunda, filtrelenmiş isabet genel isabetin üç yüzde puandan fazla altına düşerse seçimler durur. Filtrenin seçeceği satırlar izlenmeye devam eder. Koşul sonraki günlük çalışmalarda yeniden değerlendirilir.
4. **Beraberlik.** Bağımsız X sinyali için en az 60 sinyal, en fazla %36 kapsam, en az %10 yakalama ve taban oranın iki puan üstünde isabet aranır. Yanlış pozitifler ayrıca cezalandırılır. X sinyali maç sonucu seçimini zorlamaz.
5. **İY/MS.** İlk yarıdan maç sonucuna ve maç sonucundan ilk yarıya iki koşullu dağılım kurulur. Maç öncesi olasılıklar kullanılır. Gerçekleşen devre veya maç sonucu tahmin girdisi olmaz. Model ağırlığı ayrı dönemde öğrenilir. İY/MS toplamları 1/X/2 ile uyumlu tutulur.
6. **Dinamik ağırlıklar.** RC7 ile önceden kaydedilmiş Package3, RC6 ve Form7 tahminleri market başına aynı sonuçlar üzerinde karşılaştırılır. En az 60 sonuç ve beş maç günü gerektiğinden başlangıçta Package3 ağırlığı %100’dür. Daha sonra 90 günlük log loss kullanılır. Düşük kayıp daha yüksek ağırlık getirir. n/(n+120) küçültmesi küçük örneklemlerde Package3’ü korur. İY/MS ve korner uzmanları en az 100 eşleşme, sekiz maç günü ve 0,01’den fazla log loss avantajı sağlarsa %30 ağırlıkla katılır.
7. **Kalibrasyon kontrolü.** Sıcaklık katsayısı seçildikten sonra ayrı doğrulama grubunda log loss düşmezse veya Brier artarsa ham olasılığa dönülür. Karar test sezonundan önce verilir.
8. **İsabet ve kapsam.** 80 gözleme ulaşana kadar market tabanları kullanılır. Daha sonra en az 25 seçimi ve %20 kapsamı koruyan eşiklerde isabet artışı ile kapsamın karekökünün çarpımı en yüksek olan eşik seçilir. En az bir puanlık artış yoksa PAS uygulanır. RC8 geçmişi 80 sonuca ulaşana kadar başlangıç eşiği Package3 geçmişinden belirlenir.

## P1 · Analiz

1. **Lig ve market matrisi** ortak canlı kayıtlarda beş modeli ortalama log loss ile sıralar. Eşit değerler aynı sırayı alır.
2. **Favoriler** Package3’ün ev sahibi ve deplasman galibiyeti olasılıklarına göre ayrılır. Karşılaştırma yalnızca maç sonucu marketini içerir.
3. **Ortak kararlar** Package3, RC6 ve Form7 aynı en olası seçime sahipse işaretlenir. Panelde yalnızca filtreyi geçenler listelenir. Dönem raporundaki ortak grup filtre öncesidir.
4. **Bağlantılı seçimler** skor ve korner gruplarında ayrı sayılır. Aynı gruptaki seçim çifti sayısı, çoklu kayıplar ve maç başına en fazla bir öncelikli seçim raporlanır. Bu ölçüm bağımlılık için bir göstergedir. Bağımsız olasılık çarpımı yapılmaz.
5. **30, 60 ve 90 gün** bugün hariç hareketli pencerelerde isabet, log loss ve Wilson aralıkları hesaplanır. Sonuçlanmamış tahminler paydaya girmez.
6. **Hata analizi** ortak, seçilmiş ve en az %70 güvenli yanlış tahminlerde kaçırılan beraberliği, ortak model hatasını, aynı maçtaki çoklu seçimi ve yeterli veri varsa geçmiş aşırı güveni işaretler. İşaretler nedensellik kanıtı oluşturmaz.

## P2 · İzleme ve geri dönüş

1. **Kaynak sağlığı** yerel fikstür, ESPN, BSD ve SportAPI çağrılarını izler. Başarılı istek her karşılaşmanın kesin olarak kapsandığını göstermez.
2. **Yeniden deneme** son 30 gündeki eksik devre skorları için maç başlangıcından üç saat sonra her günlük çalışmada gerçekleşir. En fazla 16 ek HTTP çağrısı yapılır. Ağ hatası, çakışma veya eksik veri durumunda skor eklenmez. Mevcut iş akışı tam skor ve korner eksiklerini de yeniden kontrol eder.
3. **Haftalık rapor** pazartesi başlangıçlı model sıralaması, isabet ve bir önceki haftaya göre değişimi sunar. İçinde bulunulan hafta tamamlanmamış olabilir.
4. **Bağımsız doğrulama ve geri dönüş.** RC8’in ilk maç öncesi kaydı rc8_shadow/ altında saklanır. İleri dönem ölçümünde RC8 ile Package3 aynı doğrulanmış satırlarda karşılaştırılır. En az 300 sonuç ve sekiz ISO haftası, pozitif hafta bazlı %95 fark alt sınırı, p < 0,05/9 ve daha iyi log loss olduğunda inceleme önerilir. Tekrarlı günlük ölçümler keşif amaçlıdır. Son 90 günde en az 100 sonuç ve sekiz maç günü oluştuğunda RC8 kaybı 0,03 artarsa veya isabeti beş puandan fazla gerilerse ilgili market ailesi Package3 dağılımına döner ve RC8 seçimleri bekletilir. Aday performansı izlenmeye devam eder. Package3 ana sayfası değişmez.

## Doğrulama ve sınırlar

- Örnek panel 23 Aralık 2026 tarihli yerel kopyaya dayanır. O gün uygun maç bulunmadığı için canlı tablolar boştur. Örnek rapor GitHub üzerinde gerçekleştirilmiş bir RC8 çalışması değildir.
- ESPN kayıtlarıyla 22 Aralık’taki Braga – Académico de Viseu devre skoru 1-0, Sporting CP – Estoril devre skoru 0-1 doğrulandı. Kaynaklar ornek/rc8-sources.json dosyasındadır. Kopyadaki 1.089 sonucun 651’i doğru, 438’i yanlıştır. Kurulum eski sonuçları paketle değiştirmez. Uygun eksikler çalıştırma sırasında yeniden sorgulanır.
- Model eğitimi 2022/23 ve 2023/24 sezonlarındaki 10.756 maçla yapıldı. 2024/25 sırasıyla 1.947 ayar, 1.695 kalibrasyon, 876 doğrulama ve 744 eşik seçimi maçına ayrıldı. 2025/26 dönemindeki 5.227 maçta geçmiş test yapıldı. Bu sezon önceki çalışmalar için de kullanıldığından ileri dönem testi ayrıca gereklidir.
- X sinyali 1.212 maçta 371 doğru verdi. 841 yanlış sinyal, %30,61 isabet ve %26,83 yakalama oranı elde edildi. Daha az yanlış sinyal karşılığında daha fazla beraberlik kaçtı. X kalibrasyonu reddedildi. İY/MS test kaybı 1,91221 ile önceki Form7 sonucundan daha yüksek kaldı.
- Korner uzmanı geçmiş testte 948 seçimden 658 doğru verdi. %69,41 isabet ve %18,14 kapsam tek başına canlı başarı garantisi oluşturmaz. Mevcut Package3 geçmişinde 10,5 korner için yeterli eşik bulunmadığından örnek panelde PAS görülür.
- Dönemler ve arşivler karıştırılmaz. rc8-filter.csv yalnızca RC7’deki Package3 seçim yönteminin geçmiş kontrolüdür. RC8’in ileri dönem sonuçları yeni kayıtlar geldikçe ayrı oluşur.

## Denetim ve kaldırma

Yerel denetim için bağımlılıkları kurulu depoda `python -m unittest test_rc8 test_rc7` çalıştırılabilir. Günlük komut aynı gün üretilmiş RC7 ve kaynak raporlarını gerektirir. Testlerde geçmişteki bir maçın kaydı ve dokuz marketin sonuçlanması ayrıca canlandırılmıştır. Bu kayıt pakete eklenmemiştir.

Geri dönmek için kurulum commit’ini geri alın veya yedek ZIP içindeki iş akışını geri yükleyip yeni-dosyalar.txt listesindeki yeni kodları kaldırın. Arşivleri ve doğrulanmış sonuçları koruyun. Günlük iş akışını yeniden çalıştırın.
