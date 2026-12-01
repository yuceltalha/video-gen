# Teknik kararlar

## Yerel çalışma

Flask yönetim arayüzünü sunar. SQLite, WAL kipinde sürümleri, onayları, görevleri ve maliyetleri saklar. Ayrı işçi süreci görevleri işlem içinde alır ve süreli görev kiralarıyla çalışır. Web süreci yerel adrese bağlıdır. Arayüz CSRF doğrulaması ve video için aralık istekleri kullanır. Ağ dağıtımı için ayrı kimlik doğrulaması ve işletim kontrolleri gerekir.

Varsayılan üretim, kurallı senaryo taslakları, yerel seslendirme, Pillow ve FFmpeg kullanır. İsteğe bağlı Ollama ve Claude değiştirilebilir sağlayıcılardır. Ücretli API istekleri için açık izin ve onaylı bütçeden maliyet ayırma gerekir.

## Editoryal kurallar ve video

Araştırma, izinli gözlemleri ve kaynak tarihlerini saklar. Rakip performansı aynı hesap içinde ve her kaynağın en son ölçümü kullanılarak karşılaştırılır. Onaylı marka ve strateji yeni bir sürüm onaylanana dek geçerlidir.

Her kurgu sahneleri, iddia incelemesini ve revizyon notlarını saklar. Bir sahne değiştiğinde eski video ve iddia onayları geçersiz olur. İddia onayı video oluşturmayı kuyruğa alır. FFmpeg, zamanlı altyazılarla 720 × 1280 H.264/AAC video oluşturur ve NVENC destekler. İçe aktarılan medya için kaynak, haklar ve dosya özeti saklanır.

## Yayın ve performans

Deneme paketleri, onaylı kurguya bağlı MP4, SRT, zamanlama ve platforma özel üstveri içerir. Proje ve sürüm kontrolleriyle dosya özetleri yinelenen yayınları engeller. Özel YouTube yüklemesinden önce işlem veritabanına kaydedilir. Sonucu belirsiz bir yükleme operatör doğrulaması bekler.

Yayın saatleri için iki zaman diliminin her birinde en az üç örnek varsa ikinci gün görüntülemelerinin ortancası kullanılır, diğer durumlarda platforma göre varsayılan saat seçilir. Raporlar platform içi betimleyici istatistiklere dayanır. Başlık deneylerinde senaryo sabit tutulur ve revize edilen kurgular karşılaştırmaya girmez.

[Yerel doğrulama](validation.md) · [Depo incelemesi](repository-review.md)
