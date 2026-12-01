# Doğrulama

## 1 Aralık 2026 · Windows

- `python -m unittest discover -v` ile 19 birim ve entegrasyon testi geçti.
- Yerel HTTP kontrolü 16 yönetim ekranını, MP4 parça istekleri için 206 yanıtını ve üç yayın ZIP’inin bütünlüğünü doğruladı.
- `python -m pip check` bağımlılık uyuşmazlığı bildirmedi. `pip-audit -r requirements.txt` çözümlenen Python bağımlılıklarında bilinen güvenlik açığı bulmadı. Bu tarama FFmpeg yürütülebilir dosyasını ve Windows kitaplıklarını kapsamıyor.

Testler görev kurtarmayı, tekrar deneme sınırlarını, yinelenen görevleri, bütçe ve belirsiz harcama kayıtlarını, rakip ve strateji onaylarını, kurgu geçmişini, kaynak kayıtlarını, Windows seslendirmesini, video kodlamayı, CSRF ve yerel sunucu doğrulamasını, yayın paketlerini, eksik metrikleri ve deney atamalarını kapsar.

Demo, açıkça etiketlenen örnek araştırma ve onay verileriyle 19,18 saniyelik bir H.264/AAC video, altyazı ve üç platform için ZIP paketi oluşturdu. NVIDIA GeForce RTX 4070 Ti, `h264_nvenc` ile 720 × 1280 videoyu kodladı.

Canlı çağrılar operatör kimlik bilgileri ve izni gerektirir. Sağlayıcı hataları testlerde dış hesap API’lerine istek gönderilmeden sınandı. Tarayıcının adresi doğrulanamadığı için görsel tarayıcı kontrolü durdu. HTTP kontrolleri yerel sunucu ve Flask test istemcisiyle tamamlandı.

## Stüdyo genişletmesi

- `python -m unittest discover -v` ile 28 test geçti.
- Var olan çalışma veritabanı salt okunur açıldı. Şema güncellemesi kopyasında doğrulandı ve asıl dosyanın SHA-256 özeti değişmedi. Eski onay satırlarının taşınmasını doğrulayan ayrı regresyon testi eklendi.
- Yerel Kokoro WAV ve kelime zaman damgası istekleri, 18 yönetim ekranı ve önizleme akışı doğrulandı. Örnek, NVENC ile 14,24 saniyelik ve 12 altyazı bölümlü MP4 üretti.
- RTX 4070 Ti üzerinde çalışan yerel Ollama ve `qwen2.5:1.5b`, denizaltı internet kabloları için üç konuya özgü sahne üretti. Oluşturulan iddia incelemesi editör onayı bekledi.
- Üretim ön ayarı, hareketli MP4, ses miksajı, konu içe aktarma, RAG, Ollama yanıt sözleşmesi ve onaylı Postiz taslağı test edildi. Chatterbox bağlantısı ve Pexels/YouTube/Postiz ağ yanıtları test verileriyle sınandı. Chatterbox Turbo ağırlıkları indirme süresi sınırını aştığından gerçek Chatterbox sentezi doğrulanmadı.
- Mevcut 15 konulu JSON, geçici bir veritabanına içe aktarıldı. Proje dosyası düzenlenmedi ve Git’e eklenmedi.

## Senaryo arşivi entegrasyonu

- 15 kaynak video yerel SQLite veritabanına alındı. İkinci içe aktarma 0 yeni kayıt oluşturdu. Kaynak JSON dosyası ve mevcut operasyonel kayıtlar korundu.
- `AGENCY_TEST_KOKORO=yes` ile `python -m unittest discover -v` çalıştırıldığında 33 test geçti. Gerçek Kokoro testi kaynak senaryoyu, 1080 × 1920 videoyu, yerel onay kapılarını ve üretilen maliyet, onay ve test metriklerinin dışa aktarılmasını doğruladı.
- Testler yinelenen kimlikleri, eski sürümlerin yeniden alınmasını, sürüm geçmişinin yeni bir veritabanına aktarılmasını, önceden doldurulan formları ve yerel medya eşleştirmesini de kapsar. Test yayın kaydı izole veritabanına yazıldı. Dış yayın yapılmadı.
