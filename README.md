# AI Video Stüdyosu

Tek kullanıcılı video üretim stüdyosu. Bir konu gir veya JSON aktar, senaryoyu düzenle, anlatıcıyı ve video ayarlarını seç, ardından MP4 üret. Konu listesinden birden fazla taslağı aynı anda kuyruğa alabilirsin.

## Kurulum

Python 3.11 ve Git gerekir. Aşağıdaki komutlar Windows PowerShell içindir.

```powershell
git submodule update --init --recursive
python -m venv .venv
.venv\Scripts\python -m pip install uv
.venv\Scripts\uv pip install --python .venv\Scripts\python.exe --overrides vendor/MoneyPrinterTurbo/requirements-security.txt -r requirements.txt
```

Ollama’yı başlatıp ilk yerel modeli indir. İçe aktarılan hazır senaryoların üretimi Ollama gerektirmez.

```powershell
ollama pull qwen2.5:7b
```

Kokoro FastAPI’yi `127.0.0.1:8880` üzerinde başlat. Docker ile ilk kurulum için:

```powershell
docker run --rm -p 127.0.0.1:8880:8880 ghcr.io/remsky/kokoro-fastapi-cpu:latest
```

Ardından proje dizininde:

```powershell
.venv\Scripts\python -m agency web
```

Tarayıcıdan [yerel stüdyoyu aç](http://127.0.0.1:8000). Ayarlar sayfası Kokoro, Ollama modelleri, isteğe bağlı ses servisleri ve NVIDIA NVENC durumunu gösterir. Ollama `127.0.0.1:11434`, isteğe bağlı Chatterbox `127.0.0.1:4123` ve VoxCPM `127.0.0.1:8001` adresinde ilgili OpenAI uyumlu servisi bekler. Edge TTS kullanıldığında seçilen metin Microsoft’un çevrimiçi ses hizmetine gönderilir.

## Video üretimi

- **Ana Sayfa** son üretimleri ve kuyruk durumunu gösterir.
- **Video Oluştur** konuya göre Ollama senaryosu üretir veya içe aktarılan senaryoyu açar. Senaryoyu düzenleyebilir, seçilen sesi dinleyebilir ve konuşma hızını değiştirebilirsin.
- **Konu Listesi** düzenlenebilir 15 teknoloji taslağıyla başlar. JSON içe ve dışa aktarımı ile seçilen taslakların toplu üretimini buradan yap.
- **Video Kütüphanesi** MP4 oynatma ve indirme, SRT, kaynak dosyası ve isteğe bağlı maliyet kaydı sunar.
- **Ayarlar** varsayılanları, açık ve koyu temayı ve yerel medya dosyalarını saklar. Gelişmiş seçenekler kapalı başlar.

İlk ayarlar İngilizce, Kokoro `am_adam`, konuşma hızı `1.0`, Ollama `qwen2.5:7b`, 1080 × 1920, 9:16, 30 FPS, 30–60 saniye hedefi, açık altyazı ve otomatik GPU seçimidir. Süre hedefi yeni senaryo isteminde kullanılır. Hazır senaryonun çıktısı, metnin seçilen ses ve hızla okunma süresini izler.

Ayarlar’dan görsel, klip veya müzik yüklerken kaynak ve lisansı belirt. MoneyPrinterTurbo, `AGENCY_PEXELS_KEY` veya `AGENCY_PIXABAY_KEY` tanımlandığında ilgili stok servisinden konuya göre klip arayabilir. Otomatik seçim yüklenen görselleri tercih eder. Görsel ve stok anahtarı bulunmadığında özgün başlık kartları kullanılır. `Otomatik` GPU ayarı NVENC kodlamayı dener ve gerektiğinde yazılım kodlamasına geçer.

## JSON ve dosyalar

`hidden_technology_video_backlog.json` ilk başlangıçta SQLite’a aktarılır. UTF-8 bir JSON dizisi veya `schema_version: "1.0"` ve `videos` alanları olan bir nesne yüklenebilir. Her kayıt `id`, `topic` ve doğrudan `script` veya senaryo satırları içeren `scenes` kullanabilir. Tanınan ayarlar üretim formuna taşınır. Dışa aktarma güncel senaryoyu ve taşınabilir ayarları SQLite’tan okur. Yerel medya bağlantıları SQLite’ta saklanır. Aynı kimlikle gelen değişiklikler sürüm geçmişinde izlenir.

Önceki `data/agency.sqlite3` dosyası yerinde açılır. Eski tablolar korunur ve mevcut kütüphane dosyaları erişilebilir olduğunda kaydedilir. Yeni MP4, kapak, SRT, üretim günlüğü ve kaynak listesi `data/output/` içinde kalıcıdır. Farklı bir veri dizini için `AGENCY_DATA` değişkenini ayarla.

## Test

```powershell
.venv\Scripts\python -m unittest discover -s tests -v
```

Kokoro çalışırken Konu Listesi’nden bir taslağı açıp **Video üret** ile kuyruğa al. Ardından listeden birkaç taslağı seçip **Seçilenleri üret** düğmesini kullan. Kütüphaneden çıktıların MP4 oynatıcısını, indirmeleri ve altyazılarını kontrol et.

## Üretim motoru ve lisans

Stüdyo, MoneyPrinterTurbo’nun özgün senaryo, stok medya, anlatım, altyazı, müzik, geçiş, kodlama ve çoklu çıktı kodunu sabitlenmiş Git alt modülünden çalıştırır. Stüdyo tek kullanıcılı yerel üretime odaklanır. [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) · [MIT lisansı](docs/moneyprinterturbo-LICENSE.txt)
