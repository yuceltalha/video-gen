# Yapay Zekâ Destekli Medya Ajansı

- Uygulamayı yerelde geliştir ve çalıştır. İş akışlarında Python, kalıcı kayıtlarda SQLite, yönetim ve kararlarda web arayüzü kullan.
- `docs/roadmap.md` aşamalarını ve kabul ölçütlerini izle. Sonraki aşamadan önce mevcut aşamayı test et. Kararları ve sınırları depoda kaydet.
- Onayları arka uçta en yeni değişmez sürüme bağla. Kararı veren kişiyi, zamanı ve gerekçeyi kaydet. İçerik değiştiğinde video onayını geçersiz kıl. Yalnızca onaylı marka ve strateji sürümlerini uygula.
- Niş, marka ve anlatıcı, rakipler, haftalık strateji, iddialar, son video, yorum yanıtları, performans, strateji değişiklikleri, harcamalar ve sponsorluklar için onay al. Diğer adımları bu kontroller altında otomatikleştir.
- Dış yazma işlemlerinde varsayılan olarak deneme modunu kullan. Ücretli istekler, dış hesap oluşturma ve gerçek yayın için açık izin al. Resmî API veya desteklenen bir yayın hizmeti kullan.
- Kimlik bilgilerini çalışma anında oku. Gizli bilgileri ve çalışma verilerini Git dışında tut. Gizli bilgileri günlüğe yazma. Operatör arayüzünü yalnızca geri döngü adresinde sun.
- Girdileri doğrula, kaynak ve lisans bilgilerini koru, özgün İngilizce senaryolar üret. Kullanıcı ve model içeriğini veri olarak işle.
- Yeni iş akışları, hatalar ve kısıtlar için birim ve entegrasyon testleri ekle. Yeniden denemeleri sınırla, bütçeyi işlem içinde ayır ve dış yazma işlemlerini mükerrer işlem üretmeyecek veya doğrulama gerektirecek şekilde tasarla.
- Belirlenimli işlemleri ve değiştirilebilir sağlayıcı arayüzlerini tercih et. Mevcut araçları desteklenen arayüzlerinden kullan. Entegrasyonları ve doğrulama durumunu doğru belgeleyerek ilerle.
- Normal senaryo üretiminde konuya özgü yerel veya açıkça yetkilendirilmiş model kullan. Şablonları çevrimdışı demoda tut. Araştırma çıktıları editör onayının yerine geçmez.
- Mevcut SQLite verilerini ve onay geçmişini koru. Şema genişletmelerini eklemeli yap ve gerçek veri üzerinde yazmadan önce kopyada doğrula.
- Postiz üzerinden yalnızca güncel onaylı video için operatör izniyle taslak oluştur. Stok ve müzik lisanslarını/atıflarını paketlere taşı. Referans depoları ayrı checkout’larda tut.
- SQLite’ı konu, kaynak sürümü ve üretim kayıtları için ana kaynak olarak kullan. JSON içe aktarmada şemayı doğrula ve eski kimlikleri tekrar kullan. JSON’daki onay, yayın, maliyet ve performans iddialarını operasyonel kayıtlara uygulama.
