# Stüdyo entegrasyonları

Referanslar proje köküne komşu `video-gen-references/` klasöründe ayrı Git depoları olarak klonlandı. Üretim ortamı bu klonları çalışma sırasında yüklemez.

- **MoneyPrinterTurbo** · MIT. `app/services/material.py` içindeki portre video seçim kuralı kaynak ve lisans kaydıyla uyarlandı. `app/services/video.py` ve `app/utils/subtitle_writer.py` incelendi. Geçişler, düşük seviyeli müzik miksajı ve altyazı çıktıları mevcut FFmpeg/Pillow hattına eklendi. [Revizyon 7248b48](https://github.com/harry0703/MoneyPrinterTurbo/tree/7248b48f4ce89b1601f5aedc07b629792e0d5087) · [MIT bildirimi](moneyprinterturbo-LICENSE.txt)
- **Postiz** · AGPL-3.0. `public.integrations.controller.ts` ve `create.post.dto.ts` incelendi. Bağımlılık API ile sınırlı. MP4 yükleme ve `type: draft` isteği, yerel ve güncel onay ile açık operatör izni gerektirir. Başarısız veya belirsiz aktarım otomatik olarak yinelenmez. [Revizyon 12e34e5](https://github.com/gitroomhq/postiz-app/tree/12e34e52bc0dde0bbdcc0f352c06ed6bee49f137) · [Taslak API’si](https://docs.postiz.com/public-api/posts/create)
- **Chatterbox** · MIT. `tts_turbo.py` içindeki `from_local` ve `generate` çağrıları ayrı Python ortamından kullanılır. Varsayılan ses ve yerel ağırlık klasörü kullanılır. [Revizyon ab55923](https://github.com/resemble-ai/chatterbox/tree/ab55923c27757c90cfcc407baa57dc25a7d25217)
- **InstaReelRAG** · Depo genelinde lisans bulunamadı. `rag/retriever.py`, `database/bm25_index.py` ve `database/frames_db.py` incelendi. SQLite FTS5 dizini ve izinli kare/transkript akışı bu projede bağımsız olarak yazıldı. [Revizyon ed60b9d](https://github.com/Himesh-29/InstaReelRAG/tree/ed60b9d355455d97ec18e1863d48138e22bdf6d4)
- **VyralForge** · MIT. `analyzer/viral_score.py` ve `planner/generate_week.py` incelendi. Mevcut editoryal araştırma akışı resmî üstveri ve operatörün sağladığı kanıtlarla genişletildi. [Revizyon b57d96b](https://github.com/TopStriker33/vyralforge/tree/b57d96b556890357892806c451e9c2cd49907860)

## Editoryal ve teknik davranış

- Konu, üretim anında önceliğe göre seçilir. İçe aktarılan senaryolar ve kaynak ipuçları bir onay veya doğrulama kaydı sayılmaz.
- İddia kaynakları dizinde bulunan tam kaynak adresi ve alıntı metniyle eşleştirilir. Editör kaynak güvenilirliğini, bağlamı ve eşleşmeyen iddiaları inceler.
- İzinli metin, transkript ve görsel özetleri FTS5 ile aranır. Yerel görsel model ayarlanmamışsa kareler yön ve ortalama renk gibi ölçülebilir özelliklerle özetlenir. Çok modlu görüntü modeli ayrı yapılandırılır.
- YouTube Data API’den alınan rakip üstverisi kaynak bağlantısıyla ekranda gösterilir. Bu API verisi araştırma dizinine veya senaryo girdilerine aktarılmaz. [YouTube API Hizmetlerinin geliştirici politikaları](https://developers.google.com/youtube/terms/developer-policies)
- Stok görüntü için Pexels varlık kimliği, kaynak sayfası, yaratıcı, lisans ve dosya özeti korunur. Müzik ve diğer içe aktarılan medyanın atfı yayın paketindedir.
- Postiz’de oluşturulmuş bir taslak yerel kurgu değişince **güncelliğini yitirdi** olarak işaretlenir. Uzak taslak operatör tarafından kaldırılır.
