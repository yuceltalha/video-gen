"""Local studio adapter. MoneyPrinterTurbo owns the production pipeline."""
import base64
from contextlib import ExitStack
from datetime import timedelta
from functools import lru_cache
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4
import wave

from .scenes import build_scenes, search_queries
from .settings import NARRATORS
from .store import DEFAULTS, ROOT, Store, StudioError, json_text, supported_settings


VENDOR = ROOT / "vendor" / "MoneyPrinterTurbo"
SERVICES = {"kokoro": "http://127.0.0.1:8880", "chatterbox": "http://127.0.0.1:4123"}
DISPLAY_VOICES = {"kokoro": ("am_adam", "af_heart", "am_michael", "bm_george"),
                  "chatterbox": ("default",)}
STOCK = ("pexels", "pixabay")
PCM_RATE = 24000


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


def stock_keys():
    return {name: os.environ["AGENCY_" + name.upper() + "_KEY"]
            for name in STOCK if os.environ.get("AGENCY_" + name.upper() + "_KEY")}


def detect():
    result = {"stock": sorted(stock_keys()), "voices": dict(DISPLAY_VOICES), "gpu": gpu_available(),
              "engine": (VENDOR / "app" / "services" / "task.py").is_file()}
    for name in SERVICES:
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


def ffmpeg(*arguments, cwd=None, timeout=180):
    from imageio_ffmpeg import get_ffmpeg_exe
    return subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                           *map(str, arguments)], capture_output=True, timeout=timeout, cwd=cwd, check=True)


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


def stage_visual(source, directory, seconds, codec):
    from PIL import Image, ImageOps

    if source.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        target = directory / "source.mp4"
        scale = ("scale=w='trunc(iw*max(1,480/min(iw,ih))/2)*2':"
                 "h='trunc(ih*max(1,480/min(iw,ih))/2)*2'")
        ffmpeg("-i", source, "-t", seconds + .2, "-map", "0:v:0", "-an",
               "-vf", scale, "-c:v", codec, "-pix_fmt", "yuv420p", target)
        return target
    target = directory / "source.jpg"
    with Image.open(source) as image:
        upright = ImageOps.exif_transpose(image).convert("RGB")
        scale = min(1800 / max(upright.size), 1.0)
        scale = max(scale, 480 / min(upright.size))
        if scale != 1:
            upright = upright.resize(tuple(round(value * scale) for value in upright.size), Image.Resampling.LANCZOS)
        upright.save(target, quality=93)
    return target


def public_asset(item):
    return {key: value for key, value in item.items() if key not in {"path", "relative_path"}}


def load_assets(store, settings, scenes):
    visuals = set(settings.get("visuals", [])) | {scene["media_id"] for scene in scenes if scene.get("media_id")}
    music = int(settings["music"]) if settings.get("music") else None
    assets = {}
    with store.connection() as db:
        for ident, kind in [(ident, "visual") for ident in visuals] + ([(music, "music")] if music else []):
            row = db.execute("SELECT * FROM studio_assets WHERE id=? AND kind=?", (ident, kind)).fetchone()
            if not row:
                raise StudioError("Seçilen medya artık bu kütüphanede bulunmuyor.")
            assets[ident] = {**row, "path": str(store.path(row["relative_path"]))}
    return assets, assets.get(music)


def visual_sources(task, video, utils, schema, scene_id, folder, scene, title, asset, provider, params, seconds, codec):
    if asset:
        path = stage_visual(Path(asset["path"]), folder, seconds, codec)
        attribution = {"visual": public_asset(asset)}
    elif provider != "local":
        queries = search_queries(scene, title)
        stock_params = params.model_copy(update={"video_source": provider, "video_terms": queries,
                                                 "match_materials_to_script": True})
        task.save_script_data(scene_id, scene["script"], queries, stock_params)
        clips = task.get_video_materials(scene_id, stock_params, queries, seconds)
        manifest = Path(utils.task_dir(scene_id)) / "script.json"
        if clips:
            sources = json.loads(manifest.read_text(encoding="utf-8")).get("material_sources", [])
            return clips, {"provider": provider, "queries": queries, "stock_assets": sources}
        path = editorial_card(folder, scene["title"] if scene["query"] else title, 0)
        attribution = {"warning": "Stok klibi bulunamadı.", "provider": provider, "queries": queries}
    else:
        caption = scene["title"] if not scene["title"].startswith("Sahne ") else title
        path = editorial_card(folder, caption, 0)
        attribution = {}
    if not asset:
        attribution["visual"] = {"title": path.stem, "source": "Stüdyo başlık kartı", "license": "Özgün stüdyo görseli"}
    materials = video.preprocess_video([schema.MaterialInfo(provider="local", url=str(path))],
                                       clip_duration=math.ceil(seconds) + 2, image_motion=params.image_motion)
    if not materials:
        raise StudioError(f"{scene['title']} için görsel hazırlanamadı.")
    return [item.url for item in materials], attribution


