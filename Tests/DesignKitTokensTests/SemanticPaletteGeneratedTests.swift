import Foundation
import Testing
@testable import DesignKitTokens

/// The generated semantic palette (DesignKit 3.1.0): one theme's tokens under the
/// design system's own names. These pin values read off the vendored token files,
/// in both themes, so a swapped theme key or a dropped inheritance fails here.
@Suite struct SemanticPaletteGeneratedTests {
	private typealias P = Tokens.SemanticPalette
	private typealias C = Tokens.Color

	/// In the token files the key `light` holds the dark base and `root-light`
	/// the light theme. `bg` is `#1e1e1e` under `light` and `#ffffff` under `root-light`.
	@Test func darkIsTheDarkBaseAndLightIsRootLight() {
		#expect(P.dark.bg == C(hex: 0x1E1E1E))
		#expect(P.light.bg == C(hex: 0xFFFFFF))
		#expect(P.dark.fg == C(hex: 0xFFFFFF, alpha: 0.85))
		#expect(P.light.fg == C(hex: 0x000000, alpha: 0.85))
		#expect(P.dark.accent == C(hex: 0x0A99FF))
		#expect(P.light.accent == C(hex: 0x0078F0))
		#expect(P.dark != P.light)
	}

	@Test func surfacesTextAndBorders() {
		#expect(P.dark.bgSurface == C(hex: 0x262627))
		#expect(P.light.bgSurface == C(hex: 0xF6F6F6))
		#expect(P.dark.bgSunken == C(hex: 0x2E2E30))
		#expect(P.light.bgElevated == C(hex: 0xFFFFFF))
		#expect(P.dark.fgSecondary == C(hex: 0xFFFFFF, alpha: 0.55))
		#expect(P.light.fgSecondary == C(hex: 0x000000, alpha: 0.56))
		#expect(P.dark.fgDisabled == C(hex: 0xFFFFFF, alpha: 0.15))
		#expect(P.light.fgDisabled == C(hex: 0x000000, alpha: 0.18))
		#expect(P.dark.borderStrong == C(hex: 0xFFFFFF, alpha: 0.35))
		#expect(P.light.borderStrong == C(hex: 0x000000, alpha: 0.43))
		#expect(P.dark.fillPrimary == C(hex: 0xFFFFFF, alpha: 0.10))
		#expect(P.light.fillQuinary == C(hex: 0x000000, alpha: 0.02))
	}

	/// An alias is followed inside its own theme, and an alias with no Root Light
	/// value is inherited as an alias, not as the dark colour it resolved to.
	@Test func aliasesResolveInsideEachTheme() {
		#expect(P.dark.accentText == P.dark.accent)
		#expect(P.light.accentText == C(hex: 0x0064D6))
		#expect(P.dark.focusRing == P.dark.accent)
		#expect(P.light.focusRing == P.light.accent)
		#expect(P.dark.statusPaused == C(hex: 0xFF9F0A))
		#expect(P.light.statusPaused == C(hex: 0xC57300))
		#expect(P.dark.ringRunning == P.dark.statusSuccess)
		#expect(P.light.ringRunning == C(hex: 0x299B45))
		#expect(P.dark.btnSecondaryOn == P.dark.fg)
		#expect(P.light.btnSecondaryOn == P.light.fg)
		#expect(P.dark.fieldBg == P.dark.bgSurface)
		#expect(P.light.fieldBg == C(hex: 0xFFFFFF))
	}

	@Test func aTokenWithNoRootLightValueKeepsItsDarkBaseValue() {
		#expect(P.dark.accentContrast == C(hex: 0xFFFFFF))
		#expect(P.light.accentContrast == C(hex: 0xFFFFFF))
		#expect(P.light.ansiRed == P.dark.ansiRed)
		#expect(P.dark.ansiRed == C(hex: 0xF44747))
	}

	@Test func buttonsAndStatus() {
		#expect(P.dark.btnPrimaryFill == C(hex: 0x0A6FD6))
		#expect(P.light.btnPrimaryFill == C(hex: 0x0064D6))
		#expect(P.dark.btnTonalFill == C(hex: 0x0A99FF, alpha: 0.2))
		#expect(P.dark.btnTonalOn == C(hex: 0x4AB4FF))
		#expect(P.light.btnTonalOn == C(hex: 0x005DBA))
		#expect(P.dark.statusErrorFg == C(hex: 0xFF6961))
		#expect(P.light.statusErrorFg == C(hex: 0xB8201A))
		#expect(P.light.statusSuccessFg == C(hex: 0x1E7B34))
		#expect(P.dark.statusCaution == C(hex: 0xFFD60A))
		#expect(P.light.statusCaution == C(hex: 0xA08500))
		#expect(P.dark.statusInfoFg == C(hex: 0x4CB0FF))
		#expect(P.light.statusInfoFg == P.light.accentText)
	}

