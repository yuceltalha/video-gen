# AI Video Stüdyosu

Bu proje Türkçe arayüzlü, tek kullanıcılı bir yerel video stüdyosudur. Kullanıcı konu veya JSON seçer, senaryoyu oluşturur veya düzenler, anlatıcı ve video ayarlarını belirler, ardından bir veya daha fazla MP4 üretir.

## Kod ve veri

- Flask arayüzü `agency/studio_web.py` içinde. Sayfalar Ana Sayfa, Video Oluştur, Konu Listesi, Video Kütüphanesi ve Ayarlar.
- `agency/engine.py`, sabitlenmiş MIT lisanslı MoneyPrinterTurbo Git alt modülünün üretim akışını kullanır. LLM, stok medya, anlatım, altyazı, müzik veya birleştirme için ikinci bir üretim motoru ekleme.
- SQLite ana veri kaynağıdır. `studio_*` tabloları mevcut veritabanına eklenir. Eski tablolar, sürümler ve üretim dosyaları korunur. Şema geçişi tekrar çalıştırılabilir olmalı.
- Medya ve veritabanını Git dışında tut. `data/output/` bitmiş dosyaları içerir. Medya kaynaklarını ve lisans bilgilerini kayıtlarla birlikte sakla.
- Üretim sırası ve hata bilgileri yereldir. İsteğe bağlı kaynak ve maliyet kayıtlarını koru. Onay, yayınlama ve kurumsal yönetim adımları ekleme.
- Yerel varsayılanlar Kokoro, `am_adam`, Ollama ve `qwen2.5:7b`. Ücretli çağrı veya harici yayın yapma.
- Türkçe arayüz metinleri, iki tema, bireysel ve toplu üretim birlikte çalışmalıdır.

## Doğrulama

`python -m unittest discover -s tests -v` komutunu çalıştır. Üretim entegrasyonu değiştiğinde Kokoro ile bir gerçek MP4 üret. MP4'ün çözülebildiğini, altyazı zamanlamasını ve kütüphanenin oynatma ve indirme uçlarını doğrula. GPU ayarına dokunulduğunda FFmpeg kodlama denemesi yap.
