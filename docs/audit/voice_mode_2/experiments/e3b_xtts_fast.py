"""E3b: can XTTS v2 with the Fish reference reach real time on this PC?

Isolated venv .research/venv_dml (torch 2.4.1 + torch-directml + TTS 0.22.0 +
transformers 4.40.2).  Uses the already-downloaded XTTS v2 checkpoint
(read-only) and .research/fish_reference_24s.wav.  Jarvis is not touched.

Speed levers measured separately:
  * conditioning latents computed ONCE per voice (instead of per phrase);
  * device: CPU (all cores) vs AMD GPU through DirectML;
  * streaming (inference_stream): time to first audio chunk.

Usage: python e3b_xtts_fast.py <repo-root> <out-dir> cpu|cpuq|dml [threads]
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

ROOT = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve()
DEVICE = sys.argv[3]
THREADS = int(sys.argv[4]) if len(sys.argv) > 4 else 0
SAMPLES = OUT / "samples"
SAMPLES.mkdir(parents=True, exist_ok=True)
PHRASES = json.loads((Path(__file__).with_name("e3_phrases.json")).read_text(encoding="utf-8"))
REFERENCE = ROOT / ".research" / "fish_reference_24s.wav"
MODEL_DIR = Path(os.environ["LOCALAPPDATA"]) / "tts" / "tts_models--multilingual--multi-dataset--xtts_v2"


def main() -> int:
    from TTS.tts.configs.xtts_config import XttsConfig
    from TTS.tts.models.xtts import Xtts

    if DEVICE == "dml":  # inference_mode tensors break on DirectML; no_grad is used instead
        for name in ("inference", "inference_stream"):
            method = getattr(Xtts, name)
            setattr(Xtts, name, getattr(method, "__wrapped__", method))
    if THREADS:
        torch.set_num_threads(THREADS)
    result = {"device": DEVICE, "threads": torch.get_num_threads(), "torch": torch.__version__, "rows": []}
    began = time.perf_counter()
    config = XttsConfig()
    config.load_json(str(MODEL_DIR / "config.json"))
    model = Xtts.init_from_config(config)
    model.load_checkpoint(config, checkpoint_dir=str(MODEL_DIR), use_deepspeed=False)
    model.eval()
    result["load_s"] = round(time.perf_counter() - began, 2)

    # Voice latents once, on CPU (the library wraps this in inference_mode,
    # which DirectML cannot handle); then reused for every phrase.
    began = time.perf_counter()
    gpt_cond_latent, speaker_embedding = model.get_conditioning_latents(audio_path=[str(REFERENCE)])
    gpt_cond_latent, speaker_embedding = gpt_cond_latent.clone(), speaker_embedding.clone()
    result["latents_s"] = round(time.perf_counter() - began, 2)
    if DEVICE == "cpuq":  # int8 dynamic quantization of the autoregressive GPT (CPU only)
        from transformers.pytorch_utils import Conv1D

        def to_linear(module):
            for child_name, child in module.named_children():
                if isinstance(child, Conv1D):
                    linear = torch.nn.Linear(child.weight.shape[0], child.weight.shape[1])
                    linear.weight.data = child.weight.data.t().contiguous()
                    linear.bias.data = child.bias.data
                    setattr(module, child_name, linear)
                else:
                    to_linear(child)

        to_linear(model.gpt)
        torch.quantization.quantize_dynamic(model.gpt, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)
    if DEVICE == "dml":
        import torch_directml

        target = torch_directml.device()
        result["gpu"] = torch_directml.device_name(0)
        model.to(target)
        gpt_cond_latent, speaker_embedding = gpt_cond_latent.to(target), speaker_embedding.to(target)

    def full(text):
        with torch.no_grad():
            out = model.inference(text, "ru", gpt_cond_latent, speaker_embedding, temperature=0.7,
                                  enable_text_splitting=True)
        return np.asarray(out["wav"].cpu() if hasattr(out["wav"], "cpu") else out["wav"], dtype="float32")

    def stream(text):
        began = time.perf_counter()
        first, chunks = None, []
        with torch.no_grad():
            for chunk in model.inference_stream(text, "ru", gpt_cond_latent, speaker_embedding,
                                                stream_chunk_size=20, enable_text_splitting=True):
                if first is None:
                    first = time.perf_counter() - began
                chunks.append(chunk.cpu().numpy().astype("float32"))
        return first, np.concatenate(chunks) if chunks else np.zeros(1, dtype="float32")

    full("РџСЂРѕРІРµСЂРєР°.")  # warm-up
    for item in PHRASES:
        name, text = item["name"], item["text"]
        row = {"name": name, "chars": len(text)}
        try:
            began = time.perf_counter()
            audio = full(text)
            row["synth_s"] = round(time.perf_counter() - began, 2)
            row["audio_s"] = round(len(audio) / 24000, 2)
            row["rtf"] = round(row["synth_s"] / max(row["audio_s"], 0.01), 2)
            sf.write(str(SAMPLES / f"xtts_{DEVICE}_{name}.wav"), audio, 24000)
        except Exception as error:  # noqa: BLE001 - recorded per phrase
            row["full_error"] = f"{type(error).__name__}: {str(error)[:200]}"
        try:
            began = time.perf_counter()
            first, audio = stream(text)
            row["stream_first_audio_s"] = round(first, 2) if first is not None else None
            row["stream_total_s"] = round(time.perf_counter() - began, 2)
            row["stream_rtf"] = round(row["stream_total_s"] / max(len(audio) / 24000, 0.01), 2)
        except Exception as error:  # noqa: BLE001
            row["stream_error"] = f"{type(error).__name__}: {str(error)[:200]}"
        result["rows"].append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    label = f"{DEVICE}{THREADS or ''}"
    (OUT / f"e3b_xtts_{label}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUMMARY", json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

