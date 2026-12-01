# DesignKit

Shared design system for CodeEditorKit, DiagramKit, and RepoPrompt.

- `DesignKitTokens` — primitive tokens (spacing, shape, typography, size, opacity, elevation, motion, fallback palette) and `Tokens.SemanticPalette`, each theme's semantic tokens under the design system's own names. Foundation-only.
- `DesignKitThemes` — the semantic theme pair (`Theme.dark`, `Theme.light`), accessibility resolution, SwiftUI/AppKit/UIKit bridges. Re-exports DesignKitTokens.
- `DesignKitThemeSelection` / `DesignKitThemeSelectionUI` — the user's appearance preference (System / Light / Dark), its persistence and controller, and the SwiftUI installation modifier.

The theme values are generated from the Apple Systems design system's token
files (`semantic.json`, `tokens.json`, `type-scales.json`), vendored under
`Scripts/token-sources/` with the design-system commit recorded in
`SOURCE.md` (plus `platform.css` for the layout values it alone carries). The
generated outputs are committed and never edited by hand:

- `Sources/DesignKitThemes/Themes/Theme+ReadyRoom.swift` — the dark and light themes;
- `Sources/DesignKitTokens/Size+Layout.swift` — window and pane metrics (`layout-*`);
- `Sources/DesignKitTokens/Tokens+Generated.swift` — spacing, radii and strokes,
  type sizes / weights / line heights / tracking / font stacks, and opacities;
- `Sources/DesignKitTokens/Palette+Generated.swift` — the accent and its hover,
  pressed and tint states, status colours, traffic lights and terminal ANSI;
- `Sources/DesignKitTokens/SemanticPalette+Generated.swift` —
  `Tokens.SemanticPalette.dark` and `.light`: surfaces, ink, borders, rows,
  fields, buttons, status, rings, shadows, glass, ANSI, syntax, widget
  rendering and the accent opacity ladder, each member named after its token
  (`bg-surface` is `bgSurface`).

The hand-written token files hold only the enum namespaces and the constants the
design system has no token for.

- Refresh from a local Platform checkout:
  `python3 -I Scripts/generate-themes.py --sync --design-system <Platform>/projects/design-system`
- Verify the committed Swift matches the vendored sources (CI runs this):
  `python3 -I Scripts/generate-themes.py --check`
- The role-to-token mapping lives in `render()` inside the generator, the
  scalar and palette mappings in `SCALAR_MAP` / `render_palette`, and the
  semantic palette's members in `SEMANTIC_MAP` (member, token, kind); change
  them there, regenerate, and review the Swift diff.
- Test the generator: `python3 -I Scripts/generate-themes-tests.py`

Platforms: macOS 14, iOS 17, visionOS 1, watchOS 10, tvOS 17.

## Usage

```swift
import DesignKitThemes

struct Sidebar: View {
    @Environment(\.designTheme) private var theme

    var body: some View {
        Text("Files")
            .font(.system(size: Tokens.Typography.Size.bodySM))
            .foregroundStyle(Color(tokens: theme.style.text.muted))
            .padding(Tokens.Spacing.md)
            .background(Color(tokens: theme.style.chrome.panelBackground))
    }
}

// At the window root (folds in the system accessibility environment):
ContentView().designTheme(.dark)
```

`Theme` is the editor-facing vocabulary. A UI layer with its own role names
reads the design system's values directly, without importing a UI framework:

```swift
import DesignKitTokens

let palette = Tokens.SemanticPalette.dark
palette.bgSurface      // Tokens.Color, `bg-surface`
palette.shadowCard     // Tokens.Elevation.Shadow, `shadow-card`
palette.glassBlur      // Double (points), `glass-blur`
```

Themes: `Theme.all == [.dark, .light]`, `Theme.default == .dark`,
`Theme.theme(for:)` picks by appearance. Build custom themes from primary
colors with `Theme.derive(name:appearance:background:foreground:accent:)`.

## License

MIT — see [LICENSE](LICENSE).
