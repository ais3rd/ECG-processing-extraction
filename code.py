import csv
import io
import math

import streamlit as st


def compute_dft(samples, fs):
    n_samples = len(samples)
    frequencies = []
    magnitudes = []
    for k in range(n_samples // 2 + 1):
        real = 0.0
        imag = 0.0
        for n, value in enumerate(samples):
            angle = 2 * math.pi * k * n / n_samples
            real += value * math.cos(angle)
            imag -= value * math.sin(angle)
        magnitude = math.sqrt(real ** 2 + imag ** 2)
        if k == 0 or (n_samples % 2 == 0 and k == n_samples // 2):
            magnitude = magnitude / n_samples
        else:
            magnitude = magnitude / (n_samples / 2)
        frequencies.append(k * fs / n_samples)
        magnitudes.append(magnitude)
    return frequencies, magnitudes


uploaded_file = st.sidebar.file_uploader("Upload CSV", type="csv")

if uploaded_file is None:
    st.write("Upload a CSV file.")
    st.stop()

reader = csv.DictReader(io.StringIO(uploaded_file.getvalue().decode("utf-8")))
rows = list(reader)

if not rows or "time_s" not in rows[0] or "adc_centered" not in rows[0]:
    st.error("CSV must contain time_s and adc_centered columns.")
    st.stop()

time_s = [float(row["time_s"]) for row in rows]
adc_centered = [float(row["adc_centered"]) for row in rows]

page = st.sidebar.segmented_control(
    "Page",
    ["Signal", "MAV", "Filter"],
    default="Signal",
    required=True,
)

if page != "MAV":
    st.session_state["mav_plotted"] = False
    st.session_state.pop("mav_dft_input", None)
    st.session_state.pop("mav_dft_frequencies", None)
    st.session_state.pop("mav_dft_magnitudes", None)
if "mav_plotted" not in st.session_state:
    st.session_state["mav_plotted"] = False

if "mav_m_number" not in st.session_state:
    st.session_state["mav_m_number"] = 10
if "mav_direction" not in st.session_state:
    st.session_state["mav_direction"] = "forward"

signal_dft_clicked = False
mav_dft_clicked = False

if page == "Signal":
    st.sidebar.slider(
        "Time range (s)",
        min_value=min(time_s),
        max_value=max(time_s),
        value=(5.0, 15.0),
        key="signal_time_range",
        persist_state="session",
    )
    st.sidebar.number_input(
        "freq",
        value=150.0,
        key="signal_fs",
        persist_state="session",
    )
    signal_dft_clicked = st.sidebar.button("DFT")
elif page == "MAV":
    st.sidebar.number_input(
        "Order M",
        min_value=1,
        max_value=100,
        step=1,
        key="mav_m_number",
        persist_state="session",
    )
    st.sidebar.radio(
        "Direction",
        ["forward", "backward"],
        key="mav_direction",
        persist_state="session",
    )
    if st.sidebar.button("Plot"):
        st.session_state["mav_plotted"] = True
    mav_dft_clicked = st.sidebar.button(
        "DFT", disabled=not st.session_state["mav_plotted"]
    )
else:
    st.sidebar.write("Filter settings")

start, end = st.session_state.get("signal_time_range", (5.0, 15.0))
fs = st.session_state.get("signal_fs", 150.0)

visible_time = [t for t, a in zip(time_s, adc_centered) if start <= t <= end]
visible_adc = [a for t, a in zip(time_s, adc_centered) if start <= t <= end]

m = st.session_state["mav_m_number"]
direction = st.session_state["mav_direction"]
n_samples = len(visible_adc)
y1 = []
for n in range(n_samples):
    count = min(m, n + 1)
    y1.append(sum(visible_adc[n - j] for j in range(count)) / count)
if direction == "forward":
    output = y1
else:
    output = []
    for n in range(n_samples):
        count = min(m, n_samples - n)
        output.append(sum(y1[n + j] for j in range(count)) / count)

st.subheader("Signal")
chart_data = {
    "time_s": list(visible_time),
    "value": list(visible_adc),
    "Series": ["Signal"] * len(visible_time),
}
if st.session_state["mav_plotted"]:
    chart_data["time_s"] += visible_time
    chart_data["value"] += output
    chart_data["Series"] += ["MAV"] * len(visible_time)
st.vega_lite_chart(
    chart_data,
    {
        "params": [
            {
                "name": "series_pick",
                "select": {"type": "point", "fields": ["Series"]},
                "bind": "legend",
            }
        ],
        "mark": "line",
        "encoding": {
            "x": {"field": "time_s", "type": "quantitative", "title": "time_s"},
            "y": {
                "field": "value",
                "type": "quantitative",
                "title": "adc_centered",
            },
            "color": {"field": "Series", "type": "nominal", "title": "Series"},
            "opacity": {
                "condition": {"param": "series_pick", "value": 1},
                "value": 0,
            },
        },
    },
)

current_input = (uploaded_file.name, uploaded_file.size, start, end, fs)

if signal_dft_clicked:
    if n_samples < 2:
        st.session_state.pop("dft_input", None)
        st.error("Need at least 2 samples for DFT.")
    else:
        frequencies, magnitudes = compute_dft(visible_adc, fs)
        st.session_state["dft_input"] = current_input
        st.session_state["dft_frequencies"] = frequencies
        st.session_state["dft_magnitudes"] = magnitudes

if st.session_state.get("dft_input") == current_input:
    st.subheader("Signal DFT")
    st.vega_lite_chart(
        {
            "frequency_hz": st.session_state["dft_frequencies"],
            "magnitude": st.session_state["dft_magnitudes"],
        },
        {
            "mark": "bar",
            "encoding": {
                "x": {
                    "field": "frequency_hz",
                    "type": "quantitative",
                    "title": "Frequency (Hz)",
                    "axis": {"format": ".0f", "tickMinStep": 1},
                },
                "y": {
                    "field": "magnitude",
                    "type": "quantitative",
                    "title": "Magnitude (mV)",
                },
            },
        },
    )

current_input = (uploaded_file.name, uploaded_file.size, start, end, fs, m, direction)

if mav_dft_clicked:
    if n_samples < 2:
        st.session_state.pop("mav_dft_input", None)
        st.error("Need at least 2 samples for DFT.")
    else:
        frequencies, magnitudes = compute_dft(output, fs)
        st.session_state["mav_dft_input"] = current_input
        st.session_state["mav_dft_frequencies"] = frequencies
        st.session_state["mav_dft_magnitudes"] = magnitudes

if st.session_state.get("mav_dft_input") == current_input:
    st.subheader("MAV DFT")
    st.vega_lite_chart(
        {
            "frequency_hz": st.session_state["mav_dft_frequencies"],
            "magnitude": st.session_state["mav_dft_magnitudes"],
        },
        {
            "mark": "bar",
            "encoding": {
                "x": {
                    "field": "frequency_hz",
                    "type": "quantitative",
                    "title": "Frequency (Hz)",
                    "axis": {"format": ".0f", "tickMinStep": 1},
                },
                "y": {
                    "field": "magnitude",
                    "type": "quantitative",
                    "title": "Magnitude (mV)",
                },
            },
        },
    )
