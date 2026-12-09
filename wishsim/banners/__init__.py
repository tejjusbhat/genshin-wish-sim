from __future__ import annotations

from ..config import Banner
from .base import BannerRules
from .character import CharacterBanner
from .standard import StandardBanner
from .weapon import WeaponBanner

_RULES: dict[Banner, BannerRules] = {
    Banner.CHARACTER: CharacterBanner(),
    Banner.WEAPON: WeaponBanner(),
    Banner.STANDARD: StandardBanner(),
}


def get_rules(banner: Banner) -> BannerRules:
    return _RULES[banner]


__all__ = ["BannerRules", "get_rules"]
