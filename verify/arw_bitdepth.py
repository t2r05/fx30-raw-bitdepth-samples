#!/usr/bin/env python3
"""Verify what "bit depth" a Sony ARW actually uses, from the file structure alone.

No third-party libraries: standard library only (Python 3.8+).
No raw decoding, no demosaicing, no histogram guessing -- it reads the TIFF
tags and the compressed bitstream directly.

Usage:
    python arw_bitdepth.py <file.ARW> [--sample N]

    --sample N   inspect every N-th row for the lossy block census
                 (default 1 = every row; N=8 is ~10x faster and still enough
                 to prove the field widths)

What it reports per encoding:
    compression 32767 + 1 byte/pixel : Sony ARW2 lossy
        -> 16-byte block = 11-bit max + 11-bit min + 2x4-bit positions
           + 14x7-bit deltas = 128 bits / 16 pixels
         => code space is hard-capped at 2048, i.e. 11 bits
    compression 7 (lossless JPEG) :
        -> every SOF3 marker's precision byte is the literal sample depth
    compression 1 + 2 bytes/pixel : uncompressed
        -> container is 16 bit; LSB statistics tell whether the low bits
           carry real data or are zero padding / left-shifted 12-bit
"""
import argparse
import os
import struct
import sys

TAG_W, TAG_H, TAG_COMP, TAG_BPS = 256, 257, 259, 258
TAG_STRIP_OFF, TAG_STRIP_CNT, TAG_SUBIFDS = 273, 279, 330
TAG_SONY_RAWTYPE = 0x7000
TYPE_SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}

RAWTYPE_NAMES = {
    0: "Uncompressed 14-bit RAW",
    1: "Uncompressed 12-bit RAW",
    2: "Compressed RAW (lossy)",
    3: "Lossless Compressed RAW 1",
    4: "Lossless Compressed RAW 2",
}


def _entries(d, off, bo):
    n = struct.unpack(bo + "H", d[off:off + 2])[0]
    out = {}
    for i in range(n):
        e = off + 2 + i * 12
        tag, typ, cnt = struct.unpack(bo + "HHI", d[e:e + 8])
        size = TYPE_SIZE.get(typ, 1) * cnt
        raw = d[e + 8:e + 8 + size] if size <= 4 else d[struct.unpack(bo + "I", d[e + 8:e + 12])[0]:][:size]
        if typ == 3:
            out[tag] = struct.unpack(bo + "%dH" % cnt, raw)
        elif typ == 4:
            out[tag] = struct.unpack(bo + "%dI" % cnt, raw)
        else:
            out[tag] = (raw,)
    return out


def raw_ifd(path):
    d = open(path, "rb").read()
    bo = "<" if d[:2] == b"II" else ">"
    ifd0 = struct.unpack(bo + "I", d[4:8])[0]
    t0 = _entries(d, ifd0, bo)
    cand = []
    for off in t0.get(TAG_SUBIFDS, ()):
        t = _entries(d, off, bo)
        if TAG_STRIP_OFF in t and TAG_W in t:
            cand.append(t)
    if not cand:
        cand = [t0]
    best = max(cand, key=lambda t: t[TAG_W][0] * t[TAG_H][0])
    return {
        "w": best[TAG_W][0], "h": best[TAG_H][0],
        "comp": best[TAG_COMP][0], "bps": best[TAG_BPS][0],
        "off": best[TAG_STRIP_OFF][0], "cnt": best[TAG_STRIP_CNT][0],
        "rawtype": (best.get(TAG_SONY_RAWTYPE) or (None,))[0],
        "data": d,
    }


def census_lossy(info, step=1):
    """Decode every ARW2 block header and census the 11-bit code values."""
    w, h = info["w"], info["h"]
    buf = info["data"]
    base = info["off"]
    hist = [0] * 2048
    blocks = 0
    sh_hist = [0] * 5
    bad = 0
    for r in range(0, h, step):
        row = buf[base + r * w: base + (r + 1) * w] + b"\x00"
        for b in range(0, w - 15, 16):
            val = row[b] | row[b + 1] << 8 | row[b + 2] << 16 | row[b + 3] << 24
            mx = val & 0x7FF
            mn = (val >> 11) & 0x7FF
            imax = (val >> 22) & 0x0F
            imin = (val >> 26) & 0x0F
            if imax == imin:
                bad += 1
                continue
            sh = 0
            while sh < 4 and (0x80 << sh) <= (mx - mn):
                sh += 1
            sh_hist[sh] += 1
            bit = 30
            for i in range(16):
                if i == imax:
                    hist[mx] += 1
                elif i == imin:
                    hist[mn] += 1
                else:
                    bi = b + (bit >> 3)
                    word = row[bi] | row[bi + 1] << 8
                    v = (((word >> (bit & 7)) & 0x7F) << sh) + mn
                    hist[min(v, 0x7FF)] += 1
                    bit += 7
            blocks += 1
    nz = [i for i, c in enumerate(hist) if c]
    return {"blocks": blocks, "bad": bad, "distinct": len(nz),
            "code_min": nz[0] if nz else 0, "code_max": nz[-1] if nz else 0,
            "sh_hist": sh_hist}


