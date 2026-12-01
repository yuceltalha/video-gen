"""Turkish display strings. Stored workflow identifiers and content are language-neutral."""

import re

LABELS = {
    "pending": "Bekliyor", "approved": "Onaylandı", "rejected": "Reddedildi",
    "superseded": "Yerine yeni sürüm geldi", "revision_requested": "Revizyon istendi",
    "queued": "Kuyrukta", "running": "Çalışıyor", "paused": "Duraklatıldı",
    "cancelled": "İptal edildi", "failed": "Başarısız", "completed": "Tamamlandı",
    "simulated": "Deneme tamamlandı", "stale": "Güncelliğini yitirdi", "scheduled": "Planlandı",
    "published": "Yayımlandı", "uploaded_private": "Özel video olarak yüklendi",
    "uncertain": "Belirsiz", "abandoned": "Vazgeçildi", "dry_run": "Deneme modu",
    "youtube_private": "YouTube özel yükleme", "active": "Aktif", "closed": "Kapalı",
    "reserved": "Ayrıldı", "recorded": "Kaydedildi", "approve": "Onay", "reject": "Ret",
    "revise": "Revizyon isteği", "other": "Diğer", "niche": "Niş", "brand": "Marka",
    "strategy": "Strateji", "strategy_change": "Strateji değişikliği", "competitor": "Rakip",
    "facts": "İddia incelemesi", "video": "Video", "comment": "Yorum",
    "performance": "Performans", "budget": "Bütçe", "expense": "Harcama",
    "sponsorship": "Sponsorluk", "script": "Senaryo", "render": "Video oluşturma",
    "publication": "Yayın", "metrics": "Metrikler", "report": "Rapor",
    "visual": "Görsel", "audio": "Ses", "views": "Görüntüleme", "reach": "Erişim",
    "watch_seconds": "İzlenme süresi (saniye)", "retention_pct": "İzleyici tutma (%)",
    "engagement": "Etkileşim", "follower_growth": "Takipçi değişimi",
    "topic": "Konu", "topics": "Konular", "audience": "Hedef kitle", "format": "Biçim",
    "hook": "Açılış", "opportunity": "Fırsat", "evidence": "Dayanak", "sources": "Kaynaklar",
    "source": "Kaynak", "comparisons": "Karşılaştırmalar", "observations": "Gözlemler",
    "name": "Ad", "tone": "Ton", "voice": "Anlatıcı", "rules": "Kurallar", "accent": "Vurgu rengi",
    "goal": "Hedef", "week": "Hafta", "brand_id": "Marka kimliği", "niche_id": "Niş kimliği",
    "collected": "Toplama tarihi", "seconds": "Süre (saniye)", "narration": "Anlatım",
    "license": "Lisans", "claim": "İddia", "claims": "İddialar", "excerpt": "Alıntı",
    "assessment": "Değerlendirme", "scene": "Sahne", "scenes": "Sahneler",
    "revision": "Kurgu sürümü", "method": "Yöntem", "encoder": "Kodlayıcı",
    "caption_count": "Altyazı sayısı", "caption": "Altyazı", "title": "Başlık",
    "dimensions": "Boyutlar", "synthetic": "Sentetik içerik", "metadata": "Üstveri",
    "qc": "Kalite kontrolleri", "peak_db": "Tepe ses düzeyi (dB)",
    "operator_fields": "Operatörün kontrol edeceği alanlar", "status": "Durum",
    "description": "Açıklama", "platform": "Platform", "account": "Hesap",
    "sample": "Örneklem", "higher": "Yüksek performans", "lower": "Düşük performans",
    "median": "Ortanca", "median_views": "Ortanca görüntüleme", "missing": "Eksik",
    "recommendation": "Öneri", "groups": "Gruplar", "notes": "Notlar",
    "from": "Başlangıç", "through": "Bitiş", "distinct_videos": "Farklı video sayısı",
    "confirmed_cost_microusd": "Doğrulanan maliyet (µUSD)",
    "unsettled_cost_microusd": "Kesinleşmemiş maliyet (µUSD)",
    "category": "Kategori", "estimate": "Tahmin", "actual": "Gerçekleşen", "usage": "Kullanım",
    "reason": "Gerekçe", "operation": "İşlem", "day": "Gün", "month": "Ay",
    "timezone": "Saat dilimi", "text provider": "Metin sağlayıcısı",
    "paid inference": "Ücretli üretim", "publishing": "Yayın", "reply": "Yanıt",
    "terms": "Koşullar", "rationale": "Gerekçe", "handle": "Hesap adı",
    "screening": "Ön inceleme", "url": "Bağlantı", "outcome": "Sonuç",
    "control_count": "Kontrol grubu sayısı", "variant_count": "Deney grubu sayısı",
    "control_mean_views": "Kontrol grubu ortalaması", "variant_mean_views": "Deney grubu ortalaması",
    "mean_difference": "Ortalama farkı", "bootstrap_interval": "Bootstrap aralığı",
    "opening": "Açılış", "captions": "Altyazılar", "repetition": "Tekrar", "pacing": "Tempo",
    "response": "Yanıt", "value": "Değer", "dimension": "Boyut", "existing claims": "Mevcut iddialar",
}


