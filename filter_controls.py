"""Read-only output selector evidence. A control word is not a relay designator."""
from functools import lru_cache
from struct import pack, unpack_from

from firmware_core import BANDS, BLOCK_SIZE, block_offset

MODELS = {".pk1": "2K-FA", ".pk2": "1.3K-FA", ".pk3": "1.5K-FA",
          ".pk4": "1.5K Taurus", ".pk5": "1.0K Taurus"}
# Sheet 4 of SCE-PE000080 M1 Rev A. Key is the inferred PK1 selector.
COILS = {0: "L1 L2", 1: "L34 L5 L6", 2: "L35 L3 L4", 3: "L36 L7 L9",
         4: "L37 L10 L11", 5: "L38 L12 L13", 6: "L39 L14 L15"}
# Independent of the editor's recognition/permissions. Normalized payloads
# where the +4 row field was followed to a 16-bit lookup and two output bytes.
# Each value is (bank-2 table offset, byte offset in the runtime record).
_TRACED = {
    "fa418339f244c1a45a26d4383b55095783bdccc3e64c6145c9933e45793fdc1b": (0x18278, 16),
    "c680e855bbcbd5fbbf3fa45e5a3a5f14c7a11637aa5f271c347c98efa7bfcd18": (0x1D9CC, 16),
    "16021a09612b247c67f553e0db284018c61e297bb40e27dae7906765d086c997": (0x1DCAC, 18),
    "48720e19d70aa0a8795796f2af417a4d315a1135363a78c36ef2db5f84253df4": (0x1E2D8, 18),
    "9812f86e41dbf7fd3dd29df32151201c18d76b58703557054577a6eb1401d0ca": (0x1E380, 18),
}
_WORDS = tuple(1 << i for i in reversed(range(10))) + (0x8080,)
_PATTERN = pack("<11H", *_WORDS) + bytes(10)


@lru_cache(maxsize=2)
def _scan(source, first, blocks, fingerprint):
    bank = b"".join(source[block_offset(i):block_offset(i)+BLOCK_SIZE]
                    for i in range(first, blocks))
    offset = bank.find(_PATTERN)
    if offset < 0 or offset % 2 or bank.find(_PATTERN, offset+1) >= 0:
        return None
    traced_at, runtime = _TRACED.get(fingerprint, (None, None))
    return (offset, runtime if offset == traced_at else None, unpack_from("<11H", bank, offset))


def selector_table(image):
    if image is None or not getattr(image, "source", None):
        return None
    p = image.profile
    expected = {".pk2": 155, ".pk3": 155, ".pk4": 155, ".pk5": 172}.get(p.extension)
    if not expected or (p.row_size, p.active_rows) != (28, expected):
        return None
    return _scan(image.source, p.first_bank_blocks, p.blocks, p.fingerprint)


def selector_info(table):
    if table is None:
        return None
    offset, runtime, _ = table
    return {"bank": 2, "payload_offset_hex": f"0x{offset:X}",
            "runtime_field_offset": runtime,
            "evidence": "firmware trace" if runtime else "pattern only, use unconfirmed"}


def word_for(table, fid):
    if table is None or not 0 <= fid < len(table[2]):
        return None
    return f"0x{table[2][fid]:04X}"


def path_note(fid):
    if fid == 10:
        return "40 m bit + bit 15"
    if fid == 9:
        return "6 m / extra row"
    if 0 <= fid <= 8:
        return BANDS[fid] + " selector"
    return "Unknown"


def board_reference(fid):
    if fid not in COILS:
        return None
    line = fid + 1
    return {"connector": f"J1 pin {line}", "input": f"FLT_{line}",
            "driver": f"ISO{line}", "output": f"FLT_B_{line}",
            "coils": COILS[fid].split()}


def profile_basis(profile):
    if profile.extension == ".pk1":
        return "7 paths, no 60 m row" if profile.active_rows == 134 else "7 paths, 60 m with 40 m"
    if profile.fingerprint in _TRACED:
        return "Selector traced, contacts unknown"
    return "IDs only until file is checked"
