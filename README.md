# Kişisel haftalık olasılık sayfası

Seçtiğin liglerin geçmiş maçlarını (yarı ve maç sonu skorlarıyla) çeker, bu hafta oynanacak maçlar için
İY/MS, maç sonucu, ilk yarı, alt/üst 2,5 ve karşılıklı gol olasılıklarını hesaplar ve telefonda açılan tek bir HTML sayfası üretir.

## Önemli dürüstlük notu
Model basit bir istatistik modeli. Sayfadaki **rozet** her lig için "geriye dönük test" sonucudur: model, her maçı yalnızca
o maçtan önceki verilerle tahmin edip lig ortalaması taban çizgisiyle kıyaslanır. "Zayıf sinyal" yazıyorsa o ligde model
lig ortalamasını geçemiyor demektir. Kendi Serie B verinde de böyleydi (takım başına 12 maç çok az).
Bahis kararı için garanti değildir.

## Hızlı deneme (anahtarsız)
    python main.py          # docs/index.html üretir (Python 3.9+, ek paket gerekmez)
Varsayılan kaynak football-data.co.uk CSV'leri (anahtar gerekmez; Serie B = I2, Süper Lig = T1). Bu adresleri
bu geliştirme ortamında canlı deneyemedim; ilk çalıştırmada hata olursa sayfada ligin altında hata mesajı görünür.

## Ligleri değiştirme: config.json
| provider | gerekenler | not |
|---|---|---|
| footballdata-couk | code, season ("2627") | anahtarsız; kod listesi football-data.co.uk |
| football-data.org | code (PL, SA...), env FOOTBALL_DATA_KEY | ücretsiz: 12 yarışma, 10 istek/dk; ikinci ligler genelde yok |
| api-football | league_id, season, env API_FOOTBALL_KEY | ücretsiz: günde 100 istek |

`markets`: htft, ms, ht, ou25, btts. Hangilerini istersen listede bırak.

## Telefondan açma (GitHub Pages)
1. Özel bir GitHub deposu aç, bu klasörü yükle.
2. Settings → Pages → Branch: main, klasör: /docs. (Ücretsiz hesapta Pages sayfası herkese açık adrestedir; adresi paylaşma.)
3. API kullanacaksan Settings → Secrets → Actions altına anahtarı ekle.
4. Actions sekmesinden "Haftalik rapor"u bir kez elle çalıştır. Sonra her Perşembe-Cumartesi otomatik güncellenir.
5. Sayfa adresini telefonda "Ana ekrana ekle" ile kısayol yap.

## Dosyalar
model.py (Poisson modeli), backtest.py (test + rozet), providers.py (veri), report.py (sayfa), main.py, tests/synth_test.py.
Test: `python tests/synth_test.py`
