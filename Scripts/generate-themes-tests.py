#!/usr/bin/env python3
"""Tests for generate-themes.py. Run: python3 -I Scripts/generate-themes-tests.py"""
import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import importlib.util

sys.dont_write_bytecode = True  # a stale __pycache__ entry must never shadow the script under test
_spec = importlib.util.spec_from_file_location(
    "generate_themes", Path(__file__).resolve().parent / "generate-themes.py")
generate_themes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(generate_themes)
SOURCES_DIR, SYNTAX_KEYS, UnresolvableToken = (
    generate_themes.SOURCES_DIR, generate_themes.SYNTAX_KEYS, generate_themes.UnresolvableToken)
load_tokens, main, parse_color, render, resolve = (
    generate_themes.load_tokens, generate_themes.main, generate_themes.parse_color,
    generate_themes.render, generate_themes.resolve)


class ColorParsing(unittest.TestCase):
    def test_hex6(self):
        self.assertEqual(parse_color("#1e1e1e"), (0x1E1E1E, 1.0))

    def test_hex8(self):
        self.assertEqual(parse_color("#0a99ff33"), (0x0A99FF, 0.2))

    def test_rgba(self):
        self.assertEqual(parse_color("rgba(255,255,255,0.85)"), (0xFFFFFF, 0.85))

    def test_rgb(self):
        self.assertEqual(parse_color("rgb(56,56,58)"), (0x38383A, 1.0))


class Resolution(unittest.TestCase):
    def test_alias_resolves_within_theme(self):
        tokens = load_tokens(SOURCES_DIR)
        self.assertEqual(resolve(tokens, "accent-text", "light"), parse_color("#0a99ff"))

    def test_missing_light_inherits_dark(self):
        tokens = load_tokens(SOURCES_DIR)
        self.assertEqual(resolve(tokens, "accent-contrast", "root-light"), parse_color("#ffffff"))

    def test_generatorRejectsUnresolvableAlias(self):
        tokens = load_tokens(SOURCES_DIR)
        tokens.semantic["field-bg"] = {"light": "{no-such-token}"}
        with self.assertRaises(UnresolvableToken) as cm:
            resolve(tokens, "field-bg", "light")
        self.assertIn("no-such-token", str(cm.exception))


class Emission(unittest.TestCase):
    def test_emits_both_themes(self):
        swift = render(load_tokens(SOURCES_DIR), source_commit="9fa9816f")
        self.assertIn("public static let dark = Theme(", swift)
        self.assertIn("public static let light = Theme(", swift)
        self.assertIn('name: "Dark"', swift)
        self.assertIn("Tokens.Color(hex: 0x1E1E1E)", swift)
        self.assertIn("Tokens.Color(hex: 0xFFFFFF, alpha: 0.85)", swift)
        self.assertIn("9fa9816f", swift.splitlines()[0])

    def test_every_syntax_key_emitted(self):
        swift = render(load_tokens(SOURCES_DIR), source_commit="x")
        for key in SYNTAX_KEYS:
            self.assertIn(f'"{key}": SyntaxStyle(', swift)


class Check(unittest.TestCase):
    def test_generatorCheckFailsOnDrift(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            out = Path(tmp) / "Theme+ReadyRoom.swift"
            self.assertEqual(main(["--sources", str(sources), "--output", str(out), "--layout-output", str(Path(tmp) / "Size+Layout.swift"), "--tokens-output", str(Path(tmp) / "Tokens+Generated.swift"), "--palette-output", str(Path(tmp) / "Palette+Generated.swift"), "--semantic-output", str(Path(tmp) / "SemanticPalette+Generated.swift")]), 0)
            self.assertEqual(main(["--check", "--sources", str(sources), "--output", str(out), "--layout-output", str(Path(tmp) / "Size+Layout.swift"), "--tokens-output", str(Path(tmp) / "Tokens+Generated.swift"), "--palette-output", str(Path(tmp) / "Palette+Generated.swift"), "--semantic-output", str(Path(tmp) / "SemanticPalette+Generated.swift")]), 0)
            sem = json.loads((sources / "semantic.json").read_text())
            next(t for t in sem["tokens"] if t["name"] == "accent")["value"]["light"] = "#5a9dd8"
            (sources / "semantic.json").write_text(json.dumps(sem))
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["--check", "--sources", str(sources), "--output", str(out), "--layout-output", str(Path(tmp) / "Size+Layout.swift"), "--tokens-output", str(Path(tmp) / "Tokens+Generated.swift"), "--palette-output", str(Path(tmp) / "Palette+Generated.swift"), "--semantic-output", str(Path(tmp) / "SemanticPalette+Generated.swift")]), 1)
            self.assertIn("Theme+ReadyRoom.swift", err.getvalue())
            self.assertIn("0x5A9DD8", err.getvalue())


