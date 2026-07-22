"""Color correction for SeedVR2 output (spec §6.3: color correction = wavelet).

Standard StableSR/SUPIR wavelet reconstruction + an AdaIN alternative. Keeps the
model output's high-frequency detail while restoring the input's low-frequency
colour, which removes the slight colour drift SeedVR2 can introduce.

Runs in the embedded env (torch present). Pure torch, device-agnostic.
"""
from __future__ import annotations

import torch
import torch.nn.functional as F


def _wavelet_blur(image: torch.Tensor, radius: int) -> torch.Tensor:
    """Depthwise blur with a fixed 3x3 kernel dilated by `radius`."""
    kernel = torch.tensor(
        [[0.0625, 0.125, 0.0625],
         [0.125, 0.25, 0.125],
         [0.0625, 0.125, 0.0625]],
        dtype=image.dtype, device=image.device,
    )
    kernel = kernel[None, None].repeat(image.shape[1], 1, 1, 1)  # (C,1,3,3)
    image = F.pad(image, (radius,) * 4, mode="replicate")
    return F.conv2d(image, kernel, groups=image.shape[1], dilation=radius)


def _wavelet_decomposition(image: torch.Tensor, levels: int = 5):
    high = torch.zeros_like(image)
    low = image
    for i in range(levels):
        radius = 2 ** i
        blurred = _wavelet_blur(low, radius)
        high = high + (low - blurred)
        low = blurred
    return high, low


def wavelet_reconstruction(content: torch.Tensor, reference: torch.Tensor) -> torch.Tensor:
    """content's high freq + reference's low freq. Inputs (B,C,H,W) float."""
    if content.shape[-2:] != reference.shape[-2:]:
        reference = F.interpolate(reference, size=content.shape[-2:],
                                  mode="bicubic", align_corners=False)
    c_high, _ = _wavelet_decomposition(content.float())
    _, r_low = _wavelet_decomposition(reference.float())
    return (c_high + r_low).to(content.dtype)


def adain_color_fix(content: torch.Tensor, reference: torch.Tensor) -> torch.Tensor:
    """Match per-channel mean/std of `content` to `reference`."""
    if content.shape[-2:] != reference.shape[-2:]:
        reference = F.interpolate(reference, size=content.shape[-2:],
                                  mode="bicubic", align_corners=False)
    c = content.float()
    r = reference.float()
    c_mean = c.mean(dim=(-2, -1), keepdim=True)
    c_std = c.std(dim=(-2, -1), keepdim=True) + 1e-5
    r_mean = r.mean(dim=(-2, -1), keepdim=True)
    r_std = r.std(dim=(-2, -1), keepdim=True) + 1e-5
    return (((c - c_mean) / c_std) * r_std + r_mean).to(content.dtype)


def apply_color_correction(content: torch.Tensor, reference: torch.Tensor,
                           mode: str = "wavelet") -> torch.Tensor:
    if mode == "wavelet":
        return wavelet_reconstruction(content, reference).clamp(0, 1)
    if mode == "adain":
        return adain_color_fix(content, reference).clamp(0, 1)
    return content
