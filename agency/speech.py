import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .db import RuleError


VOICES = {
    "en-us": "Sistem · İngilizce (ABD)",
    "Microsoft David Desktop": "Windows · David",
    "Microsoft Zira Desktop": "Windows · Zira",
    "kokoro:am_adam": "Kokoro · Adam",
    "kokoro:am_michael": "Kokoro · Michael",
    "kokoro:af_heart": "Kokoro · Heart",
    "kokoro:bm_george": "Kokoro · George",
    "chatterbox:default": "Chatterbox · Varsayılan ses",
}

CHATTERBOX_FILES = ("conds.pt", "ve.safetensors", "t3_turbo_v1.safetensors", "s3gen_meanflow.safetensors")


def chatterbox_ready():
    python = os.environ.get("AGENCY_CHATTERBOX_PYTHON")
    weights = os.environ.get("AGENCY_CHATTERBOX_WEIGHTS")
    if not python or not weights or not Path(python).is_file():
        return False
    try:
        return all((Path(weights) / name).stat().st_size > 0 for name in CHATTERBOX_FILES)
    except OSError:
        return False


def narrate_chatterbox(text, output, speed):
    from .render import ffmpeg
    python = os.environ.get("AGENCY_CHATTERBOX_PYTHON")
    weights = os.environ.get("AGENCY_CHATTERBOX_WEIGHTS")
    if not chatterbox_ready():
        raise RuleError("Chatterbox için yerel Python yolunu ve tamamlanmış Turbo ağırlıklarını ayarla.")
    inherited = {"PATH", "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "TMPDIR", "HOME",
                 "USERPROFILE", "APPDATA", "LOCALAPPDATA", "CUDA_PATH", "CUDA_VISIBLE_DEVICES", "OMP_NUM_THREADS"}
    env = {name: value for name, value in os.environ.items() if name.upper() in inherited}
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    with TemporaryDirectory(prefix="agency-voice-") as directory:
        raw = Path(directory) / "voice.wav"
        try:
            subprocess.run([python, str(Path(__file__).with_name("chatterbox_worker.py")), str(raw)],
                           input=json.dumps({"text": text, "weights": weights,
                                             "device": os.environ.get("AGENCY_CHATTERBOX_DEVICE", "cpu")}),
                           text=True, capture_output=True, check=True, timeout=150, env=env)
            ffmpeg("-f", "wav", "-i", raw, "-af", f"atempo={speed:.2f}", "-c:a", "pcm_s16le", output)
        except (subprocess.SubprocessError, OSError) as exc:
            raise RuleError("Chatterbox ses üretimi başarısız. Yerel model dosyalarını ve aygıtı kontrol et.") from exc
    return "chatterbox:default"
