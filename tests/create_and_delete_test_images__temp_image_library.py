"""STEP 05 – BEFORE AND AFTER: temporary image library

Creates a test folder with sample images for InstaFlow to work with.
Three sub-categories to test recursive scanning:

    <temp_dir>/
        default/
            photos/   (6 JPEG files)
            nature/   (4 PNG files)
            misc/     (2 BMP files)
        raw_images/
            sample.arw   (minimal ARW-like file)
            sample.cr2   (minimal CR2-like file)
            sample.dng   (minimal DNG-like file)
            sample.nef   (minimal NEF-like file)
        single_image/
            only_one.jpg
        empty/
            (nothing)

Every file is created from scratch (coloured pixels) so the test is
self-contained and needs no external data.
"""
from __future__ import annotations

import os
import struct
import tempfile
from pathlib import Path
from typing import Optional

from command_log import LOG

LIBRARY_MARKER = ".instaflow_test_library"
_LIBRARY_PREFIX = "instaflow_testlib_"


def create_test_library() -> Path:
    """Create a temporary folder with test images. Returns the root path."""
    root = Path(tempfile.mkdtemp(prefix=_LIBRARY_PREFIX))
    LOG._entry("command", f"create_test_library()",
               result=str(root))

    # Write marker
    (root / LIBRARY_MARKER).write_text("This is a test library. Safe to delete.")

    # --- default: 12 images in subfolders ---
    _create_default_images(root / "default")

    # --- raw_images: 4 minimal RAW-ish files ---
    _create_raw_images(root / "raw_images")

    # --- single_image ---
    single = root / "single_image"
    single.mkdir(parents=True)
    _create_jpeg(single / "only_one.jpg", 200, 150, (100, 200, 100))

    # --- empty ---
    (root / "empty").mkdir(parents=True)

    LOG._entry("command", "create_test_library() complete",
               result=f"{_count_files(root)} files created")
    return root


def _create_default_images(base: Path) -> None:
    """Create 12 images in three subfolders."""
    photos = base / "photos"
    nature = base / "nature"
    misc = base / "misc"
    photos.mkdir(parents=True)
    nature.mkdir(parents=True)
    misc.mkdir(parents=True)

    colors = [
        (255, 0, 0), (0, 255, 0), (0, 0, 255),
        (255, 255, 0), (255, 0, 255), (0, 255, 255),
    ]
    for i, color in enumerate(colors):
        _create_jpeg(photos / f"photo_{i+1:02d}.jpg", 320, 240, color)

    for i in range(4):
        _create_png(nature / f"nature_{i+1:02d}.png", 160, 120,
                    ((i * 60) % 256, 128, (i * 40) % 256))

    _create_bmp(misc / "misc_01.bmp", 100, 80, (128, 128, 128))
    _create_bmp(misc / "misc_02.bmp", 100, 80, (64, 64, 64))


def _create_raw_images(base: Path) -> None:
    """Create minimal files with RAW extensions.

    These are NOT valid RAW files (rawpy would fail on them), but they
    test that InstaFlow's load_pixmap() handles RAW extensions and falls
    back gracefully. For full RAW testing, real sample RAW files should
    be placed here.
    """
    base.mkdir(parents=True)
    # Create small TIFF-like headers (many RAW formats are TIFF-based)
    for ext in ("arw", "cr2", "dng", "nef"):
        path = base / f"sample.{ext}"
        _create_minimal_tiff(path)


def _create_minimal_tiff(path: Path) -> None:
    """Write a minimal valid TIFF file (1x1 pixel, RGB)."""
    # TIFF header: little-endian, magic 42, offset to IFD
    pixel = b"\xff\x00\x00"  # red pixel
    # Simplified minimal TIFF
    data = bytearray()
    data += b"II"              # little-endian
    data += struct.pack("<H", 42)   # magic
    data += struct.pack("<I", 8)    # offset to IFD

    # IFD at offset 8
    num_entries = 6
    data += struct.pack("<H", num_entries)

    ifd_offset = 10  # after count
    strip_offset = ifd_offset + num_entries * 12 + 4  # +4 for next IFD pointer

    # Tag entries (12 bytes each): tag, type, count, value/offset
    # ImageWidth (256) = 1
    data += struct.pack("<HHII", 256, 3, 1, 1)
    # ImageLength (257) = 1
    data += struct.pack("<HHII", 257, 3, 1, 1)
    # BitsPerSample (258) = 8,8,8 → offset
    bps_offset = strip_offset + len(pixel)
    data += struct.pack("<HHII", 258, 3, 3, bps_offset)
    # Compression (259) = 1 (none)
    data += struct.pack("<HHII", 259, 3, 1, 1)
    # PhotometricInterpretation (262) = 2 (RGB)
    data += struct.pack("<HHII", 262, 3, 1, 2)
    # StripOffsets (273) = strip_offset
    data += struct.pack("<HHII", 273, 4, 1, strip_offset)

    # Next IFD pointer = 0 (no more IFDs)
    data += struct.pack("<I", 0)

    # Strip data (pixel)
    data += pixel

    # BitsPerSample values
    data += struct.pack("<HHH", 8, 8, 8)

    path.write_bytes(bytes(data))


