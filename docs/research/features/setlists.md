# Setlists (`HX_SETLISTS=1`, `tools/features/setlists.py`, `src/m4/setlists.s`)

Eight setlists of 126 presets instead of one. Status tags as in [conventions.md](../conventions.md).

## On the unit [verified on unit, RAM runs, 2026-12-08]

- **Picking a setlist:**
  - On Home, press the Upper Knob to see the eight setlists by name.
  - Turn to pick one, then press to open its presets. Opening another setlist loads its first preset.
  - Press again to go Home.
  - ACTION renames the highlighted setlist on the stock Save screen (mode 4, 16 characters).
- **No wraparound:** the footswitches, the preset scroll and MIDI Program Change stay inside the current setlist.
- **MIDI CC 32**, values 0–7, picks setlist 1–8 and keeps the preset slot.
- **Saving into any setlist:** on the Save screen (mode 0), pressing the Upper Knob steps through setlists 1–8. The setlist is shown in front of the destination preset's name ("1A  S3 New Preset"), and turning the knob still picks the slot.
  - After saving, the unit is on the copy, the same as when stock saves to a different slot.
  - Checked over USB: a copy from setlist 1 into setlist 3 landed in setlist 3, and setlists 1 and 2 were unchanged.
- **At boot**, any of setlists 2–8 that has no file is created with 126 "New Preset"s.
- **Remembering the current setlist** across power cycles uses virtual setting `0xf5` (`setlists.current`, container 114 bits 4..7). This needs an install to verify.


## The setlist on Home [verified offline: tests/test_setlists.py; seen on the unit, RAM run, 2026-12-08]

- Home shows the current setlist as `S1`–`S8` just left of the preset number, e.g. `S4 11A`. It's always shown, including `S1`.
- `sl_top` runs after the top view's paint (`chain_ptr` on the literal `0x28d96d90`, paint `0x28dca359`, shared with [more snapshots](more-snapshots.md)'s camera digits). It draws straight into the framebuffer, as that feature does. The next paint's GPDMA copy keeps those pixels, so the tag is redrawn after every top-view paint.
- **Placement:**
  - The preset number is the text widget at `0x2812ab10` (top view `0x2812aae0` + 0x30): hx35_boldFont, white, anchor 7 at (160, 237).
  - The tag is hx28_boldFont, white, anchor 0 (left, bottom), at x 8 whatever the number's width.
  - Its cell bottom is 5 rows below the number's (`237 - height - 5`), because hx28_boldFont inks rows 5–25 of its cell and hx35_boldFont from row 0. That keeps the bottoms of the characters level.
  - The snapshot camera at the right is untouched.
- **Erasing:**
  - Each paint fills the tag's 46×30 box black before drawing the text, with glyph pixels only (mode 1).
  - While the number is hidden there is no tag, and the last one is erased.
- **Known conflict:** with [BPM Display](bpm.md)'s dot at Left (x 70–99), the tag can cover part of the dot.
- **Offline preview:** rendered from the stock firmware's own glyphs and camera icons by a script outside this tree.

## Names

- Setlist 1's name is the stock SetlistDirectory record at `0x2822a2ec`. Stock HX Edit shows it.
- The names of setlists 2–8 are kept in Globals file 6, which no stock code uses:
  - Written as 8 entries of `{u32 id, char name[32]}`; entry N is setlist N+1, and entry 0 is unused.
  - Read at boot (`sl_read_names`).
  - Written with `0x28def790(entries, 8, 0, 6; [0x2822a2bc, 0x10])`.

## USB: command `0x64`, the setlist names [verified offline: tests/test_setlists.py; verified on unit, RAM run, 2026-12-08]

HX Edit's editor service (service 6) gets one more command. It claims its line in `tools/usb_commands.py`, and stock HX Edit never sends it. It is registered at boot by a `chain_bl` after `0x28d96adc`, like the [screen mirror](screen-mirror.md). The framing is in `tools/hx_ctl.py`'s docstring; the service is described in [m4/usb-editor.md](../m4/usb-editor.md).

| Request params (key `0x65`) | Action |
| --- | --- |
| nil, `{}`, or a map without `0x6d` | read |
| `{0x6b: setlist 0..7, 0x6d: name}` | rename that setlist, then read |

Rename details:
- Only the first 16 bytes of the name are kept.
- `""` clears a name, so the list shows "Setlist N" again.
- Setlist 0 (setlist 1) is renamed through the stock rename, so HX Edit sees the change.
- Keys may come in any order.
- Values may be a positive fixint or uint8 for `0x6b`, and str (fixstr or str8) or bin8 for `0x6d`.

Reply:
- `{0x66: seq, 0x67: 0, 0x68: [8 x str]}`, setlist 1 first. Each name is a str8 of up to 32 bytes, and an unnamed setlist is `""`.
- A bad request gets the service's error reply, status 255 with `{0x6f: -3}`. That covers a setlist outside 0..7, a name without a setlist, params that aren't a map, or a value that runs past the request.

Example (`tools/hx_ctl.py`):

```
hx_ctl.py setlist-names                 # 1  PRESETS / 2  Gig / 3  ...
hx_ctl.py setlist-names --set 2 Sunday  # rename setlist 3, then list
```

```python
from hx_ctl import HxCtl
with HxCtl() as hx:
    names = hx.setlist_names()          # ['PRESETS', '', 'Gig', '', '', '', '', '']
    hx.rename_setlist(2, 'Sunday')      # -> the 8 names
```

Raw, on the editor stream:
- Request: `{0x66: seq, 0x64: 0x64, 0x65: nil}`, or `0x65: {0x6b: 2, 0x6d: "Sunday"}`.
- `0x65` must be the last key; `hx_ctl` packs it that way.

## What stays untested

- An installed build: whether names and the current setlist survive a power cycle. A RAM run keeps every write in RAM.
- Whether HX Edit backups (.hxb) include setlists 2–8. Names 2–8 are not in them.
