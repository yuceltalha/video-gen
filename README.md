# AI Video Stüdyosu

Bir senaryo yaz veya JSON aktar, istersen sahnelere görsel ata ve videoyu üret. Stüdyo, MoneyPrinterTurbo ile anlatımı, görüntüyü, geçişleri, altyazıyı ve müziği birleştirir.

## Kurulum

Python 3.11 ve Git gerekir. Aşağıdaki komutlar Windows PowerShell içindir.

```powershell
git submodule update --init --recursive
python -m venv .venv
.venv\Scripts\python -m pip install uv
.venv\Scripts\uv pip install --python .venv\Scripts\python.exe --overrides vendor/MoneyPrinterTurbo/requirements-security.txt -r requirements.txt
```

Kokoro FastAPI’yi `127.0.0.1:8880` üzerinde başlatmak için Docker örneği:

```powershell
docker run --rm -p 127.0.0.1:8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu:latest
```

Chatterbox için yerel OpenAI uyumlu sunucunun `http://127.0.0.1:4123/v1/audio/speech` uç noktasını başlat ve anlatıcı olarak Chatterbox’ı seç. Ayarlar sayfası mevcut anlatıcı servisleri ile NVIDIA NVENC’i gösterir. [Chatterbox](https://github.com/resemble-ai/chatterbox)

```powershell
.venv\Scripts\python -m agency web
```

[Stüdyoyu aç](http://127.0.0.1:8000). Gerekirse `web --port 8766` gibi farklı bir yerel bağlantı noktası seç.

## Dört sayfa

- **Video Oluştur** senaryonu yazabileceğin, JSON aktarabileceğin ve medyayı sahnelere atayabileceğin sayfa. Paragrafları boş satırla ayır, taslağı kaydet ve **Sahne medyası** listesinden dosya seç. **Projeler** bölümünde birden fazla taslağı toplu üretime alabilirsin.
- **Medya Kütüphanesi** görselleri, klipleri ve müziği dosya veya izinli doğrudan HTTPS bağlantısından ekler. Kaynak ve lisans bilgileriyle birlikte yerel bir kopya saklar.
- **Videolarım** kuyruk durumunu, MP4 oynatıcıyı, indirme bağlantısını, SRT’yi ve her çıktının kaynak kaydını gösterir.
- **Ayarlar** iki tema, varsayılan üretim ayarları, servis durumu ve yeniden kullanılabilir ön ayarlar sunar. Bir ön ayarı seçip düzenleyebilir veya yeni adla kaydedebilirsin.

## Otomatik üretim

Sahne süresi, anlatım sesinin uzunluğundan kare hassasiyetinde belirlenir. Her sahne için bir medya seçebilirsin. Otomatik mod, kayıtlı proje medyasını veya yapılandırılan stok sağlayıcısını kullanır. Stok bulunmadığında başlık kartı oluşturulur. **Gelişmiş ayarlar** içinde en-boy oranı, çözünürlük, FPS, kadraj, fotoğraf hareketi, geçiş, altyazı animasyonu ve müzik seviyesi düzenlenebilir. İlk ayarlar Kokoro `am_adam`, İngilizce, 1.0 hız, 1080 × 1920, 30 FPS ve otomatik GPU seçimidir.

Kokoro’nun zaman damgaları altyazıda kullanılır. Chatterbox uyumlu sunucu kelime zaman damgası sağlamıyorsa MoneyPrinterTurbo sahne içi zamanlamayı metinden ve gerçek anlatım süresinden tahmin eder.

Otomatik stok için `AGENCY_PEXELS_KEY` veya `AGENCY_PIXABAY_KEY` ortam değişkenini tanımla. İçe aktarılan veya düzenleyicide girilen sahne arama terimleri tercih edilir. Diğer sahneler için senaryodan ve proje başlığından arama ifadesi oluşturulur.

Doğrudan bağlantılarda Wikimedia Commons, Pexels ve Pixabay medya sunucuları varsayılan olarak izinlidir. Kullanmaya yetkili olduğun başka bir genel HTTPS medya alan adını, gerektiğinde virgülle ayrılmış `AGENCY_MEDIA_HOSTS` listesiyle ekleyebilirsin. Yerel ağ adresleri ve web sayfası bağlantıları medya dosyası olarak alınmaz. Dosya sınırı 48 MB’dır.

## JSON ve kalıcı veri

`hidden_technology_video_backlog.json` ilk başlangıçta SQLite’a aktarılır. Doğrudan `script` veya `scenes` dizisi kullanılabilir.

```json
{
  "schema_version": "1.0",
  "videos": [
    {
      "id": "example-01",
      "topic": "Fiber-optic cables",
      "scenes": [
        {
          "title": "Light pulses",
          "script": "A fiber-optic cable transmits data as pulses of light.",
          "asset_search_terms": "fiber optic cable light"
        }
      ],
      "studio_settings": { "aspect": "9:16", "motion": "zoom" }
    }
  ]
}
```

Sahnelerde isteğe bağlı `media_id`, aynı yerel medya kütüphanesindeki dosyayı belirtir. JSON dışa aktarma güncel senaryo, ayar ve sahne atamalarını SQLite’tan okur. Aynı proje kimliği yeni bir proje açmadan sürümlenir.

Önceki `data/agency.sqlite3` yerinde açılır. Projeler, medya ve önceki MP4 kayıtları korunur. Çıktılar `data/output/` altında MP4, kapak, SRT, kaynak kaydı ve üretim günlüğü olarak saklanır. `AGENCY_DATA` farklı bir veri dizini seçer.

## Test ve lisans

Deney dalında **Video Oluştur → Üretim motoru → HyperFrames · Deneysel** seçeneği bulunur. Kokoro ve Docker Desktop ile yerelde çalışır. Ayrıntılar, örnek JSON ve kurulum [HyperFrames deney notlarında](docs/hyperframes-experiment.md).

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

Yerel kullanımda bir projeden bireysel MP4 üret. Ardından iki projeyi toplu kuyruğa al ve Videolarım sayfasından MP4, SRT ve kaynak kayıtlarını kontrol et.

Stüdyonun üretim motoru sabitlenmiş MoneyPrinterTurbo Git alt modülüdür. [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) · [MIT lisansı](docs/moneyprinterturbo-LICENSE.txt)