class Layout(unittest.TestCase):
    def test_layout_tokens_parsed(self):
        layout = generate_themes.load_layout(SOURCES_DIR)
        self.assertEqual(layout["layout-sidebar-ideal"], 220)
        self.assertEqual(layout["layout-inspector-ideal"], 300)  # platform.css, not tokens.json
        self.assertEqual(layout["layout-window-min-w"], 960)

    def test_conflicting_and_scoped_layout_declarations_are_refused(self):
        for extra in (":root { --layout-sidebar-ideal: 180px; }",
                      ".compact { --layout-sidebar-ideal: 180px; }",
                      "@media (max-width: 800px) { :root { --layout-sidebar-ideal: 180px; } }"):
            with tempfile.TemporaryDirectory() as tmp:
                sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
                css = sources / "platform.css"
                css.write_text(css.read_text() + "\n" + extra)
                with self.assertRaises(UnresolvableToken):
                    generate_themes.load_layout(sources)

    def test_layout_render(self):
        swift = generate_themes.render_layout(generate_themes.load_layout(SOURCES_DIR), source_commit="9fa9816f")
        self.assertIn("9fa9816f", swift.splitlines()[0])
        self.assertIn("public static let sidebarIdeal: Double = 220", swift)
        self.assertIn("public static let inspectorStep: Double = 16", swift)
        for identifier in generate_themes.LAYOUT_MAP.values():
            self.assertIn(f"public static let {identifier}: Double = ", swift)

    def test_unknown_layout_token_rejected(self):
        layout = generate_themes.load_layout(SOURCES_DIR)
        del layout["layout-detail-min"]
        with self.assertRaises(UnresolvableToken) as cm:
            generate_themes.render_layout(layout, source_commit="x")
        self.assertIn("layout-detail-min", str(cm.exception))

    def test_check_covers_layout_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            out = Path(tmp) / "Theme+ReadyRoom.swift"
            layout_out = Path(tmp) / "Size+Layout.swift"
            argv = ["--sources", str(sources), "--output", str(out), "--layout-output", str(layout_out),
                    "--tokens-output", str(Path(tmp) / "Tokens+Generated.swift"),
                    "--palette-output", str(Path(tmp) / "Palette+Generated.swift"), "--semantic-output", str(Path(tmp) / "SemanticPalette+Generated.swift")]
            self.assertEqual(main(argv), 0)
            self.assertEqual(main(["--check"] + argv), 0)
            css = (sources / "platform.css").read_text().replace("--layout-inspector-ideal: 300px", "--layout-inspector-ideal: 312px")
            (sources / "platform.css").write_text(css)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["--check"] + argv), 1)
            self.assertIn("Size+Layout.swift", err.getvalue())


