# Super Mario World Real-ACE Video Player (`10.02 FPS` + `4bpp` Sprite Faces + `5,680 Hz` BRR)

Plays a 20-second video clip with synced voice audio inside an **unmodified `Super Mario World (USA) Rev 0`** ROM using **cold-boot Arbitrary Code Execution (ACE)** — zero ROM patches, zero emulator memory pokes, and zero live input streaming during playback.

> **Verification status:** Verified byte-for-byte (`0 / 237,513` mismatches across all 4 stages) in **`lsnes` (`bsnes v085 Compatibility` core)**. All techniques are designed to be legal on stock NTSC SNES hardware (two Super Multitaps / replay device), though it has **not yet been tested on a physical SNES console**.

---

## Architecture (`231.91 KB` across all 4 physical SNES RAM pools)

| Physical SNES Pool | Used / Capacity | Utilization | Contents |
| :--- | ---: | ---: | :--- |
| **WRAM Bank `$7E`** | `58,321 / 58,368 B` | `99.9%` | Scene bits, 2bpp BP1 stream, 4bpp Face P1 (`f=0..182`) |
| **WRAM Bank `$7F`** | `63,599 / 65,536 B` | `97.0%` | 65816 player engine (`7.0 KB`), 2bpp BP0, Attr LZSS, Face P1 (`f=183..199`) |
| **S-PPU VRAM (3 blocks)** | `50,300 / 50,944 B` | `98.7%` | `$0880..$3FFF`, `$4C00..$5FFF`, `$6800..$7FFF` (Face P0+P2+P3, read back via hardware B→A DMA `$4300=$81, $4301=$39`) |
| **SPC700 ARAM** | `64,156 / 65,536 B` | `97.9%` | 51-byte custom `$0400` SPC uploader + `5,680 Hz` BRR audio (`63,900 B` @ `$0600..$FF9B`) |

### Key Technical Details
- **Video:** `72×128` 2bpp BG1 (`8` perceptual palettes per scene, SMW's authentic olive-green backdrop `$01E8` preserved) + **`32×32` `4bpp` (15-color) OAM hardware sprite face overlay** (4 `16×16` sprites on OAM `2..5`, Sprite Palette 1, priority 3).
- **Framerate:** Exact **`10.02 FPS`** (`200` frames, locked `6` NTSC VBlanks/frame) with atomic VBlank #0 uploads (palettes + 2bpp body + 4bpp face + attributes).
- **Audio:** `5,680 Hz` S-DSP BRR (`20.00s` voice audio) loaded via a custom 51-byte SPC700 uploader at `$0400` that disables SMW's S-DSP echo RAM writes (`DSP[$6C] = $20`) before streaming `$0500..$FF9B`.
- **Upload:** 4-stage `8 B/frame` auto-joypad (`$4218..$421F`) loader booted from a 92-byte bootloader pumped via the SMW Yoshi's Island 2 ACE setup.

---

## Reproducing Locally

You must supply your own legally obtained copy of **`Super Mario World (USA)` (Rev 0)** matching the official No-Intro hashes:
- **Size:** `524,288 B` (unheadered `.sfc`)
- **CRC32:** `B19ED489`
- **MD5:** `cdd3c8c37322978ca8669b34bc89c804`
- **SHA-1:** `6b47bb75d16514b6a476aa0c73a683a2a4c18765`
- **SHA-256:** `0838e531fe22c077528febe14cb3ff7c492f1f5fa8de354192bdff7137c27f5b`

### Running the Pre-Built TAS Movie (`.lsmv`)
1. Place your verified `smw_usa.sfc` in `ace_tas/smw_usa.sfc`.
2. Open **`lsnes` (`bsnes v085 Compatibility`)** with `ace_tas/smw_usa.sfc`.
3. Load `ace_tas/saiyanfeld_real_ace_10fps_4bpp.lsmv` (`33,857` frames; playback begins at frame `32,601` after the ~8m21s controller-input upload — use turbo during upload).

### Rebuilding from Source
Requires Python 3.10+ (`numpy`, `pillow`), `ffmpeg`, `asar` (`tools/asar/asar.exe`), the base `3989M.lsmv` prefix from TASVideos (`ace_tas/3989M.lsmv`), and a 20-second source video (`input.mp4` in the repo root, or set `SOURCE_VIDEO=/path/to/video.mp4`).

```bash
python gen_scenery_v23.py                  # generates v22_scenery_data.inc
python ace_tas/build_percep_palettes.py    # fits 8 perceptual YCbCr palettes per scene
python ace_tas/encode_5680hz_brr.py        # encodes 5,680 Hz BRR + $0500..$FF9B ARAM blob
python ace_tas/encode_10fps_4bpp.py        # encodes 200f 72x128 2bpp + 32x32 4bpp OAM data
python ace_tas/build_10fps_lsmv.py         # assembles all 5 stages & splices .lsmv
```

---

## Credits & Acknowledgments
- **SMW ACE Exploit Setup (`f=0..2504`):** Based on [TASVideos 3989M](https://tasvideos.org/3989M) (*Super Mario World "game end glitch"*) by **Doomsday31415**, **BrunoVisnadi**, and **Masterjun**.
- **Emulator & Assembler:** `lsnes` (`bsnes v085` by Near/byuu) and `asar` 65816 assembler.
- **No copyrighted ROMs, Nintendo assets, or source video files are included in this repository.**
