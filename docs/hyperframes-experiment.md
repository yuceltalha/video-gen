# HyperFrames prosedürel animasyon deneyi

Bu çalışma `experiment/hyperframes-procedural-animation` dalındadır. Video Oluştur sayfasındaki motor seçimi, mevcut MoneyPrinterTurbo iş akışının yanına deneysel modu ekler. SQLite projeleri, sürümleri, kuyruk ve oynatıcı iki modda da kullanılır. Deney çıktıları `data/experiments/hyperframes/` altında saklanır.

## Kurulum ve üretim

Docker Desktop Linux konteynerlerini çalıştırmalı. Python bağımlılıklarını ve yerel Kokoro servisini ana README’deki adımlarla hazırla. İmajı derlemek ve uygulamayı açmak için aşağıdaki PowerShell komutlarını çalıştır.

```powershell
docker build -t video-gen/hyperframes:0.10.9 experiments/hyperframes
.venv\Scripts\python -m agency web --port 8767
```

Video Oluştur sayfasında manuel İngilizce senaryo yaz veya `experiments/hyperframes/demo-projects.json` dosyasını içe aktar. Sahneler için boş satır veya JSON `scenes` dizisi kullan. Deneysel motoru seçtikten sonra tek projeyi üret ya da Projeler bölümünden batch başlat. Videolarım ilerlemeyi, MP4 oynatmayı ve indirmeyi, SRT’yi ve ölçümleri içeren kaynak kaydını gösterir.

Sahne JSON’unda `visual` nesnesi kullanılabilir. Varsayılan çizici `setting`, `label`, `costume` ve `actions` alanlarını kullanır. Serbest çiziciler bu nesnenin kendi alanlarını okuyabilir. `actions` içindeki `walk`, `interact` ve `surprise` olaylarının `at` alanı, sahnenin 0–1 arasındaki konumudur. `effects` ses olayları `pop`, `pulse`, `tick` ve `chime` olabilir. `studio_settings.renderer` değerini `hyperframes` yaparak motoru JSON’dan seçebilirsin.

Kendi JavaScript’ini `hyperframes.code` alanına veya üretim formundaki animasyon alanına gir. Fonksiyon aynı zamana çağrıldığında aynı kareyi üretmeli. `scene.visual` sahnenin yönlendirmesini, `pixels` ortak çizim işlevlerini taşır.

```javascript
window.paintScene = (ctx, scene, seconds, progress, pixels) => {
  pixels.box(ctx, 0, 0, 180, 320, "#2b3543");
  pixels.dot(ctx, 24 + progress * 132, 140, 8, "#f1bd83");
};
```

## Motor ve izolasyon

Örnekler çizimleri 180 × 320 Canvas üzerinde üretir ve en yakın piksel ölçekleme ile 1080 × 1920’ye taşır. HyperFrames, 30 FPS HTML kompozisyonunu resmî `data-composition-id`, süre ve `clip` sözleşmesiyle işler. GSAP zaman çizelgesi kayıtlıdır. Çizici resmî `hf-seek` olayında, zamanın fonksiyonu olarak çalışır. Geçişler 0,24 saniyelik piksel silmelerdir. Kokoro’nun yerel PCM sesi ve kelime zamanları sahne aralıklarını ve altyazıyı belirler. Her sınır bir video karesine hizalanır.

JavaScript, makinedeki tarayıcı profiliyle veya Flask sayfasında çalıştırılmaz. Her iş ağ bağlantısı kapalı Linux konteynerine sadece hazırlanmış girdi ve boş sonuç dizini bağlar. Kök dosya sistemi salt okunur, süreç root dışı, yetkiler düşürülmüş ve kaynaklar sınırlıdır. Kalıcı dizine yalnızca doğrulanmış MP4 ve uygulamanın hazırladığı yan dosyalar taşınır. Sır veya kullanıcı ortam değişkeni render konteynerine aktarılmaz.

