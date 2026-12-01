# Stüdyo JSON arşivi

`hidden_technology_video_backlog.json`, 15 İngilizce video taslağı içeren sürüm 1.0 belgesidir. SQLite ana veri kaynağıdır. Uygulama dosyayı izleyip kendiliğinden değiştirmez. Yeni JSON çıktısı her indirmede SQLite’tan üretilir.

## İçe aktarma biçimi

- Zorunlu üst alanlar `schema_version`, `purpose`, `brand`, `defaults` ve `videos` alanlarıdır. UTF-8, en çok 4 MB ve belge başına en çok 500 video desteklenir.
- Her video kalıcı bir `id`, konu, açılış, kategori, İngilizce dil kodu, hedef süre, iki ila beş sahne, araştırma ipuçları, yayın ve üretim ayarları taşır. Her sahne senaryo, altyazı, görsel tarifi, arama terimi, isteğe bağlı medya kimliği ve iddia listesi içerir.
- İsteğe bağlı `assets` listesinde `id`, `kind`, `sha256`, `source` ve `license` bulunur. `visual_id`, `audio_id` ve `music_asset_id` bu bildirimlere bağlanır. Üretim için eşleşen dosya stüdyoya aynı tür, dosya özeti, kaynak ve lisansla yüklenmiş olmalıdır.
- İsteğe bağlı `history`, belgede yer alan bir video kimliğine ait önceki taslakları sıralar. Yeni bir veritabanına aktarım bu taslak sürümlerini de korur. Mevcut bir kaydın yerel geçmişi yeniden sıralanmaz.

Aynı kimliğe ait aynı içerik bir daha eklenmez. Aynı kimliğe ait yeni içerik yeni sürüm oluşturur. İçe aktarma sırasında eski bir sürüm tekrar görülürse daha yeni yerel sürüm etkin kalır. Aynı konuyu farklı kimliklerle ekleme girişimi reddedilir.

## Kurgu ve onaylar

Bir video üretime alındığında kaynak sürümü projeye bağlanır. İçe aktarılan senaryo doğrudan kullanılır. Üretim, seçilen ön ayarı, onaylı anlatıcı ve hızı, 9:16 çözünürlüğü ve 30 FPS’yi kullanır. Varsayılan görsel ön ayar Hızlı anlatım’dır. Hedef süre bir editoryal hedeftir. Çıktı süresini seslendirme belirler. Serbest metin olarak verilen müzik isteği arşivlenir. Müzik kullanmak için lisanslı yerel bir dosya seç veya belgeye `music_asset_id` ekle.

Kaynak JSON’daki eski dosya yolları açılmaz. Dosyadaki onay, yayın, maliyet ve performans alanları kaynak verisi olarak saklanır. Marka ve strateji onayı, iddia incelemesi, son video onayı ve gerçek yayın izinleri mevcut iş akışından geçer.

## Dışa aktarma

- Taşınabilir çıktıda `videos` en yeni düzenlenebilir taslakları, `history` önceki kaynak sürümlerini, `assets` ise dosya bildirimlerini içerir.
- Tam çıktının `sqlite` bölümü bağlı projeleri, gerçek kurgu sürümlerini, onay geçmişini, maliyetleri, yayınları, performans ölçümlerini ve ilgili medya kayıtlarını içerir. Yeni bir içe aktarma bu çalışma kayıtlarını yeniden etkinleştirmez. Çıktı medya dosyalarının baytlarını içermez.