class Scalars(unittest.TestCase):
    def test_rendersSpacingShapeTypographyOpacity(self):
        swift = generate_themes.render_tokens(generate_themes.load_scalars(SOURCES_DIR), source_commit="9fa9816f")
        self.assertIn("Platform design-system 9fa9816f", swift)
        for line in ("extension Tokens.Spacing {", "public static let smMd: Double = 10",
                     "public static let cardPadding: Double = 16",
                     "extension Tokens.Shape {", "public static let radiusFull: Double = 9999",
                     "public static let strokeMedLight: Double = 1.5",
                     "extension Tokens.Typography.Size {", "public static let displayXL: Double = 80",
                     "extension Tokens.Typography.Weight {", "public static let semibold = 600",
                     "extension Tokens.Typography.LineHeight {", "public static let relaxed: Double = 1.5",
                     "extension Tokens.Typography.Tracking {", "public static let caps: Double = 0.5",
                     "extension Tokens.Opacity {", "public static let glassHighlight: Double = 0.15",
                     '"SF Mono", "ui-monospace", "Menlo", "Consolas", "monospace"'):
            self.assertIn(line, swift)

    def test_unknownTokenFailsLoudly(self):
        scalars = generate_themes.load_scalars(SOURCES_DIR)
        del scalars["sp-md"]
        with self.assertRaises(UnresolvableToken) as cm:
            generate_themes.render_tokens(scalars, source_commit="x")
        self.assertIn("sp-md", str(cm.exception))

    def test_checkCoversTokensOutput(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            argv = ["--sources", str(sources), "--output", str(Path(tmp) / "a.swift"),
                    "--layout-output", str(Path(tmp) / "b.swift"), "--tokens-output", str(Path(tmp) / "Tokens+Generated.swift"),
                    "--palette-output", str(Path(tmp) / "Palette+Generated.swift"), "--semantic-output", str(Path(tmp) / "SemanticPalette+Generated.swift")]
            self.assertEqual(main(argv), 0)
            self.assertEqual(main(["--check"] + argv), 0)
            data = json.loads((sources / "tokens.json").read_text())
            for token in data["spacing"]["tokens"]:
                if token["name"] == "sp-md":
                    token["value"] = "14px"
            (sources / "tokens.json").write_text(json.dumps(data))
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["--check"] + argv), 1)
            self.assertIn("Tokens+Generated.swift", err.getvalue())


class OklchParsing(unittest.TestCase):
    """CSS Color 4 reference points (the spec's own oklch values for the sRGB primaries)."""
    def assertNear(self, value, expected):
        got = [(value[0] >> 16) & 0xFF, (value[0] >> 8) & 0xFF, value[0] & 0xFF]
        want = [(expected >> 16) & 0xFF, (expected >> 8) & 0xFF, expected & 0xFF]
        for g, w in zip(got, want):
            self.assertLessEqual(abs(g - w), 1, f"{got} vs {want}")

    def test_knownValues(self):
        self.assertNear(parse_color("oklch(0.628 0.2577 29.23)"), 0xFF0000)
        self.assertNear(parse_color("oklch(0.452 0.313 264.05)"), 0x0000FF)
        self.assertNear(parse_color("oklch(0.8664 0.2948 142.5)"), 0x00FF00)
        self.assertEqual(parse_color("oklch(1 0 0)"), (0xFFFFFF, 1.0))
        self.assertEqual(parse_color("oklch(0 0 0)"), (0x000000, 1.0))

    def test_accentHoverIsADarkerAccent(self):
        hover, _ = parse_color("oklch(0.6027 0.1647 249.12)")
        accent = 0x0A99FF
        self.assertLess(sum((hover >> s) & 0xFF for s in (16, 8, 0)), sum((accent >> s) & 0xFF for s in (16, 8, 0)))
        self.assertGreater(hover & 0xFF, (hover >> 16) & 0xFF, "still blue")


class Palette(unittest.TestCase):
    def test_rendersAccentStatusTrafficLightANSI(self):
        swift = generate_themes.render_palette(load_tokens(SOURCES_DIR), source_commit="9fa9816f")
        for line in ("extension Tokens.Palette.Accent {", "public static let dark = Tokens.Color(hex: 0x0A99FF)",
                     "public static let light = Tokens.Color(hex: 0x0078F0)", "public static let tint10Dark = Tokens.Color(hex: 0x0A99FF, alpha: 0.1)",
                     "public static let tint25Light = Tokens.Color(hex: 0x0078F0, alpha: 0.25)",
                     "extension Tokens.Palette.Status {", "public static let successLight = Tokens.Color(hex: 0x299B45)",
                     "public static let infoDark = Tokens.Color(hex: 0x0A99FF)",
                     "extension Tokens.Palette.TrafficLight {", "public static let close = Tokens.Color(hex: 0xFF5C60)",
                     "extension Tokens.Palette.ANSI {", "public static let red = Tokens.Color(hex: 0xF44747)"):
            self.assertIn(line, swift)


