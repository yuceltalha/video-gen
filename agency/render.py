from functools import lru_cache
from base64 import b64decode
from io import BytesIO
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import textwrap
import wave
import json
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from .providers import NoRedirect

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

from .db import RuleError
from .editorial import by_id, propose
from .jobs import checkpoint
from .editing import segments
from .production import cut, file_digest, get_asset, project, record_local_cost
from .stock import stock_clip
from .studio import PRESETS, options


WIDTH, HEIGHT = 720, 1280
FPS = 30
AUDIO_RATE = 44_100


def run(command, *, cwd=None, timeout=100):
    return subprocess.run(command, cwd=cwd, timeout=timeout, capture_output=True, check=True)


def ffmpeg(*args, cwd=None, timeout=110):
    return run([get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-y", *map(str, args)],
               cwd=cwd, timeout=timeout)


@lru_cache(maxsize=3)
def choose_encoder(mode):
    if mode == "cpu":
        return "libx264"
    try:
        ffmpeg("-f", "lavfi", "-i", "color=s=720x1280", "-frames:v", 1, "-c:v",
               "h264_nvenc", "-f", "null", "-", timeout=15)
        return "h264_nvenc"
    except (subprocess.SubprocessError, OSError):
        if mode == "nvenc":
            raise RuleError("NVENC is unavailable in the installed FFmpeg or GPU driver") from None
        return "libx264"


def validate_asset(kind, data):
    try:
        if kind == "visual":
            if data[4:8] == b"ftyp":
                with TemporaryDirectory(prefix="agency-import-") as directory:
                    file = Path(directory) / "clip.mp4"
                    file.write_bytes(data)
                    ffmpeg("-xerror", "-f", "mov", "-i", file, "-map", "0:v:0",
                           "-frames:v", 24, "-f", "null", "-", timeout=15)
                return "mp4"
            with Image.open(BytesIO(data)) as image:
                if image.format not in {"JPEG", "PNG"} or image.width * image.height > 24_000_000:
                    raise RuleError("Use a JPEG or PNG image up to 24 megapixels")
                image.verify()
                return image.format.lower()
        with wave.open(BytesIO(data), "rb") as audio:
            duration = audio.getnframes() / audio.getframerate()
            max_duration = 120 if kind == "music" else 30
            if not 1 <= duration <= max_duration or audio.getsampwidth() not in {1, 2, 3, 4}:
                raise RuleError(f"1 ila {max_duration} saniyelik PCM WAV dosyası kullan.")
            return "wav"
    except (UnidentifiedImageError, OSError, wave.Error, EOFError, Image.DecompressionBombError, subprocess.SubprocessError) as exc:
        raise RuleError("The media file is damaged or unsupported") from exc


def narrate_kokoro(text, voice, output, speed=1.0, words=None):
    """Use a self-hosted Kokoro server on loopback; never silently fall back."""
    preset = voice.removeprefix("kokoro:")
    if not re.fullmatch(r"[ab][mf]_[a-z0-9_]{1,40}", preset):
        raise RuleError("Select an English Kokoro voice such as kokoro:am_adam")
    payload = json.dumps({"model": "kokoro", "input": text, "voice": preset,
                          "response_format": "wav", "speed": speed, "stream": False}).encode("utf-8")
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def fetch(path, accept, limit):
        request = Request("http://127.0.0.1:8880" + path, data=payload,
                          headers={"Content-Type": "application/json", "Accept": accept})
        with opener.open(request, timeout=90) as response:
            return response.read(limit)

    try:
        data = None
        if words is not None:
            try:
                response = json.loads(fetch("/dev/captioned_speech", "application/json", 16_300_000))
                data = b64decode(response["audio"], validate=True)
                for item in response.get("timestamps", []):
                    if any(char.isalnum() for char in item["word"]):
                        words.append((item["word"], float(item["start_time"])))
            except HTTPError as exc:
                if exc.code not in {404, 405, 422}:
                    raise
        if data is None:
            data = fetch("/v1/audio/speech", "audio/wav", 12_000_001)
        if not 0 < len(data) <= 12_000_000:
            raise RuleError("Kokoro returned an empty or oversized audio file")
        # Kokoro/FFmpeg can report an unknown RIFF length while streaming.
        with wave.open(BytesIO(data), "rb") as audio:
            rate, channels, width = audio.getframerate(), audio.getnchannels(), audio.getsampwidth()
            pcm = audio.readframes(rate * 31)
        if len(pcm) % (channels * width) or not 1 <= len(pcm) / (rate * channels * width) <= 30:
            raise RuleError("Kokoro seslendirmesi 1 ila 30 saniye sürmeli.")
        with wave.open(str(output), "wb") as audio:
            audio.setparams((channels, width, rate, 0, "NONE", "not compressed"))
            audio.writeframes(pcm)
    except (OSError, wave.Error, EOFError, ValueError, KeyError, TypeError) as exc:
        raise RuleError("Kokoro narration failed. Start the local Kokoro server on port 8880.") from exc
    return voice


def narrate(text, voice, output, speed=1.0, words=None):
    if voice.startswith("kokoro:"):
        return narrate_kokoro(text, voice, output, speed, words)
    if voice == "chatterbox:default":
        from .speech import narrate_chatterbox
        return narrate_chatterbox(text, output, speed)
    request = output.with_suffix(".json")
    try:
        if os.name == "nt":
            from .db import encode
            request.write_text(encode({"text": text, "voice": voice, "path": str(output),
                                       "rate": round((speed - 1) * 10)}), encoding="utf-8")
            script = Path(__file__).with_name("narrate.ps1")
            return run(["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script),
                        str(request)], timeout=35).stdout.decode(errors="replace").strip()
        espeak = shutil.which("espeak-ng")
        if not espeak or not re.fullmatch(r"en(?:-[\w-]+)?", voice):
            raise RuleError("Install espeak-ng and approve an English voice such as en-us")
        run([espeak, "-v", voice, "-s", str(round(157 * speed)), "-w", str(output), "--", text], timeout=35)
        return voice
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise RuleError("Narration failed. Verify that the approved English voice is installed.") from exc
    finally:
        request.unlink(missing_ok=True)


@lru_cache(maxsize=15)
def font(size, bold=False):
    candidates = (["segoeuib.ttf", "DejaVuSans-Bold.ttf"] if bold else ["segoeui.ttf", "DejaVuSans.ttf"])
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def wrapping(value, limit):
    return textwrap.wrap(" ".join(value.split()), width=limit, break_on_hyphens=False)


def illustration(draw, accent, idx, title):
    draw.rounded_rectangle((56, 430, 664, 882), radius=26, fill="#183a33", outline="#39554b", width=2)
    for x in range(82, 660, 44):
        draw.line((x, 454, x, 858), fill="#23483e")
    for y in range(454, 859, 44):
        draw.line((80, y, 640, y), fill="#23483e")
    lighting = any(term in title.casefold() for term in ("lamp", "light", "shadow", "angle"))
    if lighting:
        if idx == 0:
            panels = [(354, 240)]
        elif idx == 1:
            panels = [(354, 150)]
        else:
            panels = [(226, 135), (490, 590)]
        for center, lamp in panels:
            draw.polygon([(lamp, 581), (center - 91, 770), (center + 91, 770)], fill="#3d6650")
            draw.rounded_rectangle((lamp - 22, 554, lamp + 22, 581), 7, fill=accent)
            draw.ellipse((center - 92, 755, center + 92, 800), fill="#284d43")
            draw.ellipse((center - 52, 653, center + 52, 757), fill="#8ca58e")
            draw.ellipse((center - 43 if lamp < center else center - 5, 667,
                          center + 5 if lamp < center else center + 43, 719), fill="#e5e8be")
    else:
        for step, x in enumerate((180, 360, 540)):
            if step != 2:
                draw.line((x + 39, 652, x + 141, 652), fill="#52766a", width=4)
            draw.rounded_rectangle((x - 40, 611, x + 40, 693), radius=16,
                                   fill=accent if step == min(idx, 2) else "#385f50")
            draw.ellipse((x - 11, 641, x + 11, 663), fill="#183a33")


def card(scene, brand, idx, count, caption, visual, target):
    moving = visual and visual.suffix.lower() == ".mp4"
    base = Image.new("RGBA" if moving else "RGB", (WIDTH, HEIGHT), "#11201f")
    draw = ImageDraw.Draw(base)
    accent = brand["accent"]
    for y in range(HEIGHT):
        shade = int(17 + 13 * y / HEIGHT)
        draw.line((0, y, WIDTH, y), fill=(shade - 4, shade + 15, shade + 10))
    draw.line((56, 138, 664, 138), fill="#39554b", width=2)
    draw.text((56, 86), brand["name"][:34].upper(), font=font(27, True), fill=accent)
    draw.text((56, 194), "\n".join(wrapping(scene["title"], 19)), font=font(50, True),
              fill="#f5f8ef", spacing=7)
    if moving:
        draw.rectangle((56, 430, 663, 881), fill=(0, 0, 0, 0))
    elif visual:
        with Image.open(visual) as picture:
            picture = ImageOps.fit(ImageOps.exif_transpose(picture).convert("RGB"), (608, 452))
            base.paste(picture, (56, 430))
    else:
        illustration(draw, accent, idx, scene["script"])
    draw.rounded_rectangle((42, 929, 678, 1130), radius=25, fill="#0b1616")
    draw.multiline_text((360, 1027), caption, font=font(32, True), fill="#f5f8ef",
                        anchor="mm", align="center", spacing=9)
    for i in range(count):
        x = 56 + i * (608 / count)
        draw.rounded_rectangle((x, 1176, x + 608 / count - 9, 1184), radius=4,
                               fill=accent if i <= idx else "#39554b")
    base.save(target)


def timestamp(seconds):
    whole, millis = divmod(round(seconds * 1000), 1000)
    minutes, sec = divmod(whole, 60)
    hour, minute = divmod(minutes, 60)
    return f"{hour:02}:{minute:02}:{sec:02},{millis:03}"


def verified_asset(store, db, asset_id, kind):
    if asset_id is None:
        return None, None
    asset = get_asset(db, asset_id, kind)
    path = store.config.data / asset["path"]
    if not path.is_file() or file_digest(path) != asset["sha256"]:
        raise RuleError("An imported asset is missing or has changed")
    return path, {key: asset[key] for key in ("id", "source", "license", "sha256")}


def encode_segment(card_image, output, length, offset, clip, fade):
    fade_filter = ",fade=t=in:d=0.18:color=0x142722" if fade else ""
    image_input = ["-loop", "1", "-framerate", FPS, "-i", card_image]
    if clip:
        inputs = ["-stream_loop", -1, "-f", "mov", "-i", clip, *image_input]
        graph = ("[0:v]fps=30,scale=608:452:force_original_aspect_ratio=increase,crop=608:452,"
                 "setsar=1,pad=720:1280:56:430[base];[base][1:v]overlay,format=yuv420p" + fade_filter)
        filters = ["-filter_complex_threads", 1, "-filter_complex", graph]
    else:
        inputs = image_input
        filters = ["-vf", "format=yuv420p" + fade_filter]
    ffmpeg(*inputs, *filters, "-ss", f"{offset if clip else 0:.6f}", "-t", f"{length:.6f}", "-an",
           "-c:v", "libx264", "-preset", "ultrafast", output)


def render_media(store, job, brand, scenes, settings=None):
    destination = (store.config.data / "media" / str(job.payload["project"]) /
                   f"cut-{job.payload['revision']}-{job.token}")
    cues, references, voices = [], [], []
    settings = settings or {"preset": "field_notes", "music_id": None}
    width, height = settings.get("resolution", (WIDTH, HEIGHT))
    style = PRESETS[settings["preset"]]
    using_segments = style["transition"] == "fade" or style["stock"]
    with store.connection() as db:
        music, music_ref = verified_asset(store, db, settings["music_id"], "music")
    destination.mkdir(parents=True)
    try:
        with TemporaryDirectory(prefix="agency-render-") as tmp:
            staging = Path(tmp)
            image_list = []
            total = 0
            with wave.open(str(staging / "narration.wav"), "wb") as narration:
                narration.setparams((1, 2, AUDIO_RATE, 0, "NONE", "not compressed"))
                for idx, scene in enumerate(scenes):
                    words = []
                    with store.connection() as db:
                        checkpoint(db, job)
                        visual, visual_ref = verified_asset(store, db, scene["visual_id"], "visual")
                        audio, audio_ref = verified_asset(store, db, scene["audio_id"], "audio")
                    if audio is None:
                        audio = staging / f"raw-{idx}.wav"
                        voices.append(narrate(scene["script"], brand["voice"], audio, brand.get("speed", 1.0), words))
                    normalized = staging / f"normalized-{idx}.wav"
                    ffmpeg("-f", "wav", "-i", audio, "-af",
                           "loudnorm=I=-16:TP=-2.5:LRA=7,alimiter=limit=0.79:level=0:latency=1",
                           "-ar", AUDIO_RATE, "-ac", 1, normalized)
                    with wave.open(str(normalized), "rb") as segment:
                        length = segment.getnframes()
                        narration.writeframes(segment.readframes(length))
                    length = length / AUDIO_RATE
                    if not 1 <= length <= 30:
                        raise RuleError(f"Scene {idx + 1} must contain one to 30 seconds of audio")
                    if not visual and style["stock"] and scene.get("visual_query"):
                        visual, visual_ref = stock_clip(scene["visual_query"], length, destination / f"stock-{idx}.mp4")
                    chunks = segments(scene["caption"], length, style, words)
                    if not chunks:
                        raise RuleError(f"Scene {idx + 1} captions move too quickly for its audio")
                    for j, (start, end, caption) in enumerate(chunks):
                        cues.append((total + start, total + end, caption))
                        image = f"card-{idx}-{j}.png"
                        moving = visual and visual.suffix.lower() == ".mp4"
                        card(scene, brand, idx, len(scenes), "\n".join(wrapping(caption, 26)), visual, staging / image)
                        if using_segments:
                            segment = f"segment-{idx}-{j}.mp4"
                            frames = round((total + end) * FPS) - round((total + start) * FPS)
                            encode_segment(staging / image, staging / segment, frames / FPS, start,
                                           visual if moving else None, style["transition"] == "fade" and idx > 0 and j == 0)
                            image_list.append(f"file '{segment}'")
                        elif moving:
                            raise RuleError("MP4 görseller için Hızlı anlatım veya Stok görüntülü anlatım ön ayarını seç.")
                        else:
                            image_list.extend([f"file '{image}'", f"duration {end - start:.6f}"])
                    total += length
                    references.append({"scene": idx + 1, "visual": visual_ref or {
                        "source": "Studio procedural graphics", "license": "Original project material",
                    }, "audio": audio_ref or {"source": voices[-1], "license": "Local speech engine"}})
            if not 5 <= total <= 90:
                raise RuleError("The full short must run five to 90 seconds")
            if not using_segments:
                image_list.append(image_list[-2])
            (staging / "cards.txt").write_text("\n".join(image_list) + "\n", encoding="ascii")
            video = destination / "video.mp4"
            captions = destination / "captions.srt"
            captions.write_text("".join(f"{i}\n{timestamp(start)} --> {timestamp(end)}\n{caption}\n\n"
                                       for i, (start, end, caption) in enumerate(cues, 1)), encoding="utf-8")
            encoder = choose_encoder(store.config.encoder)
            try:
                music_inputs = (["-stream_loop", -1, "-f", "wav", "-i", music,
                                 "-filter_complex", "[2:a]aresample=44100,aformat=channel_layouts=mono,volume=0.11[bed];"
                                 "[1:a][bed]amix=inputs=2:duration=first:normalize=0,"
                                 "alimiter=limit=0.84:level=0:latency=1[mix]",
                                 "-map", "0:v", "-map", "[mix]"] if music else [])
                ffmpeg("-f", "concat", "-safe", 1, "-i", "cards.txt", "-i", "narration.wav", *music_inputs,
                       "-vf", f"fps={FPS},scale={width}:{height}:flags=lanczos", "-t", f"{total:.6f}", "-c:v", encoder,
                       "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                       "-movflags", "+faststart", video, cwd=staging)
                check = ffmpeg("-xerror", "-i", video, "-af", "volumedetect", "-f", "null", "-")
            except (subprocess.CalledProcessError, TimeoutError) as exc:
                raise RuleError("FFmpeg could not render or decode the video. Check the encoder and assets.") from exc
            streams = check.stderr.decode(errors="replace").split("Stream mapping:", 1)[0]
            audio = re.search(r"max_volume:\s*(-?[\d.]+) dB", check.stderr.decode(errors="replace"))
            duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", streams)
            actual_duration = (int(duration[1]) * 3600 + int(duration[2]) * 60 + float(duration[3])) if duration else 0
            if (f"{width}x{height}" not in streams or not re.search(r"Video: h264", streams) or
                    not re.search(r"Audio: aac", streams) or not audio or not -45 < float(audio[1]) < 0 or
                    abs(actual_duration - total) > 0.2):
                logging.getLogger("agency").warning(
                    "render.qc_failed expected_seconds=%.3f decoded_seconds=%.3f peak_db=%s",
                    total, actual_duration, audio[1] if audio else None,
                )
                raise RuleError("Quality control failed for video dimensions, duration, or narration level")
        return {
            "file": video.relative_to(store.config.data).as_posix(), "sha256": file_digest(video),
            "captions": captions.relative_to(store.config.data).as_posix(), "captions_sha256": file_digest(captions),
            "encoder": encoder, "seconds": round(total, 2), "dimensions": [width, height],
            "target_duration_seconds": settings.get("target_duration_seconds"),
            "caption_count": len(cues), "peak_db": float(audio[1]), "sources": references,
            "production_preset": settings["preset"], "music": music_ref,
            "qc": ["H.264/AAC full decode", "9:16 dimensions", "Non-silent narration", "Caption timing",
                   "Non-duplicated scene narration", "Human fact approval"],
        }
    except BaseException:
        shutil.rmtree(destination)
        raise


def render_job(store, job):
    project_id, revision = job.payload["project"], job.payload["revision"]
    with store.connection() as db:
        checkpoint(db, job)
        item = project(db, project_id)
        current = cut(db, project_id, revision)
        if item["revision"] != revision or by_id(db, current["facts_id"])["status"] != "approved":
            raise RuleError("The cut or its fact approval changed before rendering")
        brand = by_id(db, item["brand_id"])["data"]
        settings = options(db, project_id)
        if any(scene.get("visual_id") and get_asset(db, scene["visual_id"], "visual")["path"].endswith(".mp4")
               for scene in current["scenes"]) and settings["preset"] == "field_notes":
            settings = {**settings, "preset": "explainer"}
    output = render_media(store, job, brand, current["scenes"], settings)

    def commit(db):
        if project(db, project_id)["revision"] != revision or by_id(db, current["facts_id"])["status"] != "approved":
            raise RuleError("The cut changed while rendering")
        video_id = propose(db, "video", str(project_id), {
            "revision": revision, "title": item["topic"], "synthetic": True, **output,
        })
        record_local_cost(db, store.config, f"render:{project_id}:{revision}", "Render",
                          {key: output[key] for key in ("encoder", "seconds", "caption_count")})
        return {"video": video_id, "project": project_id, "encoder": output["encoder"]}
    return commit