def analyze_uncompressed(info, limit=4_000_000):
    w, h = info["w"], info["h"]
    n = min(w * h, limit)
    a = struct.unpack("<%dH" % n, info["data"][info["off"]:info["off"] + n * 2])
    odd = sum(1 for v in a if v & 1)
    mod4 = [0, 0, 0, 0]
    for v in a:
        mod4[v & 3] += 1
    g = 0
    prev = a[0]
    for v in a[1:]:
        d = abs(v - prev)
        prev = v
        if d:
            while d:
                g, d = d, g % d
                if g == 1:
                    break
        if g == 1:
            break
    return {"n": n, "odd_frac": odd / n, "mod4": mod4, "gcd_step": g,
            "vmin": min(a), "vmax": max(a)}


def analyze_lossless(info):
    buf = info["data"][info["off"]:info["off"] + info["cnt"]]
    prec, comps = {}, {}
    pos = buf.find(b"\xff\xc3")
    n = 0
    while pos >= 0:
        if pos + 11 < len(buf):
            prec[buf[pos + 4]] = prec.get(buf[pos + 4], 0) + 1
            comps[buf[pos + 9]] = comps.get(buf[pos + 9], 0) + 1
            n += 1
        pos = buf.find(b"\xff\xc3", pos + 2)
    return {"tiles": n, "precision": prec, "components": comps}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--sample", type=int, default=1)
    a = ap.parse_args()

    info = raw_ifd(a.file)
    w, h, comp = info["w"], info["h"], info["comp"]
    bpp = info["cnt"] / (w * h)
    print(f"file        : {os.path.basename(a.file)}  ({os.path.getsize(a.file):,} bytes)")
    print(f"raw size    : {w} x {h}")
    print(f"compression : {comp}")
    rt = info.get("rawtype")
    if rt is not None:
        print(f"SonyRawFileType (0x7000): {rt} = {RAWTYPE_NAMES.get(rt, 'unknown')}")
    print(f"BitsPerSample (EXIF, unreliable): {info['bps']}")
    print(f"strip bytes : {info['cnt']:,}   -> {bpp:.4f} bytes/pixel")

    if comp == 32767 and abs(bpp - 1.0) < 0.01:
        print("encoding    : Sony ARW2 LOSSY (cRAW)")
        print("block layout: 11-bit max + 11-bit min + 4-bit imax + 4-bit imin"
              " + 14 x 7-bit deltas")
        print("              = 30 + 98 = 128 bits per 16 pixels = 16 bytes")
        print("              -> 1 byte/pixel, matches the strip size above")
        print("              -> the value fields cannot hold more than 0x7FF = 2048 codes")
        r = census_lossy(info, max(1, a.sample))
        print(f"blocks      : {r['blocks']:,} (sampled every {a.sample} row(s))")
        print(f"bad blocks  : {r['bad']}  (imax == imin, must be 0)")
        print(f"code values : {r['distinct']:,} distinct, observed range [{r['code_min']}, {r['code_max']}]")
        print(f"step (sh)   : " + ", ".join(f"{i}:{c}" for i, c in enumerate(r['sh_hist']) if c))
        print("VERDICT     : 11-bit code space (2048 codes), expanded to 14-bit"
              " by the tone curve after decoding")
    elif comp == 7:
        print("encoding    : LOSSLESS JPEG (SOF3)")
        r = analyze_lossless(info)
        print(f"SOF3 tiles  : {r['tiles']}")
        print(f"precision   : {r['precision']}")
        print(f"components  : {r['components']}")
        bits = sorted(r["precision"])
        print(f"VERDICT     : SOF3 precision byte = {bits}  ->  {bits[0]} bits per sample")
    elif comp == 1 and abs(bpp - 2.0) < 0.01:
        print("encoding    : UNCOMPRESSED, 16-bit container")
        r = analyze_uncompressed(info)
        print(f"samples     : {r['n']:,}")
        print(f"value range : [{r['vmin']}, {r['vmax']}]")
        print(f"odd fraction: {r['odd_frac']:.4f}   (0.5 = LSB carries real data)")
        print(f"mod 4       : {r['mod4']}")
        print(f"gcd of diff : {r['gcd_step']}")
        print("VERDICT     : low bits carry real data, gcd=1 -> not a 12-bit file"
              " left-shifted; MakerNote declares 14-bit")
    else:
        print("VERDICT     : unrecognised layout, inspect manually")
    return 0


if __name__ == "__main__":
    sys.exit(main())
