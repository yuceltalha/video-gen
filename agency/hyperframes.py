"""Experimental local HyperFrames production. Authored JavaScript runs only in Docker."""
from array import array
from base64 import b64decode
from datetime import timedelta
from html import escape
from io import BytesIO
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from uuid import uuid4
import wave

from .engine import SERVICES, ffmpeg, gpu_available, read_json
from .scenes import build_scenes
from .store import ROOT, StudioError


RESOURCES = ROOT / "experiments" / "hyperframes"
IMAGE = "video-gen/hyperframes:0.10.9"
FPS, RATE = 30, 24000
EFFECTS = {"pop": (250, .14), "pulse": (620, .22), "tick": (920, .09), "chime": (523.25, .38)}
ACTIONS = {"walk", "interact", "surprise"}
EXAMPLES = {"knuckles", "ocean", "parcel"}


def validate_options(source):
    options = source.get("hyperframes", {})
    if not isinstance(options, dict):
        raise StudioError("HyperFrames ayarları bir JSON nesnesi olmalı.")
    if "code" in options and (not isinstance(options["code"], str) or len(options["code"]) > 100_000):
        raise StudioError("HyperFrames code alanı geçersiz.")
    if "sfx" in options and not isinstance(options["sfx"], bool):
        raise StudioError("HyperFrames ses efekti ayarı true veya false olmalı.")
    if "example" in options and (not isinstance(options["example"], str) or options["example"] not in EXAMPLES):
        raise StudioError("Bilinmeyen HyperFrames örneği.")
    for scene in source.get("scenes", []):
        visual = scene.get("visual", {})
        if not isinstance(visual, dict):
            raise StudioError("Sahne visual alanı bir JSON nesnesi olmalı.")
        for key in ("label", "setting", "costume", "direction", "shot"):
            if key in visual and (not isinstance(visual[key], str) or len(visual[key]) > 480):
                raise StudioError(f"Sahne {key} alanı geçersiz.")
        for key, names in (("actions", ACTIONS), ("effects", EFFECTS)):
            entries = visual.get(key, [])
            if not isinstance(entries, list) or len(entries) > 24:
                raise StudioError(f"Sahne {key} listesi geçersiz.")
            for entry in entries:
                if (not isinstance(entry, dict) or not isinstance(entry.get("type"), str) or entry["type"] not in names
                        or type(entry.get("at")) not in (int, float) or not 0 <= entry["at"] <= 1):
                    raise StudioError(f"Sahne {key} türünü ve 0–1 zamanını kontrol et.")
    return options


def speech(text, voice, speed):
    data = read_json(SERVICES["kokoro"] + "/dev/captioned_speech", {
        "model": "kokoro", "input": text, "voice": voice, "speed": speed,
        "response_format": "wav", "stream": False, "return_timestamps": True,
    }, timeout=110)
    with wave.open(BytesIO(b64decode(data["audio"], validate=True)), "rb") as track:
        if (track.getnchannels(), track.getsampwidth(), track.getframerate()) != (1, 2, RATE):
            raise StudioError("Kokoro 24 kHz mono PCM döndürmeli.")
        samples = array("h")
        samples.frombytes(track.readframes(RATE * 120))
    if not samples or not data.get("timestamps"):
        raise StudioError("Kokoro ses veya altyazı zaman damgası üretmedi.")
    return samples, data["timestamps"]


def captions(timestamps, offset, duration):
    words = []
    for stamp in timestamps:
        token = stamp["word"].strip()
        start = max(float(stamp["start_time"]), 0)
        end = min(float(stamp["end_time"]), duration)
        if token and start < end:
            words.append((token, start + offset, end + offset))
    group = []
    for word in words:
        attaches = word[0][0] in ",.;:!?\u2019'"
        if group and not attaches and (len(caption_text(group + [word])) > 33 or len(group) >= 6):
            yield group[0][1], group[-1][2], caption_text(group)
            group = []
        group.append(word)
        if word[0].endswith((".", "!", "?")):
            yield group[0][1], group[-1][2], caption_text(group)
            group = []
    if group:
        yield group[0][1], group[-1][2], caption_text(group)


def caption_text(group):
    phrase = " ".join(item[0] for item in group)
    phrase = re.sub(r"\s+([,.;:!?])", r"\1", phrase)
    return re.sub(r"\s*(['’])\s*(s|t|re|ve|ll|d|m)\b", r"\1\2", phrase)


