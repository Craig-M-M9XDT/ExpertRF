"""Offline PK1 circuit comparison and PK2–PK5 selector lookup. Never changes firmware or sends commands."""
from dataclasses import dataclass
from math import log10, pi

from firmware_core import BANDS
from filter_controls import MODELS, board_reference, selector_table, selector_info, word_for

SCHEMATIC = "SPE 2K-FA SCE-PE000080 M1 Rev A, sheets 3–4 (2011)"


@dataclass(frozen=True)
class PathSpec:
    low: int
    high: int
    bands: str
    network: tuple[float, ...]


# Inclusive integer kHz. A shared crossover belongs to the higher path.
# Equivalent shunt C0, series L0, C1, (L1 || T1), C2, (L2 || T2), C3.
# C and T are pF, L is microhenry. T is across its series inductor.
PATHS = {
    6: PathSpec(1600, 2699, "160 m", (990, 1.62, 990, 3.62, 132, 1800, 3.09, 400, 990)),
    5: PathSpec(2700, 4799, "80 m", (0, .672, 720, 1.98, 78, 1037, 1.54, 200, 630)),
    4: PathSpec(4800, 7999, "60 / 40 m", (0, .363, 328, 1.27, 8200/182, 600, .924, 135, 328)),
    3: PathSpec(8000, 11999, "30 m", (0, .153, 169, .663, 6800/168, 368, .594, 99, 180)),
    2: PathSpec(12000, 18999, "20 / 17 m", (0, .290, 117, .590, 19.5, 236, .456, 50, 117)),
    1: PathSpec(19000, 30000, "15 / 12 / 10 m", (0, .060, 88, .290, 11, 135, .267, 41, 76)),
    0: PathSpec(50000, 54000, "6 m", (40, 0, 0, .267, 0, 120, .200, 0, 40)),
}


def mapped(image):
    """Use only the recognised PK1 header layouts supplied by the editor."""
    p = image.profile
    return p.extension == ".pk1" and (p.row_size, p.active_rows) in {(12, 134), (18, 154)}


def reference_id(khz):
    return next((i for i, path in PATHS.items() if path.low <= khz <= path.high), None)


def path_label(fid):
    return f"K{2*fid+1} / K{2*fid+2}" if fid in PATHS else "—"


def attenuation(fid, khz):
    """Ideal S21 loss, matched 50-ohm ports. Work backwards from a 1 V load."""
    c0, l0, c1, l1, t1, c2, l2, t2, c3 = PATHS[fid].network
    w = 2 * pi * khz * 1000
    v, current = 1, 1/50
    for c, inductance, trap in ((c3,l2,t2), (c2,l1,t1), (c1,l0,0), (c0,0,0)):
        current += 1j * w * c * 1e-12 * v
        denom = 1 - w*w * inductance * trap * 1e-18
        if not denom:
            return float("inf")
        v += 1j * w * inductance * 1e-6 / denom * current
    return 20 * log10(abs(v + 50 * current) / 2)


def compare_ranges(image):
    """Report only occupied spans outside the corresponding schematic labels."""
    if not mapped(image):
        return []
    cuts = sorted({edge for p in PATHS.values() for edge in (p.low, p.high+1)})
    spans = []
    for row in sorted(image.sub, key=lambda r: r.low):
        lo = row.low
        for end in [k for k in cuts if lo < k <= row.high] + [row.high+1]:
            ref = reference_id(lo)
            if row.filter != ref:
                if spans and spans[-1][2:] == (row.filter, ref) and lo <= spans[-1][1]+1:
                    lo = spans.pop()[0]
                spans.append((lo, end-1, row.filter, ref))
            lo = end
    return spans


def inspect_frequency(image, khz):
    """Distinguish an unoccupied frequency, an ambiguous edge and a known row."""
    ids, rows = image.lookup(khz) if image is not None else ([], [])
    stored = sorted({r.filter for r in rows})
    supported = image is None or mapped(image)
    ref = reference_id(khz) if supported else None
    model = None
    basis = "unmapped"
    if supported and len(stored) == 1 and stored[0] in PATHS:
        model, basis = stored[0], "operating row"
    elif not stored and ref is not None:
        model, basis = ref, "schematic only"
    harmonics = []
    for order in range(2, 6):
        extra = None
        if model is not None:
            extra = round(attenuation(model, khz*order) - attenuation(model, khz), 2)
        harmonics.append(dict(order=order, khz=khz*order, extra_db=extra))
    table = selector_table(image)
    words = {fid: word for fid in stored if (word := word_for(table, fid))}
    return dict(selector=selector_info(table), selector_words=words,
                board=board_reference(model) if model is not None else None, khz=khz, cat_ids=ids, slots=[r.slot for r in rows], stored_ids=stored,
                reference_id=ref, model_id=model, basis=basis, harmonics=harmonics,
                mismatch=supported and ref is not None and any(i != ref for i in stored))


def report_for(image):
    supported = mapped(image)
    spans = compare_ranges(image)
    table = selector_table(image)
    groups = []
    for band in sorted({r.band for r in image.sub}, key=lambda b: image.sub_for(b)[0].low):
        rows = image.sub_for(band)
        ids = sorted({r.filter for r in rows})
        groups.append(dict(band=BANDS[band], stored_ids=ids,
                           selector_words={fid: word for fid in ids if (word := word_for(table, fid))},
                           board_paths=[board_reference(i) for i in ids if i in PATHS] if supported else [],
                           relays=[path_label(i) for i in ids] if supported else []))
    return dict(package_family=MODELS.get(image.profile.extension), selector=selector_info(table),
                schematic=SCHEMATIC if supported else None, bands=groups,
                scope="Offline comparison. PK1 ID association inferred by frequency. Control words do not identify physical contacts. Relay state and RF performance unverified.",
                mismatch_khz_count=sum(b-a+1 for a,b,_,ref in spans if ref is not None) if supported else None,
                exceptions=[dict(low_khz=a, high_khz=b, stored_id=i, reference_id=ref)
                            for a,b,i,ref in spans])
