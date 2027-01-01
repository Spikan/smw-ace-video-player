"""Minimal, rock-solid Python ctypes wrapper for snes9x_libretro.dll (SNES emulation).

Provides:
  - 1-frame stepping (`emu.tick()`)
  - 256x224 RGB24 video framebuffer (`emu.frame_rgb`)
  - Stereo int16 audio chunks (`emu.audio_chunks`)
  - 2-port 12-button SNES joypad inputs (`emu.set_pad(port, mask)`)
  - Direct 128 KB WRAM access (`emu.wram[0..0x1FFFF]` = `$7E0000..$7FFFFF`)
  - Save states (`emu.save_state(path)` / `emu.load_state(path)`)
"""

from __future__ import annotations

import ctypes
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
DEFAULT_DLL = ROOT / "tools" / "snes9x" / "snes9x_libretro.dll"
DEFAULT_ROM = ROOT / "ace_tas" / "smw_usa.sfc"

# Libretro constants
RETRO_ENVIRONMENT_SET_PIXEL_FORMAT = 10
RETRO_PIXEL_FORMAT_0RGB1555 = 0
RETRO_PIXEL_FORMAT_XRGB8888 = 1
RETRO_PIXEL_FORMAT_RGB565 = 2
RETRO_DEVICE_JOYPAD = 1
RETRO_DEVICE_MULTITAP = (1 << 8) | RETRO_DEVICE_JOYPAD  # 257 (Hudson Super Multitap!)
RETRO_MEMORY_SYSTEM_RAM = 2

# Libretro joypad button IDs -> standard SNES $4218/$4219 bit order!
# SNES native 16-bit joypad register ($4218 low / $4219 high):
#   Bit 15: B, 14: Y, 13: Select, 12: Start, 11: Up, 10: Down, 9: Left, 8: Right
#   Bit  7: A,  6: X,  5: L,       4: R,      3..0: 0
SNES_BTN_TO_LIBRETRO = {
    "b": 0,
    "y": 1,
    "select": 2,
    "start": 3,
    "up": 4,
    "down": 5,
    "left": 6,
    "right": 7,
    "a": 8,
    "x": 9,
    "l": 10,
    "r": 11,
}

# Bit mask matching SNES $4218/$4219 16-bit register layout (bits 4..15)
SNES_BTN_MASK = {
    "b": 1 << 15,
    "y": 1 << 14,
    "select": 1 << 13,
    "start": 1 << 12,
    "up": 1 << 11,
    "down": 1 << 10,
    "left": 1 << 9,
    "right": 1 << 8,
    "a": 1 << 7,
    "x": 1 << 6,
    "l": 1 << 5,
    "r": 1 << 4,
}


class RetroGameInfo(ctypes.Structure):
    _fields_ = [
        ("path", ctypes.c_char_p),
        ("data", ctypes.c_void_p),
        ("size", ctypes.c_size_t),
        ("meta", ctypes.c_char_p),
    ]


class RetroGameGeometry(ctypes.Structure):
    _fields_ = [
        ("base_width", ctypes.c_uint),
        ("base_height", ctypes.c_uint),
        ("max_width", ctypes.c_uint),
        ("max_height", ctypes.c_uint),
        ("aspect_ratio", ctypes.c_float),
    ]


class RetroSystemTiming(ctypes.Structure):
    _fields_ = [
        ("fps", ctypes.c_double),
        ("sample_rate", ctypes.c_double),
    ]


class RetroSystemAVInfo(ctypes.Structure):
    _fields_ = [
        ("geometry", RetroGameGeometry),
        ("timing", RetroSystemTiming),
    ]


ENV_CB = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint, ctypes.c_void_p)
VIDEO_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_size_t)
AUDIO_SAMPLE_CB = ctypes.CFUNCTYPE(None, ctypes.c_int16, ctypes.c_int16)
AUDIO_BATCH_CB = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.POINTER(ctypes.c_int16), ctypes.c_size_t)
INPUT_POLL_CB = ctypes.CFUNCTYPE(None)
INPUT_STATE_CB = ctypes.CFUNCTYPE(ctypes.c_int16, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint)


