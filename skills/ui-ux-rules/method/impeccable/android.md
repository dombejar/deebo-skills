> **Changed by us.** Copied from <https://github.com/pbakaus/impeccable>, file `skill/reference/android.md`, at commit `e81c01c2b8d73c3dec77091137bcc8200647a692` (2026-12-02). License: Apache-2.0, in `LICENSE` beside this file, with `NOTICE.md`. Copyright 2025 Paul Bakaus. This is a changed copy, not the original. Its phone rules come from ehmo's <https://github.com/ehmo/platform-design-skills> (MIT), as `NOTICE.md` says; that license is in `LICENSE-platform-design-skills`.
>
> Explains rules: B2, B7, H1, H2
>
> We changed it:
> - Deleted the hidden rule comments.
> - Cut the `adb` capture, theme and font-scale commands; kept the advice to capture each device class and check dark theme and a larger font scale.
> - Changed the touch target from 48 dp to 44 dp, to match list line H1. The line now also says Material's guide gives 48 dp.
> - Cut the step to build and install the app on a device; the screenshot rule stays.
>
> Hidden characters: none.

# Android platform

For native Android apps: Jetpack Compose, Android Views, React Native, Expo, Flutter shipping to Android hardware.

On native, the visitor mode narrows what expression may override. Material Design 3 governs structure, navigation, and interaction in every mode; brand expresses through Material's theming (color roles, type scale, shape, motion). A Material-everywhere cross-platform app that also ships to iPhone still owes iOS its OS guarantees on that hardware: safe-area insets, Reduce Motion, edge-swipe back.

## The Android slop test

Would a fluent Android user trust this app, or trip on off-spec components? The most common tell is an iOS app wearing Android's skin: a bottom-only navigation copied from iPhone, a back arrow that ignores the system Back gesture, Cupertino-shaped switches and dialogs. Material 3 is the rulebook; follow its components and theme the brand through it.

## Layout & structure

- **Material navigation, matched to size.** Navigation bar (bottom, 3–5 destinations) on compact width; navigation rail or drawer on expanded width. Never ship a phone bottom-bar untouched on a tablet.
- **System Back always works.** Honor the predictive Back gesture and Back button; never trap the user or hijack the gesture.
- **Edge-to-edge with window insets.** Apply the status bar, navigation bar, display cutout, and IME insets so content never hides behind system bars or the keyboard.
- **Top app bar for screen context**; pair with a FAB when the screen has a single primary action.

## Touch targets

- **44×44 dp minimum** for every touch target, with at least 8 dp between them. (Material's own guide says 48 dp.)

## Typography

- **Material type scale.** Display, Headline, Title, Body, Label roles (large/medium/small each). Map text to roles; never hand-pick sizes per screen.
- **Roboto is the system face**; theme a brand face in through the type scale, keeping body, labels, and controls legible and consistent.
- **sp units, never fixed px**, so type follows the system font-size setting.

## Color & theming

- **Material color roles** (primary, on-primary, surface, surface-variant, secondary-container, outline, error). Role tokens resolve light/dark and contrast variants automatically; raw hex breaks there.
- **Dynamic Color (Material You)** where it fits: derive the scheme from the user's wallpaper on Android 12+, with a static fallback.
- **Dark theme is a first-class scheme.** Design and test it; never a quick invert.
- **Tonal elevation.** Convey elevation through the standard surface tonal levels (plus shadow where appropriate); no arbitrary drop shadows.

## Components & motion

- **Material components.** Buttons (filled / tonal / outlined / text), FAB, switches, chips, snackbars, bottom sheets, Material dialogs, navigation bar/rail/drawer. Never port iOS controls or invent equivalents.
- **One FAB, one primary action.** Never stack FABs or spend one on a secondary task.
- **Snackbars for transient feedback** (actionable when useful, never a toast for that); dialogs only for decisions that must interrupt.
- **Material motion patterns.** Container transform, shared-axis, fade-through, with standard easing and durations; honor the system Remove animations setting with a crossfade or instant cut.

## Verifying the build

- **Screenshots come from the emulator or a real device, never a browser.** Capture every device class the app ships to, at least one phone and, when tablets are a target, one tablet.
- **Dark theme and font scale belong in the pass.** A check in the dark theme and at a larger font scale catches the clipped labels a fixed layout hides.
- **Emulators give breadth; gestures, refresh rates, and performance need hardware.** Say which one produced the evidence.
