#!/usr/bin/env python3
"""Generate DesignKit's theme pair from the vendored Apple Systems token files.

    --sync --design-system DIR   copy DIR/tokens/semantic.json, DIR/tokens.json,
                                 DIR/tokens/type-scales.json and DIR/platform.css into
                                 Scripts/token-sources/, record DIR's git commit in
                                 SOURCE.md, then regenerate
    --check                      regenerate in memory and fail (exit 1) if the committed
                                 Swift differs
    (no flags)                   regenerate Sources/DesignKitThemes/Themes/Theme+ReadyRoom.swift,
                                 Sources/DesignKitTokens/Size+Layout.swift,
                                 Sources/DesignKitTokens/Tokens+Generated.swift,
                                 Sources/DesignKitTokens/Palette+Generated.swift and
                                 Sources/DesignKitTokens/SemanticPalette+Generated.swift

Exit 2 when a token or alias cannot be resolved. Standard library only.
"""
import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SOURCES_DIR = SCRIPTS_DIR / "token-sources"
OUTPUT = SCRIPTS_DIR.parent / "Sources" / "DesignKitThemes" / "Themes" / "Theme+ReadyRoom.swift"
LAYOUT_OUTPUT = SCRIPTS_DIR.parent / "Sources" / "DesignKitTokens" / "Size+Layout.swift"
TOKENS_OUTPUT = SCRIPTS_DIR.parent / "Sources" / "DesignKitTokens" / "Tokens+Generated.swift"
PALETTE_OUTPUT = SCRIPTS_DIR.parent / "Sources" / "DesignKitTokens" / "Palette+Generated.swift"
SEMANTIC_OUTPUT = SCRIPTS_DIR.parent / "Sources" / "DesignKitTokens" / "SemanticPalette+Generated.swift"

# The design system's theme keys are historical: "light" is the DARK base theme,
# "root-light" is the light theme. A value missing from root-light inherits the base.
DARK = "light"
LIGHT = "root-light"
SOURCE_FILES = ("semantic.json", "tokens.json", "type-scales.json", "platform.css")

# Design-system layout token -> Tokens.Size.Layout member. tokens.json carries the
# layout-* family (inside its "spacing" group); platform.css carries the two it had
# no room for (inspector ideal and step). Every row is explicit and reviewable.
LAYOUT_MAP = {
    "layout-window-w": "windowWidth",
    "layout-window-h": "windowHeight",
    "layout-window-min-w": "windowMinWidth",
    "layout-window-min-h": "windowMinHeight",
    "layout-sidebar-min": "sidebarMin",
    "layout-sidebar-ideal": "sidebarIdeal",
    "layout-sidebar-max": "sidebarMax",
    "layout-detail-min": "detailMin",
    "layout-inspector-min": "inspectorMin",
    "layout-inspector-ideal": "inspectorIdeal",
    "layout-inspector-max": "inspectorMax",
    "layout-inspector-step": "inspectorStep",
    "layout-popover-w": "popoverWidth",
    "layout-popover-max-h": "popoverMaxHeight",
    "layout-sheet-w": "sheetWidth",
    "layout-sheet-max-h": "sheetMaxHeight",
}

# Design-system scalar token -> (Swift enum, member, kind). kind: "double" (px or a bare
# number), "int" (a weight) or "stack" (a CSS font list). Constants with no token
# (Tracking.tight, Size.*) stay hand-written in their enums. Every row is reviewable.
SCALAR_MAP = [
    ("Spacing", "xxxs", "sp-xxxs", "double"), ("Spacing", "xxs", "sp-xxs", "double"),
    ("Spacing", "xs", "sp-xs", "double"), ("Spacing", "sm", "sp-sm", "double"),
    ("Spacing", "smMd", "sp-smMd", "double"), ("Spacing", "md", "sp-md", "double"),
    ("Spacing", "lg", "sp-lg", "double"), ("Spacing", "xl", "sp-xl", "double"),
    ("Spacing", "xxl", "sp-xxl", "double"), ("Spacing", "xxxl", "sp-xxxl", "double"),
    ("Spacing", "cardPadding", "sp-card-padding", "double"), ("Spacing", "section", "sp-section", "double"),
    ("Spacing", "content", "sp-content", "double"),
    ("Shape", "radiusXS", "radius-xs", "double"), ("Shape", "radiusSM", "radius-sm", "double"),
    ("Shape", "radiusMD", "radius-md", "double"), ("Shape", "radiusLG", "radius-lg", "double"),
    ("Shape", "radiusXL", "radius-xl", "double"), ("Shape", "radiusXXL", "radius-xxl", "double"),
    ("Shape", "radiusChip", "radius-chip", "double"), ("Shape", "radiusWindow", "radius-window", "double"),
    ("Shape", "radiusFull", "radius-full", "double"),
    ("Shape", "strokeHairline", "stroke-hairline", "double"), ("Shape", "strokeThin", "stroke-thin", "double"),
    ("Shape", "strokeMedLight", "stroke-med-light", "double"), ("Shape", "strokeMedium", "stroke-medium", "double"),
    ("Shape", "strokeThick", "stroke-thick", "double"), ("Shape", "strokeRing", "stroke-ring", "double"),
    ("Typography", "fontSansStack", "type.families.sans", "stack"),
    ("Typography", "fontDisplayStack", "type.families.display", "stack"),
    ("Typography", "fontRoundedStack", "type.families.rounded", "stack"),
    ("Typography", "fontMonoStack", "type.families.mono", "stack"),
    ("Typography.Size", "displayXL", "fs-display-xl", "double"), ("Typography.Size", "displayLG", "fs-display-lg", "double"),
    ("Typography.Size", "displayMD", "fs-display-md", "double"), ("Typography.Size", "displaySM", "fs-display-sm", "double"),
    ("Typography.Size", "titleXL", "fs-title-xl", "double"), ("Typography.Size", "titleLG", "fs-title-lg", "double"),
    ("Typography.Size", "titleMD", "fs-title-md", "double"), ("Typography.Size", "titleSM", "fs-title-sm", "double"),
    ("Typography.Size", "headingLG", "fs-heading-lg", "double"), ("Typography.Size", "headingMD", "fs-heading-md", "double"),
    ("Typography.Size", "bodyLG", "fs-body-lg", "double"), ("Typography.Size", "bodyMD", "fs-body-md", "double"),
    ("Typography.Size", "bodySM", "fs-body-sm", "double"), ("Typography.Size", "captionLG", "fs-caption-lg", "double"),
    ("Typography.Size", "captionMD", "fs-caption-md", "double"), ("Typography.Size", "overline", "fs-overline", "double"),
    ("Typography.Weight", "regular", "fw-regular", "int"), ("Typography.Weight", "medium", "fw-medium", "int"),
    ("Typography.Weight", "semibold", "fw-semibold", "int"), ("Typography.Weight", "bold", "fw-bold", "int"),
    ("Typography.LineHeight", "tight", "lh-tight", "double"), ("Typography.LineHeight", "normal", "lh-normal", "double"),
    ("Typography.LineHeight", "relaxed", "lh-relaxed", "double"),
    ("Typography.Tracking", "caps", "tracking-caps", "double"),
    ("Opacity", "faint", "op-faint", "double"), ("Opacity", "dim", "op-dim", "double"),
    ("Opacity", "subtle", "op-subtle", "double"), ("Opacity", "mist", "op-mist", "double"),
    ("Opacity", "soft", "op-soft", "double"), ("Opacity", "tint", "op-tint", "double"),
    ("Opacity", "glassFill", "op-glass-fill", "double"), ("Opacity", "glassBorder", "op-glass-border", "double"),
    ("Opacity", "glassHighlight", "op-glass-highlight", "double"), ("Opacity", "light", "op-light", "double"),
    ("Opacity", "disabled", "op-disabled", "double"), ("Opacity", "medium", "op-medium", "double"),
    ("Opacity", "strong", "op-strong", "double"), ("Opacity", "heavy", "op-heavy", "double"),
    ("Opacity", "near", "op-near", "double"),
]

