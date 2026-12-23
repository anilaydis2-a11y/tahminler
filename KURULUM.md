# Günlük Futbol Analizi · RC11

RC10 üzerine kurulan P0, P1 ve P2 paketi. Package3 üretimde kalır. RC11 ayrı kayıt tutar ve otomatik geçiş yapmaz. Denenen RC10 sürümü d7739c3f87eacf9703cbb28125bca67ea5311d5d.

## Kurulum ve ilk çalıştırma

1. ZIP’i deponun dışında bir klasöre çıkarın. Örnek panel için ornek/rc11.html dosyasını açın. Yanındaki CSV ve JSON dosyalarını aynı klasörde bırakın.
2. Güncel RC10 deposunun yerel kopyasını hazırlayın. Kurucunun bulunduğu dizinde Python 3.12 ile aşağıdaki komutları çalıştırın. ../tahminler yerine depo yolunuzu belirtin. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu bağımlı dosyaları ve SHA-256 özetlerini kontrol eder. Çakışma halinde durur. Deponun üst klasöründe rc11-yedek-…zip oluşturur. Beş Python dosyasını ve .github/workflows/main.yml değişikliğini inceleyip birlikte GitHub’a gönderin. Kurucu gönderim yapmaz.
4. Elle kurulum için yalnızca **dosyalar/** içeriğini aynı yollarla depo köküne aktarın. Gizli **.github/workflows/main.yml** dahildir. Yerel düzenlemeleriniz varsa iş akışı farklarını kontrol edin. Kurucuyu, manifestleri veya örnek dosyaları yüklemeyin.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow. Yeni bağımlılık veya API anahtarı gerekmez. Model eğitimleri çalışma süresini artırır. RC11 adımında 26 test ve v40-rc11-p0-p1-p2 çıktısını kontrol edin. Ana sayfada RC11 ortak maç analizi bağlantısı görünür.
6. Maç yoksa canlı tablolar boş kalır. Kaydı doğrulanmış RC10 maçları başlamadan önce rc11_shadow/ altına bir kez yazılır. Önceki kayıt, model protokolü ve RC10 veri kopyası denetlenir. Güncel bir kaynak doğrulanamazsa deney hata verir, önceki ana raporun kaydedilmesi için iş akışı devam eder. Hata günlüğü son adımda bildirilir.

**Geri alma** için kurulum commit’ini geri alın veya yedek ZIP’teki iş akışını geri yükleyip yeni-dosyalar.txt listesindeki yeni kod dosyalarını kaldırın. Tahmin arşivlerini ve veri kopyalarını koruyun. İş akışını yeniden çalıştırın.

## Panelde karşılaştırmalar

- **Ortak** listede üç sürümün de seçtiği karşılaşmalar bulunur. Aynı maçta hangi tahminin değiştiğini görmek için değişim tablosuna bakın.
- **Eşit sayı** listesinde her sürümün kendi filtresinden geçen seçimler olasılıklarına göre sıralanır. En küçük liste tüm sürümlere ortak sayı sınırı verir. Karşılaşmalar farklı olabilir. Bu geriye dönük değerlendirme canlı bir kota oluşturmaz.
- **RC11 listesi** tablosunda her sürümün ilk tercihi yalnızca RC11’in seçtiği karşılaşmalarda ölçülür.
- **Kapsam ve isabet** grafiği, filtre uygulanmadan olasılığa göre sıralanan tüm maçlardan oluşturulur. Oranlar %10, %20, %30, %50, %75 ve %100’dür. Eşit puanlarda girdi sırası korunur.
- **İlk tercih** en yüksek olasılıklı sonuçtur. Seçim eşiği geçilmezse PAS gösterilir. Beraberlik sinyali ayrı bir izleme ölçüsüdür. Güvenilirlik puanı başarı garantisi vermez.

## 24 geliştirme

### P0 · Model ve kararlar

1. Genel 1-X-2 modeliyle lig modelleri kısmi havuzlama yoluyla birleştirilir. Az verili ligler genel modele daha fazla ağırlık verir.
2. Beraberlik için önce bağımsız lojistik sınıflandırıcı, ardından ayrı zaman diliminde eğitilen ikinci sınıflandırıcı kullanılır. İkinci aşama skor dağılımı ve güç dengesini hesaba katar.
3. Hücum ve savunma gücü geçmiş maçlardan güncellenir. Geçmiş gözlemlerin ağırlığı her 90 günde yarılanır.
4. Çift değişkenli Poisson modeli ortak gol bileşenini tahmin eder. Ev ve deplasman hızları maçtan maça değişir.
5. İlk yarı 1-X-2 sınıflandırıcısı ayrı eğitilir.
6. İlk yarı durumundan maç sonuna bir adımlı Markov geçiş matrisi hesaplanır. Üç durum maç öncesinde olasılıklarıyla ağırlıklandırılır.
7. Devre beraberliği görülen eğitim maçlarıyla X/1, X/X ve X/2 için üç ayrı ikili model eğitilir. Gerçek devre skoru tahmin girdisi olarak kullanılmaz.
8. Dokuz marketin karışım ağırlığı ayrı belirlenir. Doğrulamada log loss düşmeli, Brier kötüleşmemelidir. İY/MS, maç sonucu olasılıklarına uyarlanır. Gol ve korner çizgilerinin sırası korunur.
9. Aynı maçlarda değişen tahminler, kazanılan ve kaybedilen doğrular ve net fark ayrı hesaplanır.
10. Seçim için ayar ve doğrulamada en az 30 gözlem, sabit ve lig referanslarının iyisine karşı en az iki ek doğru ve en az bir puan isabet katkısı aranır. Tek yön yoğunluğu %95’e ulaşırsa seçim engellenir. Yön kotası uygulanmaz.

### P1 · Girdiler ve zaman kontrolleri

11. Geçmiş şut hacmi, isabetli şut oranı ve gol/şut oranı kullanılır. Bunlar konum tabanlı xG verisi değildir.
12. Önceki maçtan beri geçen gün ve son 14 gündeki maç sayısı izlenir. Yalnızca veri kümesindeki karşılaşmalar sayılır. Dinlenme süresi 30 günde sınırlandırılır.
13. Ev ve deplasman profilleri takım ortalamasına doğru dengelenir.
14. Devre üstünlüğünü koruma ve geriden en az beraberliğe gelme sıklıkları eklenir.
15. Devre beraberliği eğilimi ve iki takımın ortak profili kullanılır.
16. İki takımın korner hızları ayrı tahmin edilir. Negatif binom dağılımları birleştirilir. Dağılımın ek saçılma parametreleri ev ve deplasman için ayrı tahmin edilir.
17. Gol ve korner çizgileri dahil her market için seçim eşiği ayrı aranır. Olasılık modelinin kabulü seçim yapılmasını zorunlu kılmaz.
18. Kayan pencerelerde ham aday 2023/24, 2024/25 ve 2025/26 sezonları öncesinde ayrı eğitilir. İlk pencerede bir, diğerlerinde iki önceki sezon kullanılır. Önceki verilerin son yaklaşık %18’i ikinci aşama ayarına ayrılır. Gün içi sonuçlar aynı günün girdilerine katılmaz.

### P2 · İzleme

19. Eşit sayı ve eşit sayıda beraberlik olasılığı sıralamaları raporlanır.
20. RC9, RC10 ve RC11 ortak maç karşılaştırmaları sezon ve canlı kayıtlar için ayrı tutulur.
21. İsabet ve kapsam eğrileri çevrimdışı çalışır.
22. Lig ve market puanı 100 × (1 − kalibrasyon hatası) × n / (n + 50) olarak hesaplanır. Kalibrasyon hatası en yüksek olasılığın on sabit aralıktaki ağırlıklı mutlak hata ortalamasıdır. 50’den az maç CSV’de işaretlenir.
23. Genel ve lig modeli, ortak gollü model, X düzeltmesi öncesi, Markov ve uzmanlı geçişler ile son karışım ayrı ölçülür. Küçük log loss ve Brier daha iyidir. Bileşen karşılaştırmaları nedensel etki kanıtı sağlamaz.
24. Eski arşiv uyarıları ve RC11’in kendi izleme uyarıları ayrı bölümlerde yer alır. Eski kayıtlar değiştirilmez.

## Test sonuçları ve sınırlar

2025/26 döneminin 5.227 maçı üzerinde RC10 yeniden hesaplanmış, önceki sürümlerin seçim ve isabet sayıları raporlarla eşleştirilmiştir. İlk iki sezon eğitim, 2024/25 dönemi ikinci aşama, karışım, kontrol ve sinyal doğrulaması için kullanılmıştır. Bu sezon testi önceki sürümler için de incelendiğinden yeni canlı sonuçların ayrıca takip edilmesi gerekir.

| Ölçüm | RC9 | RC10 | RC11 |
|---|---:|---:|---:|
| Maç sonucu, tüm maçlarda doğru | 2.590 | 2.589 | 2.587 |
| İY/MS, tüm maçlarda doğru | 1.571 | 1.564 | 1.574 |
| Maç sonucu, ortak 2.398 maç | 1.402 | 1.402 | 1.402 |
| İY/MS, ortak 855 maç | 355 | 355 | 355 |
| Maç sonucu, eşit 2.638 seçim | 1.511 | 1.514 | 1.537 |
| İY/MS, eşit 948 seçim | 380 | 383 | 436 |

RC11’in kendi tam seçim listelerinde 4.025 maç sonucu tahmininin 2.142’si (%53,22), 3.869 İY/MS tahmininin 1.274’ü (%32,93) doğru çıktı. Yüksek olasılıklı alt kümeler tüm kullanıma genellenemez. X sinyali 2.938 maçta 833 beraberlik yakaladı. İsabet %28,35, yakalama %60,23. En yüksek olasılık olarak X yalnızca iki maçta görüldü.

İY/MS yeni geçiş modelinin karışım ağırlığı sıfır kaldı. Devre dağılımında RC10 esas alındı. Yeni maç sonucu olasılıklarıyla uyarlama yapıldı. 3,5 gol adayı da kabul edilmedi. 44 haftalık yeniden örneklemede iki ana markette RC10’a göre kayıp kazancı için %95 aralığı sıfırı içeriyor. Üstünlük doğrulanmadı.

23 Aralık 2026 örneğinde canlı RC11 sonucu yoktur. Bir maçlık teknik prova örnek rapora katılmadı. rc11-status.json tüm ölçümleri, rc11.html paneli, CSV dosyaları da panelin altındaki ayrıntıları içerir.
