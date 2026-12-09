# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

`FTVIEW.WMF`: the FT812 viewer plugin of Wild Commander Improved 1.11i (C, SDCC) for TS-Conf with
the FT812 (Karabas Go / Mini G, ZX Evolution + VDAC2): JPG, PNG, DLS, DXP, AVI, XM / XMZ (ZiFi32).
It is FTView of github.com/andrewinsidelazarev/Wild-Commander-Improved (`source/plugins/ftview`,
MIT, Andrew Lazarev; LICENSE.WCI) with the sound of an AVI through the audio player of the ESP32
(ZiFi32) and the `-mode` option.

Branches: `master` = this build for WC Improved (versions `X.Y.Zi`, tag `vX.Y.Zi`); `legacy` =
FTVIEW32 for the stock WC 1.09..1.11 (Korochinskiy's ftview base, its own SD reader, versions
without `i`). A fix of a shared part (ftconv, the ESP client) goes to both.

## Source of truth

`build.py`, `src/`, `vendor/`, `tests/` (except `test_ftconv.py`) are the same as
`source/plugins/ftview` of the branch `feature/ftview-esp` of the fork
andykarpov/Wild-Commander-Improved (worktree `../wci-ftv`). Change them there (rebase that branch
on a new upstream FTView, run its tests), then copy here; `docs/WCI.md` is the upstream README of
the plugin with a note on top. Only `-mode` went upstream (PR #11 of WC Improved); the ESP sound
and the fourth bank are hardware-specific and stay in this repo (the maintainer does not take
such plugins into the tree).

## Build and tests

- `make`: SDCC 4.3.0 (`$SDCC_HOME`, default `~/.local/opt/sdcc-4.3.0`); the WMF is the same to the
  byte as the WC tree build and as CI (the 4.3.0 binary of sourceforge); CI fails if the
  committed `FTVIEW.WMF` differs from the build of the commit: commit the rebuilt WMF.
- `make venv`: intelhex, Pillow and z80 **1.0b3** (patched setup.py; the tests use its internals,
  1.2.0 breaks them). `make test`: test_ftview (the plugin on a Z80 model of WC, the FT812 SPI /
  DMA), test_esp (the ESP client against a ZiFi32 model, the choice of the sink, a whole AVI with
  its sound in the ESP), test_gs (needs `gs105a.rom` in `$GS_ROM_DIR`, else skipped), test_ftconv
  (ffmpeg). Run the tests with `-B`, not `-I` (they import their neighbours).
- Banks: image (page 0), video (9), list (10), aux (11: the HUD template, `src/esp.c` with its
  ring #A400..#B7FF); 8 buffer pages; header 12 pages. The page-1 tail holds the parameter
  blocks: LIST_FAR #FE00, HUD_FAR #FE40, AVI_FAR #FF00, ESP_WFX #FF70, ESP_FAR #FFC0 (#FFC0 is
  free in every buffer page). build.py checks the area limits of every bank.

## Release

Version in README (`Версия X.Y.Zi`) and CHANGELOG.md; tag `vX.Y.Zi` after the user's go
(a board check on the Mini G first). karabas-go ships it in its WC distribution.
