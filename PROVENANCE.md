# Asset provenance

This file records the origin of the artwork and the extra programs shipped with
Oyarsa Music Center. It is not a substitute for a legal review, but it is the
project's written record of where each piece came from.

## Oyarsa logo and app icon

- **Full logo source:** `branding/oyarsa-logo.png`
- **App icon source (1.34):** `branding/oyarsa-icon-1.34.png` (1024 × 1024 RGBA,
  transparent) and its vector source `branding/oyarsa-icon-1.34.svg`, drawn by
  Roger Barthares and digitised for 1.34 (variant 5, "aurora": a thin ring, a
  cassette, and a ten-bar wave across both gaps).
- **App icon source (1.27):** `branding/oyarsa-icon.png`, the cleaner circular mark
  supplied by the copyright holder (original file `Nebula Icon.png`,
  221 × 221 RGBA, transparent corners); renamed with the app in 1.30.
- **App icon:** `oyarsa.png`, generated from `branding/oyarsa-icon-1.34.png` at
  512 × 512. From 1.27 to 1.33 it was generated from `branding/oyarsa-icon.png`.
- **1.26 icon:** `oyarsa.png` was a crop of the purple circle in the full logo.
- **Copyright:** Copyright (C) 2026 Roger Barthares.
- **License:** distributed under GPL-3.0-only with the application.
- **Evidence:** original source image supplied by the copyright holder.

## Sync log icon

- **File:** `sync-log.png`
- **Icon:** Lucide `file-clock`.
- **Source:** <https://lucide.dev/icons/file-clock>
- **License:** ISC, with Feather-derived portions under MIT. See
  `LICENSES/Lucide.txt`.

## Repeat and shuffle icons

- **Location:** vector paths drawn in `oyarsa.py` (`player_icon` / `mode_icon`).
- **Icons:** `repeat`, `repeat-one`, `repeat-off`, `shuffle`, `shuffle-off`.
- **Source:** derived from Lucide's icon set.
- **License:** ISC, with Feather-derived portions under MIT. See
  `LICENSES/Lucide.txt`.

## EQ icon

- **File:** `assets/icons/eq.svg`
- **Icon:** a six-bar equalizer outline, drawn for Oyarsa Music Center by the
  copyright holder. It is not taken from an icon set.
- **License:** distributed under GPL-3.0-only with the application.
- **Note:** `PySide6.QtSvg` is not bundled and the app does not depend on it, so
  the button paints these six bars as paths (like `player_icon`) rather than
  loading the file at runtime.

## Playback-speed icon

- **File:** `assets/icons/gauge.svg`
- **Icon:** Lucide `gauge`, supplied by the copyright holder.
- **Source:** <https://lucide.dev/icons/gauge>
- **License:** ISC, with Feather-derived portions under MIT. See
  `LICENSES/Lucide.txt`.
- **Note:** painted as vector paths (`gauge_icon_pixmap`), like the EQ and chapter
  glyphs, because `PySide6.QtSvg` is not bundled.

## Other UI icons

- The remaining interface glyphs are drawn in `oyarsa.py`, use Qt standard icons,
  or are emoji rendered by the user's system font. They are not separate bundled
  image files.

## mtp-mount binaries

- **Files:** `bin/mtp-mount`, `bin/mtp-mountd`
- **Version:** 0.6.0
- **Source:** <https://github.com/vdavid/mtp-mount>
- **Copyright:** Copyright (c) 2026 David Veszelovszki.
- **License:** MIT OR Apache-2.0. See `LICENSES/MIT.txt` and
  `LICENSES/Apache-2.0.txt`.
- **Build:** unmodified source from crates.io, built locally on 2026-12-09 with
  Rust 1.100.1 (`cargo install mtp-mount --locked`), glibc 2.39, x86_64.
- **Why bundled:** the Ubuntu/Debian archives have no mtp-mount package, and the
  app must run without `cargo install`.

## Third-party fonts and libraries

See `THIRD_PARTY_LICENSES.md` for the bundled fonts, Qt/PySide6, FFmpeg, mutagen
and the native libraries. Those components keep their own copyrights and licenses.
