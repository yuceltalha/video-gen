# Yapay Zekâ Destekli Medya Ajansı

Kısa videolara yönelik araştırma, editoryal onay, İngilizce seslendirmeli video üretimi ve yayın paketi hazırlığı için yerel bir stüdyo. Python iş akışlarını çalıştırır, SQLite kayıtları tutar ve Flask yönetim arayüzünü sunar.

## Kurulum ve başlatma

Python 3.11 veya üstünü kullan. Windows’ta en az bir İngilizce masaüstü sesi kurulu olmalı. Linux’ta paket yöneticinle `espeak-ng` ve DejaVu yazı tiplerini kur. Doğrulama Windows’ta yapıldı.

Proje klasöründe bir PowerShell aç.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m agency web --port 8000
```

Aynı klasörde ikinci bir PowerShell aç ve arka plan işçisini başlat.

```powershell
.\.venv\Scripts\python.exe -m agency worker
```

[Yerel stüdyoyu aç](http://127.0.0.1:8000). Linux’ta her iki komutta da `.venv/bin/python` kullan. Varsayılan veri klasörü `data/`. Arayüz, bilgisayarın kullanıcı sınırına dayanır ve yalnızca geri döngü adresine bağlanacak şekilde çalışır.

## Bir kısa video üret

İlk açılışta **Kurulum** bölümündeki önerileri düzenle, marka ve hedef kitleyi onaya gönder ve üretim tercihlerini kaydet. Daha sonra **Konu listesi** bölümüne elle konu ekle veya JSON, CSV ve TXT dosyası içe aktar. Önceliği en yüksek hazır konu bir sonraki projeye atanır. Varsayılan Ollama modelini hazırlamak için `ollama pull qwen2.5:1.5b` çalıştır. Yerel model servisi normal üretimde çalışıyor olmalı.

### Hazır bir JSON senaryosundan üret

1. **Konu listesi** bölümünde `hidden_technology_video_backlog.json` dosyasını seç veya aşağıdaki içe aktarma komutunu çalıştır. Aynı dosyayı ikinci kez içe aktarmak kayıt sayısını artırmaz.
2. **Kurulum** bölümünde içe aktarılan marka ve hedef kitle alanları doldurulur. Marka ve nişi ayrı ayrı onayla, ardından haftalık stratejiyi onayla. Bu belgedeki anlatıcı `kokoro:am_adam`. Kokoro servisini yerelde çalıştır.
3. **Konu listesi** bölümünde bir taslağı düzenle veya **Üretime al** düğmesini kullan. Onaylı strateji başına günde bir proje açılır. Uygulama hazır İngilizce sahneleri doğrudan kullanır. Önce iddiaları, video oluştuktan sonra da videoyu onayla.
4. **Konu listesi** üzerinden taşınabilir taslakları veya projeleri, onayları, maliyetleri ve metrikleri içeren SQLite anlık görüntüsünü indir.

```powershell
.\.venv\Scripts\python.exe -m agency backlog-validate .\hidden_technology_video_backlog.json
.\.venv\Scripts\python.exe -m agency backlog-import .\hidden_technology_video_backlog.json
.\.venv\Scripts\python.exe -m agency backlog-export --output .\studio-backlog.json
```

`--source-only` yalnız düzenlenebilir taslakları, önceki kaynak sürümlerini ve taşınabilir medya bildirimlerini dışa aktarır. `--output` yeni bir UTF-8 dosyası oluşturur. [JSON sözleşmesi ve çalışma kayıtları](docs/backlog.md)

### Konudan yeni senaryo üret

Ollama ve model seçimini **Sistem ayarları** bölümünden kaydedebilirsin. Bu seçim yeni projelere uygulanır. Claude seçimi tek başına ücretli isteğe izin vermez. Ortam izni, API anahtarı ve onaylı bütçe de gerekir. [Ollama](https://ollama.com/library/qwen2.5:1.5b)

1. **Rakipler** bölümünde hesapları onaya sun. İzinli gözlemleri UTF-8 CSV ile içe aktar veya tek tek gir. Bulunmayan metrikleri boş bırak. **Araştırma** bölümünde hedef kitle önerisi oluştur ve onayla.
2. **Marka kimliği** bölümünde editoryal kuralları ve İngilizce anlatıcıyı belirleyip onayla. Windows’ta `Microsoft Zira Desktop` gibi kurulu bir ses seçebilir veya `en-us` ile kurulu bir ABD İngilizcesi sesi kullanabilirsin.
3. **İçerik stratejisi** bölümünde haftalık planı oluşturup onayla. **İçerik takvimi** bölümünden bugünün videosunu kuyruğa al.
4. **Video ve onaylar** bölümünde senaryonun iddia incelemesini onayla. Bu işlem video oluşturmayı kuyruğa alır. Tamamlanan videoyu onaylayabilir, reddedebilir veya revizyon isteyebilirsin. **Revizyon talepleri** bölümünde sahneleri, İngilizce seslendirmeyi ve altyazıyı düzenleyebilir, lisanslı medya ekleyebilir ve eski kurguları inceleyebilirsin. Yeni bir kurgu iddia ve video onaylarını yeniden gerektirir.
5. **Yayın** bölümünde onaylı bir sürümü planla, MP4, SRT ve JSON bilgilerini içeren ZIP’i indir. Otomasyon etkinse son onaydan sonra seçili platformlar için deneme yayını planlanır. Yetkili operatör gerçek yayını doğruladığında platform kimliğini ve yayın zamanını kaydet.
6. **Performans raporları** bölümünde ölçümleri ekle veya yapılandırılmış resmî okuma API’lerini etkinleştir. Haftalık raporu ve strateji değişikliklerini ayrı ayrı onayla. **Yorum onayı** bölümü, operatörün kullanacağı yanıt taslağını editör incelemesine hazırlar.

Örnek verilerle çalışmak için aşağıdaki komutu kullan. Her çalıştırma `data/demo/` altında yeni bir klasör açar, örnek onayları etiketler ve MP4, SRT ile üç yayın paketi üretir. Demo yerel üretim kullanır ve dış servislere istek göndermez.

```powershell
.\.venv\Scripts\python.exe -m agency demo
```


### Yerel İngilizce seslendirme

**Marka kimliği** bölümünde İngilizce ses ve konuşma hızını seç. **Sesi dinle** örnek WAV oynatır. **Marka ön ayarını kaydet** seçimleri daha sonra düzenlenebilen bir taslak olarak tutar. Yeni ses ve hız, marka ile strateji onaylandıktan sonra yeni projelerde uygulanır.

Yerel Kokoro için denetlenmiş CPU veya GPU imajına ait sürüm etiketini `TAG` yerine yaz. [Kokoro-FastAPI](https://github.com/remsky/Kokoro-FastAPI)

```powershell
docker run --rm -p 127.0.0.1:8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu:TAG
```

Kokoro için `kokoro:am_adam`, `kokoro:am_michael`, `kokoro:af_heart` veya `kokoro:bm_george` seç. Desteklenen yerel serviste kelime zaman damgaları altyazıya aktarılır. Düzenlenmiş altyazı sesle kelime kelime eşleşmezse altyazı süreleri ses uzunluğuna göre dağıtılır.

Chatterbox için Python bağımlılıklarını ana uygulamadan ayrı bir ortamda kur ve resmî Turbo ağırlıklarını yerel klasöre indir. `AGENCY_CHATTERBOX_PYTHON` ile o ortamın Python yolunu, `AGENCY_CHATTERBOX_WEIGHTS` ile ağırlık klasörünü ve isteğe bağlı `AGENCY_CHATTERBOX_DEVICE` ile `cpu` veya `cuda` ayarla. Ardından `chatterbox:default` sesini seç. [Chatterbox](https://github.com/resemble-ai/chatterbox) · [Turbo ağırlıkları](https://huggingface.co/ResembleAI/chatterbox-turbo)

```powershell
python -m venv ../video-gen-references/.chatterbox-env
& ../video-gen-references/.chatterbox-env/Scripts/python.exe -m pip install chatterbox-tts==0.1.7
$env:AGENCY_CHATTERBOX_PYTHON = (Resolve-Path ../video-gen-references/.chatterbox-env/Scripts/python.exe).Path
$env:AGENCY_CHATTERBOX_WEIGHTS = (Resolve-Path ../video-gen-references/chatterbox-turbo-weights).Path
```

CUDA seçimi CUDA destekli PyTorch kurulumu gerektirir. Ağırlıkları indirdikten sonra seslendirme çevrimdışı çalışır.

## Yapılandırma

Ayarları uygulamayı çalıştıran terminallerin ortam değişkenlerine ekle. Gizli anahtarları işlem ortamında veya işletim sisteminin kimlik bilgileri yöneticisinde sakla. Uygulama ortam dosyalarını otomatik yüklemez.

```powershell
$env:AGENCY_DATA = 'C:\yol\ajans-verileri'
$env:AGENCY_TIMEZONE = 'Europe/Istanbul'
$env:AGENCY_ENCODER = 'auto'
$env:AGENCY_PROVIDER = 'ollama'
$env:AGENCY_MODEL = 'qwen2.5:1.5b'
```

- `AGENCY_ENCODER=cpu` libx264 kullanır. `nvenc` NVIDIA donanım kodlayıcısını zorunlu kılar. `auto` önce NVENC’i dener, gerekirse libx264’e geçer. Kendi FFmpeg dosyanı kullanmak için `IMAGEIO_FFMPEG_EXE` ayarla.
- Ollama için yerel hizmeti çalıştır, `AGENCY_PROVIDER=ollama` ve `AGENCY_MODEL` değişkenlerini ayarla. Bağlantı adresi `127.0.0.1:11434`.
- **Rakipler** bölümüne izinli transkript, kare ve kaynak bilgisi ekleyebilirsin. Öğe bazında resmî YouTube Shorts üstverisi toplamak için `AGENCY_YOUTUBE_RESEARCH_KEY` ayarla. Görsel analizi için isteğe bağlı olarak `AGENCY_VISION_MODEL` ile kurulmuş bir yerel Ollama görsel modeli seç. **Araştırma** aramasındaki ilgili kaynaklar senaryo üretiminde kullanılır ve iddialar editör incelemesine gider.
- **Sistem ayarları** bölümünde Saha Notları, Hızlı anlatım veya Stok görüntülü anlatımı seç. Hızlı anlatım kısa altyazılar ve sahne geçişleri kullanır. Stok ön ayarı için mevcut bir `AGENCY_PEXELS_KEY` ayarla. Görselleri ve WAV arka plan müziğini kaynak ve lisansla **Revizyon talepleri** bölümünden yükle. Seçtiğin müzik ve ön ayar yeni projelere uygulanır. [Pexels API](https://www.pexels.com/api/) · [Pexels lisansı](https://www.pexels.com/license/)
- Postiz taslağı için `AGENCY_POSTIZ_ALLOW_DRAFT=yes`, `AGENCY_POSTIZ_KEY` ve ilgili `AGENCY_POSTIZ_YOUTUBE_ID`, `AGENCY_POSTIZ_INSTAGRAM_ID` veya `AGENCY_POSTIZ_TIKTOK_ID` değişkenlerini ayarla. Kendi sunucun için `AGENCY_POSTIZ_API` ile `/public/v1` API taban adresini belirt. **Yayın** bölümünde güncel onaylı video için aktarımı açıkça onayla. Uygulama Postiz’e yalnızca taslak gönderir. Kurgu değişirse Postiz’deki eski taslağı kaldır. [Postiz API](https://docs.postiz.com/public-api/introduction)
- Claude için `AGENCY_PROVIDER=claude`, `AGENCY_MODEL`, `ANTHROPIC_API_KEY`, `AGENCY_CLAUDE_INPUT_USD_PER_MTOK` ve `AGENCY_CLAUDE_OUTPUT_USD_PER_MTOK` değişkenlerini ayarla. Hesabının ve modelinin güncel fiyatlarını gir. **Bütçe** bölümünde limitleri onayla ve ücretli üretime izin vermek için `AGENCY_ALLOW_PAID=yes` ayarla. İşçi tahmini üst sınırı ayırır, yanıt gelince kullanımı ve maliyeti kaydeder. Belirsiz ücretleri **Bütçe** bölümünden doğrula. [Claude fiyatlandırması](https://platform.claude.com/docs/en/about-claude/pricing)
- Günlük metrikleri **Sistem ayarları** bölümünde etkinleştir. İşçi ortamında YouTube Data API ve Analytics kapsamları için `AGENCY_YOUTUBE_READ_TOKEN`, Instagram için `AGENCY_INSTAGRAM_READ_TOKEN` ve `AGENCY_META_GRAPH_VERSION`, TikTok Display için `AGENCY_TIKTOK_READ_TOKEN` kullan. Eksik metrikler boş kalır. OAuth erişim belirteçlerinin alınması ve yenilenmesi platformların kendi akışlarından yapılır. [YouTube Analytics](https://developers.google.com/youtube/analytics/reference/reports/query) · [Instagram istatistikleri](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/insights) · [TikTok Display API](https://developers.tiktok.com/docs/en/display-api-overview)
- Planlı **özel YouTube yüklemesi** için iki işlemde de `AGENCY_ALLOW_YOUTUBE_UPLOAD=yes` ve yükleme kapsamına sahip `AGENCY_YOUTUBE_UPLOAD_TOKEN` ayarla. **Yayın** bölümünde ilgili sürüm için izin ver. Belirtecin planlanan yükleme saatinde geçerli olması gerekir. Hedef kitle ayarını ve herkese açık yayını YouTube Studio’dan kontrol et. Diğer platformlar ZIP paketiyle ilerler. [YouTube yükleme kılavuzu](https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol)

## İşletim

**İş akışı takibi** bölümünde uygun görevleri duraklatabilir, sürdürebilir, iptal edebilir veya tekrar deneyebilirsin. Acil durdurma yeni görevlerin başlamasını ve iş sonuçlarının kaydedilmesini engeller. Başlamış bir dış istek yine de tamamlanabilir. Yükleme yanıtı kaybolursa sistem sonucu belirsiz olarak işaretler ve yeni teslimattan veya kurgu değişikliğinden önce operatör doğrulaması ister. Dosya yedeği almadan önce iki işlemi de durdur. SQLite dosyalarını ve medya klasörünü birlikte yedekle.

İddia incelemesi girilen metinleri kaynak alıntılarıyla karşılaştırır. Kaynak güvenilirliğini ve bağlamı editör doğrular. Belirsiz iddiaların onayı gerekçe gerektirir. Stüdyo tarafından üretilen görseller özgündür. İçe aktarılan medya için kaynak ve lisans kaydedilir.

Deneyler konu, biçim ve yerel seslendirmeyi sabit tutarak açılış başlığını değiştirir. Yayımdan sonraki ikinci takvim gününde alınan ölçümler karşılaştırılır. Marka ve strateji değişiklikleri editör onayı gerektirir.

## Testler ve proje belgeleri

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m pip check
```

[Doğrulama sonuçları](docs/validation.md) · [Yol haritası](docs/roadmap.md) · [Teknik kararlar](docs/decisions.md) · [On iki depo incelemesi](docs/repository-review.md) · [Entegrasyon kaynakları ve lisanslar](docs/studio-integrations.md)

## Kalan işler

- Yetkili hesaplarla OAuth kapsamlarını, metrikleri, belirteç yenilemeyi ve özel YouTube yüklemesini doğrula.
- Uygun platform izinleri alındığında herkese açık yayın ve yorum gönderimi ekle. Instagram ve TikTok paketleri manuel teslimata hazır. TikTok Direct Post kuralları özel yükleme araçlarını kapsam dışında bırakıyor. [TikTok paylaşım kuralları](https://developers.tiktok.com/docs/en/content-sharing-guidelines)
- İzinli rakip veri kaynakları ve bağımsız birincil kaynak keşfi ekle. Bu sürüm manuel gözlemleri, izinli CSV’leri ve sağlanan alıntıları kullanır.
- Claude’u düzenli üretimde kullanmadan önce editoryal kalite, revizyon ve maliyet ölçümlerini karşılaştır. Tahmin modelleri için güvenilir deney verisi topla.
