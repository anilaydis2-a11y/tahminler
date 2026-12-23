# Günlük Futbol Analizi · RC9

Bu paket tahmin yönü çeşitliliği, beraberlik ve İY/MS üzerine hazırlanmıştır. RC8 kurulu anilaydis2-a11y/tahminler deposu için denenen temel sürüm b5c89e3b64110a8539f2e0caab7348f1bc5fe942. Package3 üretimde kalır. RC9 ayrı bir deney olarak çalışır ve ana sayfaya rapor bağlantısı ekler.

## Kurulum

1. ZIP dosyasını depo dışında bir klasöre çıkarın. Önizleme için ornek/rc9.html dosyasını açın. Yanındaki CSV ve JSON dosyaları aynı klasörde kalmalıdır.
2. RC8 kurulu güncel depo kopyanız hazır olduğunda kur.py dosyasının bulunduğu dizinde aşağıdaki komutları çalıştırın. ../tahminler yerine depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu dosyaların SHA-256 özetlerini kontrol eder. Uyumsuz değişiklik algılarsa kurulumu durdurur. Üst klasörde rc9-yedek-…zip kaydeder, beş Python dosyası ekler ve .github/workflows/main.yml dosyasını günceller. Bu altı dosyayı inceleyip birlikte GitHub’a gönderin. Kurucu gönderim yapmaz.
4. Elle kurulum seçeneğinde yalnızca **dosyalar/** klasörünün içeriğini aynı yollarla depo köküne aktarın. Gizli **.github/workflows/main.yml** dosyası da kopyalanmalıdır. İş akışında kendi değişiklikleriniz varsa önce karşılaştırın. Paket kurucusu, manifestler ve örnek raporu depoya yüklemeyin.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow. Yeni API anahtarı veya paket kurulumu gerekmez. Mevcut çalışma saatleri değişmez.
6. Çıktı **v40-rc9-yon-x-iyms**, rapor **docs/rc9.html** olur. Ana sayfada “RC9 yön, beraberlik ve İY/MS” bağlantısını ve çalışma günlüğünde 19 RC9 testini kontrol edin.

## Paneli okuma

- **İlk tercih** modelin en yüksek olasılık verdiği sonuçtur.
- **Göreli yön** o ligdeki tarihsel sıklığına göre oransal olarak en fazla yükselen sonuçtur. Nadir olaylar bu ölçümde öne çıkabilir. Göreli yönün kendi olasılığı da gösterilir.
- **Yön sinyali** yeterli örnek ve ayrı doğrulama koşulunu geçen göreli yöndür. Sadece inceleme içindir.
- **Seçim** yön sinyali ile ilk tercih aynı olduğunda ve hem sınıf hem market referans denetimini geçtiğinde üretilir. Diğer satırlar PAS kalır.
- **X sinyali** bağımsız eşikle çalışan bir beraberlik göstergesidir. Göreli yön sinyalinden farklı bir değerlendirmedir. En olası maç sonucu değişmez. Olasılık ile gerçekleşen isabet farklı kavramlardır.

### 1 · Tahmin yönü çeşitliliği

Dokuz markette en sık tercih, kullanılan sınıf sayısı, sınıf başına doğruluk, yakalama oranı, normalize edilmiş entropi ve sabit tercihe göre ek doğru sayısı izlenir. En az 30 tercihin %90’ı tek yöndeyse yoğunlaşma uyarısı üretilir. Bu durum tek başına model hatası anlamına gelmez.

Sabit tercih eğitim dönemindeki en sık sonuçtur. Lig referansında aynı ligdeki oranlara 160 maçlık genel ön ağırlık eklenir. Karşılaştırma yalnızca aynı satırlar üzerinden yapılır. Fark +10 ise model sabit tercihten 10 fazla doğru üretmiştir. Boş fark, değerlendirilebilecek seçim olmadığını gösterir.

Kalibrasyonda her market ve yön için oran eşikleri ayrı aranır. En az 40 gözlem, 6 doğru ve lig tabanına göre en az 1 puan artış gerekir. Ayrı doğrulamada en az 20 sinyal, 3 doğru ve taban üstünde isabet aranır. Ana seçim için aynı yönde en az 20 ilk tercih, sabit ve lig referanslarının gerisine düşmeme ve market genelinde iki referansa da pozitif net katkı koşulu vardır. İstatistiksel anlamlılık veya gelecek başarı garantisi vermez.

### 2 · Beraberlik

Takım ve saha bazında son 24 ve 16 karşılaşmada devre beraberliği, golsüz devre, 0-0, 1-1, tek farklı sonuç, devre üstünlüğünü kaybetme, geriden gelme, hücum ve güç dengesi özellikleri kullanılır. Skor dağılımı, lojistik regresyon ve gradyan artırmalı karar ağaçları birlikte değerlendirilir. Karışım yalnızca bağımsız kontrol döneminde log loss düşer ve Brier kötüleşmezse kabul edilir.

X eşiği en az 60 sinyalle, en az %20 yakalama ve taban oranın iki puan üzerinde isabet koşuluyla F0,5 üzerinden seçilir. Son kontrol döneminde en az 30 sinyal ve gerçekleşen taban oranın üzerinde isabet aranır. X göstergesiyle maç sonucu ilk tercihinin performansı ayrı raporlanır.

### 3 · İY/MS

Dokuz sınıfta temel model, ilk yarı durumuna bağlı ikinci yarı gol modeli, her olası maç sonucu için ilk yarı dağılımını hesaplayan ters koşullu model ve doğrudan dokuz sınıflı lojistik regresyon karşılaştırılır. Ters koşullu model tahmin sırasında olası üç maç sonucu üzerinden ortalama alır. Gerçek maç sonucu veya devre skoru maç öncesinde kullanılmaz.

İY/MS olasılıkları maç sonucu olasılıklarıyla tutarlı tutulur. Her sınıf için gerçek ve beklenen sayı, tercih, doğru, yakalama ve Brier değeri izlenir. Kalibrasyon karışımı bağımsız kontrolü geçemezse temel devre modeli kullanılır.

## Deney düzeni ve örnek sonuçlar

14 ligde aynı günkü sonuçlar o günün tahmin girdilerine katılmaz. 2022/23 ve 2023/24 sezonlarında 10.756 maç eğitim için kullanıldı. 2024/25 sezonunda sırasıyla 1.947 maç temel ayara, 1.695 maç karışım ve eşik seçimine, 876 maç model kontrolüne ve 744 maç sinyal doğrulamasına ayrıldı. 2025/26 tarihsel testinde 5.227 maç vardır. Önceki sürümlerde aynı sezon incelendiği için yeni canlı sonuçlar ayrıca değerlendirilmelidir.

- Beraberlik sinyali 3.027 karşılaşmada verildi, 867 doğru çıktı. 1.383 beraberliğin %62,69’u yakalandı. İsabet %28,64 oldu. RC8’e göre daha fazla beraberlik yakalanırken yanlış sinyal sayısı 841’den 2.160’a yükseldi. X hâlâ ilk tercih olmadı.
- İY/MS ilk tercihleri 5 sınıfa dağıldı. Tüm maçlarda 1.571 doğru ve %30,06 isabet görüldü. Seçilen 948 maçta 380 doğru elde edildi. İsabet %40,08, kapsam %18,14 oldu. Aynı 948 maçta sabit 1/1 tercihi 242 doğru verdi. Seçim filtresinden yalnızca 1/1 ve 2/2 geçti.
- Beraberlik karışımı kontrolü geçti. İY/MS karışımı geçmedi. RC9 bu nedenle temel İY/MS dağılımını güncellenen maç sonucu olasılıklarıyla uzlaştırdı.
- Bu eğitim verisiyle KG Var/Yok, 1,5 ve 2,5 gol ile 8,5 ve 10,5 korner marketlerinde seçim filtresi PAS kaldı. İlk tercih olasılıkları yine görünür. Bu filtre yalnızca RC9 deneyini etkiler.
- Örnek raporda 23 Aralık 2026 için uygun yeni maç bulunmadığından canlı tablolar boştur. Önceki sürümlerin tahminleri RC9 canlı başarısına dahil edilmez.

## Dosyalar, doğrulama ve geri dönüş

rc9-directions.csv market dağılımlarını, rc9-classes.csv sınıf ayrıntılarını, rc9-rules.csv eşik ve kararları, rc9-picks.csv maç öncesi seçimleri, rc9-paired.csv ortak canlı sonuçları içerir. rc9-status.json tüm deney raporudur. CSV dosyalarında top ilk tercih, relative göreli yön, signal izleme sinyali ve selection filtreli seçim anlamına gelir.

rc9_shadow/ yalnızca başlangıçtan önce RC8 ile eşleşen ilk kayıtları tutar. Kayıt zamanı, kaynak özeti ve sonuç bilgisi denetlenir. Aynı tahmin ikinci kez yazılmaz. Önceki protokoller ayrı sayılır. 19 yeni testi yerelde çalıştırmak için iş akışındaki bağımlılıklar kurulu ortamda depo kökünde `python -m unittest test_rc9` kullanılabilir.

Geri almak için kurulum commit’ini geri alın veya yedek ZIP içindeki iş akışını geri yükleyip yeni-dosyalar.txt listesindeki yeni kodları kaldırın. Tahmin arşivlerini koruyun ve günlük iş akışını yeniden çalıştırın.