class SNESEmu:
    def __init__(self, rom_path: Path = DEFAULT_ROM, dll_path: Path = DEFAULT_DLL) -> None:
        self.lib = ctypes.CDLL(str(dll_path))
        self.pixel_format = RETRO_PIXEL_FORMAT_0RGB1555
        self.pads = [0] * 8  # 16-bit SNES button masks (bits 4..15) for up to 8 Multitap pads
        self.multitap = False
        self._input_log: set[tuple[int, int, int]] | None = None
        self.frame_rgb = np.zeros((224, 256, 3), dtype=np.uint8)
        self.record_audio = False
        self.audio_chunks: list[bytes] = []

        # Keep callback references alive
        self._env_cb = ENV_CB(self._on_env)
        self._video_cb = VIDEO_CB(self._on_video)
        self._audio_sample_cb = AUDIO_SAMPLE_CB(self._on_audio_sample)
        self._audio_batch_cb = AUDIO_BATCH_CB(self._on_audio_batch)
        self._input_poll_cb = INPUT_POLL_CB(self._on_input_poll)
        self._input_state_cb = INPUT_STATE_CB(self._on_input_state)

        self.lib.retro_set_environment(self._env_cb)
        self.lib.retro_set_video_refresh(self._video_cb)
        self.lib.retro_set_audio_sample(self._audio_sample_cb)
        self.lib.retro_set_audio_sample_batch(self._audio_batch_cb)
        self.lib.retro_set_input_poll(self._input_poll_cb)
        self.lib.retro_set_input_state(self._input_state_cb)

        self.lib.retro_init()

        self._rom_bytes = rom_path.read_bytes()
        info = RetroGameInfo(
            path=str(rom_path).encode("utf-8"),
            data=ctypes.cast(ctypes.c_char_p(self._rom_bytes), ctypes.c_void_p),
            size=len(self._rom_bytes),
            meta=None,
        )
        self.lib.retro_load_game.restype = ctypes.c_bool
        if not self.lib.retro_load_game(ctypes.byref(info)):
            raise RuntimeError(f"Failed to load SNES ROM: {rom_path}")

        self.av_info = RetroSystemAVInfo()
        self.lib.retro_get_system_av_info(ctypes.byref(self.av_info))
        self.fps = float(self.av_info.timing.fps)
        self.sample_rate = float(self.av_info.timing.sample_rate)

        self.lib.retro_get_memory_data.restype = ctypes.c_void_p
        self.lib.retro_get_memory_size.restype = ctypes.c_size_t
        wram_ptr = self.lib.retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM)
        wram_sz = self.lib.retro_get_memory_size(RETRO_MEMORY_SYSTEM_RAM)
        self.wram = (ctypes.c_uint8 * wram_sz).from_address(wram_ptr)

        self.lib.retro_serialize_size.restype = ctypes.c_size_t
        self.lib.retro_serialize.restype = ctypes.c_bool
        self.lib.retro_unserialize.restype = ctypes.c_bool

    def _on_env(self, cmd: int, data: ctypes.c_void_p) -> bool:
        if cmd == RETRO_ENVIRONMENT_SET_PIXEL_FORMAT and data:
            self.pixel_format = ctypes.cast(data, ctypes.POINTER(ctypes.c_uint)).contents.value
            return True
        return False

    def _on_video(self, data: ctypes.c_void_p, width: int, height: int, pitch: int) -> None:
        if not data or width == 0 or height == 0:
            return
        if self.pixel_format == RETRO_PIXEL_FORMAT_RGB565:
            raw = np.ctypeslib.as_array((ctypes.c_uint8 * (height * pitch)).from_address(data))
            rows = raw.reshape(height, pitch)[:, : width * 2].view(np.uint16)
            r = ((rows >> 11) & 0x1F) * 255 // 31
            g = ((rows >> 5) & 0x3F) * 255 // 63
            b = (rows & 0x1F) * 255 // 31
            rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
        elif self.pixel_format == RETRO_PIXEL_FORMAT_XRGB8888:
            raw = np.ctypeslib.as_array((ctypes.c_uint8 * (height * pitch)).from_address(data))
            bgra = raw.reshape(height, pitch)[:, : width * 4].reshape(height, width, 4)
            rgb = bgra[:, :, [2, 1, 0]].copy()
        else:  # 0RGB1555
            raw = np.ctypeslib.as_array((ctypes.c_uint8 * (height * pitch)).from_address(data))
            rows = raw.reshape(height, pitch)[:, : width * 2].view(np.uint16)
            r = ((rows >> 10) & 0x1F) * 255 // 31
            g = ((rows >> 5) & 0x1F) * 255 // 31
            b = (rows & 0x1F) * 255 // 31
            rgb = np.stack([r, g, b], axis=-1).astype(np.uint8)
        # Normalize to 256x224
        if rgb.shape[0] > 224:
            rgb = rgb[:224]
        if rgb.shape[1] > 256:
            rgb = rgb[:, :256]
        self.frame_rgb = rgb

    def _on_audio_sample(self, left: int, right: int) -> None:
        if self.record_audio:
            self.audio_chunks.append(np.array([left, right], dtype=np.int16).tobytes())

    def _on_audio_batch(self, data: ctypes.POINTER(ctypes.c_int16), frames: int) -> int:
        if self.record_audio and data and frames > 0:
            buf = ctypes.string_at(data, frames * 4)
            self.audio_chunks.append(buf)
        return frames

    def _on_input_poll(self) -> None:
        pass

    def enable_multitap(self, port0: bool = True, port1: bool = True) -> None:
        """Enable Hudson Super Multitap (up to 8 SNES pads) in snes9x_libretro.dll."""
        self.lib.retro_set_controller_port_device.argtypes = [ctypes.c_uint, ctypes.c_uint]
        if port0:
            self.lib.retro_set_controller_port_device(0, RETRO_DEVICE_MULTITAP)
        if port1:
            self.lib.retro_set_controller_port_device(1, RETRO_DEVICE_MULTITAP)
        self.multitap = port0 or port1

    def _on_input_state(self, port: int, device: int, index: int, btn_id: int) -> int:
        if self._input_log is not None:
            self._input_log.add((port, device, index))
        if device not in (RETRO_DEVICE_JOYPAD, RETRO_DEVICE_MULTITAP):
            return 0
        # Snes9x libretro sends either port=0..7 (index=0) or port=0..1 (index=0..3)
        pad_idx = port if index == 0 else (port * 4 + index)
        if not (0 <= pad_idx < len(self.pads)):
            return 0
        mask = self.pads[pad_idx]
        # Map libretro btn_id (0..11) to SNES $4218/$4219 bit (15..4)
        if 0 <= btn_id <= 11:
            bit = 15 - btn_id if btn_id < 8 else (7 - (btn_id - 8))
            return 1 if (mask & (1 << bit)) else 0
        return 0

    def set_pad(self, port: int, mask: int) -> None:
        self.pads[port] = mask & 0xFFF0

    def set_buttons(self, port: int, *buttons: str) -> None:
        m = 0
        for b in buttons:
            m |= SNES_BTN_MASK[b.lower()]
        self.pads[port] = m

    def tick(self, frames: int = 1) -> None:
        for _ in range(frames):
            self.lib.retro_run()

    def press(self, button: str, hold: int = 4, wait: int = 12, port: int = 0) -> None:
        self.pads[port] |= SNES_BTN_MASK[button.lower()]
        self.tick(hold)
        self.pads[port] &= ~SNES_BTN_MASK[button.lower()]
        self.tick(wait)

    def save_state(self, path: Path) -> None:
        sz = self.lib.retro_serialize_size()
        buf = ctypes.create_string_buffer(sz)
        if not self.lib.retro_serialize(buf, sz):
            raise RuntimeError("retro_serialize failed")
        path.write_bytes(buf.raw)

    def load_state(self, path: Path) -> None:
        raw = path.read_bytes()
        buf = ctypes.create_string_buffer(raw, len(raw))
        if not self.lib.retro_unserialize(buf, len(raw)):
            raise RuntimeError("retro_unserialize failed")

    def close(self) -> None:
        self.lib.retro_unload_game()
        self.lib.retro_deinit()


if __name__ == "__main__":
    from PIL import Image

    emu = SNESEmu()
    print(f"Loaded SMW! FPS={emu.fps:.2f}, Audio={emu.sample_rate:.0f}Hz, WRAM={len(emu.wram)}B")
    emu.tick(180)
    Image.fromarray(emu.frame_rgb).save(ROOT / "smw_boot_test.png")
    print("Saved smw_boot_test.png")
    emu.close()
