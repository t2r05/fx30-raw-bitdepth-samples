# Sony FX30 — RAW bit-depth reference samples (firmware 6.01)

Six files, one per RAW compression mode, all from the same camera and the same static
scene. The point is to settle "how many bits is this RAW actually" by **file structure**,
not by histogram guessing.

Experimental test data. Contributions from other bodies and firmware versions are welcome.

---

## Background

The ILCE-FX30 on firmware 6.01 exposes only **Compressed RAW** (lossy) in the menu. A
15-byte equal-length product-flag patch unlocks the other two entries — *Lossless
Compressed* and *Uncompressed* — without touching any encoder parameter. Patch details are
in [t2r05/fx30-senser-map](https://github.com/t2r05/fx30-senser-map); no firmware binaries
are published there.

These six files were shot **after** the unlock, on the same body, same lens, same scene.
The three single shots are 7–10 s apart with unchanged framing.

## Download

All six ARW files are attached to the **[v0.1-experimental release](https://github.com/t2r05/fx30-raw-bitdepth-samples/releases/tag/v0.1-experimental)**
(238 MB total). They are deliberately kept out of the git history so the repository itself
stays a few hundred kilobytes.

```bash
gh release download v0.1-experimental -R t2r05/fx30-raw-bitdepth-samples
```

or just grab them from the release page with a browser.

**Second data set:** [v0.2-screen-pwm](#screen-pwm-data-set) adds three ISO-matched
frames shot through a phone screen at full brightness. They measure the delivered
quantization grid directly (12-bit vs 14-bit) and are documented in
[`SCREEN_PWM.md`](SCREEN_PWM.md).

## Files

| File | Mode | Sequence | Size | TIFF `Compression` | bytes/px |
|---|---|---|---|---|---|
| `fx30_601_lossy_single.ARW` | lossy | single | 29.3 MB | `32767` | 1.0000 |
| `fx30_601_lossy_burst10.ARW` | lossy | burst frame 11/21 | 29.1 MB | `32767` | 1.0000 |
| `fx30_601_lossless_single.ARW` | lossless | single | 35.0 MB | `7` | 1.0331 |
| `fx30_601_lossless_burst10.ARW` | lossless | burst frame 11/19 | 34.3 MB | `7` | 1.0247 |
| `fx30_601_uncompressed_single.ARW` | uncompressed | single | 55.3 MB | `1` | 2.0000 |
| `fx30_601_uncompressed_burst10.ARW` | uncompressed | burst frame 11/19 | 55.2 MB | `1` | 2.0000 |

SHA-256 and full tag dump: [`MANIFEST.csv`](MANIFEST.csv) — applies to the files as
downloaded from the release.

Rename note: files were renamed for clarity; `source_file` in `MANIFEST.csv` keeps the
original card filename, so nothing is lost.

## What the files show

| Mode | `SonyRawFileType` (0x7000) | Storage | Verdict |
|---|---|---|---|
| lossy | `2` = Compressed RAW | 16-byte blocks: 11-bit max + 11-bit min + 4-bit imax + 4-bit imin + 14 × 7-bit delta = **128 bits / 16 px** | **11-bit code space** (2048 codes), expanded to 14-bit output by a tone curve |
| lossless | `4` = Lossless Compressed RAW 2 | lossless JPEG, `Compression=7`, 117 tiles of 512×512 | **14-bit** (SOF3 `precision` byte = 14 in all 117 tiles) |
| uncompressed | `0` = Uncompressed 14-bit RAW | 16-bit container, 2 bytes/pixel | **14-bit** (LSB carries real data, GCD of first differences = 1) |

**Do not trust `BitsPerSample`.** All three files report `12`. It is a fixed Sony value and
has nothing to do with the actual depth. The same goes for Adobe Bridge, which says 16.

The lossy code space is not measured by counting levels — it is what the fields can hold.
`0x7FF` is 2048 codes; the deltas are 7-bit with a power-of-two step, which is exactly the
classic Sony cRAW layout documented by RawDigger and implemented identically in
dcraw/LibRaw (`sony_arw2_load_raw`) and RawSpeed (`SonyArw2Decompressor`).

## Verify it yourself

Standard library only, no raw decoding, no `rawpy`:

```bash
python verify/arw_bitdepth.py fx30_601_lossy_single.ARW --sample 8
```

```
block layout: 11-bit max + 11-bit min + 4-bit imax + 4-bit imin + 14 x 7-bit deltas
              = 30 + 98 = 128 bits per 16 pixels = 16 bytes
              -> 1 byte/pixel, matches the strip size above
bad blocks  : 0  (imax == imin, must be 0)
VERDICT     : 11-bit code space (2048 codes), expanded to 14-bit by the tone curve
```

`--sample 8` inspects every 8th row (~10 s). Drop it for the full 1.6 M block census.

For the other two:

```bash
python verify/arw_bitdepth.py fx30_601_lossless_single.ARW
# SOF3 tiles: 117   precision: {14: 117}   VERDICT: 14 bits per sample

python verify/arw_bitdepth.py fx30_601_uncompressed_single.ARW
# odd fraction: 0.5000   mod4: [1001702, 991601, 998298, 1008399]   gcd: 1
```

Quick metadata check with ExifTool:

```bash
exiftool -RAWFileType -CompressedBitsPerPixel -SonyToneCurve -BitsPerSample \
         -Compression -StripByteCounts *.ARW
```

`CompressedBitsPerPixel` reads 8 / 10 / 16 and `SonyToneCurve` is non-zero **only** for the
lossy file — the tone curve is part of the lossy pipeline.

## Why not just read the histogram

Because a single frame lies. RawDigger's `Values` count (distinct non-zero histogram bins)
on these three files gives **1310 / 4625 / 4093** — which reads as 11 / 12 / 12 bit, while
the uncompressed file is 14 bit. `Values` counts how many levels *this scene* used, not how
many bits the *format* stores. It is only usable as a lower bound, and only across many
different scenes.

## Caveats

- One burst frame per mode does **not** prove "burst keeps the same bit depth". It only
  shows the structure is identical frame to frame. We checked all 62 burst frames locally
  (21 lossy / 19 lossless / 19 uncompressed, metrics identical); the full set is available
  on request.
- Scene is a desk: a black pouch, a cable, a tablet showing a numeric table. Metadata
  contains `Artist` / `Copyright` = `TR`, an `InternalSerialNumber` and capture timestamps.
  No GPS, no faces, no documents with names.
- "11-bit" refers to the code space of the lossy format, not to delivered gradation: the
  code is expanded through a tone curve to a 14-bit output range, so shadow steps and
  highlight steps differ (measured: step 2 below ~2000, 4 above, 8 above ~4000).

## Screen-PWM data set

A second, independent measurement: three frames of a phone screen at full brightness
(the PWM stripes form a step wedge), one per RAW mode, ISO-matched for lossy vs lossless.
See [`SCREEN_PWM.md`](SCREEN_PWM.md) for the full method and expected numbers.

| File | Mode | Size |
|---|---|---|
| `fx30_601_pwm_lossy.ARW` | lossy (Compressed RAW) | 31.4 MB |
| `fx30_601_pwm_lossless.ARW` | lossless | 40.3 MB |
| `fx30_601_pwm_uncompressed.ARW` | uncompressed | 57.3 MB |

Attached to the **v0.2-screen-pwm release**; SHA-256 in `MANIFEST_PWM.csv`.

```bash
gh release download v0.2-screen-pwm -R t2r05/fx30-raw-bitdepth-samples
python verify/screen_pwm_bitdepth.py fx30_601_pwm_*.ARW
```

Result in band 2200–4000: the lossy file has GCD **4** and 100% of values divisible by 4
(12-bit grid); lossless and uncompressed have GCD **1** (14-bit grid), a factor-of-four
difference in resolvable steps. This is the **delivered** bit depth of the file, which
agrees with Sony support article 00229990 for a same-sensor body.

## 12-bit lossless prototype (offline conversion, NOT in-camera)

The camera reads out **14-bit** in all three RAW modes; we did **not** find an in-camera
12-bit lossless mode. As a software-only stopgap, [`verify/arw_lossless.py`](verify/arw_lossless.py)
decodes the 117-tile Sony lossless bitstream and re-encodes it at 12-bit precision
(`v12 = (v14 + 2) >> 2`, SOF3 precision=12, WhiteLevel=4095, BlackLevel=128).
Identity 14-bit re-encoding is byte-exact against the Sony strip; the 12-bit variant
shrinks a lossless file by ~10.8% (39.85 MB → 35.55 MB) and still decodes in LibRaw/rawpy.

Release **[v0.3-12bit-lossless-prototype](https://github.com/t2r05/fx30-raw-bitdepth-samples/releases/tag/v0.3-12bit-lossless-prototype)**
carries one derived file, `fx30_601_pwm_lossless_12bit.ARW` (from a screen-PWM lossless frame,
`TR_01509`), plus SHA-256 in `MANIFEST_12BIT.csv`. It is a **PC repack of already-captured
14-bit data**, not evidence of in-camera 12-bit capture. Requirements: Python 3 + numpy.

```bash
python verify/verify_12bit_capture.py fx30_601_pwm_lossless_12bit.ARW
# -> comp=7  SOF3prec=12  white=4095  black=128  真 12bit 无损文件（软件重打包）
python verify/arw_lossless.py convert in.ARW out12.ARW --bits 12 --mode quant
```

Caveats: 2 LSBs are quantised away; LibRaw uses its built-in Sony black level (512) rather
than tag 0x7310 (128), while the raw values themselves are the 12-bit ones. A 16-bit
"container" variant (`--bits 16 --mode shift`, `v << 2`) was also tested: it is +19.5%
larger with the same number of distinct values and **no information gain** — not published.

### What did NOT work for in-camera 12-bit (please don't repeat)

- **Single-byte CP shadow poke** (`reg35`: 3 → 2 in the CP shadow table) while shooting
  lossless: output remained 14-bit (`comp=7`, SOF3 precision=14, no factor-of-4 grid;
  `TR_01538/39`). The shadow is rewritten by the camera when leaving service mode.
- **Matrix column edit** (row 12 / `reg35` column 7 2 → 3, persisted): compressed output
  unchanged, no effect on RAW bit depth.
- **Full firmware tree scan** (4,274 files, 693 MB, all extensions): zero hits for SOF3,
  DHT symbols/counts, code-length tables or code words (only random data coincidences).
  The lossless encoder is not a plaintext constant table in any shipped module.
- **Static appFw string xrefs**: `STILL_RAW_TYPE_*` strings exist, but no direct
  ADRP+ADD/pointer/reloc references were found.
- **Dynamic appFw GOT-hook probe**: appFw is lazy-bound (`DT_FLAGS_1=0x8` is
  `DF_1_NODELETE`, not `NOW`), and after the first `dlopen(self, RTLD_NODELETE)` probe the
  Jiritsu payload-execution channel stopped reloading new helpers. All injected files were
  removed and the camera was power-cycled; RAM-only patches never touched firmware
  partitions. The encoder write site remains unlocated.
- **16-bit readout**: IMX571 has 11/12/14/16-bit ADC modes, but FX30 6.01 firmware is
  configured for 14-bit only (WhiteLevel 16380). No 16-bit sensor mode writer was found;
  a 16-bit container alone does not add information.

## Contributions welcome

Especially wanted:

- **FX30 on firmware 6.00** — is the layout identical before the 6.01 change?
- **Bodies with a 12-bit burst mode** (a6700, a7S III, FX3, a7 IV, a9 III) — a pair of
  single-shot and burst files from the same scene would let us verify the documented
  "burst drops to 12 bit" claim the same way.
- **`0x7000 = 1` (Uncompressed 12-bit RAW)** — does any body actually produce it?
- Lossless files from other bodies, to compare tile size and compression ratio.

Open an issue with body + firmware + RAW mode. The smallest useful contribution is this
one-liner, no file upload needed:

```bash
exiftool -RAWFileType -Compression -StripByteCounts -ImageWidth -ImageHeight -BitsPerSample file.ARW
```

If you want to add a file, put it in `samples/` with the naming
`<body>_<fw>_<mode>_<single|burstN>.ARW` and add a `MANIFEST.csv` row with its SHA-256.

## License

Sample files: CC BY 4.0. Scripts: MIT.

---

## 中文要点

- **目的**：给出同一台 FX30（6.01）、同一场景、三种 RAW 编码各一张的对照样本，让位深可以用**文件结构**判定，而不是靠直方图猜。
- **结论**：有损 = **11 位码空间**（11+11+4+4+14×7 = 128 bit / 16 px，经曲线展开到 14 位输出）；无损 = **14 位**（117 个 SOF3 瓦片 precision 全是 14）；未压缩 = **14 位**（16 bit 容器、低位全为真实数据）。
- **坑**：三档的 `BitsPerSample` 全都写 `12`，不可用；单帧直方图 `Values` 计数会给出 1310 / 4625 / 4093，按字面读会把 14 位误判成 12 位。
- **验证**：`python verify/arw_bitdepth.py <file> --sample 8`，纯标准库，不依赖 rawpy。
- **欢迎共享数据**：尤其想要 FX30 **6.00** 的同类样本、以及 a6700 / a7S III / FX3 等"连拍掉 12 bit"机型的单张+连拍对照。
- **12bit 机内结论（未实现）**：传感器真实读出是 14 bit；reg35 单字节影子 poke 阴性、矩阵列改无效、全固件树明文扫描 0 命中、动态 GOT 探针未定位编码器且 Jiritsu 重载通道失效（残留已清理、相机已断电恢复）。不要再把这四条当可重复路线。
- **可用部分（PC 离线原型）**：`verify/arw_lossless.py` 可对无损 ARW 做 12bit 重编码（SOF3 prec=12、WhiteLevel=4095、BlackLevel=128、体积 -10.8%、LibRaw 可解），样本见 Release **v0.3-12bit-lossless-prototype**；这是对已拍 14bit 数据的软件重打包，不是机内 12bit 实拍。
- **16bit 容器无收益**：只是 `v<<2` 且体积 +19.5%，信息量仍 14bit，未发布。
