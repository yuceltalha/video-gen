"""Local studio adapter. MoneyPrinterTurbo owns the production pipeline."""
import base64
from contextlib import ExitStack
from functools import lru_cache
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4
import wave

from .settings import NARRATORS
from .store import ROOT, StudioError, json_text


VENDOR = ROOT / "vendor" / "MoneyPrinterTurbo"
SERVICES = {"ollama": "http://127.0.0.1:11434", "kokoro": "http://127.0.0.1:8880",
            "chatterbox": "http://127.0.0.1:4123", "voxcpm": "http://127.0.0.1:8001"}
DISPLAY_VOICES = {"kokoro": ("am_adam", "af_heart", "am_michael", "bm_george"),
                  "edge": ("en-US-GuyNeural", "en-US-JennyNeural", "en-GB-RyanNeural", "tr-TR-EmelNeural"),
                  "chatterbox": ("default",), "voxcpm": ("default",)}


class LocalOnlyRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def read_json(url, payload=None, timeout=2):
    body = None if payload is None else json_text(payload).encode()
    headers = {"Content-Type": "application/json"} if body else {}
    opener = build_opener(ProxyHandler({}), LocalOnlyRedirects())
    with opener.open(Request(url, body, headers), timeout=timeout) as response:
        return json.loads(response.read(16_000_000))


@lru_cache(maxsize=1)
def gpu_available():
    from imageio_ffmpeg import get_ffmpeg_exe
    try:
        return subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error",
                               "-f", "lavfi", "-i", "color=s=160x160", "-frames:v", "1",
                               "-c:v", "h264_nvenc", "-f", "null", "-"],
                              capture_output=True, timeout=12).returncode == 0
    except (subprocess.SubprocessError, OSError):
        return False


def detect():
    result = {"models": [], "voices": dict(DISPLAY_VOICES), "gpu": gpu_available(),
              "engine": (VENDOR / "app" / "services" / "task.py").is_file()}
    try:
        models = read_json(SERVICES["ollama"] + "/api/tags")["models"]
        result["models"] = [row["name"] for row in models if "cloud" not in row["name"].casefold()]
        result["ollama"] = True
    except (URLError, TimeoutError, ValueError, KeyError):
        result["ollama"] = False
    for name in ("kokoro", "chatterbox", "voxcpm"):
        try:
            read_json(SERVICES[name] + ("/health" if name == "kokoro" else "/v1/models"))
            result[name] = True
        except (URLError, TimeoutError, ValueError):
            result[name] = False
    if result["kokoro"]:
        try:
            voices = read_json(SERVICES["kokoro"] + "/v1/audio/voices")["voices"]
            names = [voice for voice in voices if isinstance(voice, str)]
            if names:
                result["voices"]["kokoro"] = names
        except (URLError, TimeoutError, KeyError, TypeError, ValueError):
            pass
    return result


def run_engine(store, mode, payload, *, output=None):
    if not (VENDOR / "app" / "services" / "task.py").is_file():
        raise StudioError("MoneyPrinterTurbo kaynağı eksik. Git alt modülünü başlat.")
    with TemporaryDirectory(prefix="video-studio-") as scratch:
        scratch = Path(scratch)
        result = scratch / "result.json"
        target = output or scratch
        env = {**os.environ, "MPT_HOME": str(store.data / "moneyprinterturbo"),
               "MPT_DESKTOP": "0", "PYTHONIOENCODING": "utf-8"}
        try:
            finished = subprocess.run([sys.executable, "-m", "agency.engine", mode, str(target), str(result)],
                                      input=json_text(payload), text=True, encoding="utf-8", errors="replace",
                                      env=env, cwd=ROOT, capture_output=True,
                                      timeout=1500 if mode == "video" else 150)
        except subprocess.TimeoutExpired as exc:
            raise StudioError("Üretim motoru zaman sınırını aştı.") from exc
        if output:
            (output / "engine.log").write_text(finished.stdout + "\n" + finished.stderr, encoding="utf-8")
        if not result.is_file():
            last = [line.strip() for line in finished.stderr.splitlines() if line.strip()][-1:]
            raise StudioError("MoneyPrinterTurbo başlatılamadı. " + (last[0][:300] if last else ""))
        body = json.loads(result.read_text(encoding="utf-8"))
        if body.get("error"):
            raise StudioError(body["error"])
        if mode == "preview":
            return (scratch / "preview.mp3").read_bytes()
        return body