def render_scenes(task, video, utils, schema, params, payload, folder, output, codec, cleanup):
    from edge_tts.srt_composer import Subtitle, compose
    from app.utils.subtitle_reader import moviepy_subtitles

    settings = payload["settings"]
    scenes = payload.get("scenes") or build_scenes(payload)
    if not scenes:
        raise StudioError("Üretmek için önce bir senaryo yaz.")
    assets, music = load_assets(Store(Path(os.environ["MPT_HOME"]).parent), settings, scenes)
    if music:
        songs = Path(utils.song_dir())
        songs.mkdir(parents=True, exist_ok=True)
        staged_song = songs / (uuid4().hex + Path(music["path"]).suffix)
        shutil.copyfile(music["path"], staged_song)
        cleanup.callback(staged_song.unlink, missing_ok=True)
        params.bgm_file = str(staged_song)
    pool = settings.get("visuals", [])
    selected_stock = settings["stock"]
    keys = stock_keys()
    if selected_stock in STOCK and selected_stock not in keys and any(not scene.get("media_id") for scene in scenes):
        raise StudioError("Stok araması için seçilen sağlayıcının API anahtarını ayarla.")
    provider = next(iter(keys), "local") if selected_stock == "auto" else selected_stock
    fps = settings["fps"]
    frame_samples = PCM_RATE // fps
    pcm = folder / "narration.wav"
    subtitle_path = output / "altyazi.srt"
    cues, timeline, filenames = [], [], []
    cursor = 0
    with wave.open(str(pcm), "wb") as narration:
        narration.setparams((1, 2, PCM_RATE, 0, "NONE", "not compressed"))
        for index, scene in enumerate(scenes):
            scene_id = uuid4().hex
            work = folder / f"s-{index:02d}"
            work.mkdir()
            audio_file, _, maker = task.generate_audio(scene_id, params, scene["script"])
            if not audio_file:
                raise StudioError(f"{scene['title']} için anlatım oluşturulamadı.")
            scene_pcm = work / "scene.wav"
            ffmpeg("-i", audio_file, "-vn", "-ac", 1, "-ar", PCM_RATE, "-c:a", "pcm_s16le", scene_pcm)
            with wave.open(str(scene_pcm), "rb") as audio:
                count = audio.getnframes()
                samples = audio.readframes(count)
            if not count:
                raise StudioError(f"{scene['title']} için anlatım boş.")
            frames = (count + frame_samples - 1) // frame_samples
            narration.writeframesraw(samples + bytes((frames * frame_samples - count) * 2))
            if settings["subtitles"]:
                clip_subtitles = task.generate_subtitle(scene_id, params, scene["script"], maker, audio_file)
                entries = moviepy_subtitles(clip_subtitles)
                if not entries:
                    raise StudioError(f"{scene['title']} için altyazı oluşturulamadı.")
                for (start, end), caption in entries:
                    clipped = min(end, frames / fps)
                    if start < clipped:
                        cues.append(Subtitle(len(cues) + 1, timedelta(seconds=cursor / fps + start),
                                             timedelta(seconds=cursor / fps + clipped), caption))
            asset_id = scene.get("media_id")
            if not asset_id and pool and selected_stock in {"local", "auto"}:
                asset_id = pool[index % len(pool)]
            local_asset = assets.get(asset_id)
            seconds = frames / fps
            clips, detail = visual_sources(task, video, utils, schema, scene_id, work, scene, payload["title"],
                                           local_asset, provider, params, seconds, codec)
            combined = work / "combined.mp4"
            video.combine_videos(str(combined), clips, audio_file, video_aspect=params.video_aspect,
                                 video_concat_mode="sequential", video_transition_mode=params.video_transition_mode,
                                 video_fit_mode=params.video_fit_mode, max_clip_duration=math.ceil(seconds) + 2)
            # Impose the narration frame count at every join. Extend a partial final
            # frame if an upstream material runs short.
            exact = f"scene-{index:02d}.mp4"
            ffmpeg("-i", combined, "-an", "-vf", "tpad=stop_mode=clone:stop_duration=1",
                   "-frames:v", frames, "-c:v", codec, "-pix_fmt", "yuv420p", "-r", fps, folder / exact)
            filenames.append(exact)
            timeline.append({"index": index + 1, "title": scene["title"], "start_frame": cursor,
                             "end_frame": cursor + frames, **detail})
            cursor += frames
    if settings["subtitles"]:
        subtitle_path.write_text(compose(cues), encoding="utf-8")
    order = folder / "order.txt"
    order.write_text("".join(f"file '{name}'\n" for name in filenames), encoding="ascii")
    montage = folder / "montage.mp4"
    ffmpeg("-f", "concat", "-safe", 1, "-i", order, "-c", "copy", montage)
    filename, poster = "video-1.mp4", "kapak-1.jpg"
    mixed = video.generate_video(str(montage), str(pcm), str(subtitle_path) if cues else "", str(output / filename), params)
    warnings = []
    if music and not mixed:
        warnings.append("Arka plan müziği karıştırılamadı.")
    if any(scene.get("warning") for scene in timeline):
        warnings.append("Bazı sahnelerde stok yerine başlık kartı kullanıldı.")
    ffmpeg("-ss", min(1, cursor / fps / 3), "-i", output / filename,
           "-frames:v", 1, "-vf", "scale=480:-2", output / poster)
    ffmpeg("-xerror", "-i", output / filename, "-f", "null", "-", timeout=350)
    (output / "kaynaklar.json").write_text(json.dumps({
        "engine": "MoneyPrinterTurbo", "encoder": codec, "fps": fps,
        "scene_timing": "narration", "scenes": timeline, "music": public_asset(music) if music else None,
        "warnings": warnings,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"videos": [{"mp4": filename, "poster": poster, "subtitles": subtitle_path.name if cues else None,
                        "duration": cursor / fps}]}


def make_result(mode, payload, output, cleanup):
    sys.path.insert(0, str(VENDOR))
    from app.config import config
    from app.models import schema
    from app.services import task, video, voice
    from app.utils import utils

    settings = {**DEFAULTS, **supported_settings(payload["settings"])}
    payload["settings"] = settings
    config.app.update(subtitle_provider="edge", enable_redis=False,
                      upload_post_enabled=False, upload_post_auto_upload=False)
    keys = stock_keys()
    for name in STOCK:
        config.app[f"{name}_api_keys"] = [keys[name]] if name in keys else []
    config.kokoro.update(base_url=SERVICES["kokoro"] + "/v1", api_key="", model_id="kokoro")
    config.chatterbox.update(base_url=SERVICES["chatterbox"] + "/v1", api_key="", model_id="chatterbox")

    narrator = settings["narrator"]
    if narrator not in NARRATORS:
        raise StudioError("Desteklenen bir anlatıcı seç.")
    voice_name = f"{narrator}:{settings['voice'].removeprefix(narrator + ':')}"
    if narrator == "kokoro":
        voice.kokoro_tts = kokoro_timestamps(voice.kokoro_tts, voice)
    if mode == "preview":
        preview = output / "preview.mp3"
        maker = voice.tts(text=payload["script"], voice_name=voice_name, voice_rate=settings["rate"],
                          voice_file=str(preview))
        if maker is None or not preview.is_file():
            raise StudioError("Ses önizlemesi oluşturulamadı. Anlatıcı servisini kontrol et.")
        return {}
    if mode != "video":
        raise StudioError("Üretim işlemi desteklenmiyor.")

    gpu = settings["gpu"]
    codec = "h264_nvenc" if gpu != "cpu" and gpu_available() else "libx264"
    if gpu == "nvenc" and codec != "h264_nvenc":
        raise StudioError("NVIDIA NVENC bu makinede kullanılamıyor.")
    config.app.update(video_codec=codec, video_threads=4)
    video.fps = settings["fps"]
    if settings["resolution"] == "720":
        natural_resolution = schema.VideoAspect.to_resolution
        schema.VideoAspect.to_resolution = lambda aspect: tuple(round(value * 2 / 3) for value in natural_resolution(aspect))

    params = schema.VideoParams(
        video_subject=payload["title"], video_language=settings["language"], video_aspect=settings["aspect"],
        voice_name=voice_name, voice_rate=settings["rate"], video_source="local",
        video_transition_mode=settings["transition"] or None, video_fit_mode=settings["fit"],
        image_motion=settings["motion"], bgm_type="custom" if settings["music"] else "",
        bgm_volume=settings["music_gain"], font_name="BeVietnamPro-Bold.ttf", font_size=58,
        subtitle_enabled=settings["subtitles"], subtitle_position="bottom",
        subtitle_display_mode=settings["captions"],
        subtitle_animation="pop_spring" if settings["captions"] == "word_by_word" else "none",
    )
    folder = Path(cleanup.enter_context(TemporaryDirectory(prefix="studio-", dir=utils.storage_dir("local_videos", create=True))))
    return render_scenes(task, video, utils, schema, params, payload, folder, output, codec, cleanup)


if __name__ == "__main__":
    mode, output, result = sys.argv[1:]
    try:
        with ExitStack() as cleanup:
            body = make_result(mode, json.load(sys.stdin), Path(output), cleanup)
    except Exception as exc:
        import traceback
        traceback.print_exc()
        detail = exc.stderr.decode(errors="replace").strip() if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else str(exc)
        body = {"error": detail[-550:] or type(exc).__name__}
    Path(result).write_text(json_text(body), encoding="utf-8")
