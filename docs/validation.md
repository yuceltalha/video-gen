# Doğrulama

## 1 Aralık 2026 · Windows

- `python -m unittest discover -v` ile 19 birim ve entegrasyon testi geçti.
- Yerel HTTP kontrolü 16 yönetim ekranını, MP4 parça istekleri için 206 yanıtını ve üç yayın ZIP’inin bütünlüğünü doğruladı.
- `python -m pip check` bağımlılık uyuşmazlığı bildirmedi. `pip-audit -r requirements.txt` çözümlenen Python bağımlılıklarında bilinen güvenlik açığı bulmadı. Bu tarama FFmpeg yürütülebilir dosyasını ve Windows kitaplıklarını kapsamıyor.

Testler görev kurtarmayı, tekrar deneme sınırlarını, yinelenen görevleri, bütçe ve belirsiz harcama kayıtlarını, rakip ve strateji onaylarını, kurgu geçmişini, kaynak kayıtlarını, Windows seslendirmesini, video kodlamayı, CSRF ve yerel sunucu doğrulamasını, yayın paketlerini, eksik metrikleri ve deney atamalarını kapsar.

Demo, açıkça etiketlenen örnek araştırma ve onay verileriyle 19,18 saniyelik bir H.264/AAC video, altyazı ve üç platform için ZIP paketi oluşturdu. NVIDIA GeForce RTX 4070 Ti, `h264_nvenc` ile 720 × 1280 videoyu kodladı.

Canlı çağrılar operatör kimlik bilgileri ve izni gerektirir. Sağlayıcı hataları testlerde dış hesap API’lerine istek gönderilmeden sınandı. Tarayıcının adresi doğrulanamadığı için görsel tarayıcı kontrolü durdu. HTTP kontrolleri yerel sunucu ve Flask test istemcisiyle tamamlandı.
