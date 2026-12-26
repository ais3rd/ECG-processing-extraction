import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE_DIR / "20261210-6.csv"
FIG_DIR = BASE_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

m1, M_fir = 3, 45

data = pd.read_csv(CSV_PATH, sep=None, engine="python")
time_s = data["time_s"].tolist()
ecg_signal = data["adc_centered"].tolist()
N = len(ecg_signal)
fs = round((N - 1) / (time_s[-1] - time_s[0]))
m2 = int(0.075 * fs)


def show(title, figsize=(14, 4.5), xl="Waktu (detik)", yl="Amplitudo (ADC)"):
    plt.figure(figsize=figsize)
    plt.title(title)
    plt.xlabel(xl)
    plt.ylabel(yl)
    plt.grid(True, alpha=0.5)


def done(name):
    plt.tight_layout()
    plt.savefig(FIG_DIR / name, dpi=150)
    plt.close()


show("Sinyal ECG Mentah")
plt.plot(time_s, ecg_signal, color="blue", linewidth=0.8)
done("01-raw-ecg.png")


def dft_mag(x, n, half=False):
    out = []
    for k in range(n // 2 + 1 if half else n):
        re = im = 0.0
        for j, v in enumerate(x):
            ang = 2 * math.pi * k * j / n
            re += v * math.cos(ang)
            im -= v * math.sin(ang)
        out.append(math.hypot(re, im))
    return out


magX = dft_mag(ecg_signal, N, True)
k = range(math.ceil(N / 2))
show("Spektrum Frekuensi Sinyal ECG", xl="Frekuensi (Hz)", yl="Magnitudo")
plt.bar([i * fs / N for i in k], [magX[i] for i in k], width=0.4, color="purple")
plt.xlim(0, fs / 2)
plt.xticks(range(0, int(fs / 2) + 1, 5))
done("02-ecg-spectrum.png")

idx_awal, idx_akhir = 204, 294
ecg_beat = ecg_signal[idx_awal:idx_akhir + 1]
time_beat = [t - time_s[idx_awal] for t in time_s[idx_awal:idx_akhir + 1]]

segments = [("P Wave", 207, 219, "blue"), ("QRS Complex", 228, 246, "red"), ("T Wave", 266, 292, "green")]
waves = {name: ecg_beat[a - idx_awal:b - idx_awal] for name, a, b, _ in segments}
times = {name: time_beat[a - idx_awal:b - idx_awal] for name, a, b, _ in segments}

show("Segmentasi Satu Detak ECG (P, QRS, dan T)", figsize=(10, 4))
plt.plot(time_beat, ecg_beat, color="black", linewidth=1, label="ECG")
for name, _, _, color in segments:
    plt.plot(times[name], waves[name], color=color, linewidth=2, label=name)
plt.legend()
done("03-beat-segmentation.png")


def spectrum(x, pad=1):
    n = len(x) * pad
    return [k * fs / n for k in range(n // 2 + 1)], dft_mag(x + [0.0] * (n - len(x)), n, True)


specs = [(label, *spectrum(waves[label], 8), color) for label, _, _, color in segments]
fl_bpf, fh_bpf, fc_lpf = 8.0, 18.0, 10.0

show("Spektrum DFT Gelombang P, QRS, T & Pemilihan Frekuensi Cutoff", figsize=(10, 5), xl="Frekuensi (Hz)", yl="Magnitudo")
for label, f, mag, color in specs:
    plt.plot(f, mag, color=color, label=label)
for value, label, color in [(fl_bpf, "f_c1 (BPF Low)", "navy"), (fc_lpf, "f_c (LPF)", "darkgreen"), (fh_bpf, "f_c2 (BPF High)", "darkred")]:
    plt.axvline(value, color=color, linestyle="--", linewidth=1.1, label=f"{label} = {value:g} Hz")
plt.xlim(0, fs / 2)
plt.legend()
done("04-wave-spectra-cutoffs.png")


def mav(x, k, back=False):
    n = len(x)
    out = [0.0] * n
    for i in (range(n - 1, -1, -1) if back else range(n)):
        s = 0.0
        for j in range(k):
            if back:
                if i + j < n:
                    s += x[i + j]
            elif i - j >= 0:
                s += x[i - j]
        out[i] = s / k
    return out


def fir_hn(kind, M, fc=0.0, fl=0.0, fh=0.0):
    wc, w1, w2 = 2 * math.pi * fc / fs, 2 * math.pi * fl / fs, 2 * math.pi * fh / fs
    out = []
    for n in range(-M, M + 1):
        w = 0.54 + 0.46 * math.cos(math.pi * n / M)
        if kind == "LPF":
            h = wc / math.pi if n == 0 else math.sin(wc * n) / (math.pi * n)
        else:
            h = (w2 - w1) / math.pi if n == 0 else (math.sin(w2 * n) - math.sin(w1 * n)) / (math.pi * n)
        out.append(h * w)
    return out


def filt(x, h):
    n, L = len(x), len(h)
    yf = [0.0] * n
    for i in range(n):
        s = 0.0
        for j in range(L):
            if i - j >= 0:
                s += h[j] * x[i - j]
        yf[i] = s
    yb = [0.0] * n
    for i in range(n - 1, -1, -1):
        s = 0.0
        for j in range(L):
            if i + j < n:
                s += h[j] * yf[i + j]
        yb[i] = s
    return yf, yb


def envelope(x):
    sqr = [v * v for v in x]
    m2v = mav(mav(sqr, m2), m2, True)
    thr = sum(m2v) / len(m2v)
    return sqr, m2v, thr, [1 if v > thr else 0 for v in m2v]


def plot_env(env, kind, name):
    sqr, m2v, thr, _ = env
    show(f"Envelope Detection: SQR, MAV 2, dan Threshold ({kind})", yl="Energi (ADC²)")
    plt.plot(time_s, sqr, color="blue", linewidth=0.7, alpha=0.6, label=f"SQR {kind}")
    plt.plot(time_s, m2v, color="red", linewidth=1.1, label=f"MAV 2 {kind}")
    plt.axhline(thr, color="green", linestyle="--", linewidth=1.1, label=f"Threshold = {thr:.1f}")
    plt.legend()
    done(name)


ecg_pre_fwd = mav(ecg_signal, m1)
ecg_pre = mav(ecg_pre_fwd, m1, True)

zoom_n = min(N, int(2.5 * fs))
show("Pre-filter MAV 1 (Zoom 2.5 Detik Pertama)")
plt.plot(time_s[:zoom_n], ecg_signal[:zoom_n], color="gray", linewidth=0.8, alpha=0.6, label="ECG Mentah")
plt.plot(time_s[:zoom_n], ecg_pre_fwd[:zoom_n], color="blue", linewidth=0.9, label="MAV Forward")
plt.plot(time_s[:zoom_n], ecg_pre[:zoom_n], color="red", linewidth=1.0, label="MAV Forward-Backward")
plt.legend()
done("05-mav1-prefilter.png")

ecg_bpf = filt(ecg_pre, fir_hn("BPF", M_fir, fl=fl_bpf, fh=fh_bpf))[1]
show(f"Hasil Band Pass Filter ({fl_bpf:g}–{fh_bpf:g} Hz)")
plt.plot(time_s, ecg_pre, color="orange", linewidth=0.7, alpha=0.6, label="MAV 1 (Pre-filter)")
plt.plot(time_s, ecg_bpf, color="red", linewidth=0.9, label="BPF Output")
plt.legend()
done("06-bpf-output.png")

bpf_env = envelope(ecg_bpf)
plot_env(bpf_env, "BPF", "07-bpf-envelope.png")
biner_bpf = bpf_env[3]

r_peaks = []
in_qrs = False
jarak_min = int(0.3 * fs)
for i in range(N + 1):
    val = biner_bpf[i] if i < N else 0
    if val and not in_qrs:
        in_qrs, start_idx = True, i
    elif in_qrs and not val:
        in_qrs = False
        w_start = max(0, start_idx - int(0.05 * fs))
        w_end = min(N, i + int(0.05 * fs))
        peak_idx = max(range(w_start, w_end), key=ecg_signal.__getitem__)
        if not r_peaks or peak_idx - r_peaks[-1] >= jarak_min:
            r_peaks.append(peak_idx)
        elif ecg_signal[peak_idx] > ecg_signal[r_peaks[-1]]:
            r_peaks[-1] = peak_idx

rr = [(r_peaks[i] - r_peaks[i - 1]) / fs for i in range(1, len(r_peaks))]
hr = [60 / r if r > 0 else float("nan") for r in rr]
hasil_rr = ([float("nan")] + rr)[:len(r_peaks)]
hasil_hr = ([float("nan")] + hr)[:len(r_peaks)]

ecg_lpf = filt(ecg_pre, fir_hn("LPF", M_fir, fc=fc_lpf))[1]
show(f"Hasil Low Pass Filter ({fc_lpf:g} Hz)")
plt.plot(time_s, ecg_signal, color="blue", linewidth=0.7, alpha=0.6, label="ECG Mentah")
plt.plot(time_s, ecg_lpf, color="green", linewidth=1.0, label="LPF Output")
plt.legend()
done("08-lpf-output.png")

lpf_env = envelope(ecg_lpf)
plot_env(lpf_env, "LPF", "09-lpf-envelope.png")
biner_lpf = lpf_env[3]

t_candidates = []
in_t = False
for i in range(N + 1):
    val = biner_lpf[i] if i < N else 0
    if val and not in_t:
        in_t, start_t = True, i
    elif in_t and not val:
        in_t = False
        t_idx = max(range(start_t, i), key=ecg_lpf.__getitem__)
        t_candidates.append((t_idx, max(lpf_env[1][start_t:i])))

s_indices, hasil_peak_t, hasil_waktu_t, hasil_interval_st = [], [], [], []
snap_w = int(0.04 * fs)

for i, r in enumerate(r_peaks):
    s_idx = min(range(r, min(N, r + int(0.10 * fs))), key=ecg_signal.__getitem__)
    s_indices.append(s_idx)
    t_start = r + int(0.12 * fs)
    t_end = min(N, r_peaks[i + 1] - int(0.08 * fs) if i < len(r_peaks) - 1 else r + int(0.60 * fs))
    chosen = None
    for t_idx, energy in t_candidates:
        if t_start <= t_idx < t_end and (chosen is None or energy > chosen[1]):
            chosen = (t_idx, energy)
    if chosen is not None:
        raw_t_idx = max(
            range(max(0, chosen[0] - snap_w), min(N, chosen[0] + snap_w + 1)),
            key=ecg_signal.__getitem__
        )
        hasil_peak_t.append(ecg_signal[raw_t_idx])
        hasil_waktu_t.append(time_s[raw_t_idx])
        hasil_interval_st.append(time_s[raw_t_idx] - time_s[s_idx])
    else:
        hasil_peak_t.append(float("nan"))
        hasil_waktu_t.append(float("nan"))
        hasil_interval_st.append(float("nan"))

show("Verifikasi Deteksi Titik R, S, dan T pada Sinyal ECG")
plt.plot(time_s, ecg_signal, color="black", linewidth=0.8, label="ECG Mentah")
plt.scatter([time_s[r] for r in r_peaks], [ecg_signal[r] for r in r_peaks], color="red", marker="o", s=35, label="Peak R", zorder=3)
plt.scatter([time_s[s] for s in s_indices], [ecg_signal[s] for s in s_indices], color="blue", marker="v", s=35, label="Titik S", zorder=3)
valid = [i for i, v in enumerate(hasil_waktu_t) if math.isfinite(v)]
plt.scatter([hasil_waktu_t[i] for i in valid], [hasil_peak_t[i] for i in valid], color="green", marker="o", s=35, label="Peak T", zorder=3)
plt.legend()
done("10-rst-verification.png")

hasil_per_detak = pd.DataFrame({
    "Detak ke-": list(range(1, len(r_peaks) + 1)),
    "Waktu R (s)": [time_s[r] for r in r_peaks],
    "Peak R (ADC)": [ecg_signal[r] for r in r_peaks],
    "RR (s)": hasil_rr,
    "HR (BPM)": hasil_hr,
    "Waktu Peak T (s)": hasil_waktu_t,
    "Peak T (ADC)": hasil_peak_t,
    "S to T-peak (s)": hasil_interval_st,
})

print("\nHASIL PENGUKURAN SETIAP DETAK ECG")
print(hasil_per_detak.round(3).to_string())


def avg(v):
    vals = [x for x in v if x is not None and math.isfinite(x)]
    return sum(vals) / len(vals) if vals else float("nan")


print("\nRATA-RATA KESELURUHAN HASIL ECG")
print("-----------------------------------")
print(f"Jumlah Detak R       : {len(r_peaks)} detak")
print(f"Average RR           : {avg(hasil_rr):.3f} detik")
print(f"Average HR           : {avg(hasil_hr):.2f} BPM")
print(f"Average Peak R       : {avg([ecg_signal[r] for r in r_peaks]):.2f} ADC")
print(f"Average Peak T       : {avg(hasil_peak_t):.2f} ADC")
print(f"Average S to T-peak  : {avg(hasil_interval_st):.3f} detik")
