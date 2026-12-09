"""Pure-Python ISO/IEC 18004 QR Code generator (Versions 1-14, Byte mode).

Zero external dependencies. Produces SVG, PNG/BMP-free terminal ANSI/Unicode,
and raw boolean matrices suitable for local Wi-Fi QR file sharing.
"""

from __future__ import annotations

import html
from typing import List, Tuple

# GF(256) with primitive polynomial 0x11D (x^8 + x^4 + x^3 + x^2 + 1)
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_generator_poly(degree: int) -> List[int]:
    poly = [1]
    for i in range(degree):
        # Multiply poly by (x - alpha^i) in GF(256)
        next_poly = [0] * (len(poly) + 1)
        root = _GF_EXP[i]
        for j, coef in enumerate(poly):
            next_poly[j] ^= coef
            next_poly[j + 1] ^= _gf_mul(coef, root)
        poly = next_poly
    return poly


def _rs_remainder(data: List[int], ec_count: int) -> List[int]:
    gen = _rs_generator_poly(ec_count)
    res = list(data) + [0] * ec_count
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


# Alignment pattern coordinates (ISO/IEC 18004 Table E.1) for Versions 1-14
_ALIGNMENT_POSITIONS = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
    11: [6, 30, 54],
    12: [6, 32, 58],
    13: [6, 34, 62],
    14: [6, 26, 46, 66],
}

# EC block structure: (ec_cw_per_block, g1_blocks, g1_data_cw, g2_blocks, g2_data_cw)
_EC_TABLE = {
    "M": {
        1: (10, 1, 16, 0, 0),
        2: (16, 1, 28, 0, 0),
        3: (26, 1, 44, 0, 0),
        4: (18, 2, 32, 0, 0),
        5: (24, 2, 43, 0, 0),
        6: (16, 4, 27, 0, 0),
        7: (18, 4, 31, 0, 0),
        8: (22, 2, 38, 2, 39),
        9: (22, 3, 36, 2, 37),
        10: (26, 4, 43, 1, 44),
        11: (30, 1, 50, 4, 51),
        12: (22, 6, 36, 2, 37),
        13: (22, 8, 37, 1, 38),
        14: (24, 4, 40, 5, 41),
    },
    "L": {
        1: (7, 1, 19, 0, 0),
        2: (10, 1, 34, 0, 0),
        3: (15, 1, 55, 0, 0),
        4: (20, 1, 80, 0, 0),
        5: (26, 1, 108, 0, 0),
        6: (18, 2, 68, 0, 0),
        7: (20, 2, 78, 0, 0),
        8: (24, 2, 97, 0, 0),
        9: (30, 2, 116, 0, 0),
        10: (18, 2, 68, 2, 69),
        11: (20, 4, 81, 0, 0),
        12: (24, 2, 92, 2, 93),
        13: (26, 4, 107, 0, 0),
        14: (30, 3, 115, 1, 116),
    },
}

_EC_FORMAT_BITS = {"L": 0b01, "M": 0b00}


def _select_version_and_level(byte_len: int, preferred_level: str = "M") -> Tuple[int, str]:
    levels = [preferred_level] + (["L"] if preferred_level != "L" else [])
    for lvl in levels:
        table = _EC_TABLE[lvl]
        for ver in range(1, 15):
            _, g1b, g1d, g2b, g2d = table[ver]
            total_data_cw = g1b * g1d + g2b * g2d
            count_bits = 8 if ver <= 9 else 16
            # Mode (4 bits) + count bits + payload + terminator (up to 4 bits)
            bits_needed = 4 + count_bits + byte_len * 8
            if bits_needed <= total_data_cw * 8:
                return ver, lvl
    raise ValueError(f"Payload too long for QR v1-14 ({byte_len} bytes)")


def _encode_data(payload: bytes, version: int, level: str) -> List[int]:
    ec_cw, g1b, g1d, g2b, g2d = _EC_TABLE[level][version]
    total_data_cw = g1b * g1d + g2b * g2d

    bits: List[int] = []

    def push_bits(val: int, length: int) -> None:
        for shift in range(length - 1, -1, -1):
            bits.append((val >> shift) & 1)

    # Byte mode indicator = 0100
    push_bits(0b0100, 4)
    push_bits(len(payload), 8 if version <= 9 else 16)
    for b in payload:
        push_bits(b, 8)

    # Terminator (up to 4 zero bits)
    max_bits = total_data_cw * 8
    term = min(4, max_bits - len(bits))
    bits.extend([0] * term)

    # Byte boundary padding
    if len(bits) % 8 != 0:
        bits.extend([0] * (8 - (len(bits) % 8)))

    codewords: List[int] = []
    for i in range(0, len(bits), 8):
        byte = 0
        for bit in bits[i : i + 8]:
            byte = (byte << 1) | bit
        codewords.append(byte)

    pad_bytes = (0xEC, 0x11)
    pad_idx = 0
    while len(codewords) < total_data_cw:
        codewords.append(pad_bytes[pad_idx])
        pad_idx ^= 1

    # Split into blocks and compute RS error correction codewords
    data_blocks: List[List[int]] = []
    ec_blocks: List[List[int]] = []
    offset = 0
    for count, size in ((g1b, g1d), (g2b, g2d)):
        for _ in range(count):
            block = codewords[offset : offset + size]
            offset += size
            data_blocks.append(block)
            ec_blocks.append(_rs_remainder(block, ec_cw))

    # Interleave data codewords, then EC codewords
    interleaved: List[int] = []
    max_data_len = max(len(b) for b in data_blocks)
    for col in range(max_data_len):
        for block in data_blocks:
            if col < len(block):
                interleaved.append(block[col])
    for col in range(ec_cw):
        for block in ec_blocks:
            interleaved.append(block[col])
    return interleaved


