"""Restrained, professional color palettes for NetSwitcher."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class ThemePalette:
    key: str
    name: str
    appearance: str  # "dark" | "light"
    bg_app: str
    bg_sidebar: str
    bg_card: str
    bg_well: str
    bg_hover: str
    bg_selected: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_fg: str
    eth_color: str
    eth_fill: str
    wifi_color: str
    wifi_fill: str
    combined_color: str
    ok_color: str
    ok_bg: str
    warn_color: str
    warn_bg: str
    err_color: str
    err_bg: str
    grid_line: str


THEMES: Dict[str, ThemePalette] = {
    "graphite": ThemePalette(
        key="graphite",
        name="Graphite Pro",
        appearance="dark",
        bg_app="#111317",
        bg_sidebar="#15171C",
        bg_card="#191C22",
        bg_well="#121419",
        bg_hover="#22262F",
        bg_selected="#1E2430",
        border="#252932",
        border_strong="#343A46",
        text_primary="#F1F5F9",
        text_secondary="#B8C1D1",
        text_muted="#717C8E",
        accent="#4F8CFF",
        accent_hover="#3B78EB",
        accent_fg="#FFFFFF",
        eth_color="#5B9BFF",
        eth_fill="#18273F",
        wifi_color="#38BDB0",
        wifi_fill="#142C2B",
        combined_color="#8B9BFF",
        ok_color="#4ADE80",
        ok_bg="#13291D",
        warn_color="#EAB308",
        warn_bg="#2B2412",
        err_color="#F87171",
        err_bg="#2E1619",
        grid_line="#20242D",
    ),
    "obsidian_brass": ThemePalette(
        key="obsidian_brass",
        name="Obsidian Brass",
        appearance="dark",
        bg_app="#0F1012",
        bg_sidebar="#141518",
        bg_card="#181A1E",
        bg_well="#111215",
        bg_hover="#22252B",
        bg_selected="#23201B",
        border="#26282E",
        border_strong="#383B44",
        text_primary="#F3F4F6",
        text_secondary="#C0C4CC",
        text_muted="#767B86",
        accent="#D4A054",
        accent_hover="#BD8B42",
        accent_fg="#111215",
        eth_color="#6EA8D8",
        eth_fill="#182531",
        wifi_color="#D4A054",
        wifi_fill="#2C2316",
        combined_color="#C49A6C",
        ok_color="#52C486",
        ok_bg="#14261D",
        warn_color="#D4A054",
        warn_bg="#2B2214",
        err_color="#E06C75",
        err_bg="#2B171A",
        grid_line="#202227",
    ),
    "nordic_slate": ThemePalette(
        key="nordic_slate",
        name="Nordic Slate",
        appearance="dark",
        bg_app="#13171E",
        bg_sidebar="#171C24",
        bg_card="#1C222C",
        bg_well="#141820",
        bg_hover="#252D3A",
        bg_selected="#202A38",
        border="#283140",
        border_strong="#39465B",
        text_primary="#ECEFF4",
        text_secondary="#B8C4D4",
        text_muted="#738299",
        accent="#74A8D8",
        accent_hover="#5C94C7",
        accent_fg="#0E1319",
        eth_color="#74A8D8",
        eth_fill="#1A2939",
        wifi_color="#6BC4B8",
        wifi_fill="#172D2D",
        combined_color="#8FB3D9",
        ok_color="#73C991",
        ok_bg="#162920",
        warn_color="#E5B567",
        warn_bg="#2B2416",
        err_color="#DF737D",
        err_bg="#2C191D",
        grid_line="#232B38",
    ),
    "studio_light": ThemePalette(
        key="studio_light",
        name="Studio Light",
        appearance="light",
        bg_app="#F5F6F8",
        bg_sidebar="#FFFFFF",
        bg_card="#FFFFFF",
        bg_well="#F8F9FB",
        bg_hover="#EEF1F5",
        bg_selected="#EDF3FF",
        border="#E3E7EE",
        border_strong="#CBD2DE",
        text_primary="#111827",
        text_secondary="#4B5563",
        text_muted="#6B7280",
        accent="#2563EB",
        accent_hover="#1D4ED8",
        accent_fg="#FFFFFF",
        eth_color="#2563EB",
        eth_fill="#E4EEFF",
        wifi_color="#0D9488",
        wifi_fill="#DFF5F2",
        combined_color="#4F46E5",
        ok_color="#15803D",
        ok_bg="#E8F8EE",
        warn_color="#B45309",
        warn_bg="#FEF3DC",
        err_color="#B91C1C",
        err_bg="#FDECEC",
        grid_line="#ECEFF4",
    ),
}

THEME_NAME_TO_KEY = {t.name: k for k, t in THEMES.items()}

_LEGACY_THEME_MAP = {
    "obsidian_amber": "obsidian_brass",
    "emerald_ops": "nordic_slate",
    "crimson_carbon": "graphite",
    "arctic_light": "studio_light",
}


def get_theme(key: str) -> ThemePalette:
    mapped = _LEGACY_THEME_MAP.get(key, key)
    return THEMES.get(mapped, THEMES["graphite"])