# Tokens.SemanticPalette member -> (design-system token, kind): one theme's semantic
# tokens under the design system's own names, emitted once for the dark base and once
# for Root Light. kind: "color" (semantic.json, then tokens.json's colour family),
# "shadow" (a single-layer CSS box-shadow from tokens.json's shadow family), "px" (a px
# length) or "number" (a bare number, such as an opacity). The member is the token name
# in camelCase; the tests hold the table to that. A token the files do not define stops
# generation. Every row is reviewable.
SEMANTIC_MAP = [
    # Surfaces. bg-surface and bg-sunken are the design system's legacy aliases of
    # bg-secondary and bg-tertiary; they are the names the SwiftUI layer's roles carry.
    ("bg", "bg", "color"), ("bgSurface", "bg-surface", "color"),
    ("bgElevated", "bg-elevated", "color"), ("bgSunken", "bg-sunken", "color"),
    # Text and glyph ink.
    ("fg", "fg", "color"), ("fgSecondary", "fg-secondary", "color"),
    ("fgTertiary", "fg-tertiary", "color"), ("fgDisabled", "fg-disabled", "color"),
    # Borders and the focus ring.
    ("borderHairline", "border-hairline", "color"), ("borderSubtle", "border-subtle", "color"),
    ("borderStrong", "border-strong", "color"), ("focusRing", "focus-ring", "color"),
    # Rows.
    ("rowHover", "row-hover", "color"), ("rowPressed", "row-pressed", "color"), ("rowSelected", "row-selected", "color"),
    # The accent.
    ("accent", "accent", "color"), ("accentHover", "accent-hover", "color"),
    ("accentText", "accent-text", "color"), ("accentContrast", "accent-contrast", "color"),
    # The neutral fill ladder, strongest first.
    ("fillPrimary", "fill-primary", "color"), ("fillSecondary", "fill-secondary", "color"),
    ("fillTertiary", "fill-tertiary", "color"), ("fillQuaternary", "fill-quaternary", "color"),
    ("fillQuinary", "fill-quinary", "color"),
    # Fields.
    ("fieldBg", "field-bg", "color"), ("fieldBorder", "field-border", "color"),
    ("fieldBorderHover", "field-border-hover", "color"), ("fieldBorderFocus", "field-border-focus", "color"),
    ("fieldBorderError", "field-border-error", "color"),
    # Buttons.
    ("btnPrimaryFill", "btn-primary-fill", "color"), ("btnPrimaryOn", "btn-primary-on", "color"),
    ("btnTonalFill", "btn-tonal-fill", "color"), ("btnTonalOn", "btn-tonal-on", "color"),
    ("btnSecondaryFill", "btn-secondary-fill", "color"), ("btnSecondaryOn", "btn-secondary-on", "color"),
    ("btnSecondaryBorder", "btn-secondary-border", "color"),
    # Status: the fill and the text colour of each, then the two single-colour statuses.
    ("statusSuccess", "status-success", "color"), ("statusSuccessFg", "status-success-fg", "color"),
    ("statusWarning", "status-warning", "color"), ("statusWarningFg", "status-warning-fg", "color"),
    ("statusError", "status-error", "color"), ("statusErrorFg", "status-error-fg", "color"),
    ("statusInfo", "status-info", "color"), ("statusInfoFg", "status-info-fg", "color"),
    ("statusCaution", "status-caution", "color"), ("statusPaused", "status-paused", "color"),
    # Live-status rings.
    ("ringRunning", "ring-running", "color"), ("ringPending", "ring-pending", "color"),
    ("ringFailed", "ring-failed", "color"), ("ringUnknown", "ring-unknown", "color"),
    # Elevation.
    ("shadowCard", "shadow-card", "shadow"), ("shadowElevated", "shadow-elevated", "shadow"),
    ("shadowDropdown", "shadow-dropdown", "shadow"), ("shadowModal", "shadow-modal", "shadow"),
    # Glass.
    ("glassBg", "glass-bg", "color"), ("glassBorder", "glass-border", "color"),
    ("glassTransport", "glass-transport", "color"), ("glassSurface", "glass-surface", "color"),
    ("glassSurfaceHover", "glass-surface-hover", "color"), ("glassSurfaceActive", "glass-surface-active", "color"),
    ("glassPanelBorder", "glass-panel-border", "color"), ("glassHighlight", "glass-highlight", "color"),
    ("glassBlur", "glass-blur", "px"), ("glassClearBlur", "glass-clear-blur", "px"),
    ("glassInteractiveBlur", "glass-interactive-blur", "px"), ("glassTintOp", "glass-tint-op", "number"),
    # Terminal ANSI.
    ("ansiBlack", "ansi-black", "color"), ("ansiRed", "ansi-red", "color"), ("ansiGreen", "ansi-green", "color"),
    ("ansiYellow", "ansi-yellow", "color"), ("ansiBlue", "ansi-blue", "color"), ("ansiMagenta", "ansi-magenta", "color"),
    ("ansiCyan", "ansi-cyan", "color"), ("ansiWhite", "ansi-white", "color"),
    # Syntax.
    ("syntaxKeyword", "syntax-keyword", "color"), ("syntaxString", "syntax-string", "color"),
    ("syntaxError", "syntax-error", "color"),
    # Extension (widget) rendering.
    ("widgetVibrantPrimary", "widget-vibrant-primary", "color"), ("widgetVibrantSecondary", "widget-vibrant-secondary", "color"),
    ("widgetVibrantTertiary", "widget-vibrant-tertiary", "color"), ("widgetVibrantBgOp", "widget-vibrant-bg-op", "number"),
    ("widgetAccentedPrimary", "widget-accented-primary", "color"), ("widgetAccentedSecondary", "widget-accented-secondary", "color"),
    # The accent opacity ladder.
    ("accentOpSubtle", "accent-op-subtle", "number"), ("accentOpFill", "accent-op-fill", "number"),
    ("accentOpSelectedRow", "accent-op-selected-row", "number"), ("accentOpActiveFill", "accent-op-active-fill", "number"),
    ("accentOpHoverFill", "accent-op-hover-fill", "number"), ("accentOpGradientHigh", "accent-op-gradient-high", "number"),
    ("accentOpBorder", "accent-op-border", "number"), ("accentOpActiveBorder", "accent-op-active-border", "number"),
    ("accentOpGlow", "accent-op-glow", "number"), ("accentOpSolid", "accent-op-solid", "number"),
]

