#!/usr/bin/env python3
"""Screen-PWM quantization probe: read the delivered bit depth out of an ARW.

Why this works
--------------
A PWM-driven phone screen at full brightness puts a stair-step intensity ramp
into the frame.  What the sensor can resolve on that ramp is exactly its
quantization grid.  The catch is WHERE you look:

  * below the cRAW tone curve's knee (~2000 here) the curve has slope 1/2,
    so the 12-bit grid (step 4 in the 14-bit domain) collapses to step 2 --
    identical to what a 14-bit readout would show after the same curve.
    That is why shadow-region steps cannot tell 12 from 14 bits.
  * above the knee the slope is 1, so the grid shows through unchanged:
     12-bit readout left-shifted 2  -> every value divisible by 4, min step 4
     14-bit readout                 -> values hit every integer, min step 1

So the discriminator is: in a bright band, GCD of the distinct values and the
smallest step.  4 => 12-bit readout.  1 => 14-bit readout.

Important limitation: this measures the DELIVERED bit depth of the file. For
lossy Sony RAW that is the code space after cRAW, not an independent ADC field.
Corroborate with Sony's own support table before calling it a sensor ADC depth.

Usage
-----
    python screen_pwm_bitdepth.py file1.ARW file2.ARW ...
    python screen_pwm_bitdepth.py --band 2200:4000 *.ARW

Requires rawpy + numpy (LibRaw).  Reads only; never writes to the camera.
"""
import argparse
import sys
from functools import reduce
from math import gcd

import numpy as np

VERDICT = {1: "14-bit readout (every integer resolvable)",
           2: "12-bit readout, or 14-bit seen through a 1/2-slope curve segment",
           4: "12-bit readout left-shifted by 2 (values land on a 4 grid)",
           8: "11-bit readout left-shifted by 3"}


def probe(path, band):
    import rawpy
    lo, hi = band
    with rawpy.imread(path) as r:
        a = r.raw_image.copy().astype(np.int64)
        white = int(r.white_level)
        black = [int(x) for x in r.black_level_per_channel]
    m = (a >= lo) & (a < hi)
    n = int(m.sum())
    if n < 1000:
        return {"file": path, "band": band, "n": n, "note": "too few pixels in band"}
    sub = a[m]
    vals = np.unique(sub)
    grid = int(reduce(gcd, vals.tolist()))
    steps = np.diff(vals)
    return {
        "file": path, "band": band, "n": n, "white": white, "black": black,
        "unique": int(vals.size), "grid": grid, "minstep": int(steps.min()),
        "div4": float((sub % 4 == 0).sum() / sub.size),
        "div2": float((sub % 2 == 0).sum() / sub.size),
        "max": int(vals[-1]),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--band", default="2200:4000",
                    help="bright band to measure in, lo:hi (default 2200:4000, "
                         "above the cRAW curve knee so the grid shows through)")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.band.split(":"))

    print(f"band {lo}-{hi} (must sit above the tone-curve knee; slope there is 1)")
    print(f"{'file':28s} {'n':>10s} {'unique':>7s} {'grid':>5s} {'minstep':>8s} "
          f"{'div4':>7s} {'div2':>7s}  verdict")
    rows = []
    for f in a.files:
        try:
            r = probe(f, (lo, hi))
        except Exception as e:                                   # noqa: BLE001
            print(f"{f:28s}  ERROR {type(e).__name__}: {e}")
            continue
        rows.append(r)
        if "note" in r:
            print(f"{f:28s} {r['n']:>10,}   {r['note']}")
            continue
        v = VERDICT.get(r["grid"], f"grid {r['grid']}: unrecognised")
        print(f"{f:28s} {r['n']:>10,} {r['unique']:>7} {r['grid']:>5} "
              f"{r['minstep']:>8} {r['div4']:>7.4f} {r['div2']:>7.4f}  {v}")

    ok = [r for r in rows if "note" not in r]
    if len(ok) >= 2:
        grids = {r["grid"] for r in ok}
        print()
        if len(grids) == 1:
            print(f"all measured files share grid {grids.pop()} -> same deliverable bit depth")
        else:
            print(f"grids differ across files: {sorted(grids)} -> different deliverable bit depths")
    return 0


if __name__ == "__main__":
    sys.exit(main())
