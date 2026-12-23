# Günlük Futbol Analizi · RC10

RC9 üzerine kurulan P0, P1 ve P2 paketi. Package3 aktif kalır. RC10 tahminleri ayrı arşivlenir. Üretim modelini değiştiren otomatik geçiş yoktur. Denenen RC9 sürümü dc520e1a1732beefd941ce1cc641ee0ecf73d5ef.

## Kurulum

1. ZIP’i deponun dışına çıkarın. Örnek panel için ornek/rc10.html dosyasını açın. CSV ve JSON dosyalarını aynı klasörde tutun.
2. Güncel RC9 deposunun bir kopyasını alın. Kurulum dosyasının bulunduğu dizinde Python 3.12 ile çalıştırın. ../tahminler kısmına kendi depo yolunuzu yazın. Windows’ta python yerine py -3.12 kullanılabilir.

```sh
python kur.py ../tahminler --kontrol
python kur.py ../tahminler
```

3. Kurucu uyumluluk ve dosya özetlerini kontrol eder. Yerel değişiklik saptarsa durur. Deponun üst dizininde rc10-yedek-…zip oluşturur. Depodaki altı değişikliği kontrol edip GitHub’a birlikte gönderin. Kurucu gönderim yapmaz.
4. Elle yüklemeyi tercih ederseniz yalnızca **dosyalar/** içeriğini aynı yollarla depo köküne kopyalayın. Beş Python dosyası ile gizli **.github/workflows/main.yml** birlikte gereklidir. Özel iş akışınız varsa farkları önce inceleyin. ZIP’in tamamını, kurucuyu veya örnek raporu depo içine koymayın.
5. GitHub → Actions → Gunluk futbol analizi → Run workflow. Mevcut çalışma saatleri ve bağımlılıklar korunur. API anahtarı eklenmez.
6. RC10 adımında 22 testin geçtiğini ve v40-rc10-p0-p1-p2 çıktısını doğrulayın. Ana sayfadaki RC10 bağlantısından docs/rc10.html dosyasına ulaşılır. Maç yoksa rapor yine üretilir. RC10 hata verirse ana raporun kayıt adımı korunur ve iş akışı sonunda hata bildirilir.

## Geliştirmeler

### P0

1. Bağımsız 1-X-2 lojistik sınıflandırıcısı ve skor dağılımı birlikte sınanır.
2. Beraberlik için iki olasılık eşiği uygulanır. Ayrı doğrulamada en az 30 sinyal, RC9 ve doğal beraberlik oranından yüksek isabet ve RC9 sinyal ürettiğinde daha az yanlış aranır.
3. Lig özelindeki X eşikleri, 150 maç ağırlıklı genel eşikle dengelenir. Yeni ligde genel eşik kullanılır.
4. Mevcut Dixon–Coles işlevi yeni girdilerle yeniden eğitilir. 0-0, 0-1, 1-0, 1-1 kütleleri düzeltilir.
5. Olası üç ilk yarı durumu üzerinden ikinci yarı golleri ve maç sonucu geçişleri hesaplanır.
6. Devreyi berabere tamamlayan eğitim maçları X/1, X/X ve X/2 uzmanını eğitir. Tahminde gerçek devre sonucu kullanılamaz.
7. İY/MS tablosunun sütun toplamları maç sonu olasılıklarına uymalıdır. 0,00000001 üzerindeki fark yeni kaydı durdurur. Geçmiş arşivler değiştirilmez.
8. Sabit ve lig bazlı tercihlerle aynı maçlarda karşılaştırma yapılır. Doğrulamada tek sonuç üreten seçimler PAS kalır. Yön kotası yoktur.

### P1

9. Lig ve takım düzeyinde olasılık hataları az örnek olduğunda sıfıra yaklaştırılır.
10. Son 5, 10 ve 20 maçın ağırlıkları takım geçmişinin uzunluğuna göre değişir. Aynı takvim gününün maçları birbirini etkilemez.
11. Maç kayıtlarında ilk ve ikinci yarı için ayrı beklenen gol sayıları saklanır. Bunlar şut konumu verisinden türetilmiş xG değerleri değildir.
12. Güven etiketi seçimin lig sıklığına göre olasılık farkını ifade eder. 15 puan ve üzeri yüksek, 8–15 puan orta, daha düşükse sınırlı olarak gösterilir. Etiket başarı garantisi vermez.
13. rc10_inputs/ altında tarihle ilişkilendirilmiş dosya özetleri, model girdileri ve sıkıştırılmış sezon kopyaları saklanır. Değişmeyen içerik tekrar yazılmaz. GitHub iş akışı bunları depoya kaydeder. Depo herkese açıksa bu veriler de görünür. Eski sürümlerde eksik olan kopyalar geriye dönük oluşturulmaz.
14. Maç başlamadan önce RC8, RC9 ve Package3 ile eşleşen ilk RC10 kaydı rc10_shadow/ altında korunur. Sonuç geldikten sonra dört model aynı maçlarda ölçülür.

### P2

15. 9 × 9 İY/MS hata matrisinde satır gerçekleşen sonuç, sütun ilk tercihtir.
16. Beraberlik isabet ve yakalama grafikleri adayı ve onaylı sinyali ayırır.
17. Dokuz marketin baskın yönü, payı, sabit ve lig farkı gösterilir. Sınıf dağılımları CSV’de yer alır.
18. En az 8 ISO haftasında eşleşmiş log loss farkları haftalar halinde 2.000 kez yeniden örneklenir. İkinci hesap ham olasılıklardan ve aynı rastgele tohumdan başlayarak sonuçları denetler. Aralıklar tek tek karşılaştırmalar içindir.
19. Haftalık tabloda dört modelin ortak sonuçları, isabeti ve kaybı gösterilir. CSV tüm marketleri içerir.
20. İnceleme için belirlenen ihtiyatlı eşikler her iki ana markette en az 500 ortak maç, 12 hafta, doğrulama kabulü, tam kayıt ve her üç rakibe karşı pozitif %95 alt sınırdır. Koşullar sağlandığında yalnızca inceleme işareti oluşur. Model kendiliğinden değişmez.

## Sonuçları yorumlama

2022/23 ve 2023/24 sezonlarında 10.756 maçla eğitim yapıldı. 2024/25 döneminde sırasıyla 1.947, 1.695, 876 ve 744 maç model ayarı, karışım ve eşik seçimi, model kontrolü ve sinyal doğrulaması için ayrıldı. 2025/26 sezonundaki 5.227 maç önceki sürümlerde de incelendi. Sonuçlar yeni canlı maçlarla doğrulanmalıdır.

| Ölçüm | RC9 | RC10 |
|---|---:|---:|
| 1-X-2 ilk tercih | 2.590 | 2.589 |
| İY/MS ilk tercih | 1.571 | 1.564 |
| İY/MS filtreli isabet | 380 / 948 | 390 / 968 |
| Beraberlik aday sinyalinde doğru | 867 / 3.027 | 529 / 1.788 |
| Beraberlik aday sinyalinde yanlış | 2.160 | 1.259 |
| Beraberlik yakalama | %62,69 | %38,25 |

RC10 maç sonucu adayı model kontrolünü geçti. Yeni İY/MS karışımı geçemedi. RC9’un devre dağılımı RC10 maç sonucu olasılıklarına uyarlandı. Yeni X sinyali doğrulamada %23,85 isabet ile RC9’un %25,71 oranının altında kaldı. Bu yüzden aday yalnızca izlenir. İlk tercih olarak X yalnızca iki maçta öne çıktı. Filtrelenmiş İY/MS tercihleri iki sınıfta kaldı. RC10’un üstünlüğü doğrulanmadı.

Örnek 23 Aralık 2026 raporunda canlı RC10 sonucu yoktur. Maçlı prova verisi örneğe katılmadı. Geçmişteki 139 karşılaşmaya ilişkin eski tutarlılık uyarısı bu paketle silinmez.

## Geri dönüş

Kurulum commit’ini geri alın veya yedek ZIP içindeki iş akışını geri yükleyip yeni-dosyalar.txt listesindeki yeni kod dosyalarını kaldırın. Tahmin arşivlerini ve veri kopyalarını koruyun. Günlük iş akışını tekrar çalıştırın. Daha önce üretilen docs/rc10* dosyaları varsa arşiv raporu olarak kalabilir.