# The 29 Zed-named syntax keys DesignKit's themes carry; CodeEditorKit looks them up by name.
SYNTAX_KEYS = [
    "attribute", "boolean", "comment", "constant", "constructor", "embedded", "emphasis",
    "function", "hint", "keyword", "label", "link_uri", "number", "operator", "predictive",
    "property", "punctuation", "punctuation.bracket", "punctuation.delimiter", "string",
    "string.special", "strong", "tag", "text.literal", "title", "type", "variable",
    "variable.special", "variant",
]
SYNTAX_COLOR = {
    "keyword": "syntax-keyword",
    "string": "syntax-string", "string.special": "syntax-string", "text.literal": "syntax-string",
    "number": "syntax-error", "boolean": "syntax-error", "constant": "syntax-error",
    "type": "accent-text", "constructor": "accent-text", "variant": "accent-text",
    "comment": "fg-secondary", "hint": "fg-secondary", "predictive": "fg-secondary",
}
SYNTAX_EXTRA = {"emphasis": ", fontStyle: .italic", "strong": ", fontWeight: 700", "title": ", fontWeight: 700"}
ANSI = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]
# The light theme's terminal slots come from the design system's light accents
# (plan Decision 4); the dark theme keeps ansi-*. A light-ANSI token set is a
# design-system follow-up: when it exists, this table points at it.
LIGHT_ANSI = {"black": "grays-black-2", "red": "accents-red", "green": "accents-green",
              "yellow": "accents-yellow", "blue": "accents-blue", "magenta": "accents-purple",
              "cyan": "accents-cyan", "white": "grays-white-2"}


class UnresolvableToken(Exception):
    pass


class Tokens:
    def __init__(self, semantic, extra):
        self.semantic = semantic  # name -> {theme: value}
        self.extra = extra        # name -> {theme: value} (tokens.json color tokens)


def _oklch_to_rgb(lightness, chroma, hue):
    """CSS Color 4: oklch -> oklab -> linear sRGB -> gamma-encoded 8-bit sRGB (clamped)."""
    import math
    a = chroma * math.cos(math.radians(hue))
    b = chroma * math.sin(math.radians(hue))
    l_ = lightness + 0.3963377774 * a + 0.2158037573 * b
    m_ = lightness - 0.1055613458 * a - 0.0638541728 * b
    s_ = lightness - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    linear = (
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )

    def encode(x):
        x = min(max(x, 0.0), 1.0)
        x = 12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055
        return int(round(min(max(x, 0.0), 1.0) * 255))

    r, g, bl = (encode(c) for c in linear)
    return (r << 16) | (g << 8) | bl


