# AI Video Stüdyosu

Tek kullanıcılı yerel stüdyo, elle yazılan veya JSON ile içe aktarılan senaryolardan video üretir. Dört sayfa Video Oluştur, Medya Kütüphanesi, Videolarım ve Ayarlar’dır.

## Kod ve veri

- `agency/studio_web.py` Türkçe Flask arayüzünü sunar. Sahnelere medya atanır, süreleri anlatım belirler. Açık ve koyu temaları, kayıtlı tercihleri ve üretim ön ayarlarını koru.
- `agency/engine.py`, sabitlenmiş MIT lisanslı MoneyPrinterTurbo Git alt modülünün anlatım, stok, kadraj, hareket, geçiş, altyazı, miks ve kodlama bileşenlerini kullanır. Sahne sınırları gerçek ses örneklerinden hesaplanır.
- SQLite ana veri kaynağıdır. Şema değişiklikleri eklemeli ve tekrar çalıştırılabilir olmalı. Önceki projeleri, proje sürümlerini, medya kayıtlarını ve üretim dosyalarını koru.
- Medya ve veritabanını Git dışında tut. Bitmiş MP4 ve altyazı `data/output/` altında kalıcıdır. Medyanın kaynağını ve lisansını kaydet.
- Kokoro ve Chatterbox yerel anlatım servisleridir. Stok kaynağı olarak Pexels ve Pixabay anahtarları isteğe bağlıdır. Üretim yalnızca kullanıcı senaryosunu kullanır. Ücretli çağrı veya harici yayın yapma.
- Projeleri bireysel ve toplu kuyruğa al. Zaman çizelgesi editörü, onay formu ve organizasyon yönetimi ekleme.

## Doğrulama

`python -m unittest discover -s tests -v` komutunu çalıştır. Üretim entegrasyonu değiştiğinde Kokoro ile en az bir gerçek MP4 üret. Sahne sınırlarını, altyazı zamanlamasını, FFmpeg çözümlemesini, kütüphaneden oynatma ve indirme uçlarını ve GPU kodlama sonucunu doğrula.
