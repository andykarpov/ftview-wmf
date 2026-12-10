# Changelog

## 1.2.1i (2026-12-10)

- JPEG, PNG and DXP files longer than one read portion (4 KiB) showed "Cannot display file" on the
  FT812: fifo_send waited for 0xFFC bytes of FIFO space, but while CMD_LOADIMAGE (CMD_INFLATE) reads
  its data its 12 (8) bytes stay in the FIFO and the space does not rise above 0xFF0. Portions are
  now at most 0x800 bytes (WC Improved PR #12).

## 1.2.0i (2026-12-10)

The first build for Wild Commander Improved 1.11i (branch `master`; FTVIEW32 1.1.0 for the stock
WC goes on in the branch `legacy`). FTView of WC Improved (with the list of videos, its own file
reading through WC) plus:

- The sound of an AVI through the audio player of the ESP32 (ZiFi32): PCM 8 / 16 bit, IMA ADPCM,
  A-law, mu-law, mono and stereo up to 65535 bytes a second, when PCM 8 bit cannot go to GS; the
  HUD says `ESP`. Pause, seek, the list of videos, PgDn / PgUp and the exit stop or restart the
  stream of the ESP.
- `-mode` in `wc.ini`: the FT812 video mode (0..14 of the SDK table, default 7 = 1024x768).
- A fourth code bank (page 11): the HUD template and the ESP client; the plugin takes 12 pages of
  the WC pool.
- `ftconv` (the converter of FTVIEW32) stays: `--audio esp` makes IMA ADPCM for the ESP.