def parse_color(text):
    """'#rrggbb' | '#rrggbbaa' | 'rgb(r,g,b)' | 'rgba(r,g,b,a)' | 'oklch(L C H)' -> (0xRRGGBB, alpha)."""
    s = text.strip()
    m = re.fullmatch(r"oklch\(\s*([0-9.]+)(%?)\s+([0-9.]+)\s+([0-9.]+)(?:deg)?\s*\)", s)
    if m:
        lightness = float(m.group(1)) / (100 if m.group(2) else 1)
        return _oklch_to_rgb(lightness, float(m.group(3)), float(m.group(4))), 1.0
    m = re.fullmatch(r"#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?", s)
    if m:
        alpha = round(int(m.group(2), 16) / 255, 4) if m.group(2) else 1.0
        return int(m.group(1), 16), alpha
    m = re.fullmatch(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([0-9.]+)\s*)?\)", s)
    if m:
        r, g, b = (int(m.group(i)) for i in (1, 2, 3))
        alpha = round(float(m.group(4)), 4) if m.group(4) is not None else 1.0
        return (r << 16) | (g << 8) | b, alpha
    raise UnresolvableToken(f"unparseable colour value {text!r}")


def load_tokens(sources_dir):
    sources_dir = Path(sources_dir)
    semantic = json.loads((sources_dir / "semantic.json").read_text())
    extra = json.loads((sources_dir / "tokens.json").read_text())
    return Tokens(
        {t["name"]: _per_theme(t["value"]) for t in semantic["tokens"]},
        {t["name"]: _per_theme(t["value"]) for t in extra["color"]["tokens"]},
    )


def _per_theme(value):
    """A bare string value is the dark-base value; a dict is already per theme."""
    return dict(value) if isinstance(value, dict) else {DARK: value}


def _resolve_value(lookup, name, theme, _seen=()):
    """The value text of `name` in `theme`. A value missing from the theme inherits the
    dark base; an alias (`{other}`) is followed inside the same theme."""
    if name in _seen:
        raise UnresolvableToken(f"alias cycle through {name!r}")
    entry = lookup(name)
    if entry is None:
        raise UnresolvableToken(f"unknown token {name!r}")
    value = entry.get(theme)
    if value is None and theme != DARK:
        value = entry.get(DARK)
    if value is None:
        raise UnresolvableToken(f"token {name!r} has no value for {theme!r} or the dark base")
    value = str(value).strip()
    if value.startswith("{") and value.endswith("}"):
        return _resolve_value(lookup, value[1:-1], theme, _seen + (name,))
    return value


def resolve(tokens, name, theme):
    def lookup(token):
        entry = tokens.semantic.get(token)
        return entry if entry is not None else tokens.extra.get(token)

    return parse_color(_resolve_value(lookup, name, theme))


# ---------------------------------------------------------------- emission

def _lit(rgb, alpha):
    if alpha == 1.0:
        return f"Tokens.Color(hex: 0x{rgb:06X})"
    return f"Tokens.Color(hex: 0x{rgb:06X}, alpha: {round(alpha, 4)!r})"


TRANSPARENT = "Tokens.Color(hex: 0x000000, alpha: 0.0)"


def render(tokens, source_commit):
    out = [
        f"// GENERATED by Scripts/generate-themes.py from Scripts/token-sources "
        f"(Platform design-system {source_commit}). Do not edit; run --sync.",
        "import DesignKitTokens",
        "",
        "extension Theme {",
    ]
    for name, theme, appearance in (("Dark", DARK, "dark"), ("Light", LIGHT, "light")):
        out += _render_theme(tokens, name, theme, appearance)
    out.append("}")
    return "\n".join(out) + "\n"


