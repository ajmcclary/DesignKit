import Foundation

/// Umbrella namespace for the DesignKit token system.
///
/// All static design values (typography, spacing, shape, opacity, animation,
/// size, fallback palette) live under this enum, and so does
/// `Tokens.SemanticPalette`: each theme's semantic tokens under the design
/// system's own names. The editor-facing roles built from them live in
/// `DesignKitThemes`' `Theme` type, not here.
///
/// This package is the canonical source of these values; the CSS mirror and
/// per-project generators it descends from are retired.
public enum Tokens {
    /// Tokens schema version. Bumped on backwards-incompatible token changes.
    public static let schemaVersion = "3.0.0"
}
