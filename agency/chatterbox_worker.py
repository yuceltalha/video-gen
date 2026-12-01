"""Standalone bridge run by the optional Chatterbox Python environment."""
import json
import sys
import wave


def main():
    from chatterbox.tts_turbo import ChatterboxTurboTTS

    request = json.load(sys.stdin)
    if request["device"] not in {"cpu", "cuda", "mps"}:
        raise ValueError("Invalid Chatterbox device")
    model = ChatterboxTurboTTS.from_local(request["weights"], request["device"])
    waveform = model.generate(request["text"]).detach().cpu().reshape(-1).clamp(-1, 1)
    pcm = (waveform * 32767).short().numpy().astype("<i2").tobytes()
    with wave.open(sys.argv[1], "wb") as file:
        file.setparams((1, 2, model.sr, 0, "NONE", "not compressed"))
        file.writeframes(pcm)


if __name__ == "__main__":
    main()
