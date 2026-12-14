"""Curated color palettes for NetSwitcher."""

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
    warn_color: str
    err_color: str
    grid_line: str


THEMES: Dict[str, ThemePalette] = {
    "obsidian_amber": ThemePalette(
        key="obsidian_amber",
        name="Obsidian Gold",
        appearance="dark",
        bg_app="#0A0B0E",
        bg_sidebar="#0F1117",
        bg_card="#141821",
        bg_well="#0D1017",
        bg_hover="#1D2230",
        border="#232938",
        border_strong="#343D52",
        text_primary="#F8FAFC",
        text_secondary="#CBD5E1",
        text_muted="#64748B",
        accent="#F59E0B",
        accent_hover="#D97706",
        accent_fg="#0A0B0E",
        eth_color="#38BDF8",
        eth_fill="#122B3B",
        wifi_color="#FB7185",
        wifi_fill="#3A1522",
        combined_color="#F59E0B",
        ok_color="#22C55E",
        warn_color="#F59E0B",
        err_color="#EF4444",
        grid_line="#1E2433",
    ),
    "emerald_ops": ThemePalette(
        key="emerald_ops",
        name="Emerald Terminal",
        appearance="dark",
        bg_app="#080D0B",
        bg_sidebar="#0C1310",
        bg_card="#111B17",
        bg_well="#0A100D",
        bg_hover="#182721",
        border="#1D3028",
        border_strong="#2C493D",
        text_primary="#ECFDF5",
        text_secondary="#A7F3D0",
        text_muted="#5C8575",
        accent="#10B981",
        accent_hover="#059669",
        accent_fg="#04120C",
        eth_color="#34D399",
        eth_fill="#103428",
        wifi_color="#FBBF24",
        wifi_fill="#3A2D10",
        combined_color="#2DD4BF",
        ok_color="#34D399",
        warn_color="#FBBF24",
        err_color="#F87171",
        grid_line="#172620",
    ),
    "crimson_carbon": ThemePalette(
        key="crimson_carbon",
        name="Crimson Carbon",
        appearance="dark",
        bg_app="#0B090C",
        bg_sidebar="#110E13",
        bg_card="#17131B",
        bg_well="#0E0B10",
        bg_hover="#231D29",
        border="#2B2332",
        border_strong="#40344A",
        text_primary="#FAF8FC",
        text_secondary="#D6CEE0",
        text_muted="#7A6D88",
        accent="#F43F5E",
        accent_hover="#E11D48",
        accent_fg="#FFFFFF",
        eth_color="#FB923C",
        eth_fill="#3B2111",
        wifi_color="#F43F5E",
        wifi_fill="#3D1320",
        combined_color="#E879F9",
        ok_color="#4ADE80",
        warn_color="#FB923C",
        err_color="#F43F5E",
        grid_line="#241D2B",
    ),
    "arctic_light": ThemePalette(
        key="arctic_light",
        name="Titanium Light",
        appearance="light",
        bg_app="#F1F5F9",
        bg_sidebar="#FFFFFF",
        bg_card="#FFFFFF",
        bg_well="#F8FAFC",
        bg_hover="#E2E8F0",
        border="#DCE3ED",
        border_strong="#CBD5E1",
        text_primary="#0F172A",
        text_secondary="#334155",
        text_muted="#64748B",
        accent="#0F172A",
        accent_hover="#1E293B",
        accent_fg="#FFFFFF",
        eth_color="#0284C7",
        eth_fill="#DBEAFE",
        wifi_color="#EA580C",
        wifi_fill="#FFEDD5",
        combined_color="#0D9488",
        ok_color="#16A34A",
        warn_color="#D97706",
        err_color="#DC2626",
        grid_line="#E2E8F0",
    ),
}

THEME_NAME_TO_KEY = {t.name: k for k, t in THEMES.items()}


def get_theme(key: str) -> ThemePalette:
    return THEMES.get(key, THEMES["obsidian_amber"])
