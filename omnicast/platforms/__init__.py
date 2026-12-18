"""Adapter nền tảng. Nạp module ở đây để chúng tự đăng ký vào ``base.REGISTRY``."""
from omnicast.platforms import facebook, mock, tiktok, youtube  # noqa: F401
