import re

from .store import DEFAULTS, StudioError


NARRATORS = {"kokoro": "Kokoro", "edge": "Edge TTS", "chatterbox": "Yerel Chatterbox", "voxcpm": "Yerel VoxCPM"}
VOICES = {"kokoro": "am_adam", "edge": "en-US-GuyNeural", "chatterbox": "default", "voxcpm": "default"}
TRANSITIONS = {"": "Kesme", "FadeIn": "Yumuşak giriş", "FadeOut": "Yumuşak çıkış",
               "SlideIn": "Kaydırma", "ZoomIn": "Yakınlaşma"}
CHOICES = {"language": ("en", "tr"), "narrator": tuple(NARRATORS), "resolution": ("720", "1080"),
           "aspect": ("9:16", "16:9", "1:1"), "gpu": ("auto", "cpu", "nvenc"),
           "stock": ("auto", "local", "pexels", "pixabay"), "transition": tuple(TRANSITIONS),
           "theme": ("light", "dark")}


def read_settings(form, current):
    result = {**DEFAULTS, **current}
    for key, allowed in CHOICES.items():
        value = form.get(key, result[key])
        if value not in allowed:
            raise StudioError("Geçersiz video ayarı.")
        result[key] = value
    for key in ("voice", "model"):
        value = str(form.get(key, result[key])).strip()
        if not re.fullmatch(r"[\w.:-]{1,100}", value) or (key == "model" and "cloud" in value.casefold()):
            raise StudioError("Geçerli bir yerel model veya ses adı gir.")
        result[key] = value
    try:
        rate = float(form.get("rate", result["rate"]))
        fps = int(form.get("fps", result["fps"]))
        minimum = int(form.get("minimum", result["minimum"]))
        maximum = int(form.get("maximum", result["maximum"]))
        variants = int(form.get("variants", result.get("variants", 1)))
    except (TypeError, ValueError) as exc:
        raise StudioError("Hız, süre ve FPS için geçerli sayılar gir.") from exc
    if not .5 <= rate <= 2 or fps not in (24, 25, 30, 60) or not 5 <= minimum <= maximum <= 180 or not 1 <= variants <= 4:
        raise StudioError("Hız, süre, FPS veya çıktı adedi geçerli aralıkta değil.")
    result.update(rate=rate, fps=fps, minimum=minimum, maximum=maximum, variants=variants)
    if "settings_form" in form:
        result["subtitles"] = form.get("subtitles") == "yes"
    result["music"] = str(form.get("music", result.get("music", "")))
    if result["music"] and not result["music"].isdigit():
        raise StudioError("Geçerli bir müzik dosyası seç.")
    if hasattr(form, "getlist") and "visual_form" in form:
        result["visuals"] = [int(v) for v in form.getlist("visuals") if v.isdigit()][:25]
    return result