def apply_effects(samples, effects):
    for effect in effects:
        start = round(len(samples) * effect["at"])
        freq, length = EFFECTS[effect["type"]]
        for index in range(min(round(length * RATE), len(samples) - start)):
            t = index / RATE
            envelope = min(t * 260, 1) * (1 - t / length) ** 2
            oscillator = math.sin(math.tau * freq * t) + .35 * math.sin(math.tau * freq * 2.01 * t)
            samples[start + index] = max(-32768, min(32767, samples[start + index] + int(1900 * envelope * oscillator)))


def prepare(payload, directory, advance):
    from edge_tts.srt_composer import Subtitle, compose

    source, settings = payload["source"], payload["settings"]
    options = validate_options(source)
    scenes = build_scenes(payload)
    if not scenes or len(scenes) > 20:
        raise StudioError("HyperFrames için 1–20 İngilizce sahne gerekli.")
    instructions = {" ".join(scene["script"].split()): scene.get("visual", {})
                    for scene in source.get("scenes", [])}
    cursor = 0
    metadata, subtitles = [], []
    (directory / "assets").mkdir()
    voice = settings.get("voice", "am_adam")
    if not voice.startswith(("am_", "af_", "bm_", "bf_")):
        voice = "am_adam"
    with wave.open(str(directory / "assets" / "narration.wav"), "wb") as narration:
        narration.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        for index, scene in enumerate(scenes):
            samples, timestamps = speech(scene["script"], voice, settings["rate"])
            start = cursor / RATE
            visual = instructions.get(" ".join(scene["script"].split()), {})
            if options.get("sfx"):
                apply_effects(samples, visual.get("effects", []))
            frame_samples = RATE // FPS
            pad = -len(samples) % frame_samples
            length = (len(samples) + pad) / RATE
            if settings.get("subtitles", True):
                subtitles.extend(captions(timestamps, start, length))
            narration.writeframesraw(samples.tobytes() + bytes(pad * 2))
            cursor += len(samples) + pad
            if cursor > RATE * 180:
                raise StudioError("Deneysel mod en çok 180 saniyelik anlatımı destekliyor.")
            metadata.append({"index": index, "title": scene["title"], "start": start, "end": cursor / RATE,
                             "visual": visual, "first_frame": round(start * FPS), "end_frame": cursor // frame_samples})
            advance(8 + round(20 * (index + 1) / len(scenes)), f"Anlatım {index + 1}/{len(scenes)}")
    duration = cursor / RATE
    project = {"title": payload["title"], "duration": duration, "scenes": metadata}
    (directory / "production.js").write_text("window.PRODUCTION=" + json.dumps(project, ensure_ascii=True) + ";", encoding="utf-8")
    for filename in ("pixels.js", "frame.js"):
        shutil.copyfile(RESOURCES / filename, directory / filename)
    fallback = RESOURCES / (options.get("example", "default") + ".js")
    (directory / "animation.js").write_text(options.get("code") or fallback.read_text(encoding="utf-8"), encoding="utf-8")
    (directory / "index.html").write_text(composition(payload["title"], duration, subtitles), encoding="utf-8")
    srt = compose([Subtitle(index, timedelta(seconds=begin), timedelta(seconds=end), caption)
                   for index, (begin, end, caption) in enumerate(subtitles, 1)])
    return project, srt


def composition(title, duration, subtitles):
    captions_html = "\n".join(
        f'<div class="clip caption" id="cue-{i}" data-start="{start:.6f}" data-duration="{end-start:.6f}" '
        f'data-track-index="2"><span>{escape(caption)}</span></div>'
        for i, (start, end, caption) in enumerate(subtitles, 1))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; media-src 'self'; img-src 'self' data:; font-src data:; connect-src 'none'; object-src 'none'; frame-src 'none'">
<title>{escape(title)}</title>
<style>
body {{ margin:0; width:1080px; height:1920px; overflow:hidden; background:#161923; }}
#root {{ position:relative; width:1080px; height:1920px; overflow:hidden; }}
canvas {{ position:absolute; inset:0; width:100%; height:100%; image-rendering:pixelated; }}
.caption {{ position:absolute; left:95px; right:95px; bottom:245px; text-align:center; z-index:4; }}
.caption span {{ display:inline-block; background:#141826; color:#fff3d5; padding:16px 24px;
  border-bottom:4px solid #9a7859; font:700 45px/1.19 'DejaVu Sans',sans-serif; }}
</style></head><body>
<main id="root" data-composition-id="main" data-width="1080" data-height="1920" data-fps="30" data-start="0" data-duration="{duration:.6f}">
<canvas id="animation" width="180" height="320"></canvas>
<audio class="clip" id="narration" src="assets/narration.wav" data-start="0" data-duration="{duration:.6f}" data-track-index="1" data-volume="1"></audio>
{captions_html}
</main>
<script src="gsap.js"></script><script src="production.js"></script><script src="pixels.js"></script>
<script src="animation.js"></script><script src="frame.js"></script>
<script>
const timeline = gsap.timeline({{paused: true}});
timeline.to({{clock: 0}}, {{clock: {duration:.6f}, duration: {duration:.6f}, ease: "none"}});
window.__timelines = window.__timelines || {{}};
window.__timelines["main"] = timeline;
</script>
</body></html>"""


def docker_args(name, project, scratch):
    return ["docker", "run", "--pull=never", "--rm", "--name", name, "--network", "none", "--read-only",
            "--user", "1000:1000", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--init", "--pids-limit", "1024",
            "--memory", "5g", "--cpus", "6", "--shm-size", "384m", "--tmpfs", "/tmp:rw,nosuid,nodev,size=3g",
            "--mount", f"type=bind,source={project},target=/input,readonly",
            "--mount", f"type=bind,source={scratch},target=/result", IMAGE]


def read_gpu():
    try:
        sample = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=utilization.gpu,utilization.encoder,memory.used", "--format=csv,noheader,nounits"],
            text=True, timeout=3).splitlines()[0]
        return [float(value.strip()) for value in sample.split(",")]
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def sample_resources(stop, name, counters):
    while not stop.is_set():
        gpu = read_gpu()
        if gpu:
            counters["gpu"].append(gpu)
        try:
            stats = subprocess.check_output(["docker", "stats", "--no-stream", "--format",
                                             "{{.CPUPerc}},{{.MemUsage}}", name],
                                            text=True, timeout=5, stderr=subprocess.DEVNULL)
            match = re.search(r"([\d.]+)%,\s*([\d.]+)\s*(KiB|MiB|GiB)", stats)
            if match:
                counters["docker"].append([float(match[1]), float(match[2]) * {"KiB": 1 / 1024, "MiB": 1, "GiB": 1024}[match[3]]])
        except (OSError, subprocess.SubprocessError):
            pass
        stop.wait(1)


def render(payload, output, advance=lambda *_: None, *, workers=2, snapshot=False):
    started = time.perf_counter()
    try:
        if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=10).returncode:
            raise StudioError("HyperFrames konteyner imajı eksik. Deney kurulumunu README’den tamamla.")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise StudioError("Yerel Docker servisine ulaşılamadı.") from exc
    advance(5, "Kokoro anlatımı")
    with TemporaryDirectory(prefix="hf-isolated-") as working:
        project, scratch = Path(working) / "project", Path(working) / "result"
        project.mkdir()
        scratch.mkdir()
        timeline, srt = prepare(payload, project, advance)
        prepared = time.perf_counter()
        name = "video-gen-hf-" + uuid4().hex[:12]
        arguments = docker_args(name, project, scratch)
        progress, samples = Event(), {"gpu": [], "docker": []}
        monitor = Thread(target=sample_resources, args=(progress, name, samples), daemon=True)
        monitor.start()
        advance(33, "HyperFrames kareleri işliyor")
        try:
            with (output / "engine.log").open("w", encoding="utf-8") as log:
                with subprocess.Popen(arguments + ["render", "--fps", str(FPS), "--workers", str(workers),
                                                      "--quality", "high", "--no-browser-gpu", "-o", "/result/capture.mp4"],
                                      stdout=log, stderr=subprocess.STDOUT) as child:
                    deadline = time.monotonic() + 1500
                    shown = 33
                    while child.poll() is None:
                        if time.monotonic() > deadline:
                            child.kill()
                            raise StudioError("HyperFrames zaman sınırına ulaştı.")
                        with (output / "engine.log").open("rb") as stream:
                            stream.seek(max(0, (output / "engine.log").stat().st_size - 7000))
                            tail = stream.read().decode(errors="replace")
                        values = re.findall(r'@hf-progress [^\r\n]*"pct":(\d{1,3})', tail)
                        if values:
                            value = min(88, 33 + round(int(values[-1]) * .55))
                            if value > shown:
                                shown = value
                                advance(value, "HyperFrames kareleri işliyor")
                        time.sleep(.8)
                    if child.returncode:
                        raise StudioError("HyperFrames render başarısız. Üretim günlüğünü kontrol et.")
            container_time = time.perf_counter() - prepared
            captured = scratch / "capture.mp4"
            if not captured.is_file() or captured.is_symlink() or not captured.resolve().is_relative_to(scratch.resolve()):
                raise StudioError("HyperFrames video dosyası üretmedi.")
            with captured.open("rb") as stream:
                if stream.read(8)[4:] != b"ftyp":
                    raise StudioError("HyperFrames geçerli bir MP4 üretmedi.")
            advance(90, "MP4 doğrulanıyor")
            video = output / "video.mp4"
            encoder = "HyperFrames/libx264"
            gpu_start = read_gpu()
            gpu_samples = []
            if payload["settings"].get("gpu") != "cpu" and gpu_available():
                done = Event()

                def encoding_usage():
                    while not done.is_set():
                        sample = read_gpu()
                        if sample:
                            gpu_samples.append(sample)
                        done.wait(.18)

                observer = Thread(target=encoding_usage, daemon=True)
                observer.start()
                try:
                    ffmpeg("-i", captured, "-c:v", "h264_nvenc", "-preset", "p6", "-cq", "17",
                           "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", video, timeout=180)
                    encoder = "h264_nvenc"
                except subprocess.CalledProcessError:
                    if payload["settings"].get("gpu") == "nvenc":
                        raise
                finally:
                    done.set()
                    observer.join()
            elif payload["settings"].get("gpu") == "nvenc":
                raise StudioError("NVIDIA NVENC bu makinede kullanılamıyor.")
            if encoder != "h264_nvenc":
                shutil.copyfile(captured, video)
            ffmpeg("-xerror", "-i", video, "-f", "null", "-", timeout=180)
            ffmpeg("-ss", min(.9, timeline["duration"] / 3), "-i", video,
                   "-frames:v", 1, "-vf", "scale=480:-2", output / "kapak.jpg")
            if srt:
                (output / "altyazi.srt").write_text(srt, encoding="utf-8")
            if snapshot:
                for scene in timeline["scenes"]:
                    for mark, at in (("mid", (scene["start"] + scene["end"]) / 2), ("cut", scene["start"] + .13)):
                        ffmpeg("-ss", at, "-i", video, "-frames:v", 1, "-vf", "scale=360:640",
                               output / f"scene-{scene['index'] + 1}-{mark}.png")
        finally:
            progress.set()
            monitor.join()
            try:
                subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=12)
            except (OSError, subprocess.TimeoutExpired):
                pass
    gpu_values = samples["gpu"] + gpu_samples
    cpu = [reading[0] for reading in samples["docker"]]
    timings = {"prepare_seconds": round(prepared - started, 2), "hyperframes_seconds": round(container_time, 2),
               "total_seconds": round(time.perf_counter() - started, 2), "output_bytes": video.stat().st_size,
               "cpu_samples": len(cpu), "cpu_average_pct": round(sum(cpu) / len(cpu), 1) if cpu else None,
               "cpu_peak_pct": max(cpu, default=None), "ram_peak_mib": max((reading[1] for reading in samples["docker"]), default=None),
               "gpu_samples": len(gpu_values), "gpu_peak_pct": max((reading[0] for reading in gpu_values), default=None),
               "nvenc_peak_pct": max((reading[1] for reading in gpu_samples), default=None),
               "vram_baseline_mib": gpu_start[2] if gpu_start else None,
               "vram_peak_mib": max((reading[2] for reading in gpu_values), default=None)}
    (output / "kaynaklar.json").write_text(json.dumps({"engine": "HyperFrames 0.10.9", "encoder": encoder,
        "fps": FPS, "external_visual_assets": [], "scenes": timeline["scenes"], "metrics": timings},
        ensure_ascii=False, indent=2), encoding="utf-8")
    advance(99, "Video kaydedildi")
    return {"videos": [{"mp4": "video.mp4", "poster": "kapak.jpg", "subtitles": "altyazi.srt" if srt else None,
                        "duration": timeline["duration"]}]}