def label(value):
    return LABELS.get(str(value).casefold(), str(value).replace("_", " "))


MESSAGES = {
    "Invalid cost estimate": "Geçersiz maliyet tahmini.",
    "Invalid actual cost": "Geçersiz gerçekleşen maliyet.",
    "No unsettled cost reservation exists": "Kesinleşmemiş maliyet kaydı bulunamadı.",
    "This operation already has a cost record. Reconcile it before new spending.": "Bu işlemin maliyet kaydı var. Yeni harcamadan önce kaydı doğrula.",
    "Unknown approval type": "Bilinmeyen onay türü.",
    "Unknown decision": "Bilinmeyen karar.",
    "Video approval requires media verification": "Video onayı için medya dosyasının doğrulanması gerekli.",
    "The baseline strategy changed. Generate a new recommendation.": "Temel strateji değişti. Yeni bir öneri oluştur.",
    "This item is not a competitor account": "Bu kayıt bir rakip hesabı değil.",
    "Each scene must be an object": "Her sahne bir nesne olmalı.",
    "Each claim must be an object": "Her iddia bir nesne olmalı.",
    "Reconcile the in-flight upload before changing this cut": "Kurguyu değiştirmeden önce devam eden yüklemeyi doğrula.",
    "The brand or strategy has been superseded. Start from the current strategy.": "Marka veya strateji değişti. Güncel stratejiden başla.",
    "The model did not return a script object": "Model geçerli bir senaryo döndürmedi.",
    "The script could not receive its experiment assignment": "Senaryo deney grubuna atanamadı.",
    "The brand or strategy changed during generation": "Üretim sırasında marka veya strateji değişti.",
    "Use a JPEG or PNG image up to 24 megapixels": "En çok 24 megapiksel boyutunda bir JPEG veya PNG kullan.",
    "Use a PCM WAV clip between 1 and 30 seconds": "1 ila 30 saniye uzunluğunda bir PCM WAV dosyası kullan.",
    "Install espeak-ng and approve an English voice such as en-us": "espeak-ng kur ve en-us gibi bir İngilizce sesi onayla.",
    "The full short must run five to 90 seconds": "Kısa video 5 ila 90 saniye sürmeli.",
    "FFmpeg could not render or decode the video. Check the encoder and assets.": "FFmpeg videoyu oluşturamadı veya çözemedi. Kodlayıcıyı ve medyayı kontrol et.",
    "Quality control failed for video dimensions, duration, or narration level": "Video boyutları, süre veya ses seviyesi kalite kontrolünden geçmedi.",
    "The cut or its fact approval changed before rendering": "Video oluşturulmadan önce kurgu veya iddia onayı değişti.",
    "The cut changed while rendering": "Video oluşturulurken kurgu değişti.",
    "NVENC is unavailable in the installed FFmpeg or GPU driver": "Kurulu FFmpeg veya ekran kartı sürücüsü NVENC’i desteklemiyor.",
    "Publication was not found": "Yayın bulunamadı.",
    "Live authorization is unavailable. Use a dry-run package.": "Gerçek yükleme izni yok. Deneme paketi kullan.",
    "Publication requires reconciliation or is no longer scheduled": "Yayın doğrulama bekliyor veya artık planlı değil.",
    "YouTube upload authorization is unavailable": "YouTube yükleme izni yok.",
    "Upload result is uncertain. Reconcile it in YouTube Studio before retrying.": "Yükleme sonucu belirsiz. Tekrar denemeden önce YouTube Studio’da doğrula.",
    "Publication is no longer scheduled": "Yayın artık planlı değil.",
    "This publication cannot receive a new receipt": "Bu yayın için yeni doğrulama kaydedilemez.",
    "The platform ID does not match the recorded upload": "Platform kimliği kayıtlı yüklemeyle eşleşmiyor.",
    "Only an uncertain upload can be reconciled this way": "Yalnızca sonucu belirsiz bir yükleme bu şekilde doğrulanabilir.",
    "Wait for the upload worker to finish or its lease to expire": "Yükleme işleminin bitmesini veya görev süresinin dolmasını bekle.",
    "A different task already uses this request key": "Bu istek anahtarını başka bir görev kullanıyor.",
    "Job is no longer active": "İş artık aktif değil.",
    "Unknown workflow action": "Bilinmeyen iş akışı işlemi.",
    "This publication has crossed the delivery boundary or is stale": "Yayın teslimata geçmiş veya güncelliğini yitirmiş.",
    "A newer or delivered publication already exists for this platform": "Bu platformda daha yeni veya teslim edilmiş bir yayın zaten var.",
    "This experiment is already closed or unavailable": "Bu deney kapalı veya bulunamadı.",
    "Platform metrics access was rejected. Check the account's read scopes.": "Platform metriklerine erişilemedi. Hesabın okuma izinlerini kontrol et.",
    "Platform read credentials have not been configured": "Platformun okuma kimlik bilgileri yapılandırılmamış.",
    "YouTube did not return this video": "YouTube bu videoyu döndürmedi.",
    "TikTok Display API did not return this owned video": "TikTok Display API, hesaba ait bu videoyu döndürmedi.",
    "Instagram did not return supported insights for this video": "Instagram bu video için desteklenen metrikleri döndürmedi.",
    "A configured and explicitly authorized YouTube upload is required": "Yapılandırılmış ve açıkça yetkilendirilmiş YouTube yüklemesi gerekli.",
    "YouTube returned an unexpected upload location": "YouTube beklenmeyen bir yükleme adresi döndürdü.",
    "Configure AGENCY_META_GRAPH_VERSION with your enabled Graph API version": "AGENCY_META_GRAPH_VERSION değişkenine etkin Graph API sürümünü gir.",
    "Ollama generation failed. Check the installed local model and response.": "Ollama üretimi başarısız oldu. Kurulu modeli ve yanıtını kontrol et.",
    "Set positive Claude input and output prices for the configured model": "Yapılandırılan Claude modelinin girdi ve çıktı fiyatlarını sıfırdan büyük bir değerle ayarla.",
    "Claude prompt is too long for the configured budget calculation": "Claude girdisi yapılandırılan bütçe hesabı için fazla uzun.",
    "Claude spend is uncertain. Check provider usage before requesting another operation.": "Claude harcaması belirsiz. Yeni işlemden önce sağlayıcının kullanım kayıtlarını kontrol et.",
    "Claude returned an unusable script. Usage was recorded.": "Claude kullanılamayan bir senaryo döndürdü. Kullanım kaydedildi.",
    "An approved niche is required": "Önce niş önerisini onayla.",
    "An approved brand is required": "Önce marka kimliğini onayla.",
    "An approved strategy is required": "Önce içerik stratejisini onayla.",
    "Only the latest pending version can receive a decision": "Yalnızca bekleyen en yeni sürüm için karar verilebilir.",
    "Explain how you resolved the uncertain claims": "Belirsiz iddiaları nasıl doğruladığını açıkla.",
    "Approve a strategy for the current brand and audience": "Mevcut marka ve hedef kitle için bir strateji onayla.",
    "The strategy needs current approved niche and brand versions": "Strateji için güncel ve onaylı niş ve marka sürümleri gerekli.",
    "A current video approval is required": "Videonun güncel sürümü onaylanmalı.",
    "Select a pending video": "Onay bekleyen bir video seç.",
    "This video version is out of date": "Bu video sürümü güncel değil.",
    "Change at least one scene field before saving a new cut": "Yeni kurguyu kaydetmeden önce en az bir sahne alanını değiştir.",
    "The cut changed. Reload it before editing.": "Kurgu değişti. Düzenlemeden önce sayfayı yenile.",
    "This project does not have a script yet": "Bu projenin henüz senaryosu yok.",
    "Choose a supported platform": "Desteklenen bir platform seç.",
    "Enter a valid account handle": "Geçerli bir hesap adı gir.",
    "Approve the competitor account before collecting observations": "Gözlem eklemeden önce rakip hesabı onayla.",
    "Use a public HTTPS source URL": "Herkese açık bir HTTPS kaynak adresi gir.",
    "Use an ISO collection date": "Toplama tarihini YYYY-AA-GG biçiminde gir.",
    "Collection date cannot be in the future": "Toplama tarihi gelecekte olamaz.",
    "Collection day cannot be in the future": "Toplama tarihi gelecekte olamaz.",
    "Use a six-digit hexadecimal accent color": "Vurgu rengi için altı basamaklı onaltılık renk kodu kullan.",
    "The strategy week must begin on a Monday": "Strateji haftası pazartesi başlamalı.",
    "The daily limit must fit within the monthly limit": "Günlük limit aylık limiti aşamaz.",
    "Enter English narration": "İngilizce seslendirme metni gir.",
    "Enter at most five claims per scene": "Sahne başına en çok beş iddia gir.",
    "A short requires two to five scenes": "Kısa video iki ila beş sahne içermeli.",
    "Repeat narration appears in multiple scenes": "Aynı seslendirme birden fazla sahnede bulunuyor.",
    "Approve the facts review for this cut before rendering": "Video oluşturulmadan önce bu kurgunun iddia incelemesini onayla.",
    "The media file is damaged or unsupported": "Medya dosyası bozuk veya biçimi desteklenmiyor.",
    "Choose a visual or audio file under 12 MB": "12 MB’tan küçük bir görsel veya ses dosyası seç.",
    "Narration failed. Verify that the approved English voice is installed.": "Seslendirme başarısız oldu. Onaylı İngilizce sesin kurulu olduğunu kontrol et.",
    "Choose a platform": "Bir platform seç.",
    "Clear the emergency stop before scheduling": "Planlama öncesinde acil durdurmayı kaldır.",
    "This version and platform already have a publication record": "Bu sürüm ve platform için zaten yayın kaydı var.",
    "This project already has an active or delivered publication for this platform": "Bu projenin bu platformda planlanmış veya teslim edilmiş bir yayını var.",
    "The same video file already has a publication record for this platform": "Aynı video dosyası için bu platformda zaten yayın kaydı var.",
    "This publication package is no longer active": "Bu yayın paketi artık geçerli değil.",
    "Enter the platform's video ID": "Platformdaki video kimliğini gir.",
    "Enter a valid historical publication date and time": "Geçmişteki geçerli bir yayın tarihi ve saati gir.",
    "Record the published video before drafting replies": "Yanıt hazırlamadan önce yayımlanan videoyu kaydet.",
    "Record a publication receipt before recording performance": "Performans kaydetmeden önce yayını doğrula.",
    "The platform ID is already recorded": "Bu platform kimliği zaten kayıtlı.",
    "End the active experiment before starting another": "Yeni bir deneye başlamadan önce aktif deneyi bitir.",
    "The hook variants must be different": "Açılış başlıkları birbirinden farklı olmalı.",
    "Approve a performance report before proposing a strategy change": "Strateji değişikliği önermeden önce performans raporunu onayla.",
    "Enter a change from the approved strategy": "Onaylı stratejiden farklı bir değişiklik gir.",
    "This workflow cannot change to the requested state": "Bu iş akışı istenen duruma geçirilemez.",
    "Workflow paused by operator": "İş akışı operatör tarafından duraklatıldı.",
    "Worker lease expired": "İşin çalışma süresi doldu.",
    "Video cut changed": "Video kurgusu değişti.",
    "The CSV contains no observations": "CSV dosyasında gözlem yok.",
    "Provide a UTF-8 CSV file": "UTF-8 biçiminde bir CSV dosyası seç.",
    "Import up to 250 KB of CSV observations": "En fazla 250 KB boyutunda bir CSV dosyası içe aktar.",
    "Use the columns url, collected, topic, hook, seconds, narration, visual, views, engagement": "Şu sütunları kullan: url, collected, topic, hook, seconds, narration, visual, views, engagement.",
    "Choose an unsettled cost record": "Kesinleşmemiş bir maliyet kaydı seç.",
    "Wait for the provider call to settle": "Sağlayıcının işlem sonucunu bekle.",
    "An imported asset is missing or has changed": "İçe aktarılan medya eksik veya değiştirilmiş.",
    "The referenced production file is missing": "İlgili üretim dosyası bulunamadı.",
    "Video project was not found": "Video projesi bulunamadı.",
    "Approval item was not found": "Onay kaydı bulunamadı.",
    "A rendered file changed after review": "Video veya altyazı dosyası incelemeden sonra değişti.",
    "Configure AGENCY_MODEL with a supported model name": "AGENCY_MODEL için desteklenen bir model adı gir.",
    "Paid inference requires AGENCY_ALLOW_PAID=yes": "Ücretli üretim için AGENCY_ALLOW_PAID=yes gerekli.",
    "Set ANTHROPIC_API_KEY to use Claude": "Claude kullanmak için ANTHROPIC_API_KEY değişkenini ayarla.",
}