	/// The accent hover is an `oklch()` value in the files: a darker accent, still blue.
	@Test func accentHoverIsADarkerAccent() {
		for palette in [P.dark, P.light] {
			let hover = palette.accentHover, base = palette.accent
			#expect(Int(hover.red) + Int(hover.green) + Int(hover.blue) < Int(base.red) + Int(base.green) + Int(base.blue))
			#expect(hover.blue > hover.red)
			#expect(hover.alpha == 1)
		}
		#expect(P.dark.accentHover == Tokens.Palette.Accent.hoverDark)
		#expect(P.light.accentHover == Tokens.Palette.Accent.hoverLight)
	}

	/// `shadow-*` are CSS box-shadow shorthand: `0 4px 10px rgba(0, 0, 0, 0.22)`.
	@Test func shadowsCarryColourBlurAndOffset() {
		typealias Shadow = Tokens.Elevation.Shadow
		#expect(P.dark.shadowCard == Shadow(color: C(hex: 0x000000, alpha: 0.12), blur: 3, x: 0, y: 1))
		#expect(P.light.shadowCard == Shadow(color: C(hex: 0x000000, alpha: 0.05), blur: 2, x: 0, y: 1))
		#expect(P.dark.shadowDropdown == Shadow(color: C(hex: 0x000000, alpha: 0.22), blur: 10, x: 0, y: 4))
		#expect(P.light.shadowDropdown == Shadow(color: C(hex: 0x000000, alpha: 0.12), blur: 8, x: 0, y: 4))
		#expect(P.dark.shadowModal == Shadow(color: C(hex: 0x000000, alpha: 0.30), blur: 20, x: 0, y: 8))
		#expect(P.light.shadowModal == Shadow(color: C(hex: 0x000000, alpha: 0.15), blur: 16, x: 0, y: 8))
	}

	@Test func glassColoursBlursAndOpacities() {
		#expect(P.dark.glassBg == C(hex: 0x2C2C2E, alpha: 0.75))
		#expect(P.light.glassBg == C(hex: 0xFFFFFF, alpha: 0.85))
		#expect(P.dark.glassSurfaceHover == C(hex: 0x50505A, alpha: 0.38))
		#expect(P.light.glassSurfaceHover == C(hex: 0x000000, alpha: 0.08))
		#expect(P.dark.glassHighlight == C(hex: 0xFFFFFF, alpha: 0.15))
		#expect(P.light.glassHighlight == C(hex: 0xFFFFFF, alpha: 0.60))
		for palette in [P.dark, P.light] {
			let blurs: [Double] = [palette.glassBlur, palette.glassClearBlur, palette.glassInteractiveBlur]
			#expect(blurs == [20, 40, 16])
			#expect(palette.glassTintOp == 0.12)
			#expect(palette.widgetVibrantBgOp == 0.10)
		}
	}

	@Test func accentOpacityLadder() {
		for palette in [P.dark, P.light] {
			let ladder: [Double] = [palette.accentOpSubtle, palette.accentOpFill, palette.accentOpSelectedRow,
				palette.accentOpActiveFill, palette.accentOpHoverFill, palette.accentOpGradientHigh, palette.accentOpBorder,
				palette.accentOpActiveBorder, palette.accentOpGlow, palette.accentOpSolid]
			#expect(ladder == [0.08, 0.10, 0.12, 0.15, 0.20, 0.25, 0.30, 0.50, 0.60, 0.80])
		}
	}

	@Test func syntaxAndWidgetRendering() {
		#expect(P.dark.syntaxKeyword == C(hex: 0x569CD6))
		#expect(P.light.syntaxKeyword == C(hex: 0x0000FF))
		#expect(P.dark.widgetVibrantPrimary == C(hex: 0xFFFFFF, alpha: 0.90))
		#expect(P.light.widgetVibrantPrimary == C(hex: 0x000000, alpha: 0.90))
		#expect(P.dark.widgetAccentedSecondary == C(hex: 0xFFFFFF, alpha: 0.55))
	}

	@Test func generatedHeaderNamesTheVendoredCommit() throws {
		let root = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
		let source = try String(contentsOf: root.appendingPathComponent("Scripts/token-sources/SOURCE.md"), encoding: .utf8)
		let commit = try #require(source.firstMatch(of: /Commit:\s*([0-9a-f]{8})/)?.1)
		let generated = try String(
			contentsOf: root.appendingPathComponent("Sources/DesignKitTokens/SemanticPalette+Generated.swift"), encoding: .utf8)
		#expect(generated.hasPrefix("// GENERATED"))
		#expect(generated.contains(String(commit)))
	}
}