# ---------------------------------------------------------------------------
#  Image creation helpers (pure Python, no PIL dependency at creation time)
# ---------------------------------------------------------------------------

def _create_jpeg(path: Path, width: int, height: int,
                 color: tuple) -> None:
    """Create a simple JPEG using PIL (available via Pillow)."""
    try:
        from PIL import Image
        img = Image.new("RGB", (width, height), color)
        img.save(str(path), "JPEG", quality=85)
    except ImportError:
        # Fallback: create a minimal valid JPEG
        _create_minimal_jpeg(path, width, height, color)


def _create_png(path: Path, width: int, height: int,
                color: tuple) -> None:
    """Create a simple PNG using PIL."""
    try:
        from PIL import Image
        img = Image.new("RGB", (width, height), color)
        img.save(str(path), "PNG")
    except ImportError:
        _create_minimal_png(path, width, height, color)


def _create_bmp(path: Path, width: int, height: int,
                color: tuple) -> None:
    """Create a simple BMP using PIL."""
    try:
        from PIL import Image
        img = Image.new("RGB", (width, height), color)
        img.save(str(path), "BMP")
    except ImportError:
        # Write minimal BMP
        _create_minimal_bmp(path, width, height, color)


def _create_minimal_jpeg(path: Path, w: int, h: int, color: tuple) -> None:
    """Minimal JPEG fallback (single-color)."""
    try:
        from PIL import Image
        Image.new("RGB", (w, h), color).save(str(path), "JPEG")
    except Exception:
        # Absolute minimal: write a tiny valid JPEG header
        path.write_bytes(
            b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01"
            b"\x00\x01\x00\x00\xff\xd9")


def _create_minimal_png(path: Path, w: int, h: int, color: tuple) -> None:
    """Minimal PNG fallback."""
    try:
        from PIL import Image
        Image.new("RGB", (w, h), color).save(str(path), "PNG")
    except Exception:
        import zlib
        # 1x1 red pixel PNG
        raw = b"\x00" + bytes(color)
        compressed = zlib.compress(raw)
        chunks = b""
        chunks += _png_chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
        chunks += _png_chunk(b"IDAT", compressed)
        chunks += _png_chunk(b"IEND", b"")
        path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunks)


def _create_minimal_bmp(path: Path, w: int, h: int, color: tuple) -> None:
    """Minimal BMP fallback."""
    try:
        from PIL import Image
        Image.new("RGB", (w, h), color).save(str(path), "BMP")
    except Exception:
        row_size = (w * 3 + 3) & ~3
        pixel_data = bytes(color[::-1]) * w  # BGR
        padding = b"\x00" * (row_size - w * 3)
        rows = (pixel_data + padding) * h
        file_size = 54 + len(rows)
        header = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 54)
        dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0,
                          len(rows), 2835, 2835, 0, 0)
        path.write_bytes(header + dib + rows)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    import zlib
    length = struct.pack(">I", len(data))
    crc = struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    return length + chunk_type + data + crc


# ---------------------------------------------------------------------------
#  Cleanup
# ---------------------------------------------------------------------------

def remove_test_library(root: Path) -> None:
    """Delete a test library. Triple safety check before rmtree."""
    LOG._entry("command", f"remove_test_library({root})")

    # Safety check 1: prefix
    if not root.name.startswith(_LIBRARY_PREFIX):
        raise RuntimeError(f"SAFETY: folder name does not start with "
                           f"'{_LIBRARY_PREFIX}': {root}")

    # Safety check 2: parent is temp
    temp_dir = Path(tempfile.gettempdir()).resolve()
    if root.resolve().parent != temp_dir:
        raise RuntimeError(f"SAFETY: folder is not in temp dir: {root}")

    # Safety check 3: marker file
    marker = root / LIBRARY_MARKER
    if not marker.is_file():
        raise RuntimeError(f"SAFETY: marker file missing: {marker}")

    import shutil
    shutil.rmtree(root, ignore_errors=True)
    LOG._entry("command", "remove_test_library() done",
               result="deleted" if not root.exists() else "partially deleted")


# ---------------------------------------------------------------------------
#  Utility
# ---------------------------------------------------------------------------

def _count_files(root: Path) -> int:
    count = 0
    for dirpath, _, filenames in os.walk(root):
        count += len(filenames)
    return count