DISPLAY = {
    "Review audience designation in YouTube Studio before public release.": "Herkese açık yayımdan önce YouTube Studio’da hedef kitleyi kontrol et.",
    "Apply Meta's AI label in the composer when required.": "Gerektiğinde Meta’nın yapay zekâ etiketini yayın ekranında seç.",
    "Select privacy, interaction settings, and AI disclosure in TikTok's composer.": "TikTok yayın ekranında gizlilik, etkileşim ve yapay zekâ açıklamasını ayarla.",
    "Compare editorial patterns and retain source dates. Use permitted data only.": "Editoryal tercihleri karşılaştır ve kaynak tarihlerini sakla. İzinli verileri kullan.",
    "Collect a views snapshot on the second calendar day after release for each short.": "Her kısa video için yayımdan sonraki ikinci takvim gününde görüntüleme sayısını kaydet.",
    "Observed difference in mean views. Consider sample size and publication timing.": "Ortalama görüntüleme farkı. Örneklem büyüklüğünü ve yayın zamanını hesaba kat.",
    "Collect three permitted examples and test a practical how-to.": "İzinli üç örnek topla ve uygulamalı bir anlatımı test et.",
    "Three-scene practical demonstration": "Üç sahneli uygulamalı anlatım",
    "Claim and excerpt screening; editor verifies source and meaning": "İddialar ve alıntılar taranır. Editör kaynağı ve bağlamı doğrular.",
    "Matching text in supplied excerpt. Review source authority and context.": "Alıntıda eşleşen metin var. Kaynağın güvenilirliğini ve bağlamını incele.",
    "Uncertain. Verify against a reliable primary source.": "Belirsiz. Güvenilir birincil kaynaktan doğrula.",
    "Review narration for claims and add sources where applicable.": "Seslendirmedeki iddiaları incele ve gerekli kaynakları ekle.",
    "Latest metric snapshot per video, descriptive medians within each platform.": "Her video için son ölçüm ve platform içi ortancalar.",
    "Compare hooks within one platform and test one change at a time.": "Açılışları aynı platformda karşılaştır ve her seferinde tek değişkeni test et.",
    "Collect platform snapshots before proposing a performance-driven change.": "Performansa dayalı değişiklik önermeden önce platform ölçümlerini topla.",
    "Official API": "Resmî API",
    "Non-silent narration": "Seslendirme duyuluyor",
    "Caption timing": "Altyazı zamanlaması",
    "Human fact approval": "İddialar editör tarafından onaylandı",
    "Studio procedural graphics": "Stüdyoda otomatik üretilen çizimler",
    "Original project material": "Projeye özgü materyal",
    "Local speech engine": "Yerel seslendirme motoru",
}


