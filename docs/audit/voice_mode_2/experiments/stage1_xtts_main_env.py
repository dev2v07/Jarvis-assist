"""Stage 1 check in the MAIN Jarvis env: XTTS via the TTS API object, voice
latents computed once from the Fish reference, optional int8 GPT.
Prints RTF and whether audio has NaN.  Read-only for Jarvis data."""

import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[4]
REF = ROOT / "backend/voice_engine/voice_refs/jarvis_fish_reference.wav"
INT8 = "--int8" in sys.argv

from TTS.api import TTS  # noqa: E402

began = time.perf_counter()
api = TTS("tts_models/multilingual/multi-dataset/xtts_v2")
model = api.synthesizer.tts_model
THREADS = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--threads=")), "12"))
print("threads before", torch.get_num_threads()); torch.set_num_threads(THREADS)
if "--eager" in sys.argv:
    for module in model.gpt.modules():
        cfg = getattr(module, "config", None)
        if cfg is not None and hasattr(cfg, "_attn_implementation"):
            cfg._attn_implementation = "eager"
    print("attn eager", flush=True)
print("load", round(time.perf_counter() - began, 1), "threads", torch.get_num_threads(), flush=True)
began = time.perf_counter()
gpt, spk = model.get_conditioning_latents(audio_path=[str(REF)])
gpt, spk = gpt.clone(), spk.clone()
print("latents", round(time.perf_counter() - began, 2), flush=True)
if INT8:
    from transformers.pytorch_utils import Conv1D

    def to_linear(module):
        for name, child in module.named_children():
            if isinstance(child, Conv1D):
                linear = torch.nn.Linear(child.weight.shape[0], child.weight.shape[1])
                linear.weight.data = child.weight.data.t().contiguous()
                linear.bias.data = child.bias.data
                setattr(module, name, linear)
            else:
                to_linear(child)

    to_linear(model.gpt)
    torch.quantization.quantize_dynamic(model.gpt, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)
for text in ("Да, сэр.", "Небо кажется голубым, потому что воздух сильнее рассеивает коротковолновый синий свет."):
    began = time.perf_counter()
    with torch.no_grad():
        out = model.inference(text, "ru", gpt, spk, temperature=0.7, enable_text_splitting=True)
    wav = np.asarray(out["wav"], dtype="float32")
    spent = time.perf_counter() - began
    print(f"chars={len(text)} audio={len(wav)/24000:.2f}s synth={spent:.2f}s rtf={spent/(len(wav)/24000):.2f} "
          f"nan={bool(np.isnan(wav).any())} peak={float(np.abs(wav).max()):.2f}", flush=True)