def kokoro_timestamps(original, voice_module):
    def render(text, voice, voice_file, voice_rate=1.0, voice_volume=1.0, model_id=""):
        try:
            doc = read_json(SERVICES["kokoro"] + "/dev/captioned_speech", {
                "model": model_id or "kokoro", "input": text, "voice": voice, "speed": voice_rate,
                "response_format": "wav", "stream": False, "return_timestamps": True,
            }, timeout=110)
        except HTTPError as exc:
            if exc.code not in {404, 405, 422}:
                raise
            return original(text, voice, voice_file, voice_rate, voice_volume, model_id)
        maker = voice_module.SubMaker()
        for item in doc["timestamps"]:
            token = item["word"]
            if token and any(char.isalnum() for char in token):
                start = max(0, float(item["start_time"]))
                end = max(start, float(item["end_time"]))
                maker.feed({"type": "WordBoundary", "offset": round(start*10_000_000),
                            "duration": round((end-start)*10_000_000), "text": token})
        if not maker.cues:
            raise StudioError("Kokoro kelime zaman damgası üretemedi.")
        with TemporaryDirectory() as work:
            pcm = Path(work) / "narration.wav"
            with wave.open(io.BytesIO(base64.b64decode(doc["audio"], validate=True)), "rb") as source:
                channels, width, rate = source.getparams()[:3]
                frames = source.readframes(source.getframerate()*600)
            with wave.open(str(pcm), "wb") as normalized:
                normalized.setnchannels(channels)
                normalized.setsampwidth(width)
                normalized.setframerate(rate)
                normalized.writeframes(frames)
            ffmpeg("-i", pcm, "-c:a", "libmp3lame", "-q:a", "3", voice_file)
        return maker
    return render


def ffmpeg(*arguments):
    from imageio_ffmpeg import get_ffmpeg_exe
    return subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                           *map(str, arguments)], capture_output=True, timeout=180, check=True)


def editorial_card(directory, title, number):
    # Offline input for MoneyPrinterTurbo's real still-image motion pipeline.
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    image = Image.new("RGB", (1080, 1920), "#171d22")
    draw = ImageDraw.Draw(image)
    palettes = ("#626f80", "#688076", "#84786b")
    ink = palettes[number % len(palettes)]
    for offset in range(150, 550, 48):
        draw.ellipse((540-offset, 980-offset, 540+offset, 980+offset), outline=ink, width=2)
    draw.rectangle((92, 420, 988, 680), fill="#171d22")
    font = ImageFont.load_default(size=67)
    draw.multiline_text((101, 426), "\n".join(textwrap.wrap(title, 23)), font=font, fill="#edf0ec", spacing=10)
    target = directory / f"artwork-{number}.jpg"
    image.save(target, quality=90)
    return target


def stage_visual(source, directory, index):
    from PIL import Image, ImageOps

    if source.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        target = directory / (str(index) + source.suffix)
        shutil.copyfile(source, target)
        return target
    target = directory / f"{index}.jpg"
    with Image.open(source) as image:
        upright = ImageOps.exif_transpose(image).convert("RGB")
        scale = max(1.0, 480 / min(upright.size))
        if scale > 1:
            upright = upright.resize(tuple(round(value * scale) for value in upright.size), Image.Resampling.LANCZOS)
        upright.save(target, quality=93)
    return target


