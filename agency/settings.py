import re

from .store import DEFAULTS, StudioError, supported_settings


NARRATORS = {"kokoro": "Kokoro", "chatterbox": "Chatterbox"}
VOICES = {"kokoro": "am_adam", "chatterbox": "default"}
TRANSITIONS = {"": "Kesme", "FadeIn": "Yumuşak giriş", "FadeOut": "Yumuşak çıkış",
               "SlideIn": "Kaydırma", "ZoomIn": "Yakınlaşma"}
CHOICES = {"language": ("en", "tr"), "narrator": tuple(NARRATORS), "resolution": ("720", "1080"),
           "aspect": ("9:16", "16:9", "1:1"), "gpu": ("auto", "cpu", "nvenc"),
           "stock": ("auto", "local", "pexels", "pixabay"), "transition": tuple(TRANSITIONS),
           "theme": ("light", "dark"), "fit": ("cover", "contain"), "motion": ("zoom", "static"),
           "captions": ("sentence", "word_by_word"), "renderer": ("moneyprinterturbo", "hyperframes")}


def read_settings(form, current):
    result = {**DEFAULTS, **supported_settings(current)}
    for key, allowed in CHOICES.items():
        value = form.get(key, result[key])
        if value not in allowed:
            raise StudioError("Geçersiz video ayarı.")
        result[key] = value
    voice = str(form.get("voice", result["voice"])).strip()
    if not re.fullmatch(r"[\w.:-]{1,100}", voice):
        raise StudioError("Geçerli bir ses adı gir.")
    try:
        rate = float(form.get("rate", result["rate"]))
        fps = int(form.get("fps", result["fps"]))
        music_gain = float(form.get("music_gain", result["music_gain"]))
    except (TypeError, ValueError) as exc:
        raise StudioError("Hız, müzik seviyesi ve FPS için geçerli sayılar gir.") from exc
    if not .5 <= rate <= 2 or fps not in (24, 25, 30, 60) or not 0 <= music_gain <= 1:
        raise StudioError("Hız, müzik seviyesi veya FPS geçerli aralıkta değil.")
    result.update(voice=voice, rate=rate, fps=fps, music_gain=music_gain)
    if "settings_form" in form:
        result["subtitles"] = form.get("subtitles") == "yes"
    result["music"] = str(form.get("music", result.get("music", "")))
    if result["music"] and not result["music"].isdigit():
        raise StudioError("Geçerli bir müzik dosyası seç.")
    return result