class Shadows(unittest.TestCase):
    """CSS box-shadow shorthand -> one Tokens.Elevation.Shadow layer: (rgb, alpha, blur, x, y)."""
    def test_parsesOffsetsBlurAndRgbaColour(self):
        self.assertEqual(generate_themes.parse_shadow("0 1px 3px rgba(0, 0, 0, 0.12)"), (0x000000, 0.12, 3, 0, 1))

    def test_parsesANegativeFractionalOffset(self):
        self.assertEqual(generate_themes.parse_shadow("-0.75px 2px 4px rgba(10, 20, 30, 0.3)"), (0x0A141E, 0.3, 4, -0.75, 2))
        self.assertEqual(generate_themes.parse_shadow("0 -8px 20px rgba(0,0,0,0.30)"), (0x000000, 0.3, 20, 0, -8))

    def test_parsesAHexColourAndAColourWrittenFirst(self):
        self.assertEqual(generate_themes.parse_shadow("1.25px 0 0 #e6e6e6"), (0xE6E6E6, 1.0, 0, 1.25, 0))
        self.assertEqual(generate_themes.parse_shadow("rgba(0, 0, 0, 0.5) 0 2px 5px"), (0x000000, 0.5, 5, 0, 2))

    def test_blurDefaultsToZeroAndAZeroSpreadIsAccepted(self):
        self.assertEqual(generate_themes.parse_shadow("0 4px rgba(0,0,0,0.2)"), (0x000000, 0.2, 0, 0, 4))
        self.assertEqual(generate_themes.parse_shadow("0 4px 10px 0 rgba(0,0,0,0.2)"), (0x000000, 0.2, 10, 0, 4))

    def test_moreLayersThanShadowCanHoldAreRefused(self):
        # m27-win-shadow's real value: two layers. Shadow holds one, and dropping one silently is a defect.
        with self.assertRaises(UnresolvableToken) as cm:
            generate_themes.parse_shadow("0 0 1px rgba(0,0,0,1), 0 18px 54px rgba(0,0,0,0.6)", "m27-win-shadow")
        self.assertIn("m27-win-shadow", str(cm.exception))
        self.assertIn("2 layers", str(cm.exception))

    def test_insetSpreadAndMalformedValuesAreRefused(self):
        for text in ("inset 0 40px 10px -40px #1a1a1a", "0 8px 15px 2px rgba(0,0,0,0.04)", "0 1px 3px", "1px rgba(0,0,0,0.1)",
                     "0 1em 3px rgba(0,0,0,0.1)", "0 1px -3px rgba(0,0,0,0.1)", ""):
            with self.assertRaises(UnresolvableToken, msg=text):
                generate_themes.parse_shadow(text, "shadow-x")

    def test_everyShadowTokenInTheFamilyIsLoadedPerTheme(self):
        shadows = generate_themes.load_shadows(SOURCES_DIR)
        self.assertEqual(shadows["shadow-card"], {"light": "0 1px 3px rgba(0, 0, 0, 0.12)", "root-light": "0 1px 2px rgba(0, 0, 0, 0.05)"})
        self.assertIn("m27-win-shadow", shadows)


