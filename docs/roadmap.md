# Geliştirme yol haritası

1. **Temel altyapı.** Git, SQLite, yapılandırma, görev kiraları ve maliyet kayıtları. Kabul ölçütleri kurtarma, tekrar deneme, mükerrer görevleri önleme, acil durdurma ve bütçe testleridir.
2. **Araştırma ve strateji.** Rakipler, kaynaklı gözlemler, hedef kitle önerileri ve sürümlü editoryal kararlar. Kabul ölçütleri onay ve kaynak kayıtlarının doğrulanmasıdır.
3. **Video üretimi.** İngilizce senaryo, iddia incelemesi, anlatım, altyazı, lisanslı görseller ve revizyon. Kabul ölçütleri oynatılabilir MP4 ve kurgu değişince onayın geçersiz olmasıdır.
4. **Yönetim arayüzü.** Editoryal, operasyonel ve bütçe ekranları. Kabul ölçütleri yerel HTTP ve kullanıcı arayüzü kontrolleridir.
5. **Yayın ve analiz.** Platform paketleri, planlama, yorum onayları, metrikler ve raporlar. Kabul ölçütleri güvenli tekrar, eski onay ve bağlı olmayan sağlayıcı testleridir.
6. **İyileştirme.** Geri bildirim, kontrollü deneyler, maliyet ve strateji önerileri. Kabul ölçütleri kalıcı deney ataması, karşılaştırma ve strateji onayıdır.
7. **Doğrulama.** Yerel örnek çalıştırma, işleyiş ve bütçe testleri, kurulum rehberi ve dış entegrasyonların durumu.

## Stüdyo genişletmesi

1. Beş referansı ayrı dizinde klonla ve lisansları incele. Kokoro’yu gerçek WAV ve zaman damgalarıyla doğrula.
2. Eklemeli SQLite şemasıyla kurulum, marka ön ayarı ve konu kuyruğunu ekle. Eski onay kayıtlarını taşıma testinde karşılaştır.
3. Normal senaryoları yerel LLM ve izinli kaynak aramasıyla üret. Düzenlenebilir planlar, ses önizleme, lisanslı müzik, hareketli görüntü ve geçişleri test et.
4. Onaylı güncel videodan Postiz taslak aktarımını test et. Canlı Postiz ve kota/scope doğrulamaları yetkili hesap veya API anahtarıyla yapılır.
5. İzinli veri toplama kapsamını ve çok modlu modeli veri kalitesiyle birlikte genişlet. Gerçek yayın ayrı yetkilendirme gerektirir.

## Senaryo arşivi ve SQLite eşitleme

1. Sürüm 1.0 JSON belgesini doğrula ve işlemsel olarak içe aktar. Yinelenen ve eski kaynak sürümlerini tekrar oluşturma.
2. Kurulum ve video taslağı formlarını SQLite verisiyle doldur. Her yeni taslak sürümünü ekle ve üretim projesini başladığı sürüme bağla.
3. Kaynak sürümlerini taşınabilir JSON olarak, canlı kurgu, maliyet, onay ve performansı da SQLite anlık görüntüsü olarak dışa aktar.
4. Gerçek Kokoro ile İngilizce senaryodan 1080 × 1920 video üret. İçe aktarılan durumların editör onayı, bütçe, yayın veya ölçüm kaydı oluşturmadığını test et.