def _format_bits(level: str, mask_id: int) -> int:
    data = (_EC_FORMAT_BITS[level] << 3) | mask_id
    rem = data << 10
    gen = 0x537
    for shift in range(4, -1, -1):
        if rem & (1 << (shift + 10)):
            rem ^= gen << shift
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version: int) -> int:
    rem = version << 12
    gen = 0x1F25
    for shift in range(5, -1, -1):
        if rem & (1 << (shift + 12)):
            rem ^= gen << shift
    return (version << 12) | rem


def _build_base_matrix(version: int) -> Tuple[List[List[bool]], List[List[bool]]]:
    size = 4 * version + 17
    modules = [[False] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: bool) -> None:
        modules[r][c] = val
        is_func[r][c] = True

    def place_finder(top: int, left: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    if not in_outer:
                        set_func(r, c, False)
                    else:
                        on_border = dr in (0, 6) or dc in (0, 6)
                        in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                        set_func(r, c, on_border or in_center)

    place_finder(0, 0)
    place_finder(0, size - 7)
    place_finder(size - 7, 0)

    # Alignment patterns
    coords = _ALIGNMENT_POSITIONS[version]
    for r_center in coords:
        for c_center in coords:
            if is_func[r_center][c_center]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = max(abs(dr), abs(dc)) != 1
                    set_func(r_center + dr, c_center + dc, val)

    # Timing patterns
    for i in range(8, size - 8):
        bit = (i % 2) == 0
        if not is_func[6][i]:
            set_func(6, i, bit)
        if not is_func[i][6]:
            set_func(i, 6, bit)

    # Dark module
    set_func(4 * version + 9, 8, True)

    # Reserve format info cells
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(1, 9):
        is_func[8][size - i] = True
    for i in range(1, 8):
        is_func[size - i][8] = True

    # Version info (v >= 7)
    if version >= 7:
        vbits = _version_bits(version)
        for i in range(18):
            bit = bool((vbits >> i) & 1)
            a = size - 11 + (i % 3)
            b = i // 3
            set_func(a, b, bit)
            set_func(b, a, bit)

    return modules, is_func


def _place_codewords(
    modules: List[List[bool]],
    is_func: List[List[bool]],
    codewords: List[int],
) -> None:
    size = len(modules)
    bit_idx = 0
    total_bits = len(codewords) * 8
    upward = True
    col = size - 1

    while col > 0:
        if col == 6:
            col -= 1
        row_range = range(size - 1, -1, -1) if upward else range(size)
        for row in row_range:
            for dc in (0, -1):
                c = col + dc
                if not is_func[row][c]:
                    if bit_idx < total_bits:
                        cw = codewords[bit_idx >> 3]
                        bit = bool((cw >> (7 - (bit_idx & 7))) & 1)
                    else:
                        bit = False
                    modules[row][c] = bit
                    bit_idx += 1
        col -= 2
        upward = not upward


def _apply_format_info(modules: List[List[bool]], level: str, mask_id: int) -> None:
    size = len(modules)
    fmt = _format_bits(level, mask_id)
    coords_tl = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    for i, (r, c) in enumerate(coords_tl):
        modules[r][c] = bool((fmt >> (14 - i)) & 1)

    for i in range(7):
        modules[size - 1 - i][8] = bool((fmt >> (14 - i)) & 1)
    for i in range(8):
        modules[8][size - 8 + i] = bool((fmt >> (7 - i)) & 1)


_MASK_FUNCS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: ((r // 2) + (c // 3)) % 2 == 0,
    lambda r, c: ((r * c) % 2) + ((r * c) % 3) == 0,
    lambda r, c: (((r * c) % 2) + ((r * c) % 3)) % 2 == 0,
    lambda r, c: (((r + c) % 2) + ((r * c) % 3)) % 2 == 0,
)


def _penalty_score(modules: List[List[bool]]) -> int:
    size = len(modules)
    score = 0

    # Rule 1: 5+ consecutive same-color modules in row/col
    for line_is_row in (True, False):
        for i in range(size):
            run_color = None
            run_len = 0
            for j in range(size):
                val = modules[i][j] if line_is_row else modules[j][i]
                if val == run_color:
                    run_len += 1
                else:
                    if run_len >= 5:
                        score += 3 + (run_len - 5)
                    run_color = val
                    run_len = 1
            if run_len >= 5:
                score += 3 + (run_len - 5)

    # Rule 2: 2x2 blocks of same color
    for r in range(size - 1):
        for c in range(size - 1):
            v = modules[r][c]
            if v == modules[r][c + 1] == modules[r + 1][c] == modules[r + 1][c + 1]:
                score += 3

    # Rule 3: 1:1:3:1:1 finder-like patterns with 4 light modules on either side
    p1 = (True, False, True, True, True, False, True, False, False, False, False)
    p2 = (False, False, False, False, True, False, True, True, True, False, True)
    for i in range(size):
        row = modules[i]
        col = [modules[r][i] for r in range(size)]
        for c in range(size - 10):
            if tuple(row[c : c + 11]) in (p1, p2):
                score += 40
            if tuple(col[c : c + 11]) in (p1, p2):
                score += 40

    # Rule 4: dark/light balance
    dark = sum(1 for row in modules for cell in row if cell)
    pct = (dark * 100) / (size * size)
    prev_mult = int(pct // 5) * 5
    next_mult = prev_mult + 5
    score += min(abs(prev_mult - 50) // 5, abs(next_mult - 50) // 5) * 10
    return score


def generate_qr_matrix(text: str, level: str = "M") -> List[List[bool]]:
    """Generate a QR code boolean matrix (True = dark module) for `text`."""
    payload = text.encode("utf-8")
    version, chosen_level = _select_version_and_level(len(payload), level)
    codewords = _encode_data(payload, version, chosen_level)
    base_modules, is_func = _build_base_matrix(version)
    _place_codewords(base_modules, is_func, codewords)

    size = len(base_modules)
    best_score = None
    best_matrix: List[List[bool]] = []

    for mask_id, mask_fn in enumerate(_MASK_FUNCS):
        cand = [row[:] for row in base_modules]
        for r in range(size):
            for c in range(size):
                if not is_func[r][c] and mask_fn(r, c):
                    cand[r][c] = not cand[r][c]
        _apply_format_info(cand, chosen_level, mask_id)
        sc = _penalty_score(cand)
        if best_score is None or sc < best_score:
            best_score = sc
            best_matrix = cand

    return best_matrix


def qr_to_svg(text: str, module_size: int = 8, border: int = 4) -> str:
    """Render `text` as a crisp, zero-gap SVG QR code."""
    matrix = generate_qr_matrix(text)
    size = len(matrix)
    dim = (size + border * 2) * module_size
    parts: List[str] = []
    for r, row in enumerate(matrix):
        y = (r + border) * module_size
        c = 0
        while c < size:
            if row[c]:
                start = c
                while c < size and row[c]:
                    c += 1
                x = (start + border) * module_size
                w = (c - start) * module_size
                parts.append(f"M{x},{y}h{w}v{module_size}h-{w}z")
            else:
                c += 1
    path_d = "".join(parts)
    safe_title = html.escape(text, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" shape-rendering="crispEdges" role="img" '
        f'aria-label="QR code for {safe_title}">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<path d="{path_d}" fill="#0f172a"/>'
        f"</svg>"
    )


def qr_to_terminal(text: str, border: int = 2, use_ansi: bool = True) -> str:
    """Render `text` as compact Unicode half-blocks for terminal scanning."""
    matrix = generate_qr_matrix(text)
    size = len(matrix)
    padded_w = size + border * 2
    grid = [[False] * padded_w for _ in range(border)]
    for row in matrix:
        grid.append([False] * border + row + [False] * border)
    grid.extend([[False] * padded_w for _ in range(border)])
    if len(grid) % 2 == 1:
        grid.append([False] * padded_w)

    lines: List[str] = []
    prefix = "\x1b[47m\x1b[30m" if use_ansi else ""
    reset = "\x1b[0m" if use_ansi else ""

    for r in range(0, len(grid), 2):
        top = grid[r]
        bot = grid[r + 1]
        chars: List[str] = []
        for t, b in zip(top, bot):
            if t and b:
                chars.append("█" if use_ansi else " ")
            elif t and not b:
                chars.append("▀" if use_ansi else "▄")
            elif not t and b:
                chars.append("▄" if use_ansi else "▀")
            else:
                chars.append(" " if use_ansi else "█")
        lines.append(f"{prefix}{''.join(chars)}{reset}")
    return "\n".join(lines)