HyperFrames `0.10.9`, GSAP `3.14.2` ve npm ağacı kilit dosyasına sabitlidir. Resmî referans klonu `C:/Personal Projects/video-gen-references/HyperFrames` altındadır. İncelenen sürüm etiketi `v0.10.9` (`d0e22b3fd137ef21268d239958b7d4054ae879c7`). Çekirdek altı Codex skill’i aynı etiketten kullanıcı skill dizinine kuruldu. HyperFrames Apache-2.0 lisanslıdır. [Resmî kaynak](https://github.com/heygen-com/hyperframes/tree/v0.10.9) · [Apache-2.0 lisansı](https://github.com/heygen-com/hyperframes/blob/v0.10.9/LICENSE) · [Codex kılavuzu](https://github.com/heygen-com/hyperframes/blob/v0.10.9/docs/guides/with-codex.mdx)

Bilim örneklerinde eklem boşluğu ve deniz altı optik aktarıcılar için birincil kaynaklar kullanıldı. [Gerçek zamanlı eklem MRI çalışması](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0119470) · [ITU-T G.972](https://www.itu.int/ITU-T/recommendations/rec.aspx?lang=en&rec=16064)

## Teknik sınırlar

- Üç örnekte konuya özgü hareketler sahne JavaScript’inde elle yazıldı. Genel çizici, özel kod sağlanana kadar ortam, karakter ve zamanlanmış olay ayarlarını kullanır. Ayrıntılı anlatı yönergeleri sahne verisi olarak korunur ve özel çizici tarafından okunabilir.
- Docker içinde Chromium 156.0.8078.114 ve FFmpeg 5.1.9 kullanıldı. Bu kurulumda görüntü yakalama yazılım modunda, NVIDIA hızlandırması son H.264 kodlamasında çalışır. NVENC açıkken ikinci bir kodlama adımı uygulanır.
- Geçişler sahne başlangıçlarını takip eder. Ses efektleri sahne içindeki oransal zamanlara yerleştirilir. Sahnede bir sözcüğe bağlanacak karmaşık hareketlerin konumu özel JavaScript ile belirlenir.
- CPU yüzde 100 değeri bir çekirdeği gösterir. RAM, Docker’ın örneklenen çalışan kümesidir. GPU ve VRAM, tüm ekran kartının örnekleridir ve masaüstü kullanımını da içerir. Kısa süreli gerçek zirveler örnekler arasında kalabilir.

## Sonuçlar · 2 Aralık 2026

Üç çıktı 1080 × 1920 ve 30 FPS olarak üretildi. FFmpeg, dosyaların tamamını ve AAC ses akışlarını çözdü. Kodlayıcı etiketi üçünde de `h264_nvenc`. Chrome’da üçü de oynatıldı, indirmelerin SHA-256 özetleri yerel dosyalarla eşleşti. Sahne sınırları kesintisiz ve son altyazı, son video karesinden önce bitiyor.

Her videonun dört sahne ortası ve geçiş başlangıcına yakın dört karesi incelendi. İlk incelemede ayrı gelen Kokoro noktalama işaretlerinin altyazıda gereksiz boşluk oluşturduğu görüldü. Altyazı birleştirmesi düzeltilip üç çıktı yeniden üretildi. Kısa bir ayrı testte haricî JavaScript’in çizdiği nesnenin iki farklı zamanda beklenen konuma ilerlediği doğrulandı.

### What Happens When You Crack Your Knuckles?

- MP4 yolu `data/experiments/hyperframes/00014-27d91c0f/video.mp4`
- 34,77 sn, 1043 kare, 21 altyazı grubu ve 3.851.350 bayt.
- HyperFrames 37,91 sn. Kokoro, son kodlama ve doğrulama dahil toplam 51,17 sn.
- Docker CPU ortalama %179,5, tepe %277,7. RAM tepesi 991,6 MiB (16 örnek).
- RTX 4070 Ti GPU tepe %17, NVENC tepe %51. VRAM başlangıcı 1635 MiB, tepe 2011 MiB (36 GPU örneği).
- Laboratuvar planında yakınlaşma ve parmak bükülmesi, kesitte basınç düşüşü ve boşluğun oluşumu gösterildi. Giyimde ve renk kodlarında dört sahne boyunca tutarlılık korundu.

### How the Internet Crosses Oceans

- MP4 yolu `data/experiments/hyperframes/00015-81b4b9c2/video.mp4`
- 35,83 sn, 1075 kare, 23 altyazı grubu ve 2.887.875 bayt.
- HyperFrames 39,55 sn. Kokoro, son kodlama ve doğrulama dahil toplam 52,92 sn.
- Docker CPU ortalama %186,5, tepe %272,9. RAM tepesi 1007,0 MiB (16 örnek).
- RTX 4070 Ti GPU tepe %17, NVENC tepe %52. VRAM başlangıcı 1641 MiB, tepe 2012 MiB (36 GPU örneği).
- Kıyıda telefon hareketi, cam liflerde ilerleyen ışık ve derin denizdeki yükseltici ayrı görsel olaylarla anlatıldı. Gönderici ile alıcı farklı kıyı ve karakter tasarımlarına sahip.

### The Midnight Parcel

- MP4 yolu `data/experiments/hyperframes/00016-ccba5430/video.mp4`
- 35,23 sn, 1057 kare, 23 altyazı grubu ve 2.788.996 bayt.
- HyperFrames 38,73 sn. Kokoro, son kodlama ve doğrulama dahil toplam 51,80 sn.
- Docker CPU ortalama %177,3, tepe %287,4. RAM tepesi 997,4 MiB (16 örnek).
- RTX 4070 Ti GPU tepe %22, NVENC tepe %51. VRAM başlangıcı 1640 MiB, tepe 2011 MiB (36 GPU örneği).
- Mira’nın kırmızı şapkası, bisikleti ve paketi sahneleri birbirine bağlıyor. Paralaks sokak, hareketli kubbe kapısı, minyatür kopya ve ufuktaki el finaldeki ölçek değişimini görünür kılıyor.

Her çıktı dizininde `altyazi.srt`, `kapak.jpg`, `kaynaklar.json`, `engine.log` ve temsilî kareler yer alır. Bu dosyalar ile mevcut SQLite veritabanı yerelde saklanır. Git dalı üretim kodunu, örnek senaryoları ve bu raporu içerir.