def make_result(mode, payload, output, cleanup):
    sys.path.insert(0, str(VENDOR))
    from app import paths
    from app.config import config
    from app.models.schema import MaterialInfo, VideoAspect, VideoParams
    from app.services import llm, state, task, video, voice
    from app.utils import utils
    from loguru import logger
    logger.enable("app")
    settings = payload["settings"]
    model = settings["model"]
    if "cloud" in model.casefold():
        raise StudioError("Yalnızca yerel Ollama modelleri kullanılabilir.")
    config.app.update(llm_provider="ollama", ollama_model_name=model, subtitle_provider="edge",
                      ollama_base_url=SERVICES["ollama"]+"/v1", enable_redis=False,
                      upload_post_enabled=False, upload_post_auto_upload=False)
    config.kokoro.update(base_url=SERVICES["kokoro"]+"/v1", api_key="", model_id="kokoro")
    config.chatterbox.update(base_url=SERVICES["chatterbox"]+"/v1", api_key="", model_id="chatterbox")
    config.voxcpm.update(base_url=SERVICES["voxcpm"]+"/v1", api_key="")
    task.upload_post.upload_post_service.is_configured = lambda: False

    if mode == "script":
        prompt = (f"Target {settings['minimum']} to {settings['maximum']} seconds of narration at "
                  f"{settings['rate']:.2f} speed. Write concise narration without directions or headings.")
        script = llm.generate_script(payload["title"], language=settings["language"], paragraph_number=2,
                                     video_script_prompt=prompt)
        if not script or script.startswith("Error:"):
            raise StudioError("Ollama senaryo döndüremedi. Ayarlar’dan kurulu modeli seç.")
        return {"script": script}

    narrator = settings["narrator"]
    if narrator not in NARRATORS:
        raise StudioError("Desteklenen bir anlatıcı seç.")
    voice_name = settings["voice"]
    if narrator != "edge":
        voice_name = f"{narrator}:{voice_name.removeprefix(narrator + ':')}"
    elif not re.fullmatch(r"[a-z]{2,3}-[A-Z]{2}-[A-Za-z0-9]+Neural", voice_name):
        raise StudioError("Edge sesi için en-US-GuyNeural gibi bir ses kimliği kullan.")
    if narrator == "kokoro":
        voice.kokoro_tts = kokoro_timestamps(voice.kokoro_tts, voice)
    if mode == "preview":
        preview = output / "preview.mp3"
        maker = voice.tts(text=payload["script"], voice_name=voice_name, voice_rate=settings["rate"],
                          voice_file=str(preview))
        if maker is None or not preview.is_file():
            raise StudioError("Ses önizlemesi oluşturulamadı. Anlatıcı servisini kontrol et.")
        return {}

    gpu = settings["gpu"]
    codec = "h264_nvenc" if gpu != "cpu" and gpu_available() else "libx264"
    if gpu == "nvenc" and codec != "h264_nvenc":
        raise StudioError("NVIDIA NVENC bu makinede kullanılamıyor.")
    config.app.update(video_codec=codec, video_threads=4)
    video.fps = settings["fps"]
    if settings["resolution"] == "720":
        natural_resolution = VideoAspect.to_resolution
        VideoAspect.to_resolution = lambda aspect: tuple(round(value*2/3) for value in natural_resolution(aspect))
    selected = payload.get("visuals", [])
    stock = settings["stock"]
    for name in ("pexels", "pixabay"):
        config.app[f"{name}_api_keys"] = [os.environ["AGENCY_" + name.upper() + "_KEY"]] if os.environ.get(
            "AGENCY_" + name.upper() + "_KEY") else []
    if stock == "auto":
        stock = "local" if selected else next((name for name in ("pexels", "pixabay")
                                             if config.app[f"{name}_api_keys"]), "local")
    if stock in ("pexels", "pixabay") and not config.app[f"{stock}_api_keys"]:
        raise StudioError("Seçilen stok sağlayıcı için API anahtarı ayarlanmalı.")
    if stock not in {"local", "pexels", "pixabay"}:
        raise StudioError("Desteklenen bir medya kaynağı seç.")
    local_materials = []
    if stock == "local":
        media_root = Path(utils.storage_dir("local_videos", create=True))
        staged = Path(cleanup.enter_context(TemporaryDirectory(prefix="studio-", dir=media_root)))
    if stock == "local" and not selected:
        selected = [{"path": str(editorial_card(staged, payload["title"], number)),
                     "source": "Stüdyo · Özgün başlık kartı", "license": "Özgün stüdyo görseli"} for number in range(3)]
        local_materials = [item["path"] for item in selected]
    elif stock == "local":
        for index, item in enumerate(selected):
            local_materials.append(str(stage_visual(Path(item["path"]), staged, index)))
    music_file = ""
    music = payload.get("music")
    if music:
        songs = paths.resource_directory("songs")
        songs.mkdir(parents=True, exist_ok=True)
        music_file = str(songs / (uuid4().hex + Path(music["path"]).suffix))
        shutil.copyfile(music["path"], music_file)
        cleanup.callback(Path(music_file).unlink, missing_ok=True)
    scenes = payload.get("source", {}).get("scenes", [])
    terms = [scene.get("asset_search_terms") for scene in scenes if isinstance(scene, dict)
             and isinstance(scene.get("asset_search_terms"), str) and scene["asset_search_terms"].strip()][:25]
    params = VideoParams(
        video_subject=payload["title"], video_script=payload["script"], video_language=settings["language"],
        video_terms=terms or (None if stock != "local" else [payload["title"]]),
        voice_name=voice_name, voice_rate=settings["rate"], video_aspect=settings["aspect"],
        video_source=stock, video_materials=[MaterialInfo(provider="local", url=file) for file in local_materials],
        video_concat_mode="sequential", video_transition_mode=settings["transition"] or None,
        bgm_type="custom" if music_file else "", bgm_file=music_file, bgm_volume=.12,
        font_name="BeVietnamPro-Bold.ttf", font_size=58, subtitle_enabled=settings["subtitles"],
        subtitle_position="bottom", video_count=settings.get("variants", 1),
    )
    task_id = uuid4().hex
    response = task.start(task_id, params)
    if not response or not response.get("videos"):
        failure = state.state.get_task(task_id) or {}
        raise StudioError("MoneyPrinterTurbo üretimi tamamlayamadı. " + str(failure.get("error", ""))[:380])
    if settings["subtitles"] and not response.get("subtitle_path"):
        raise StudioError("Senkronize altyazı oluşturulamadı. Altyazı ayarını ve ses servisini kontrol et.")
    subtitles = None
    if response.get("subtitle_path"):
        subtitles = "altyazi.srt"
        shutil.copyfile(response["subtitle_path"], output / subtitles)
    artifacts = []
    for i, source in enumerate(response["videos"], 1):
        filename, poster = f"video-{i}.mp4", f"kapak-{i}.jpg"
        shutil.copyfile(source, output / filename)
        poster_time = min(1, response["audio_duration"] / 3)
        ffmpeg("-ss", poster_time, "-i", output / filename, "-frames:v", "1", "-vf", "scale=480:-2", output / poster)
        ffmpeg("-xerror", "-i", output / filename, "-f", "null", "-")
        artifacts.append({"mp4": filename, "poster": poster, "subtitles": subtitles,
                          "duration": response["audio_duration"]})
    manifest = Path(utils.task_dir(task_id)) / "script.json"
    stock_attribution = []
    if stock != "local" and manifest.is_file():
        stock_attribution = json.loads(manifest.read_text(encoding="utf-8")).get("material_sources", [])
    (output / "kaynaklar.json").write_text(json.dumps({
        "engine": "MoneyPrinterTurbo", "encoder": codec, "stock": stock,
        "visuals": [{k: v for k,v in item.items() if k != "path"} for item in selected] if stock == "local" else [],
        "stock_assets": stock_attribution,
        "music": {k: v for k,v in music.items() if k != "path"} if music else None,
        "warnings": response.get("warnings"),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"videos": artifacts}


if __name__ == "__main__":
    mode, output, result = sys.argv[1:]
    try:
        with ExitStack() as cleanup:
            body = make_result(mode, json.load(sys.stdin), Path(output), cleanup)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        body = {"error": str(exc)[:550] or type(exc).__name__}
    Path(result).write_text(json_text(body), encoding="utf-8")
