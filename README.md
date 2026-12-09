# Günlük Futbol Analiz Sistemi

Bu proje, desteklenen liglerdeki yaklaşan karşılaşmaları geçmiş takım performanslarıyla değerlendirir ve her gün sıralama puanı en yüksek **3 maçı** HTML raporunda gösterir.

## Tahmin pazarları

- **1X2:** Ev sahibi / beraberlik / deplasman
- **OU:** 1.5, 2.5 ve 3.5 toplam gol üst olasılıkları (alt olasılığı tamamlayıcıdır)
- **BTTS:** Karşılıklı gol var / yok
- **HTFT:** İlk yarı ve maç sonu 9 kombinasyon
- **AH:** Ev sahibi -0.5 / deplasman +0.5
- **CORNER:** 8.5, 9.5 ve 10.5 toplam korner çizgileri

Korner pazarı yalnızca geçmiş maçlarda yeterli `HC` ve `AC` verisi olduğunda gösterilir. Veri yoksa sistem bu pazarı tahmin etmiş gibi davranmaz.

## Lig kapsamı

`config.json`, football-data.co.uk veri kaynağında bu proje için tanımlanmış 12 ligi kapsar: Almanya 2. Bundesliga; İngiltere Premier League, Championship, League One ve League Two; Fransa Ligue 2; İtalya Serie B; İskoçya Premiership, Championship, League One ve League Two; İspanya Segunda División.

**“Tüm ligler” sınırı:** Bu, dünyadaki bütün ligler anlamına gelmez. Mevcut veri sağlayıcısının dosya ve fikstür kapsamıyla sınırlıdır. Başka ülkeleri eklemek için ayrı veri sağlayıcı/erişim anahtarı ve takım eşleştirme çalışması gerekir.

## Model yaklaşımı

`markets.py`, geçmiş maçlardan ev sahibi ve deplasman gol üretimi/yeme ortalamalarını çıkarır, küçük örneklemleri lig ortalamasına doğru yumuşatır ve Poisson dağılımıyla olasılık üretir. İlk yarı gol beklentisi toplam gol beklentisinin %43'ü olarak varsayılır. Korner tahmini, aynı saha rolündeki geçmiş `HC` / `AC` ortalamalarına dayanır.

Bahis oranları tahmin üretmek için zorunlu değildir. Modelin sıralama puanı, farklı pazarların en olası sonuçlarını ve mevcut geçmiş maç örneklemini bir araya getiren bir sıralama ölçüsüdür; kalibre edilmiş kazanma olasılığı veya beklenen getiri değildir. Bu sürümde yeni pazarlar için geriye dönük doğrulama henüz tamamlanmış değildir; sonuçları deneysel kabul edin.

## Yerel çalıştırma

Python 3.9 veya üzeri yeterlidir; harici Python paketi gerekmez.

```bash
python main.py
```

Verileri football-data.co.uk kaynağından güncellemek ve ardından rapor üretmek için:

```bash
python main.py --download
```

Rapor: `docs/index.html`

## Günlük otomasyon

`.github/workflows/main.yml` her gün 07:00 UTC'de (Türkiye saatiyle 10:00) çalışır. Fikstür ve geçmiş CSV verilerini indirir, raporu üretir ve değişiklikleri depoya gönderir. GitHub Actions sekmesinden `workflow_dispatch` ile elle de çalıştırılabilir.

## GitHub Pages kurulumu

1. Depoda **Settings → Pages** bölümünü açın.
2. Build and deployment altında **Deploy from a branch** seçin.
3. Branch `main`, klasör `/docs` olarak ayarlayın.
4. Actions sekmesinden **Günlük futbol analizi** iş akışını bir kez elle çalıştırın.

## Dosyalar

- `main.py`: Veri indirme, ligleri tarama, günlük üç maçı seçme
- `markets.py`: Geçmiş veri okuma ve altı pazarın olasılık motoru
- `report.py`: Mobil uyumlu HTML raporu
- `config.json`: Ligler, pazarlar ve günlük maç sayısı
- `data/`: Geçmiş sezon CSV dosyaları ve fikstür
- `.github/workflows/`: Günlük rapor ve manuel veri indirme otomasyonu

## Sınırlamalar

- Fikstür ve geçmiş veri sağlayıcının yayınladığı liglerle sınırlıdır.
- Bazı liglerde veya maçlarda yeterli geçmiş veri bulunmayabilir.
- Korner verisi her lig/sezonda mevcut değildir.
- Kadro, sakatlık, ceza, hava durumu ve maç önü haberleri bu sürümde modele dahil değildir.
- Tahminler kesin sonuç vermez; finansal/bahis kararı için tek başına kullanılmamalıdır.
