# Screen-PWM bit-depth samples — FX30 6.01 (2026-12-10)

Three ARW files, one per RAW compression mode, shot through a Samsung phone
screen at maximum brightness. The screen's PWM stripes are a free, repeatable
step wedge: the quantization grid you can resolve on those stripes is the grid
the RAW delivers. This is an independent check on the structural method in
`verify/arw_bitdepth.py`, and the only one that needs no knowledge of Sony's
cRAW bitstream layout.

Same body (ILCE-FX30, firmware 6.01), same lens (f/1.8), same scene. The lossy
and lossless frames are ISO-matched (3200) so the comparison is clean.

## Download

Attached to the **[v0.2-screen-pwm release](https://github.com/t2r05/fx30-raw-bitdepth-samples/releases/tag/v0.2-screen-pwm)**
(129 MB). Kept out of git history like the v0.1 samples.

```bash
gh release download v0.2-screen-pwm -R t2r05/fx30-raw-bitdepth-samples
```

## Files

| File | Mode | Camera file | Shutter / ISO | Size |
|---|---|---|---|---|
| `fx30_601_pwm_lossy.ARW` | Compressed (lossy) | `TR_01415.ARW` | 1/8000, ISO 3200 | 31.4 MB |
| `fx30_601_pwm_lossless.ARW` | Lossless compressed | `TR_01414.ARW` | 1/8000, ISO 3200 | 40.3 MB |
| `fx30_601_pwm_uncompressed.ARW` | Uncompressed | `TR_01416.ARW` | 1/8000, ISO 4000 | 57.3 MB |

SHA-256 of each file is in `MANIFEST.csv`.

## Reproduce

```bash
pip install rawpy numpy
python verify/screen_pwm_bitdepth.py *.ARW
# default band 2200:4000 -- above the cRAW tone-curve knee, where slope is 1
```

Expected in band 2200–4000:

| Mode | Distinct values | GCD | Min step | `%4==0` | Delivered depth |
|---|---|---|---|---|---|
| lossy | 350 | **4** | 4 | **1.0000** | 12-bit grid |
| lossless | 1800 | 1 | 1 | 0.2509 | 14-bit grid |
| uncompressed | 1800 | 1 | 1 | 0.2511 | 14-bit grid |

1800 is exactly the count of integers in [2200, 4000): the 14-bit files resolve
every integer. The lossy file resolves only every fourth one, and 100% of its
values land on multiples of four. That is a clean factor-of-four difference.

## Why the shadows cannot answer this

Below the cRAW curve's knee the slope is 1/2. A 12-bit grid of 4 collapses to
step 2; a 14-bit grid of 1 through the same curve also gives step 2. Both look
identical, which is why measuring dark rows leads to the wrong answer. Only the
bright band (slope 1) preserves the grid. A useful fingerprint: the lossy
file's whole-image GCD is 2, not 4 — the dark part compresses 4 to 2 while the
bright part keeps 4. Two grids in one file is the signature of the tone curve
acting on 12-bit data.

## Scope of the claim

This measures the **delivered** quantization grid in the ARW, not a dedicated
ADC-width field in the file (none exists). Sony's own support article 00229990
gives the matching readout limits for a same-sensor body (ILCE-6700, electronic
shutter): compressed RAW 12 bits, lossless / uncompressed 14 bits. The two
sources agree; the strap is a file-side check on the specification, not a
replacement for it.

Samples from other bodies and firmware versions are welcome — open an issue.
