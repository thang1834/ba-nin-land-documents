# Accessibility

Bá Nin Land Documents is used by land-administration staff on desktop, mobile,
and a view-only TV map. We want every screen to be usable with a keyboard,
with a screen reader, and at large text sizes.

## Our target

We aim for **WCAG 2.2 level AA** on the web interface (`ui/web`):

- Text and meaningful icons meet AA contrast in both light and dark themes;
  theme colors come from shared design tokens so contrast stays consistent.
- Every interactive control is reachable and operable by keyboard, with a
  visible focus indicator.
- Controls have accessible names (visible text or `aria-label`); icon-only
  buttons carry a tooltip and an accessible label.
- Status is never conveyed by color alone — badges and map labels pair color
  with text or shape.
- Layouts reflow without horizontal scrolling at 200% zoom on common screen
  sizes; tables page at 15 rows by default to keep scanning manageable.
- Motion respects `prefers-reduced-motion` where animation is decorative.
- Windows High Contrast (`forced-colors: active`) keeps a system-color focus
  outline, selection and selected-item marker; scanned images and the map
  canvas keep their real colors because status color there is data.
- Native controls (checkbox/radio/range/progress) and the text caret follow
  the active light/dark theme token (`accent-color`/`caret-color`), not the
  browser's default blue. Chart tooltips and the worker-off dot likewise use
  the semantic surface/text/border/muted tokens instead of a fixed gray scale,
  so they match whichever theme is active.

## Known limitations

- The parcel map is inherently visual. Parcel lists, search, and owner lookup
  provide the same data in table form; the TV slideshow is view-only and is
  not a substitute for the interactive map.
- Scanned document images (OCR input) have no text alternative until OCR has
  run; the extracted text is then shown next to the image for review.
- Some legacy screens predate the design-token system and are being migrated
  in slices (see the UI token / dark-mode issues); contrast or focus gaps may
  remain there until each slice lands.

## Reporting an accessibility problem

Open an issue in this repository describing:

- the screen and what you were trying to do,
- your device, browser, and assistive technology (if any),
- what happened versus what you expected.

Please do not attach real personal records (identity numbers, land
certificates, spreadsheets with people's names) — describe the problem with
synthetic data instead. Accessibility reports are triaged like bugs and fixed
in the open.