def message(value):
    value = str(value)
    if value in MESSAGES:
        return MESSAGES[value]
    if match := re.fullmatch(r"(.+) must contain 1–(\d+) valid characters", value):
        return f"{label(match[1])} 1–{match[2]} geçerli karakter içermeli."
    if match := re.fullmatch(r"(.+) must be between (-?\d+) and (-?\d+)", value):
        return f"{label(match[1])} {match[2]} ile {match[3]} arasında olmalı."
    if value.endswith(" must be an integer"):
        return f"{label(value.removesuffix(' must be an integer'))} bir tam sayı olmalı."
    if value.endswith(" must be text"):
        return f"{label(value.removesuffix(' must be text'))} metin olmalı."
    if match := re.fullmatch(r"CSV row (\d+) has missing or extra cells", value):
        return f"CSV dosyasının {match[1]}. satırında eksik veya fazla hücre var."
    if match := re.fullmatch(r"Estimated cost exceeds the approved (day|month) budget", value):
        period = "günlük" if match[1] == "day" else "aylık"
        return f"Tahmini maliyet onaylı {period} bütçeyi aşıyor."
    return value


def display(value):
    if not isinstance(value, str):
        return value
    if value.startswith("English-speaking beginners interested in "):
        return value.removeprefix("English-speaking beginners interested in ") + " konusuna ilgi duyan, İngilizce konuşan yeni başlayanlar"
    if match := re.fullmatch(r"Test one specific demonstration about (.+) with an original opening\.", value):
        return f"{match[1]} konusunda özgün bir açılışla uygulamalı anlatım dene."
    return DISPLAY.get(value, value)
