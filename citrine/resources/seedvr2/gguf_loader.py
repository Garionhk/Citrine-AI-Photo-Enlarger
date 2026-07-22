"""Load SeedVR2 DiT weights from a GGUF file into a torch state_dict.

numz ships the DiT as GGUF (Q4_K_M etc., city96 ComfyUI-GGUF convention: tensor
names are the model's original parameter names). This reads every tensor,
dequantizes quantized types to a float compute dtype, and returns a plain
state_dict the vendored model can `load_state_dict` from.

Depends only on `gguf` (pip) + torch — both in the embedded env.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch

log = logging.getLogger(__name__)


def load_gguf_state_dict(
    path: str | Path, compute_dtype: torch.dtype = torch.float16
) -> dict[str, torch.Tensor]:
    import gguf

    reader = gguf.GGUFReader(str(path))
    state: dict[str, torch.Tensor] = {}

    for tensor in reader.tensors:
        name = tensor.name
        qtype = tensor.tensor_type
        try:
            if qtype in (gguf.GGMLQuantizationType.F32,
                         gguf.GGMLQuantizationType.F16):
                arr = np.asarray(tensor.data)
            else:
                # dequantize quantized blocks (Q4_K_M, Q5_K, Q8_0, …) → float32
                arr = gguf.quants.dequantize(tensor.data, qtype)
            t = torch.from_numpy(arr.copy())
            # GGUF stores shape reversed relative to torch
            shape = tuple(reversed([int(d) for d in tensor.shape]))
            if shape and t.numel() == int(np.prod(shape)):
                t = t.reshape(shape)
            state[name] = t.to(compute_dtype)
        except Exception as e:  # noqa: BLE001
            log.warning("GGUF tensor %s (%s) failed: %s", name, qtype, e)
            raise
    log.info("Loaded %d tensors from %s", len(state), Path(path).name)
    return state


def gguf_metadata(path: str | Path) -> dict:
    import gguf

    reader = gguf.GGUFReader(str(path))
    meta: dict = {}
    for key, field in reader.fields.items():
        try:
            meta[key] = field.contents()
        except Exception:
            meta[key] = None
    return meta