class SemanticPalette(unittest.TestCase):
    def _render(self, commit="9fa9816f"):
        return generate_themes.render_semantic(
            load_tokens(SOURCES_DIR), generate_themes.load_shadows(SOURCES_DIR),
            generate_themes.load_scalars(SOURCES_DIR), source_commit=commit)

    @staticmethod
    def _instances(swift):
        """The argument lines of the `dark` and the `light` instance, by member name."""
        out = {}
        for theme in ("dark", "light"):
            start = swift.index(f"public static let {theme} = Tokens.SemanticPalette(")
            body = swift[start:swift.index("\n    )\n", start)]
            out[theme] = dict(line.strip().rstrip(",").split(": ", 1) for line in body.splitlines()[1:])
        return out

    def test_rendersOneMemberPerTableRow(self):
        swift = self._render()
        self.assertEqual(swift.splitlines()[0],
                         "// GENERATED by Scripts/generate-themes.py from Scripts/token-sources "
                         "(Platform design-system 9fa9816f). Do not edit; run --sync.")
        self.assertIn("extension Tokens {", swift)
        self.assertIn("    public struct SemanticPalette: Hashable, Sendable {", swift)
        types = {"color": "Tokens.Color", "shadow": "Tokens.Elevation.Shadow", "px": "Double", "number": "Double"}
        instances = self._instances(swift)
        for member, token, kind in generate_themes.SEMANTIC_MAP:
            self.assertIn(f"        /// `{token}`.\n        public let {member}: {types[kind]}\n", swift)
            self.assertIn(member, instances["dark"])
            self.assertIn(member, instances["light"])
        self.assertEqual(len(instances["dark"]), len(generate_themes.SEMANTIC_MAP))
        self.assertEqual(len(instances["light"]), len(generate_themes.SEMANTIC_MAP))
        self.assertEqual(swift.count("public let "), len(generate_themes.SEMANTIC_MAP))

    def test_tableNamesAreUniqueAndTheCamelCasedTokenNames(self):
        members = [row[0] for row in generate_themes.SEMANTIC_MAP]
        tokens = [row[1] for row in generate_themes.SEMANTIC_MAP]
        self.assertEqual(len(set(members)), len(members))
        self.assertEqual(len(set(tokens)), len(tokens))
        for member, token, kind in generate_themes.SEMANTIC_MAP:
            head, *rest = token.split("-")
            self.assertEqual(member, head + "".join(part.capitalize() for part in rest), token)
            self.assertIn(kind, ("color", "shadow", "px", "number"), token)

    def test_coversEveryRoleFamilyTheProviderReads(self):
        tokens = {row[1] for row in generate_themes.SEMANTIC_MAP}
        for token in ("bg", "bg-surface", "bg-elevated", "bg-sunken", "fg-tertiary", "border-hairline", "focus-ring",
                      "row-hover", "field-border-focus", "btn-primary-fill", "btn-secondary-on", "status-info-fg",
                      "ring-running", "shadow-dropdown", "glass-surface-hover", "glass-blur", "glass-tint-op",
                      "ansi-magenta", "syntax-keyword", "widget-vibrant-primary", "widget-vibrant-bg-op",
                      "accent-op-hover-fill", "accent", "accent-hover", "accent-text",
                      "fill-primary", "fill-quinary", "status-caution", "status-paused"):
            self.assertIn(token, tokens)

    def test_valuesOfEveryKind(self):
        dark = self._instances(self._render())["dark"]
        self.assertEqual(dark["fg"], "Tokens.Color(hex: 0xFFFFFF, alpha: 0.85)")
        self.assertEqual(dark["shadowDropdown"],
                         "Tokens.Elevation.Shadow(color: Tokens.Color(hex: 0x000000, alpha: 0.22), blur: 10, x: 0, y: 4)")
        self.assertEqual(dark["glassBlur"], "20")              # 20px
        self.assertEqual(dark["glassClearBlur"], "40")
        self.assertEqual(dark["glassTintOp"], "0.12")          # a bare number
        self.assertEqual(dark["accentOpHoverFill"], "0.2")
        self.assertEqual(dark["widgetVibrantBgOp"], "0.1")

    def test_darkAndLightAreNotSwapped(self):
        # The naming trap: in the token files the key "light" is the DARK base and
        # "root-light" is the light theme. Read both raw values and pin where each lands.
        semantic = {t["name"]: t["value"] for t in json.loads((SOURCES_DIR / "semantic.json").read_text())["tokens"]}
        self.assertEqual(semantic["bg"], {"light": "#1e1e1e", "root-light": "#ffffff"})
        instances = self._instances(self._render())
        self.assertEqual(instances["dark"]["bg"], "Tokens.Color(hex: 0x1E1E1E)")
        self.assertEqual(instances["light"]["bg"], "Tokens.Color(hex: 0xFFFFFF)")
        self.assertEqual(instances["dark"]["accent"], "Tokens.Color(hex: 0x0A99FF)")
        self.assertEqual(instances["light"]["accent"], "Tokens.Color(hex: 0x0078F0)")
        self.assertEqual(instances["dark"]["fg"], "Tokens.Color(hex: 0xFFFFFF, alpha: 0.85)")
        self.assertEqual(instances["light"]["fg"], "Tokens.Color(hex: 0x000000, alpha: 0.85)")
        self.assertEqual(instances["dark"]["shadowCard"],
                         "Tokens.Elevation.Shadow(color: Tokens.Color(hex: 0x000000, alpha: 0.12), blur: 3, x: 0, y: 1)")
        self.assertEqual(instances["light"]["shadowCard"],
                         "Tokens.Elevation.Shadow(color: Tokens.Color(hex: 0x000000, alpha: 0.05), blur: 2, x: 0, y: 1)")

    def test_aTokenWithNoLightValueInheritsTheDarkBase(self):
        instances = self._instances(self._render())
        # A plain value with no root-light override is the same in both themes.
        for member, value in (("accentContrast", "Tokens.Color(hex: 0xFFFFFF)"), ("ansiRed", "Tokens.Color(hex: 0xF44747)")):
            self.assertEqual(instances["dark"][member], value)
            self.assertEqual(instances["light"][member], value)
        # An ALIAS with no root-light override is inherited as an alias and then
        # resolved inside the light theme: status-paused -> {status-warning}.
        self.assertEqual(instances["dark"]["statusPaused"], "Tokens.Color(hex: 0xFF9F0A)")
        self.assertEqual(instances["light"]["statusPaused"], "Tokens.Color(hex: 0xC57300)")
        self.assertEqual(instances["light"]["statusPaused"], instances["light"]["statusWarning"])
        self.assertEqual(instances["dark"]["ringRunning"], instances["dark"]["statusSuccess"])
        self.assertEqual(instances["light"]["ringRunning"], "Tokens.Color(hex: 0x299B45)")
        self.assertEqual(instances["light"]["focusRing"], instances["light"]["accent"])
        # Two alias hops: btn-secondary-on -> {fg1} -> {fg}.
        self.assertEqual(instances["light"]["btnSecondaryOn"], instances["light"]["fg"])
        # An alias on the dark side only: field-bg is {bg-surface} in the dark base, #ffffff in Root Light.
        self.assertEqual(instances["dark"]["fieldBg"], instances["dark"]["bgSurface"])
        self.assertEqual(instances["light"]["fieldBg"], "Tokens.Color(hex: 0xFFFFFF)")

    def test_swappingTheThemeKeysInTheSourcesSwapsTheOutput(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            sem = json.loads((sources / "semantic.json").read_text())
            bg = next(t for t in sem["tokens"] if t["name"] == "bg")
            bg["value"] = {"light": bg["value"]["root-light"], "root-light": bg["value"]["light"]}
            (sources / "semantic.json").write_text(json.dumps(sem))
            instances = self._instances(generate_themes.render_semantic(
                load_tokens(sources), generate_themes.load_shadows(sources), generate_themes.load_scalars(sources), "x"))
            self.assertEqual(instances["dark"]["bg"], "Tokens.Color(hex: 0xFFFFFF)")
            self.assertEqual(instances["light"]["bg"], "Tokens.Color(hex: 0x1E1E1E)")

    def test_unknownTokenFailsLoudly(self):
        for row in (("noSuchColour", "no-such-colour", "color"), ("shadowNope", "shadow-nope", "shadow"),
                    ("glassNopeBlur", "glass-nope-blur", "px"), ("accentOpNope", "accent-op-nope", "number")):
            saved = list(generate_themes.SEMANTIC_MAP)
            generate_themes.SEMANTIC_MAP.append(row)
            try:
                with self.assertRaises(UnresolvableToken) as cm:
                    self._render()
                self.assertIn(row[1], str(cm.exception))
            finally:
                generate_themes.SEMANTIC_MAP[:] = saved

    def test_aMissingTokenStopsGenerationWithExitTwo(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            data = json.loads((sources / "tokens.json").read_text())
            data["shadow"]["tokens"] = [t for t in data["shadow"]["tokens"] if t["name"] != "shadow-modal"]
            (sources / "tokens.json").write_text(json.dumps(data))
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(self._argv(tmp, sources)), 2)
            self.assertIn("shadow-modal", err.getvalue())
            self.assertFalse((Path(tmp) / "SemanticPalette+Generated.swift").exists())

    def test_aTableShadowWithTwoLayersStopsGeneration(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            data = json.loads((sources / "tokens.json").read_text())
            next(t for t in data["shadow"]["tokens"] if t["name"] == "shadow-card")["value"]["root-light"] = (
                "0 0 1px rgba(0,0,0,0.8), 0 1px 2px rgba(0, 0, 0, 0.05)")
            (sources / "tokens.json").write_text(json.dumps(data))
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(self._argv(tmp, sources)), 2)
            self.assertIn("shadow-card", err.getvalue())
            self.assertIn("2 layers", err.getvalue())

    def test_aKindThatDoesNotFitTheValueIsRefused(self):
        saved = list(generate_themes.SEMANTIC_MAP)
        try:
            for wrong in (("glassBlur", "glass-blur", "number"), ("glassTintOp", "glass-tint-op", "px"),
                          ("glassBlur", "glass-blur", "length")):  # the last: a kind the table does not define
                generate_themes.SEMANTIC_MAP[:] = [wrong if row[0] == wrong[0] else row for row in saved]
                with self.assertRaises(UnresolvableToken) as cm:
                    self._render()
                self.assertIn(wrong[1], str(cm.exception))
        finally:
            generate_themes.SEMANTIC_MAP[:] = saved

    @staticmethod
    def _argv(tmp, sources):
        return ["--sources", str(sources), "--output", str(Path(tmp) / "a.swift"), "--layout-output", str(Path(tmp) / "b.swift"),
                "--tokens-output", str(Path(tmp) / "c.swift"), "--palette-output", str(Path(tmp) / "d.swift"),
                "--semantic-output", str(Path(tmp) / "SemanticPalette+Generated.swift")]

    def test_checkCoversSemanticOutput(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            argv = self._argv(tmp, sources)
            self.assertEqual(main(argv), 0)
            self.assertEqual(main(["--check"] + argv), 0)
            # A token only the semantic palette reads: no other generated file may be what trips the check.
            data = json.loads((sources / "tokens.json").read_text())
            next(t for t in data["shadow"]["tokens"] if t["name"] == "shadow-card")["value"]["light"] = "0 1px 7px rgba(0, 0, 0, 0.12)"
            (sources / "tokens.json").write_text(json.dumps(data))
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["--check"] + argv), 1)
            self.assertIn("SemanticPalette+Generated.swift", err.getvalue())
            self.assertIn("blur: 7", err.getvalue())
            for other in ("a.swift", "b.swift", "c.swift", "d.swift"):
                self.assertNotIn(f"/{other} is stale", err.getvalue())  # the leading slash: "…Generated.swift" ends in "d.swift"

    def test_checkFailsWhenTheSemanticFileIsMissing(self):
        with tempfile.TemporaryDirectory() as tmp:
            sources = Path(shutil.copytree(SOURCES_DIR, Path(tmp) / "token-sources"))
            argv = self._argv(tmp, sources)
            self.assertEqual(main(argv), 0)
            (Path(tmp) / "SemanticPalette+Generated.swift").unlink()
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["--check"] + argv), 1)
            self.assertIn("SemanticPalette+Generated.swift", err.getvalue())

    def test_syncRegeneratesTheSemanticFile(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            # A stand-in design-system checkout: the vendored files in the layout --sync reads, in a git repository.
            design_system = Path(tmp) / "design-system"
            (design_system / "tokens").mkdir(parents=True)
            for src, dst in (("semantic.json", "tokens/semantic.json"), ("tokens.json", "tokens.json"),
                             ("type-scales.json", "tokens/type-scales.json"), ("platform.css", "platform.css")):
                shutil.copyfile(SOURCES_DIR / src, design_system / dst)
            data = json.loads((design_system / "tokens.json").read_text())
            next(t for t in data["shadow"]["tokens"] if t["name"] == "shadow-modal")["value"]["light"] = "0 9px 21px rgba(0, 0, 0, 0.31)"
            (design_system / "tokens.json").write_text(json.dumps(data))
            git = ["git", "-C", str(design_system), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                   "-c", "commit.gpgsign=false"]
            for command in (["init", "-q"], ["add", "."], ["commit", "-q", "-m", "tokens"]):
                subprocess.run(git + command, check=True, capture_output=True)
            commit = subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
            sources = Path(tmp) / "token-sources"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--sync", "--design-system", str(design_system)] + self._argv(tmp, sources)), 0)
            swift = (Path(tmp) / "SemanticPalette+Generated.swift").read_text()
            self.assertIn(f"Platform design-system {commit[:8]}", swift.splitlines()[0])
            self.assertEqual(self._instances(swift)["dark"]["shadowModal"],
                             "Tokens.Elevation.Shadow(color: Tokens.Color(hex: 0x000000, alpha: 0.31), blur: 21, x: 0, y: 9)")

    def test_theCommittedFileIsWhatTheGeneratorRenders(self):
        self.assertEqual(generate_themes.SEMANTIC_OUTPUT.read_text(), self._render(generate_themes._source_commit(SOURCES_DIR)))


if __name__ == "__main__":
    unittest.main()