def _render_theme(tokens, name, theme, appearance):
    def c(token, alpha=None):
        rgb, a = resolve(tokens, token, theme)
        return _lit(rgb, alpha if alpha is not None else a)

    def status(fg, base):
        return f"StatusPalette.Status(base: {c(fg)}, background: {c(base, 0.14)}, border: {c(base)})"

    def vcs(fg, base):
        return f"VCSPalette.VCS(base: {c(fg)}, background: {c(base, 0.14)}, border: {c(base)})"

    def vcs_muted(fg):
        return f"VCSPalette.VCS(base: {c(fg)}, background: {TRANSPARENT}, border: {TRANSPARENT})"

    info = f"StatusPalette.Status(base: {c('accent')}, background: {c('btn-tonal-fill')}, border: {c('accent')})"
    info_vcs = f"VCSPalette.VCS(base: {c('accent')}, background: {c('btn-tonal-fill')}, border: {c('accent')})"

    syntax_lines = []
    for key in SYNTAX_KEYS:
        color = c(SYNTAX_COLOR.get(key, "fg"))
        syntax_lines.append(f'            "{key}": SyntaxStyle(color: {color}{SYNTAX_EXTRA.get(key, "")}),')

    ansi_token = (lambda k: LIGHT_ANSI[k]) if theme == LIGHT else (lambda k: "ansi-" + k)
    def terminal_color(k):
        # The ANSI black slot must remain visible on the dark terminal surface.
        token = 'fg-secondary' if theme == DARK and k == 'black' else ansi_token(k)
        return f"Theme.hardened({c(token)}, against: {c('bg')}, appearance: .{appearance}, ratio: 3.0)"
    ansi_args = ", ".join(f"{k}: {terminal_color(k)}" for k in ANSI)
    bright_args = ", ".join(f"bright{k.capitalize()}: {terminal_color(k)}.mixed(with: {c('fg')}, amount: 0.2)" for k in ANSI)
    lower = appearance
    return [
        f"    private static let {lower}Style = ThemeStyle(",
        f"        background: {c('bg')},",
        "        editor: EditorColors(",
        f"            background: {c('bg')},",
        f"            foreground: {c('fg')},",
        f"            gutterBackground: {c('bg')},",
        f"            activeLineBackground: {c('fill-tertiary')},",   # neutral: must differ from the selection (row-selected)
        f"            highlightedLineBackground: {c('fill-secondary')},",
        f"            activeLineNumber: {c('fg')},",
        f"            lineNumber: {c('fg-secondary')},",
        f"            invisible: {c('fg-disabled')},",
        f"            indentGuide: {c('border-hairline')},",
        f"            indentGuideActive: {c('border-strong')},",
        f"            wrapGuide: {c('border-hairline')},",
        f"            activeWrapGuide: {c('border-subtle')},",
        f"            subheaderBackground: {c('bg-secondary')},",
        f"            documentHighlightRead: {c('fill-secondary')},",
        f"            documentHighlightWrite: {c('btn-tonal-fill')},",
        f"            documentHighlightBracket: {c('fill-primary')}",
        "        ),",
        "        chrome: ChromeColors(",
        f"            titleBarBackground: {c('bg-secondary')},",
        f"            titleBarInactiveBackground: {c('bg')},",
        f"            tabBarBackground: {c('bg-secondary')},",
        f"            tabActiveBackground: {c('bg')},",
        f"            tabInactiveBackground: {c('bg-secondary')},",
        f"            statusBarBackground: {c('bg-secondary')},",
        f"            toolbarBackground: {c('bg-secondary')},",
        f"            surfaceBackground: {c('bg-secondary')},",
        f"            elevatedSurfaceBackground: {c('bg-elevated')},",
        f"            panelBackground: {c('bg-secondary')},",
        f"            panelFocusedBorder: {c('accent')},",
        f"            panelIndentGuide: {c('border-hairline')},",
        f"            panelIndentGuideActive: {c('border-strong')},",
        f"            panelIndentGuideHover: {c('border-subtle')},",
        f"            paneFocusedBorder: {c('accent')},",
        f"            paneGroupBorder: {c('border-hairline')},",
        f"            tertiaryBackground: {c('bg-tertiary')}",
        "        ),",
        "        elements: ElementStates(",
        f"            element: ElementStates.States(background: {c('fill-tertiary')}, hover: {c('fill-secondary')}, active: {c('fill-primary')}, selected: {c('row-selected')}, disabled: {c('fill-quinary')}),",
        f"            ghostElement: ElementStates.States(background: {TRANSPARENT}, hover: {c('fill-tertiary')}, active: {c('fill-secondary')}, selected: {c('row-selected')}, disabled: {TRANSPARENT})",
        "        ),",
        "        borders: BorderColors(",
        f"            base: {c('border-subtle')},",
        f"            disabled: {c('border-hairline')},",
        f"            focused: {c('focus-ring')},",
        f"            selected: {c('accent')},",
        f"            transparent: {TRANSPARENT},",
        f"            variant: {c('border-hairline')},",
        f"            strong: {c('border-strong')}",
        "        ),",
        f"        text: TextLevels(base: {c('fg')}, muted: {c('fg-secondary')}, placeholder: {c('fg-secondary')}, disabled: {c('fg-disabled')}, accent: {c('accent-text')}),",
        f"        icon: IconLevels(base: {c('fg')}, muted: {c('fg-secondary')}, placeholder: {c('fg-secondary')}, disabled: {c('fg-disabled')}, accent: {c('accent')}),",
        "        status: StatusPalette(",
        f"            info: {info},",
        f"            success: {status('status-success-fg', 'status-success')},",
        f"            warning: {status('status-warning-fg', 'status-warning')},",
        f"            error: {status('status-error-fg', 'status-error')},",
        f"            conflict: {status('status-warning-fg', 'status-warning')}",
        "        ),",
        "        vcs: VCSPalette(",
        f"            created: {vcs('status-success-fg', 'status-success')},",
        f"            modified: {vcs('status-warning-fg', 'status-warning')},",
        f"            deleted: {vcs('status-error-fg', 'status-error')},",
        f"            renamed: {info_vcs},",
        f"            ignored: {vcs_muted('fg-secondary')},",
        f"            hidden: {vcs_muted('fg-disabled')},",
        f"            unreachable: {vcs_muted('fg-disabled')}",
        "        ),",
        f"        scrollbar: ScrollbarColors(trackBackground: {TRANSPARENT}, trackBorder: {TRANSPARENT}, thumbBackground: {c('fill-secondary')}, thumbBorder: {TRANSPARENT}, thumbHoverBackground: {c('fill-primary')}),",
        f"        search: SearchColors(matchBackground: {c('btn-tonal-fill')}),",
        f"        predictive: PredictiveColors(base: {c('fg-secondary')}, background: {TRANSPARENT}, border: {TRANSPARENT}),",
        f"        hint: HintColors(base: {c('fg-secondary')}, background: {c('fill-quaternary')}, border: {TRANSPARENT}),",
        f"        dropTarget: {c('btn-tonal-fill')},",
        f"        linkTextHover: {c('accent-text')},",
        f"        players: [Player(cursor: {c('accent')}, selection: {c('row-selected')})],",
        f"        accents: [{c('accent')}],",
        "        syntax: [",
        *syntax_lines,
        "        ],",
        f"        terminal: TerminalColors(foreground: {c('fg')}, background: {c('bg')}, ansi: TerminalColors.ANSI({ansi_args}, {bright_args}))",
        "    )",
        "",
        f"    private static let {lower}Glass: GlassStyle = {{",
        f"        let elevation = Tokens.Elevation.popover(.{appearance})",
        "        return GlassStyle(",
        f"            glass: GlassStyle.Glass(tint: {c('bg-elevated')}, opacity: 0.12),",
        "            shadows: GlassStyle.Shadows(popover: GlassStyle.Shadow(color: elevation.color, blur: elevation.blur, xOffset: elevation.x, yOffset: elevation.y)),",
        f"            field: GlassStyle.Field(fill: {c('field-bg')}, border: {c('field-border')}, focusedBorder: {c('field-border-focus')}),",
        f"            onAccent: {c('accent-contrast')},",
        f"            onDanger: {c('accent-contrast')}",
        "        )",
        "    }()",
        "",
        f"    /// {name} — generated from the design system's semantic tokens.",
        f"    public static let {lower} = Theme(name: \"{name}\", appearance: .{appearance}, style: {lower}Style, glass: {lower}Glass)",
        "",
    ]


