"""Vendored SeedVR2 inference code lands here (populated by fetch_vendor.py).

Kept out of git (see .gitignore). Two possible subpackages, resolved by
seedvr2_infer.resolve_binding():

  vendor/seedvr2_numz/       core inference from numz/ComfyUI-SeedVR2_VideoUpscaler
  vendor/seedvr_bytedance/   fallback from ByteDance-Seed/SeedVR

Until one is present, the pipeline uses seedvr2_infer.FallbackBinding.
"""
