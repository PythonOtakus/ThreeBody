#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline UE5.9 package-trailer / FCompressedBuffer extraction helpers.

Read-only against source .uasset files. For Oodle-compressed payloads this uses
the `oo2core.dll` that ships inside a local UE 5.9 installation (via ctypes);
the DLL is loaded for the extraction process only and is never copied.

Formats are implemented from the local engine source:
  CoreUObject/Private/UObject/PackageTrailer.cpp
  Core/Private/Compression/CompressedBuffer.cpp
  Runtime/CoreUObject/... BulkData / PackageFileSummary
"""
from __future__ import annotations

import ctypes
import os
import pathlib
import struct
from typing import Any, Dict, List, Optional, Tuple

TRAILER_HEADER_TAG = 0xD1C43B2E80A5F697
TRAILER_FOOTER_TAG = 0x29BFCA045138DE76
COMPRESSED_BUFFER_MAGIC = 0xB7756362
PACKAGE_FILE_TAG = 0x9E2A83C1

_DEFAULT_OODLE_CANDIDATES = [
    r"E:\DevTools\UE_5.9\Engine\Binaries\DotNET\AutomationTool\AutomationScripts\BuildGraph\net10.0\runtimes\win-x64\native\oo2core.dll",
]


def find_oodle_dll() -> pathlib.Path:
    env_root = os.environ.get("UE_ROOT") or os.environ.get("UE5_ROOT")
    cands = []
    if env_root:
        root = pathlib.Path(env_root)
        for p in root.glob("Engine/Binaries/DotNET/AutomationTool/AutomationScripts/*/net10.0/runtimes/win-x64/native/oo2core.dll"):
            cands.append(p)
    for raw in _DEFAULT_OODLE_CANDIDATES:
        cands.append(pathlib.Path(raw))
    for root in (pathlib.Path(r"E:\DevTools\UE_5.9"), pathlib.Path(r"E:\UE_5.9"), pathlib.Path(r"E:\Epic Games\UE_5.9")):
        for p in root.glob("Engine/Binaries/DotNET/AutomationTool/AutomationScripts/*/net10.0/runtimes/win-x64/native/oo2core.dll"):
            cands.append(p)
    seen = set()
    for p in cands:
        key = str(p).lower()
        if key in seen:
            continue
        seen.add(key)
        if p.is_file():
            return p
    raise FileNotFoundError("local UE5.9 oo2core.dll for Oodle payload extraction was not found")


class _Oodle:
    def __init__(self) -> None:
        self.dll_path = find_oodle_dll()
        self.lib = ctypes.CDLL(str(self.dll_path))
        self.get_chunk_compressor = self.lib.OodleLZ_GetChunkCompressor
        self.get_chunk_compressor.restype = ctypes.c_int
        self.get_chunk_compressor.argtypes = [ctypes.c_char_p, ctypes.c_ssize_t, ctypes.c_void_p]
        self.mem_size_needed = self.lib.OodleLZDecoder_MemorySizeNeeded
        self.mem_size_needed.restype = ctypes.c_ssize_t
        self.mem_size_needed.argtypes = [ctypes.c_int, ctypes.c_ssize_t]
        self.decompress = self.lib.OodleLZ_Decompress
        self.decompress.restype = ctypes.c_ssize_t
        self.decompress.argtypes = [
            ctypes.c_char_p, ctypes.c_ssize_t,
            ctypes.c_void_p, ctypes.c_ssize_t,
            ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_void_p, ctypes.c_ssize_t,
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_void_p, ctypes.c_ssize_t,
            ctypes.c_int,
        ]

    def decompress_block(self, block: bytes, raw_size: int) -> bytes:
        if raw_size <= 0:
            return b""
        comp = self.get_chunk_compressor(block, len(block), None)
        need = self.mem_size_needed(comp, raw_size)
        if need <= 0:
            raise RuntimeError("Oodle decoder memory size invalid (compressor=%d, raw=%d)" % (comp, raw_size))
        decoder_mem = ctypes.create_string_buffer(int(need))
        out = ctypes.create_string_buffer(raw_size)
        # OodleLZ_FuzzSafe_Yes=1, CheckCRC_No=0, Verbosity_None=0, Unthreaded=3
        n = self.decompress(block, len(block), out, raw_size, 1, 0, 0, None, 0, None, None,
                            decoder_mem, int(need), 3)
        if n != raw_size:
            raise RuntimeError("Oodle decompress failed: got %d expected %d (compressor=%d)" % (n, raw_size, comp))
        return out.raw[:raw_size]


_OODLE: Optional[_Oodle] = None


def _oodle() -> _Oodle:
    global _OODLE
    if _OODLE is None:
        _OODLE = _Oodle()
    return _OODLE


def parse_package_trailer(data: bytes) -> Dict[str, Any]:
    """Return trailer header/lookup entries. Payload 'data_offset' is absolute."""
    n = len(data)
    if n < 20:
        raise ValueError("file too small for package trailer")
    footer_tag, trailer_len, package_tag = struct.unpack_from("<QQI", data, n - 20)
    if footer_tag != TRAILER_FOOTER_TAG or package_tag != PACKAGE_FILE_TAG:
        raise ValueError("package trailer footer missing/invalid")
    trailer_off = n - trailer_len
    if trailer_off < 0:
        raise ValueError("invalid trailer length")
    header_tag, version, header_len, payloads_len, num_payloads = struct.unpack_from("<QIIQi", data, trailer_off)
    if header_tag != TRAILER_HEADER_TAG:
        raise ValueError("package trailer header tag mismatch")
    entries: List[Dict[str, Any]] = []
    p = trailer_off + 28
    for _ in range(num_payloads):
        ident = data[p:p + 20]
        offset, csize, rsize = struct.unpack_from("<qqq", data, p + 20)
        p += 44
        if version >= 2:
            flags, filter_flags = struct.unpack_from("<HH", data, p)
            p += 4
            access = data[p]
            p += 1
        elif version >= 1:
            flags = filter_flags = 0
            access = data[p]
            p += 1
        else:
            flags = filter_flags = 0
            access = 0
        entries.append({
            "id": ident.hex(),
            "offset_in_payload_data": offset,
            "compressed_size": csize,
            "raw_size": rsize,
            "flags": flags,
            "filter_flags": filter_flags,
            "access_mode": access,
            "data_offset": trailer_off + header_len + offset,
        })
    return {
        "trailer_offset": trailer_off,
        "trailer_length": trailer_len,
        "version": version,
        "header_length": header_len,
        "payloads_data_length": payloads_len,
        "num_payloads": num_payloads,
        "entries": entries,
    }


def parse_fcompressed_buffer(data: bytes, offset: int) -> Dict[str, Any]:
    """Inspect a UE FCompressedBuffer at `offset`; does not decompress."""
    magic, crc = struct.unpack_from(">II", data, offset)
    if magic != COMPRESSED_BUFFER_MAGIC:
        raise ValueError("not an FCompressedBuffer at %d (magic=%08x)" % (offset, magic))
    method, compressor, level, block_exp = data[offset + 8:offset + 12]
    block_count = struct.unpack_from(">I", data, offset + 12)[0]
    total_raw, total_compressed = struct.unpack_from(">QQ", data, offset + 16)
    raw_hash = data[offset + 32:offset + 64]
    info: Dict[str, Any] = {
        "offset": offset,
        "magic": magic,
        "crc32": crc,
        "method": method,
        "compressor": compressor,
        "level": level,
        "block_exp": block_exp,
        "block_count": block_count,
        "total_raw_size": total_raw,
        "total_compressed_size": total_compressed,
        "raw_hash": raw_hash.hex(),
    }
    if method == 3:
        info["block_sizes"] = list(struct.unpack_from(">%dI" % block_count, data, offset + 64))
    return info


def decompress_buffer(data: bytes, offset: int) -> Tuple[bytes, Dict[str, Any]]:
    """Decompress the FCompressedBuffer at `offset`; returns (raw bytes, info)."""
    info = parse_fcompressed_buffer(data, offset)
    total_raw = info["total_raw_size"]
    total_compressed = info["total_compressed_size"]
    if total_compressed < 64 or offset + total_compressed > len(data):
        raise ValueError("FCompressedBuffer size out of range")
    method = info["method"]
    if method == 0:
        raw = data[offset + 64:offset + 64 + total_raw]
        if len(raw) != total_raw:
            raise ValueError("short raw payload")
        info["decompressed_blocks"] = 0
        return raw, info
    if method != 3:
        raise ValueError("unsupported FCompressedBuffer method %d" % method)
    block_count = info["block_count"]
    block_exp = info["block_exp"]
    block_size = 1 << block_exp
    sizes = info["block_sizes"]
    p = offset + 64 + 4 * block_count
    out = bytearray()
    od = _oodle()
    decompressed_blocks = 0
    for i, csize in enumerate(sizes):
        raw_size = min(block_size, total_raw - i * block_size)
        block = data[p:p + csize]
        p += csize
        if len(block) != csize:
            raise ValueError("short compressed block %d" % i)
        if csize < raw_size:
            out += od.decompress_block(block, raw_size)
            decompressed_blocks += 1
        else:
            out += block[:raw_size]
    if len(out) != total_raw:
        raise ValueError("decompressed size mismatch: %d != %d" % (len(out), total_raw))
    info["decompressed_blocks"] = decompressed_blocks
    return bytes(out), info


def extract_primary_payload(data: bytes) -> Tuple[bytes, Dict[str, Any]]:
    """Extract the single/primary PackageTrailer payload (used by textures & meshes)."""
    trailer = parse_package_trailer(data)
    entries = trailer["entries"]
    if not entries:
        raise ValueError("package trailer has no payloads")
    # Textures and source-mesh bulk data each have a single primary payload.
    # If several exist, the caller can use extract_payloads().
    e = entries[0]
    if e["access_mode"] != 0:
        raise ValueError("payload %s is not stored locally (access=%d)" % (e["id"], e["access_mode"]))
    raw, info = decompress_buffer(data, e["data_offset"])
    return raw, {"trailer": trailer, "entry": e, "buffer": info}


def extract_payloads(data: bytes) -> List[Dict[str, Any]]:
    trailer = parse_package_trailer(data)
    out = []
    for e in trailer["entries"]:
        if e["access_mode"] != 0:
            out.append({"entry": e, "raw": None})
            continue
        raw, info = decompress_buffer(data, e["data_offset"])
        out.append({"entry": e, "raw": raw, "buffer": info})
    return out