# ---------------------------------------------------------------- layout

def _px(text, name):
    m = re.fullmatch(r"\s*(-?[0-9]+(?:\.[0-9]+)?)px\s*", str(text))
    if not m:
        raise UnresolvableToken(f"{name}: not a px dimension ({text!r})")
    value = float(m.group(1))
    return int(value) if value.is_integer() else value


def load_layout(sources_dir):
    """Every layout-* dimension: tokens.json's families, then platform.css's :root additions."""
    sources_dir = Path(sources_dir)
    layout = {}
    for family in json.loads((sources_dir / "tokens.json").read_text()).values():
        if isinstance(family, dict):
            for token in family.get("tokens", []):
                name = str(token.get("name", ""))
                if name.startswith("layout-"):
                    layout[name] = _px(token["value"], name)
    css = (sources_dir / "platform.css").read_text()
    # Layout is platform-independent. Responsive or selector-specific overrides
    # are ambiguous for Swift and must never silently replace the canonical value.
    root_matches = list(re.finditer(r"(?<![\w.-]):root\s*\{([^{}]*)\}", css))
    if any(css[:m.start()].count("{") != css[:m.start()].count("}") for m in root_matches):
        raise UnresolvableToken("layout :root declarations must be top-level")
    roots = [m.group(1) for m in root_matches]
    root_declarations = re.findall(r"--(layout-[a-z0-9-]+)\s*:\s*([^;]+);", "\n".join(roots))
    all_declarations = re.findall(r"--(layout-[a-z0-9-]+)\s*:\s*([^;]+);", css)
    if all_declarations != root_declarations:
        raise UnresolvableToken("layout tokens must be declared only in :root")
    for name, value in root_declarations:
        value = _px(value, name)
        if name in layout and layout[name] != value:
            raise UnresolvableToken(f"{name}: conflicting layout declarations")
        layout[name] = value
    return layout


