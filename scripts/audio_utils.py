"""Audio loading and cutting shared by the speech-to-text scripts. Import before torch."""
import os

# ROCm (gfx1151): without these, every new batch shape triggers a slow MIOpen kernel search
# (~80 s/batch). With them, the GPU runs at RTF ~0.05 vs ~0.13 on CPU. Must be set before importing torch.
os.environ.setdefault("MIOPEN_FIND_MODE", "FAST")
os.environ.setdefault("TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL", "1")

import numpy as np  # noqa: E402
import soundfile as sf  # noqa: E402
import soxr  # noqa: E402

SR = 16000


def load_mono_16k(path):
    audio, sr = sf.read(path, dtype="float32", always_2d=True)
    audio = audio.mean(axis=1)
    if sr != SR:
        audio = soxr.resample(audio, sr, SR)
    return audio


def split_on_silence(audio, min_s, max_s, frame_s=0.03):
    """Cut at the quietest 30 ms frame between min_s and max_s after the previous cut."""
    hop = int(frame_s * SR)
    n = len(audio) // hop
    rms = np.sqrt(np.mean(audio[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-10)
    # smooth over ~150 ms so we cut inside pauses, not between syllables
    rms = np.convolve(rms, np.ones(5) / 5, mode="same")
    cuts, start = [0], 0
    while (len(audio) - start) / SR > max_s:
        lo = start // hop + int(min_s / frame_s)
        hi = start // hop + int(max_s / frame_s)
        idx = lo + int(np.argmin(rms[lo:hi]))
        start = idx * hop + hop // 2
        cuts.append(start)
    cuts.append(len(audio))
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]


def ts(sec):
    sec = int(sec)
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"
