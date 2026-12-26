# ECG Signal Processing & Peak Extraction

**From a raw ECG recording to heart rate — DFT spectra, Hamming-window FIR filters, and R/S/T peak detection in pure Python.**

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/ais3rd/ECG-processing-extraction/blob/main/ecg_analysis.ipynb)
[![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## Results at a Glance

| Metric | Value |
|---|---:|
| Beats detected (R peaks) | 32 |
| Average RR interval | 0.935 s |
| Average heart rate | 64.46 BPM |
| Average R peak | 120.00 ADC |
| Average T peak | 87.21 ADC |
| Average S to T-peak | 0.225 s |

Measured on the bundled 30-second recording [`20261210-6.csv`](20261210-6.csv) — 4,500 samples at 150 Hz.

![R, S and T peak verification](figures/10-rst-verification.png)

## What This Program Does

An ECG is a recording of the heart's electrical activity over time. Each heartbeat has three main bumps:

- **P** = small bump before the main spike
- **QRS** = tall, sharp spike (its top is called **R**, the dip after it is **S**)
- **T** = wider bump after the spike

The program reads a recording, cleans it, finds each R and T peak, and calculates the heart rate.

- **Sample** means one measurement point.
- **Hz** means times per second.
- **ADC** is the raw number unit produced by the recording device.

The notebook and script are kept comment-free on purpose; this README is the documentation.

## Pipeline

```mermaid
flowchart TD
    CSV["Raw ECG<br/>time_s, adc_centered"] --> MAV["MAV pre-filter<br/>m1 = 3, forward + backward"]
    CSV --> SPEC["Frequency analysis"]
    SPEC --> DFT["DFT of the full signal"]
    SPEC --> SEG["One-beat P / QRS / T segmentation<br/>→ DFT per wave"]
    SEG --> CUT["Choose cutoffs<br/>BPF 8–18 Hz · LPF 10 Hz"]
    CUT -.-> BPF
    CUT -.-> LPF
    MAV --> BPF["FIR band-pass 8–18 Hz<br/>Hamming, zero-phase"]
    BPF --> BENV["Square → MAV m2 → threshold"]
    BENV --> R["R peaks → RR → HR"]
    MAV --> LPF["FIR low-pass 10 Hz<br/>Hamming, zero-phase"]
    LPF --> LENV["Square → MAV m2 → threshold"]
    LENV --> TC["T-wave candidates"]
    R --> FEAT["Per-beat features<br/>S point · T peak · S–T interval"]
    TC --> FEAT
    FEAT --> OUT["Results table + verification plot"]
```

## 1. Raw ECG Input

The program loads ready-made tools: math, tables (`pandas`) and graphs (`matplotlib`). It reads the `time_s` and `adc_centered` columns, counts the samples `N`, derives the sampling rate `fs` from the time column, and sets:

- `m1 = 3` — samples averaged per step in the pre-filter
- `M_fir = 45` — frequency-filter size (a 91-tap FIR); larger means a sharper filter
- `m2 = int(0.075 * fs)` — the second smoothing length, used for the envelopes

Two small helpers keep every graph consistent: `show()` prepares a figure with title, labels and grid, and `done()` displays it.

![Raw ECG signal](figures/01-raw-ecg.png)

## 2. Frequency Analysis — All ECG → DFT → |H(ω)| vs f

The DFT breaks a signal into the frequencies it is made of, like picking out the separate notes in a chord. `dft_mag()` computes the magnitude at each frequency bin of the full recording, plotted against frequency in Hz.

![ECG frequency spectrum](figures/02-ecg-spectrum.png)

## 3. P/QRS/T Segmentation, DFT & Frequency Tuning

One heartbeat is cut out (samples 204–294) to study its P, QRS and T parts. **The segment indices were picked by eye from one beat in this recording and must be picked again for a different recording.**

| Wave | Samples | Colour in plot |
|---|---:|---|
| P Wave | 207–219 | blue |
| QRS Complex | 228–246 | red |
| T Wave | 266–292 | green |

![One-beat P/QRS/T segmentation](figures/03-beat-segmentation.png)

`spectrum()` zero-pads each wave to 8× its length before taking the DFT, so the spectral peaks are easier to read. **The cutoffs started from the P, QRS and T spectra, then were tuned on the detection results of this recording:**

| Filter | Use | Cutoffs |
|---|---|---:|
| Band-pass (BPF) | keep the sharp QRS spike | f_c1 = 8 Hz (low), f_c2 = 18 Hz (high) |
| Low-pass (LPF) | keep the slow T wave | f_c = 10 Hz |

![P, QRS, T spectra and selected cutoffs](figures/04-wave-spectra-cutoffs.png)

## 4. Shared DSP Helpers — MAV, Hamming FIR, Zero-Phase Filter

- **MAV (moving average)** — replaces each point with the average of its neighbours, smoothing out small jitters. `mav(x, k, back)` runs forwards, or backwards when `back=True`.
- **`fir_hn()`** — builds the filter. LPF keeps slow changes only; BPF keeps a middle range. The ideal impulse response is multiplied by a Hamming window, which makes the filter behave more cleanly.
- **`filt()`** — applies the filter forwards and then backwards, so peaks do not shift in time (zero-phase filtering).
- **`envelope()`** — squares the signal (all values become positive and big ones stand out), smooths it with a forward-backward MAV of length `m2`, then marks `1` where the result is above its average and `0` elsewhere.
- **`plot_env()`** — draws the squared signal, the smoothed envelope and the threshold.

## 5. QRS / R-Peak Detection

1. **Smooth** the raw signal before any detection with a forward-backward moving average of length `m1`.
2. **Band-pass** — keep the frequencies of the sharp QRS spike (8–18 Hz).
3. **Envelope** — square the BPF output, smooth it, and threshold it into marked regions.
4. **Pick R peaks** — in every marked region, take the highest point of the raw signal as the R peak. Two candidates closer than `jarak_min = 0.3 s` are treated as one beat (this allows rates up to 200 BPM); the taller of the two is kept.

![MAV pre-filter, zoom on the first 2.5 seconds](figures/05-mav1-prefilter.png)

![Band-pass filter output](figures/06-bpf-output.png)

![BPF envelope detection](figures/07-bpf-envelope.png)

`RR` is the time between two beats. Heart rate is `HR = 60 / RR`.

## 6. T-Wave Detection

T waves are slow, so this branch starts from the same MAV pre-filter output, keeps only slow changes with a low-pass filter (10 Hz), and marks the strong regions with the same square → smooth → threshold envelope. Each marked region's highest LPF point becomes a T-wave candidate, stored together with its envelope energy.

![Low-pass filter output](figures/08-lpf-output.png)

![LPF envelope detection](figures/09-lpf-envelope.png)

> **Limitation:** 3 of 32 T waves were not detected in this recording (beats 10, 22 and 32), using reference peaks picked by waveform shape.

## 7. Feature Extraction, Table & Verification

For each beat:

- **S point** — the lowest raw signal value in the 0.10 s after R.
- **T peak** — among the T-wave candidates between 0.12 s after R and 0.08 s before the next R (or 0.60 s after R for the last beat), the candidate with the strongest envelope energy is chosen, then snapped to the highest raw sample within ±0.04 s.
- **S to T-peak** — the time from the S point to the chosen T peak.

![Detected R, S and T points](figures/10-rst-verification.png)

### Every Beat

| Beat | R time (s) | R peak (ADC) | RR (s) | HR (BPM) | T peak time (s) | T peak (ADC) | S to T-peak (s) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.713 | 116 | — | — | 0.973 | 64 | 0.227 |
| 2 | 1.580 | 120 | 0.867 | 69.231 | 1.840 | 89 | 0.227 |
| 3 | 2.387 | 94 | 0.807 | 74.380 | 2.647 | 51 | 0.233 |
| 4 | 3.273 | 96 | 0.887 | 67.669 | 3.540 | 59 | 0.173 |
| 5 | 4.160 | 82 | 0.887 | 67.669 | 4.427 | 60 | 0.187 |
| 6 | 5.000 | 119 | 0.840 | 71.429 | 5.273 | 88 | 0.240 |
| 7 | 5.927 | 123 | 0.927 | 64.748 | 6.187 | 37 | 0.193 |
| 8 | 6.833 | 98 | 0.907 | 66.176 | 7.093 | 44 | 0.193 |
| 9 | 7.713 | 111 | 0.880 | 68.182 | 7.980 | 94 | 0.240 |
| 10 | 8.673 | 167 | 0.960 | 62.500 | — | — | — |
| 11 | 9.633 | 120 | 0.960 | 62.500 | 9.900 | 87 | 0.227 |
| 12 | 10.520 | 118 | 0.887 | 67.669 | 10.787 | 80 | 0.173 |
| 13 | 11.500 | 153 | 0.980 | 61.224 | 11.773 | 87 | 0.247 |
| 14 | 12.473 | 154 | 0.973 | 61.644 | 12.740 | 95 | 0.193 |
| 15 | 13.453 | 113 | 0.980 | 61.224 | 13.727 | 111 | 0.240 |
| 16 | 14.433 | 147 | 0.980 | 61.224 | 14.700 | 81 | 0.233 |
| 17 | 15.460 | 81 | 1.027 | 58.442 | 15.733 | 97 | 0.247 |
| 18 | 16.467 | 146 | 1.007 | 59.603 | 16.733 | 93 | 0.240 |
| 19 | 17.393 | 98 | 0.927 | 64.748 | 17.660 | 75 | 0.233 |
| 20 | 18.407 | 140 | 1.013 | 59.211 | 18.673 | 99 | 0.240 |
| 21 | 19.433 | 143 | 1.027 | 58.442 | 19.707 | 108 | 0.247 |
| 22 | 20.420 | 119 | 0.987 | 60.811 | — | — | — |
| 23 | 21.440 | 122 | 1.020 | 58.824 | 21.713 | 87 | 0.247 |
| 24 | 22.413 | 138 | 0.973 | 61.644 | 22.680 | 91 | 0.207 |
| 25 | 23.347 | 124 | 0.933 | 64.286 | 23.607 | 94 | 0.227 |
| 26 | 24.327 | 146 | 0.980 | 61.224 | 24.593 | 95 | 0.233 |
| 27 | 25.267 | 100 | 0.940 | 63.830 | 25.533 | 115 | 0.240 |
| 28 | 26.160 | 109 | 0.893 | 67.164 | 26.440 | 114 | 0.247 |
| 29 | 27.093 | 115 | 0.933 | 64.286 | 27.367 | 114 | 0.240 |
| 30 | 27.933 | 107 | 0.840 | 71.429 | 28.187 | 105 | 0.227 |
| 31 | 28.793 | 114 | 0.860 | 69.767 | 29.060 | 115 | 0.233 |
| 32 | 29.687 | 107 | 0.893 | 67.164 | — | — | — |

### Overall Averages

```text
RATA-RATA KESELURUHAN HASIL ECG
-----------------------------------
Jumlah Detak R       : 32 detak
Average RR           : 0.935 detik
Average HR           : 64.46 BPM
Average Peak R       : 120.00 ADC
Average Peak T       : 87.21 ADC
Average S to T-peak  : 0.225 detik
```

## Dataset

The bundled [`20261210-6.csv`](20261210-6.csv) is the recording behind every output above.

| | |
|---|---|
| Samples | 4,500 |
| Sampling rate | 150 Hz |
| Duration | 29.99 s |
| Columns | `time_s`, `adc_raw`, `adc_centered` (`adc_centered` is used) |

Other recordings work as long as they have `time_s` and `adc_centered` columns — but the segmentation indices and filter cutoffs are specific to this one (see [Notes & Limitations](#notes--limitations)).

## How to Run

### Google Colab

Click the badge at the top of this README and run the single cell. The notebook loads `20261210-6.csv` when it sits next to it; otherwise it falls back to Colab's upload prompt.

### Locally

```bash
pip install -r requirements.txt
python ecg_analysis.py
```

- `python ecg_analysis.py path/to/recording.csv` processes a different file.
- The script saves the ten figures into `figures/` and prints the per-beat table and the summary.
- `ecg_analysis.ipynb` is the same pipeline as a notebook and loads the bundled CSV automatically.

## Project Structure

```text
ECG-processing-extraction/
├── 20261210-6.csv          30 s sample recording
├── ecg_analysis.ipynb      notebook, outputs embedded
├── ecg_analysis.py         standalone script (same pipeline)
├── figures/
│   ├── 01-raw-ecg.png
│   ├── 02-ecg-spectrum.png
│   ├── 03-beat-segmentation.png
│   ├── 04-wave-spectra-cutoffs.png
│   ├── 05-mav1-prefilter.png
│   ├── 06-bpf-output.png
│   ├── 07-bpf-envelope.png
│   ├── 08-lpf-output.png
│   ├── 09-lpf-envelope.png
│   └── 10-rst-verification.png
├── requirements.txt
├── LICENSE
└── README.md
```

## Notes & Limitations

- The P/QRS/T segment indices were picked by eye from one beat of this recording; they must be picked again for a different recording.
- The BPF/LPF cutoffs were tuned on the detection results of this recording, so another recording may need different cutoffs.
- 3 of 32 T waves were not detected here (beats 10, 22 and 32).
- The DFT is computed directly in pure Python (O(N²)); that is comfortable for 4,500 samples, but a longer recording would want an FFT.
- ADC values are raw device units, not calibrated millivolts.

## License

MIT — see [LICENSE](LICENSE).