def render_layout(layout, source_commit):
    lines = [
        f"// GENERATED by Scripts/generate-themes.py from Scripts/token-sources (Platform design-system {source_commit}). Do not edit; run --sync.",
        "",
        "extension Tokens.Size {",
        "    /// Window and pane metrics from the design system's `layout-*` tokens (points).",
        "    public enum Layout {",
    ]
    for name, identifier in LAYOUT_MAP.items():
        if name not in layout:
            raise UnresolvableToken(f"layout token {name} not found in tokens.json or platform.css")
        value = layout[name]
        lines.append(f"        /// `{name}`.")
        lines.append(f"        public static let {identifier}: Double = {value}")
    lines += ["    }", "}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- scalars

def load_scalars(sources_dir):
    """Every named scalar token in tokens.json's families, plus type.families.* stacks."""
    data = json.loads((Path(sources_dir) / "tokens.json").read_text())
    scalars = {}
    for family in data.values():
        if isinstance(family, dict):
            for token in family.get("tokens", []):
                name = token.get("name")
                if name and isinstance(token.get("value"), (str, int, float)):
                    scalars.setdefault(str(name), token["value"])
    for key, value in data.get("type", {}).get("families", {}).items():
        scalars[f"type.families.{key}"] = value
    return scalars


def _number(text, name):
    m = re.fullmatch(r"\s*(-?[0-9]+(?:\.[0-9]+)?)(?:px)?\s*", str(text))
    if not m:
        raise UnresolvableToken(f"{name}: not a number ({text!r})")
    value = float(m.group(1))
    return int(value) if value.is_integer() else value


def _stack(text):
    return [part.strip().strip('"').strip("'") for part in str(text).split(",") if part.strip()]


def render_tokens(scalars, source_commit):
    lines = [
        f"// GENERATED by Scripts/generate-themes.py from Scripts/token-sources (Platform design-system {source_commit}). Do not edit; run --sync.",
        "",
    ]
    current = None
    for enum, member, token, kind in SCALAR_MAP:
        if token not in scalars:
            raise UnresolvableToken(f"scalar token {token} not found in tokens.json")
        if enum != current:
            if current is not None:
                lines += ["}", ""]
            lines.append(f"extension Tokens.{enum} {{")
            current = enum
        value = scalars[token]
        lines.append(f"    /// `{token}`.")
        if kind == "stack":
            items = ", ".join(f'"{part}"' for part in _stack(value))
            lines.append(f"    public static let {member}: [String] = [{items}]")
        elif kind == "int":
            lines.append(f"    public static let {member} = {int(_number(value, token))}")
        else:
            lines.append(f"    public static let {member}: Double = {_number(value, token)}")
    lines += ["}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- palette

# Tokens.Palette from the design system (plan Decision 3). Every row is reviewable.
PALETTE_STATUS = [("success", "status-success"), ("warning", "status-warning"), ("error", "status-error"),
                  ("info", "status-info"), ("caution", "status-caution")]
TRAFFIC_LIGHTS = [("close", "m27-tl-close"), ("minimize", "m27-tl-minimize"), ("zoom", "m27-tl-zoom")]
ANSI_TOKENS = [(slot, f"ansi-{slot}") for slot in ("black", "red", "green", "yellow", "blue", "magenta", "cyan", "white")]
PRESSED_FACTOR = 0.8  # no token: the accent with each channel x 0.8 (the rule the hand values used)


def _hex(rgb):
    return f"0x{rgb:06X}"


def _scaled(rgb, factor):
    channels = [int(round(((rgb >> shift) & 0xFF) * factor)) for shift in (16, 8, 0)]
    return (channels[0] << 16) | (channels[1] << 8) | channels[2]


def render_palette(tokens, source_commit):
    accent = {"Dark": resolve(tokens, "accent", DARK)[0], "Light": resolve(tokens, "accent", LIGHT)[0]}
    hover = {"Dark": resolve(tokens, "accent-hover", DARK)[0], "Light": resolve(tokens, "accent-hover", LIGHT)[0]}
    lines = [
        f"// GENERATED by Scripts/generate-themes.py from Scripts/token-sources (Platform design-system {source_commit}). Do not edit; run --sync.",
        "",
        "extension Tokens.Palette.Accent {",
        "    /// `accent` (dark base).",
        f"    public static let dark = Tokens.Color(hex: {_hex(accent['Dark'])})",
        "    /// `accent` (Root Light).",
        f"    public static let light = Tokens.Color(hex: {_hex(accent['Light'])})",
        "    /// `accent-contrast`.",
        f"    public static let contrast = Tokens.Color(hex: {_hex(resolve(tokens, 'accent-contrast', DARK)[0])})",
    ]
    for mode in ("Dark", "Light"):
        lines += [
            f"    /// `accent-hover` ({mode.lower()}).",
            f"    public static let hover{mode} = Tokens.Color(hex: {_hex(hover[mode])})",
            f"    /// The {mode.lower()} accent with each channel x {PRESSED_FACTOR} (no token).",
            f"    public static let pressed{mode} = Tokens.Color(hex: {_hex(_scaled(accent[mode], PRESSED_FACTOR))})",
        ]
        for pct in (10, 15, 20, 25):
            lines.append(f"    /// `accent` at {pct}% (`accent-{pct}` in the dark base).")
            lines.append(f"    public static let tint{pct}{mode} = Tokens.Color(hex: {_hex(accent[mode])}, alpha: {pct / 100})")
    lines += ["}", "", "extension Tokens.Palette.Status {"]
    for mode, theme in (("Dark", DARK), ("Light", LIGHT)):
        for name, token in PALETTE_STATUS:
            if name == "caution" and mode == "Light":
                continue  # DesignKit has never shipped cautionLight; adding it is not this change
            lines.append(f"    /// `{token}` ({mode.lower()}).")
            lines.append(f"    public static let {name}{mode} = Tokens.Color(hex: {_hex(resolve(tokens, token, theme)[0])})")
    lines += ["}", "", "extension Tokens.Palette.TrafficLight {"]
    for name, token in TRAFFIC_LIGHTS:
        lines.append(f"    /// `{token}`.")
        lines.append(f"    public static let {name} = Tokens.Color(hex: {_hex(resolve(tokens, token, DARK)[0])})")
    lines += ["}", "", "extension Tokens.Palette.ANSI {"]
    for name, token in ANSI_TOKENS:
        lines.append(f"    /// `{token}`.")
        lines.append(f"    public static let {name} = Tokens.Color(hex: {_hex(resolve(tokens, token, DARK)[0])})")
    lines += ["}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- semantic palette

def load_shadows(sources_dir):
    """tokens.json's shadow family: name -> {theme: CSS box-shadow text}."""
    data = json.loads((Path(sources_dir) / "tokens.json").read_text())
    return {t["name"]: _per_theme(t["value"]) for t in data.get("shadow", {}).get("tokens", [])}


_SHADOW_COLOR = r"rgba?\([^()]*\)|oklch\([^()]*\)|#[0-9a-fA-F]+"


def _shadow_length(text, name):
    """A CSS length in a shadow: `0` or a px value."""
    if re.fullmatch(r"-?0+(?:\.0+)?", text):
        return 0
    return _px(text, name)


def parse_shadow(text, name="shadow"):
    """CSS box-shadow shorthand -> (0xRRGGBB, alpha, blur, x, y), the one layer a
    Tokens.Elevation.Shadow holds: `<x> <y> [<blur> [<spread>]] <colour>`, the colour first
    or last. Refused, never approximated: more than one layer, `inset`, a spread other than
    zero and a negative blur, because Shadow has nowhere to put them."""
    value = str(text).strip()
    layers = [layer.strip() for layer in re.split(r",(?![^()]*\))", value)]
    if len(layers) != 1:
        raise UnresolvableToken(
            f"{name}: {len(layers)} layers in {value!r}; Tokens.Elevation.Shadow holds one")
    colors = re.findall(_SHADOW_COLOR, value)
    if len(colors) != 1:
        raise UnresolvableToken(f"{name}: expected one colour in shadow {value!r}")
    parts = re.sub(_SHADOW_COLOR, " ", value).split()
    if "inset" in parts:
        raise UnresolvableToken(f"{name}: inset shadow {value!r}; Tokens.Elevation.Shadow is a drop shadow")
    if not 2 <= len(parts) <= 4:
        raise UnresolvableToken(f"{name}: expected <x> <y> [<blur> [<spread>]] in shadow {value!r}")
    lengths = [_shadow_length(part, name) for part in parts] + [0, 0]
    x, y, blur, spread = lengths[:4]
    if spread != 0:
        raise UnresolvableToken(f"{name}: spread {spread} in {value!r}; Tokens.Elevation.Shadow has no spread")
    if blur < 0:
        raise UnresolvableToken(f"{name}: negative blur in {value!r}")
    rgb, alpha = parse_color(colors[0])
    return rgb, alpha, blur, x, y


def _unitless(text, name):
    m = re.fullmatch(r"\s*(-?[0-9]+(?:\.[0-9]+)?)\s*", str(text))
    if not m:
        raise UnresolvableToken(f"{name}: not a bare number ({text!r})")
    value = float(m.group(1))
    return int(value) if value.is_integer() else value


_SEMANTIC_TYPES = {"color": "Tokens.Color", "shadow": "Tokens.Elevation.Shadow", "px": "Double", "number": "Double"}


def _semantic_literal(tokens, shadows, scalars, token, kind, theme):
    if kind == "color":
        return _lit(*resolve(tokens, token, theme))
    if kind == "shadow":
        rgb, alpha, blur, x, y = parse_shadow(_resolve_value(shadows.get, token, theme), token)
        return f"Tokens.Elevation.Shadow(color: {_lit(rgb, alpha)}, blur: {blur}, x: {x}, y: {y})"
    if token not in scalars:
        raise UnresolvableToken(f"semantic token {token} not found in tokens.json")
    if kind == "px":
        return str(_px(scalars[token], token))
    return str(_unitless(scalars[token], token))


def render_semantic(tokens, shadows, scalars, source_commit):
    lines = [
        f"// GENERATED by Scripts/generate-themes.py from Scripts/token-sources (Platform design-system {source_commit}). Do not edit; run --sync.",
        "",
        "extension Tokens {",
        "    /// One theme's semantic tokens, named as the design system names them: each member is",
        "    /// the token of the same name in camelCase (`bg-surface` is `bgSurface`). `dark` holds",
        "    /// the dark base theme and `light` holds Root Light; a token with no Root Light value",
        "    /// has its dark-base value in both. Lengths are points; opacities are 0...1.",
        "    public struct SemanticPalette: Hashable, Sendable {",
    ]
    for member, token, kind in SEMANTIC_MAP:
        if kind not in _SEMANTIC_TYPES:
            raise UnresolvableToken(f"semantic token {token}: unknown kind {kind!r}")
        lines.append(f"        /// `{token}`.")
        lines.append(f"        public let {member}: {_SEMANTIC_TYPES[kind]}")
    lines += ["    }", "}", "", "extension Tokens.SemanticPalette {"]
    for theme, doc in ((DARK, "The dark base theme."), (LIGHT, "Root Light.")):
        instance = "dark" if theme == DARK else "light"
        lines.append(f"    /// {doc}")
        lines.append(f"    public static let {instance} = Tokens.SemanticPalette(")
        arguments = [f"        {member}: {_semantic_literal(tokens, shadows, scalars, token, kind, theme)}"
                     for member, token, kind in SEMANTIC_MAP]
        lines.append(",\n".join(arguments))
        lines.append("    )")
        if theme == DARK:
            lines.append("")
    lines += ["}", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------- CLI

def _source_commit(sources_dir):
    text = (Path(sources_dir) / "SOURCE.md").read_text()
    m = re.search(r"Commit:\s*([0-9a-f]{7,40})", text)
    return m.group(1)[:8] if m else "unknown"


def _sync(design_system, sources_dir):
    design_system = Path(design_system)
    sources_dir = Path(sources_dir)
    sources_dir.mkdir(parents=True, exist_ok=True)
    for src, dst in (("tokens/semantic.json", "semantic.json"), ("tokens.json", "tokens.json"),
                     ("tokens/type-scales.json", "type-scales.json"), ("platform.css", "platform.css")):
        shutil.copyfile(design_system / src, sources_dir / dst)
    log = subprocess.run(
        ["git", "-C", str(design_system), "log", "-1", "--format=%H %ad", "--date=short", "--", "."],
        check=True, capture_output=True, text=True).stdout.split()
    commit, date = (log + ["unknown", "unknown"])[:2]
    (sources_dir / "SOURCE.md").write_text(
        "# Token sources\n\n"
        "Vendored copies of the Apple Systems design-system token files, the input to\n"
        "`Scripts/generate-themes.py`.\n\n"
        "- Repository: https://github.com/ajmcclary/Platform\n"
        "- Path: projects/design-system\n"
        f"- Commit: {commit}\n"
        f"- Date: {date}\n\n"
        "Replaced wholesale by `Scripts/generate-themes.py --sync`; never edited by hand.\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--design-system", metavar="DIR")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sources", metavar="DIR", default=str(SOURCES_DIR))
    parser.add_argument("--output", metavar="FILE", default=str(OUTPUT))
    parser.add_argument("--layout-output", metavar="FILE", default=str(LAYOUT_OUTPUT))
    parser.add_argument("--tokens-output", metavar="FILE", default=str(TOKENS_OUTPUT))
    parser.add_argument("--palette-output", metavar="FILE", default=str(PALETTE_OUTPUT))
    parser.add_argument("--semantic-output", metavar="FILE", default=str(SEMANTIC_OUTPUT))
    args = parser.parse_args(argv)
    sources_dir = Path(args.sources)
    try:
        if args.sync:
            if not args.design_system:
                parser.error("--sync requires --design-system DIR")
            _sync(args.design_system, sources_dir)
        commit = _source_commit(sources_dir)
        outputs = [
            (Path(args.output), render(load_tokens(sources_dir), commit)),
            (Path(args.layout_output), render_layout(load_layout(sources_dir), commit)),
            (Path(args.tokens_output), render_tokens(load_scalars(sources_dir), commit)),
            (Path(args.palette_output), render_palette(load_tokens(sources_dir), commit)),
            (Path(args.semantic_output), render_semantic(
                load_tokens(sources_dir), load_shadows(sources_dir), load_scalars(sources_dir), commit)),
        ]
    except UnresolvableToken as e:
        print(f"generate-themes: {e}", file=sys.stderr)
        return 2
    if args.check:
        stale = 0
        for output, swift in outputs:
            current = output.read_text() if output.exists() else ""
            if current == swift:
                print(f"generate-themes: {output.name} is up to date")
                continue
            stale = 1
            print(f"generate-themes: {output} is stale; run Scripts/generate-themes.py", file=sys.stderr)
            sys.stderr.writelines(difflib.unified_diff(
                current.splitlines(keepends=True), swift.splitlines(keepends=True),
                fromfile=str(output), tofile="generated"))
        return stale
    for output, swift in outputs:
        output.write_text(swift)
        print(f"generate-themes: wrote {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
