"""Generate docs/phase0_overview.html (self-contained, inline SVG) from the firmware-derived config.

Run:  python tools/make_report.py
All numbers come from config/generated/*.json (via gm03radar.fwconfig) or from #defines in the firmware.
"""
from __future__ import annotations

import sys
from datetime import date
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "report"))
sys.path.insert(0, str(ROOT / "tools" / "fw_extract"))

from svgkit import (BLUE, DARK, GREEN, GREY, ORANGE, PURPLE, RED, SERIES, Axes, Svg, fmt)  # noqa: E402
from c_parser import CContext  # noqa: E402
from gm03radar.fwconfig import (SPEED_OF_LIGHT, load_antenna_layout, load_chirp_sequences,  # noqa: E402
                                load_modulation_groups)

FW_ROOT = Path(r"C:\Users\dehc5899\Documents\Z_Drive\03_Gamma_Personal\GM03\Source")
CS = load_chirp_sequences()
GROUPS = load_modulation_groups()
ANT = load_antenna_layout()
CS1A = CS["1A"]
LAM = CS1A.wavelength_m                      # metres, at mean centre frequency of CS1A
HALF = LAM / 2.0
MM = 1e3


# ====================================================================================== figures

def fig_pipeline() -> str:
    s = Svg(900, 150, "Simulation pipeline")
    boxes = [("Scene", "targets: range,\nvelocity, angle, RCS", GREY), ("Waveform", "chirp sequence\ntiming (Phase 1)", BLUE),
             ("Front end", "beat signal, noise,\nADC (Phase 2)", BLUE), ("SPU model", "window + range FFT +\nDoppler FFT (Phase 3)", ORANGE),
             ("RSP software", "peak detect, angle,\nmatching (Phases 4-6)", GREEN)]
    w, gap, x = 150, 37, 10
    for i, (t, sub, col) in enumerate(boxes):
        s.rect(x, 35, w, 80, fill="white", stroke=col, sw=2.5, rx=8)
        s.text(x + w / 2, 62, t, 15, weight="bold", fill=col)
        for j, line in enumerate(sub.split("\n")):
            s.text(x + w / 2, 84 + j * 15, line, 11.5, fill="#334155")
        if i < len(boxes) - 1:
            s.line(x + w + 3, 75, x + w + gap - 3, 75, DARK, 2, marker="arr")
        x += w + gap
    s.text(450, 18, "Phase 0 (done) supplies every parameter in these boxes from the firmware C sources", 12, fill="#475569", italic=True)
    return s.render()


def fig_antenna() -> str:
    """Rx and Tx element positions: Y (azimuth) horizontal, Z (elevation) vertical, millimetres."""
    sc = 31.0                                   # px per mm (Y)
    scz = 20.0                                  # px per mm (Z)
    ox, W = 120, 700
    y_lo = -3.5                                 # mm shown to the left of the origin
    s = Svg(W + 60, 640, "Antenna element positions")
    px = lambda y_mm: ox + (y_mm - y_lo) * sc - 0 + 0  # noqa: E731

    def panel(top, name, color, ys, zs, labels, note):
        z_px = lambda z_mm: top + 75 - z_mm * scz  # noqa: E731  (Z=0 row at top+75)
        s.rect(40, top - 10, W - 10, 235, fill="#f8fafc", stroke="#e2e8f0", rx=8)
        s.text(55, top + 10, name, 15, anchor="start", weight="bold", fill=color)
        s.text(W - 25, top + 10, note, 11, anchor="end", fill="#64748b", italic=True)
        # axes through the origin (Y=0, Z=0)
        s.line(px(y_lo + 0.6), z_px(0), px(14.2), z_px(0), "#475569", 1.2, marker="arr")
        s.line(px(0), z_px(-6.6), px(0), z_px(3.2), "#475569", 1.2, marker="arr")
        s.text(px(14.2) + 4, z_px(0) + 4, "+Y", 12, anchor="start", weight="bold", fill="#475569")
        s.text(px(0) + 8, z_px(3.2) + 4, "+Z", 12, anchor="start", weight="bold", fill="#475569")
        s.circle(px(0), z_px(0), 4.5, fill="white", stroke=DARK, sw=2)
        s.text(px(0) - 8, z_px(0) - 8, "O", 13, anchor="end", weight="bold")
        # elements
        for y, z, lab in zip(ys, zs, labels):
            s.circle(px(y * MM), z_px(z * MM), 11, fill=color)
            s.text(px(y * MM), z_px(z * MM) + 4, lab[0], 11, fill="white", weight="bold")
            if z != 0:
                s.text(px(y * MM) + 17, z_px(z * MM) + 4, f"Y = {fmt(y * MM)} mm, Z = {fmt(z * MM)} mm", 11, anchor="start", fill="#334155")
            else:
                s.text(px(y * MM), z_px(z * MM) + 28, f"{fmt(y * MM)} mm", 11, fill="#334155")
            s.line(px(y * MM), z_px(z * MM) - 11, px(y * MM), z_px(0), color, 1, dash="2 3", opacity=0.6) if z != 0 else None
        # spacing dimensions between neighbours (top)
        for a, b in zip(ys[:-1], ys[1:]):
            s.dim_h(px(a * MM), px(b * MM), z_px(0) - 46, f"{fmt((b - a) * MM)} mm", 11, "#0f766e")
        # elevation dimension
        zmin = min(zs)
        if zmin != 0:
            s.dim_v(px(-1.1), z_px(0), z_px(zmin * MM), f"{fmt(abs(zmin) * MM)} mm", 11, "#b45309")
        # lambda/2 ruler
        ry = top + 200
        s.line(px(0), ry, px(14), ry, "#64748b", 1)
        k = 0
        while k * HALF * MM <= 14.0:
            x = px(k * HALF * MM)
            s.line(x, ry - 4, x, ry + 4, "#64748b", 1)
            if k % 2 == 0:
                s.text(x, ry + 17, str(k), 10.5, fill="#64748b")
            k += 1
        s.text(px(14) + 6, ry + 4, "x lambda/2", 10.5, anchor="start", fill="#64748b")

    rx_lab = [("R1",), ("R2",), ("R3",), ("R4",)]
    tx_lab = [("T1",), ("T2",), ("T3",)]
    panel(25, "Rx array (4 elements)", BLUE, ANT.rx_y_m[:4], ANT.rx_z_m[:4], rx_lab,
          "R1..R4 = first..fourth Rx 'from PCB centre'")
    panel(300, "Tx array (3 elements)", ORANGE, ANT.tx_y_m[:3], ANT.tx_z_m[:3], tx_lab,
          "T1..T3 = first..third Tx 'from PCB centre'")
    s.text(W / 2 + 25, 575, f"lambda/2 = {HALF * MM:.3f} mm  (lambda = {LAM * MM:.3f} mm at {sum(CS1A.valid_center_frequencies_hz) / len(CS1A.valid_center_frequencies_hz) / 1e9:.3f} GHz)",
           12, fill="#334155")
    s.text(W / 2 + 25, 597, "Each array is given relative to its own first element (Y = 0). Dots mark phase centres, not the physical patch size.",
           11.5, fill="#64748b", italic=True)
    s.text(W / 2 + 25, 617, "The Tx-to-Rx offset and the PCB outline are not part of the firmware data, so they are not drawn.",
           11.5, fill="#64748b", italic=True)
    return s.render()


def virtual_positions(cs, ant):
    """Azimuth virtual-array positions (mm, shifted to start at 0) and elevation positions for one CS.
    MIMO (Tx toggled chirp-wise): virtual = Rx + Tx for each active pair.  Otherwise the Tx is fixed: Rx only."""
    rx = [i for i in cs.rx_indices]
    tx = [i for i in cs.tx_indices]
    mimo = cs.tx_antenna_mode == "TOGGLE_CHIRP_WISE" and len(tx) > 1
    if mimo:
        az = [ant.rx_y_m[r] + ant.tx_y_m[t] for t in tx for r in rx]
        el = [ant.rx_z_m[r] + ant.tx_z_m[t] for t in tx for r in rx]
    else:
        az = [ant.rx_y_m[r] for r in rx]
        el = [ant.rx_z_m[r] for r in rx]
    m = min(az)
    return [(a - m) for a in az], el, mimo


def fig_virtual() -> str:
    rows = [("1A", "CS 1A: Rx 2,3,4 / Tx 2 only"), ("5A", "CS 5A: Rx 1-4 / Tx 2 only"),
            ("3A", "CS 3A: Rx 1-4 / Tx 3 only"), ("4A", "CS 4A: Rx 1-4 / Tx 1,2 toggled = MIMO")]
    s = Svg(860, 60 + 62 * len(rows) + 120, "Virtual antenna arrays")
    left, width = 250, 470
    xmax = 11.0                                    # in units of lambda/2
    xp = lambda v: left + v / xmax * width         # noqa: E731
    s.text(left + width / 2, 22, "Azimuth virtual array  (position in units of lambda/2, first element = 0)", 13, weight="bold")
    y = 60
    for name, label in rows:
        cs = CS[name]
        az, el, mimo = virtual_positions(cs, ANT)
        pos = [a / HALF for a in az]
        s.text(15, y + 4, label, 12, anchor="start", fill="#0f172a")
        s.line(xp(0), y, xp(xmax), y, "#cbd5e1", 1.2)
        for k in range(0, int(xmax) + 1):
            s.line(xp(k), y - 3, xp(k), y + 3, "#94a3b8", 1)
            if name == rows[-1][0]:
                s.text(xp(k), y + 18, str(k), 10.5, fill="#64748b")
        seen: dict[int, int] = {}
        for p in pos:
            key = round(p * 10)
            seen[key] = seen.get(key, 0) + 1
            s.circle(xp(p), y - 9 * (seen[key] - 1), 8, fill=ORANGE if mimo else BLUE)
        uniq = sorted({round(p, 1) for p in pos})
        s.text(left + width + 8, y + 4, f"{len(pos)} signals, {len(uniq)} distinct", 10.5, anchor="start", fill="#475569")
        y += 62
    s.text(left + width / 2, y - 14, "position  x lambda/2", 11.5, fill="#334155")
    s.text(430, y + 14, "Stacked dots = two Tx/Rx pairs that land on the same virtual position (redundant)", 11.5, fill="#64748b", italic=True)
    # elevation
    cs = CS["4A"]
    az, el, mimo = virtual_positions(cs, ANT)
    uz = sorted({round(e * MM, 3) for e in el})
    s.text(430, y + 44, "Elevation virtual array, CS 4A  (Z = Rx_z + Tx_z)", 13, weight="bold")
    zbase = y + 70
    for i, z in enumerate(uz):
        x = 430 + (i - 1) * 110
        s.circle(x, zbase, 9, fill=PURPLE)
        s.text(x, zbase + 26, f"{fmt(z)} mm", 11, fill="#334155")
    step = (uz[1] - uz[0]) / 1e3
    s.text(430, zbase + 50, f"{len(uz)} distinct Z positions, spacing {step * MM:.1f} mm = {step / LAM:.2f} lambda "
           "(firmware doc: 'positions 0,1,2 times 1.31 lambda')", 11.5, fill="#64748b", italic=True)
    s.h = zbase + 62
    return s.render()


def fig_chirp() -> str:
    c = CS1A
    s = Svg(860, 390, "FMCW chirp of CS1A")
    T = c.sampling_window_s * 1e6
    B = c.sampled_bandwidth_hz / 1e6
    ax = Axes(s, 80, 40, 640, 250, (0, T * 1.08), (-B * 0.7, B * 0.7), "time inside the sampling window  [us]",
              "frequency relative to centre  [MHz]", title="CS 1A: frequency sweep while the ADC is sampling")
    ax.polyline([(0, -B / 2), (T, B / 2)], BLUE, 3)
    for k in range(0, c.n_samples + 1, 16):                       # ADC sample ticks (every 16th)
        t = k * c.sample_period_ns * 1e-3
        s.line(ax.px(t), ax.py(0) - 5, ax.px(t), ax.py(0) + 5, GREY, 1)
    ax.hline(0, GREY, "2 4")
    ax.hline(B / 2, GREY, "2 4")
    ax.hline(-B / 2, GREY, "2 4")
    s.dim_v(ax.px(T) + 36, ax.py(-B / 2), ax.py(B / 2), "", 11, RED)
    s.text(ax.px(T) + 44, ax.py(0) + 4, f"B = {B:.1f} MHz", 12, anchor="start", fill=RED, weight="bold")
    s.dim_h(ax.px(0), ax.px(T), ax.py(-B / 2) - 14, f"{c.n_samples} samples x {c.sample_period_ns} ns = {T:.1f} us", 12, GREEN)
    s.text(ax.px(T * 0.28), ax.py(B * 0.22), f"slope S = {c.chirp_steepness_hz_per_us / 1e6:.3f} MHz/us", 12.5,
           fill=BLUE, weight="bold", rotate=-24)
    s.text(430, 372, "Grey ticks on the centre line = every 16th ADC sample (50 ns spacing, fs = 20 MHz).", 11.5, fill="#64748b", italic=True)
    return s.render()


def fig_time_budget() -> str:
    c = CS1A
    s = Svg(860, 250, "Chirp time budget")
    left, width = 40, 780
    full_us = 1e6 * (10e-3 / c.n_chirps)               # acquisition time / chirps
    xs = lambda us: left + us / full_us * width         # noqa: E731
    segs = [("sampling", c.n_samples * c.sample_period_ns / 1e3, BLUE), ("settle", c.settle_time_ns / 1e3, ORANGE),
            ("dwell", c.dwell_time_ns / 1e3, PURPLE), ("jump-back", c.jump_back_time_ns / 1e3, GREEN),
            ("reset", c.reset_time_ns / 1e3, RED)]
    x = 0.0
    s.text(left, 24, f"One chirp of CS 1A: firmware timing fields vs. 10 ms slot budget / {c.n_chirps} chirps ({full_us:.2f} us)", 13, anchor="start", weight="bold")
    for name, d, col in segs:
        s.rect(xs(x), 45, xs(x + d) - xs(x), 38, fill=col, stroke="white", sw=1)
        x += d
    total = x
    x = 0.0
    small_row = 0
    for i, (name, d, col) in enumerate(segs):
        cx = (xs(x) + xs(x + d)) / 2
        if d > 3:
            s.text(cx, 69, f"{name} {d:.2f}", 12, fill="white", weight="bold")
        else:
            # first two labels sit to the left of their leader line, the third to the right (no crossings)
            ly, anc, dx = [(100, "end", -4), (117, "end", -4), (100, "start", 5)][small_row]
            s.line(cx, 83, cx, ly - 4, col, 1)
            s.text(cx + dx, ly, f"{name} {d:.3f} us", 11, anchor=anc, fill=col, weight="bold")
            small_row += 1
        x += d
    s.rect(xs(total), 45, xs(full_us) - xs(total), 38, fill="url(#hatch)", stroke=GREY, sw=1)
    s.text((xs(total) + xs(full_us)) / 2, 69, f"? {full_us - total:.2f}", 12, fill="#334155", weight="bold")
    s.dim_h(xs(0), xs(total), 165, f"sum of firmware timing fields = {total:.3f} us", 12, BLUE)
    s.dim_h(xs(0), xs(full_us), 198, f"10 ms slot budget / 256 chirps = {full_us:.3f} us  (only valid if the whole slot were used)", 12, "#334155")
    s.text(430, 232, "The order of the non-sampling parts is NOT confirmed yet (Phase 1), and the hatched part is unexplained.", 11.5, fill="#b45309", italic=True)
    return s.render()


def fig_beat_vs_range() -> str:
    s = Svg(860, 380, "Beat frequency vs range")
    ax = Axes(s, 80, 40, 700, 290, (0, 200), (0, 11), "target range  [m]", "beat frequency  [MHz]",
              title="Beat frequency  f_b = 2 S R / c   (end of each line = last range bin the firmware outputs)")
    for i, name in enumerate(["1A", "2", "3A", "4A"]):
        c = CS[name]
        r_max = c.max_output_range_m
        f = lambda r, c=c: 2 * c.slope_hz_per_s * r / SPEED_OF_LIGHT / 1e6  # noqa: E731
        col = SERIES[i]
        ax.polyline([(0, 0), (r_max, f(r_max))], col, 2.6)
        s.circle(ax.px(r_max), ax.py(f(r_max)), 5, fill=col)
        ly = ax.t + 62 + i * 20
        s.line(ax.l + 440, ly - 4, ax.l + 466, ly - 4, col, 3)
        s.text(ax.l + 474, ly, f"CS {name}: ends at {r_max:.0f} m = {f(r_max):.2f} MHz", 12, anchor="start", fill=col, weight="bold")
    ax.hline(CS1A.sample_rate_hz / 2e6, RED, "5 4", "fs/2 = 10 MHz (Nyquist, if the ADC samples real values)")
    ax.hline(CS1A.rx_highpass_corner_khz / 1e3, GREY, "2 3", "Rx high-pass corner 0.2 MHz")
    return s.render()


def fig_res_vs_range() -> str:
    s = Svg(860, 425, "Range resolution vs maximum range")
    ax = Axes(s, 80, 40, 700, 300, (3, 400), (0.1, 4), "maximum output range  [m]  (log)", "range resolution  [m]  (log)",
              xlog=True, ylog=True, xticks=[3, 10, 30, 100, 300], yticks=[0.1, 0.2, 0.5, 1, 2, 4],
              title="Every sweeping chirp sequence: fine resolution means short range")
    groups = {"1/5 A-C": ["1A", "1B", "1C", "5A", "5B", "5C"], "2": ["2"], "3 A-C": ["3A", "3B", "3C"], "4 A/B": ["4A", "4B"]}
    for i, (gname, names) in enumerate(groups.items()):
        pts = [(CS[n].max_output_range_m, CS[n].range_resolution_m) for n in names]
        col = SERIES[i]
        for x, y in pts:
            s.circle(ax.px(x), ax.py(y), 6, fill=col)
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        s.text(ax.px(cx), ax.py(cy) - 14, f"CS {gname}", 12, fill=col, weight="bold")
    s.text(430, 410, "CS 6 (fixed frequency) and the LBT sequences have no range sweep and are not shown.", 11.5, fill="#64748b", italic=True)
    return s.render()


def fig_cube() -> str:
    c = CS1A
    nrx = len(c.rx_indices)
    s = Svg(900, 235, "Data cube")
    bw, xs0, gap = 170, 10, 62
    def block(i, title, dims, sub, col):
        x = xs0 + i * (bw + gap)
        s.rect(x + 8, 42, bw, 100, fill="none", stroke=col, sw=1, rx=8, opacity=0.4)
        s.rect(x, 50, bw, 100, fill="white", stroke=col, sw=2.5, rx=8)
        s.text(x + bw / 2, 82, title, 14, weight="bold", fill=col)
        s.text(x + bw / 2, 106, dims, 13, fill=DARK, weight="bold")
        s.text(x + bw / 2, 128, sub, 10.5, fill="#475569")
    block(0, "ADC data", f"{nrx} x {c.n_chirps} x {c.n_samples}", "Rx x chirp x sample", BLUE)
    block(1, "after range FFT", f"{nrx} x {c.n_chirps} x {c.n_range_fft_out_bins}", "Rx x chirp x range bin", ORANGE)
    block(2, "RV image", f"{nrx} x {c.n_range_fft_out_bins} x {c.n_velocity_fft_v_bins}", "Rx x range x velocity", GREEN)
    block(3, "RV image power", "log2, Q7.9, 16 bit", f"scale {c.rv_image_scaling:.0f} = 2^23", RED)
    labels = [("window +", "range FFT"), ("window +", "Doppler FFT"), ("convert to", "log2 power")]
    for i, (l1, l2) in enumerate(labels):
        x0 = xs0 + i * (bw + gap) + bw + 4
        s.line(x0, 120, x0 + gap - 8, 120, DARK, 2, marker="arr")
        s.text(x0 + (gap - 8) / 2, 100, l1, 10.5, fill="#334155")
        s.text(x0 + (gap - 8) / 2, 112, l2, 10.5, fill="#334155")
    s.text(450, 185, "Dimensions for CS 1A. Rx 2,3,4 are active, so the cube has 3 channels. The firmware software only ever sees the RV image,", 11.5, fill="#64748b", italic=True)
    s.text(450, 203, "not the ADC data, because both FFTs run in the SPU hardware accelerator (not in the C sources).", 11.5, fill="#64748b", italic=True)
    return s.render()


def acquisition_times() -> dict[str, float]:
    ctx = CContext()
    p = FW_ROOT / "RadarDataAcquisition" / "Common" / "Rda_Modulations" / "Rda_ModulationGroups.c"
    ctx.load(p)
    ms = lambda n: ctx.evaluate(n) / 1e6  # noqa: E731
    t1 = ms("RDA_MODULATION_GROUPS_ACQUISITION_TIME_CS1_CS3_CS4_CS5_NS_U32")
    return {"1": t1, "3": t1, "4": t1, "5": t1, "2": ms("RDA_MODULATION_GROUPS_ACQUISITION_TIME_CS2_NS_U32"),
            "6": ms("RDA_MODULATION_GROUPS_ACQUISITION_TIME_CS6_NS_U32")}


def fig_timeline() -> str:
    acq = acquisition_times()
    s = Svg(900, 40 + 4 * 160 + 70, "Measurement cycles")
    left, width, tmax = 130, 720, 17.0
    xs = lambda ms: left + ms / tmax * width        # noqa: E731
    y = 20
    colors = {"1": BLUE, "2": ORANGE, "3": GREEN, "4": PURPLE, "5": BLUE, "6": RED}
    for gname, g in GROUPS.items():
        s.text(15, y + 14, f"Group {gname}", 14, anchor="start", weight="bold")
        s.text(105, y + 14, "cycle:  " + "  ->  ".join(g.cycle(0)), 12, anchor="start", fill="#475569")
        for slot_i, slot in enumerate(("1", "2")):
            row_y = y + 26 + slot_i * 52
            s.text(left - 8, row_y + 22, f"slot {slot}", 11.5, anchor="end", fill="#475569")
            s.rect(left, row_y, width, 34, fill="#f8fafc", stroke="#e2e8f0")
            for p in range(g.n_positions):
                cs_name = g.sequences[0][p]
                sl, off = g.start[0][p]
                if cs_name is None or sl != slot:
                    continue
                key = cs_name[0] if cs_name[0].isdigit() else None
                start = off / 1e6
                if key is None:                       # listen-before-talk: duration not extracted
                    s.rect(xs(start), row_y + 4, xs(start + 0.5) - xs(start), 26, fill="url(#hatch)", stroke=GREY)
                    s.text(xs(start) + 2, row_y + 46, cs_name, 10.5, anchor="start", fill="#64748b")
                    continue
                dur = acq[key]
                col = colors[key]
                s.rect(xs(start), row_y + 4, xs(start + dur) - xs(start), 26, fill=col, stroke="white", rx=3, opacity=0.9)
                s.text((xs(start) + xs(start + dur)) / 2, row_y + 22, f"CS {cs_name}", 12, fill="white", weight="bold")
        # time axis
        ay = y + 26 + 2 * 52 - 2
        for t in range(0, int(tmax) + 1, 2):
            s.line(xs(t), ay, xs(t), ay + 5, "#94a3b8", 1)
            s.text(xs(t), ay + 17, str(t), 10.5, fill="#64748b")
        s.text(left + width + 4, ay + 17, "ms", 10.5, anchor="start", fill="#64748b")
        y += 160
    s.text(450, y + 8, "Bar start = start offset inside the acquisition slot (preparation time included). Bar length = reserved acquisition budget constant in the firmware (10 / 1.8 / 2.5 ms).", 11, fill="#64748b", italic=True)
    s.text(450, y + 24, "CS 4 only measures 84 chirps, so its real bar is shorter than the 10 ms budget (this is why it seems to overlap CS 6 in group 3).", 11, fill="#64748b", italic=True)
    s.text(450, y + 40, "Hatched = listen-before-talk: duration not extracted yet. Diversity 0 shown; 1B/1C replace 1A in later cycles.", 11, fill="#64748b", italic=True)
    return s.render()


# ====================================================================================== tables

def antenna_matrix() -> str:
    head = "".join(f"<th class='rx'>Rx{i + 1}</th>" for i in range(4)) + "".join(f"<th class='tx'>Tx{i + 1}</th>" for i in range(3))
    rows = []
    for name, c in CS.items():
        cells = "".join(f"<td class='{'on rx' if e else 'off'}'>{'&#9679;' if e else ''}</td>" for e in c.rx_enabled)
        cells += "".join(f"<td class='{'on tx' if e else 'off'}'>{'&#9679;' if e else ''}</td>" for e in c.tx_enabled)
        mode = c.tx_antenna_mode.replace("_", " ").lower()
        rows.append(f"<tr><th>CS {name}</th>{cells}<td class='l'>{mode}</td></tr>")
    return f"<table class='m'><tr><th></th>{head}<th>Tx mode</th></tr>{''.join(rows)}</table>"


def dims_table() -> str:
    rows = []
    for name, c in CS.items():
        nrx = len(c.rx_indices)
        sweep = c.slope_hz_per_s != 0
        rows.append(
            f"<tr><th>CS {name}</th><td>{nrx}</td><td>{c.sample_rate_hz / 1e6:g}</td><td>{c.n_samples}</td><td>{c.n_chirps}</td>"
            f"<td>{c.n_range_fft_out_bins}</td><td>{c.n_velocity_fft_v_bins}</td>"
            f"<td>{c.chirp_steepness_hz_per_us / 1e6:.3f}</td><td>{c.sampled_bandwidth_hz / 1e6:.1f}</td>"
            f"<td>{'%.3f' % c.range_resolution_m if sweep else '-'}</td>"
            f"<td>{'%.1f' % c.max_output_range_m if sweep and c.n_chirps > 5 else '-'}</td>"
            f"<td class='l nw'>{' / '.join('%.3f' % (f / 1e9) for f in c.valid_center_frequencies_hz)}</td>"
            f"<td class='l'>{c.range_window.title()}/{c.velocity_window.title()}</td></tr>")
    head = ("<tr><th>Sequence</th><th>Rx</th><th>fs MHz</th><th>samples</th><th>chirps</th><th>range bins</th><th>velocity bins</th>"
            "<th>slope MHz/us</th><th>B MHz</th><th>dR m</th><th>R max m</th><th>centre freq GHz</th><th>window R/V</th></tr>")
    return f"<table class='d'>{head}{''.join(rows)}</table>"


def velocity_table() -> str:
    c = CS1A
    rows = []
    for label, tc in (("sum of timing fields (hypothesis A)", c.timing_fields_sum_ns * 1e-9),
                      ("slot budget 10 ms / 256 chirps (hypothesis B, less likely)", 10e-3 / c.n_chirps)):
        vmax = LAM / (4 * tc)
        vres = LAM / (2 * c.n_chirps * tc)
        rows.append(f"<tr><th class='l'>{label}</th><td>{tc * 1e6:.3f}</td><td>{vmax:.1f}</td><td>{vres:.3f}</td></tr>")
    return ("<table class='d'><tr><th>Chirp repetition time T_c</th><th>T_c [us]</th><th>v_max = lambda/(4 T_c) [m/s]</th>"
            f"<th>dv = lambda/(2 N T_c) [m/s]</th></tr>{''.join(rows)}</table>")


def source_table() -> str:
    rows = "".join(f"<tr><th>CS {n}</th><td class='l mono'>{escape(c.source)}</td></tr>" for n, c in CS.items())
    g = "".join(f"<tr><th>Group {n}</th><td class='l mono'>{escape(x.source)}</td></tr>" for n, x in GROUPS.items())
    return f"<table class='d'><tr><th>Item</th><th>Firmware source (relative to Source/)</th></tr>{rows}{g}<tr><th>Antenna layout</th><td class='l mono'>{escape(ANT.source)}</td></tr></table>"


# ====================================================================================== page

CSS = """
:root{--bg:#f8fafc;--card:#fff;--ink:#0f172a;--muted:#475569;--line:#e2e8f0;--blue:#2563eb;--orange:#ea580c}
*{box-sizing:border-box}
body{margin:0;font:16px/1.55 "Segoe UI",Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg)}
header{background:linear-gradient(135deg,#0f172a,#1e3a8a);color:#fff;padding:36px 28px}
header h1{margin:0 0 6px;font-size:30px} header p{margin:0;opacity:.85;max-width:900px}
.wrap{display:flex;gap:28px;max-width:1280px;margin:0 auto;padding:24px 20px}
nav{position:sticky;top:16px;align-self:flex-start;min-width:210px;font-size:14px}
nav a{display:block;padding:5px 10px;color:var(--muted);text-decoration:none;border-left:3px solid var(--line)}
nav a:hover{color:var(--blue);border-color:var(--blue)}
main{flex:1;min-width:0}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:22px 26px;margin-bottom:22px}
h2{margin:0 0 4px;font-size:22px} h2 .n{color:var(--blue);margin-right:6px}
h3{margin:20px 0 6px;font-size:17px}
.lead{color:var(--muted);margin:0 0 14px}
.how{background:#eff6ff;border-left:4px solid var(--blue);padding:10px 14px;border-radius:6px;margin:12px 0;font-size:15px}
.warn{background:#fff7ed;border-left:4px solid var(--orange);padding:10px 14px;border-radius:6px;margin:12px 0;font-size:15px}
svg{width:100%;height:auto;display:block;margin:10px 0}
table{border-collapse:collapse;margin:10px 0;font-size:14px;width:100%}
th,td{border:1px solid var(--line);padding:5px 9px;text-align:center}
th{background:#f1f5f9} td.l,th.l{text-align:left} .mono{font-family:Consolas,monospace;font-size:12.5px}
table.m td.on{color:#fff;font-size:15px} td.on.rx{background:#2563eb} td.on.tx{background:#ea580c} td.off{background:#f8fafc}
td.l.nw{white-space:nowrap;font-size:12.5px}
th.rx{color:#2563eb} th.tx{color:#ea580c}
code{background:#f1f5f9;padding:1px 6px;border-radius:4px;font-size:.92em}
.eq{font-family:Cambria,"Times New Roman",serif;font-size:17px;background:#f8fafc;border:1px solid var(--line);padding:8px 14px;border-radius:6px;margin:8px 0}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:900px){.wrap{flex-direction:column}nav{position:static}.grid2{grid-template-columns:1fr}}
"""


def build() -> str:
    c = CS1A
    f_mean = sum(c.valid_center_frequencies_hz) / len(c.valid_center_frequencies_hz)
    sections = []

    def sec(id_, num, title, lead, body):
        sections.append(f"<section id='{id_}'><h2><span class='n'>{num}</span>{title}</h2><p class='lead'>{lead}</p>{body}</section>")

    sec("overview", 1, "What this project does",
        "A Python simulation of the GM03 radar signal chain, parameterised directly from the firmware sources.",
        f"""{fig_pipeline()}
<div class='how'><b>Idea.</b> There is no recorded radar data, so we generate synthetic raw ADC data from known targets
(range, velocity, angle) using exactly the firmware's chirp, sample and antenna settings, and then run the same processing
steps as the firmware. Phase 0 (this document) extracted those settings from the C sources.</div>
<table class='d'><tr><th>Phase</th><th>Content</th><th>Status</th></tr>
<tr><td>0</td><td class='l'>Parameter extraction, typed config, tests</td><td>done</td></tr>
<tr><td>1</td><td class='l'>Waveform and timing model, active modulation group</td><td>next</td></tr>
<tr><td>2</td><td class='l'>Scene and front end: synthetic ADC cube</td><td>planned</td></tr>
<tr><td>3</td><td class='l'>SPU model: window, range FFT, Doppler FFT, RV image</td><td>planned</td></tr>
<tr><td>4-6</td><td class='l'>Detection, angle of arrival, matching</td><td>planned</td></tr></table>""")

    sec("antenna", 2, "Antenna layout and reference origin",
        "Where the 4 receive and 3 transmit elements sit, in millimetres and in half-wavelengths.",
        f"""{fig_antenna()}
<div class='how'><b>How to read it.</b> The horizontal axis <b>Y</b> is the azimuth direction (angle left/right), the vertical axis <b>Z</b> is elevation.
<b>O</b> is the reference origin: <code>Y = 0</code> at the first element of each array and <code>Z = 0</code> on the row where elements 2 to 4 sit.
The first element is <b>5.1 mm lower</b> than the others, which is what gives the elevation measurement.
The grey ruler below each array counts half-wavelengths: the Rx elements fall on <b>0, 2, 5, 6</b> and the Tx elements on <b>0, 2, 4</b>.</div>
<table class='d'><tr><th></th><th>element 1</th><th>element 2</th><th>element 3</th><th>element 4</th></tr>
<tr><th>Rx Y [mm]</th>{''.join(f'<td>{y * MM:.1f}</td>' for y in ANT.rx_y_m[:4])}</tr>
<tr><th>Rx Z [mm]</th>{''.join(f'<td>{z * MM:.1f}</td>' for z in ANT.rx_z_m[:4])}</tr>
<tr><th>Rx Y [x lambda/2]</th>{''.join(f'<td>{y / HALF:.2f}</td>' for y in ANT.rx_y_m[:4])}</tr>
<tr><th>Tx Y [mm]</th>{''.join(f'<td>{y * MM:.1f}</td>' for y in ANT.tx_y_m[:3])}<td>-</td></tr>
<tr><th>Tx Z [mm]</th>{''.join(f'<td>{z * MM:.1f}</td>' for z in ANT.tx_z_m[:3])}<td>-</td></tr>
<tr><th>Tx Y [x lambda/2]</th>{''.join(f'<td>{y / HALF:.2f}</td>' for y in ANT.tx_y_m[:3])}<td>-</td></tr></table>
<div class='warn'><b>Caveats.</b> These are the firmware <i>default</i> values (stored as 16-bit integers, 2 micrometres per step); a real sensor's
calibration may differ slightly. Which direction is +Y on the physical board and how the sensor is mounted (left or right corner) is not part
of these tables: the firmware flips the sign of the angle depending on the mounting position, so the drawing direction is a convention.</div>""")

    sec("usage", 3, "Which antennas each chirp sequence uses",
        "Each of the 15 chirp sequences switches a different set of Rx and Tx elements on.",
        f"""{antenna_matrix()}
<div class='how'>Filled dot = element enabled in that chirp sequence. <b>Toggle chirp wise</b> means the Tx elements take turns from chirp to chirp
(time-division MIMO); <b>all on</b> means every enabled Tx transmits together.</div>""")

    sec("virtual", 4, "Virtual antenna arrays",
        "Combining Tx and Rx positions gives the effective array the angle estimator works on.",
        f"""{fig_virtual()}
<div class='how'>With one fixed Tx the array is just the Rx positions. With <b>MIMO</b> (CS 4) every Tx/Rx pair acts like one element at
<code>Rx position + Tx position</code>: 8 signals land on 7 distinct spots (0, 2, 4, 5, 6, 7, 8 x lambda/2), which matches the layout
documented in the firmware (<code>RSP_AOA_SEPARATION_LAYOUT_AZIMUTH_CS4_MIMO</code>). The elevation array uses the 5.1 mm height offset and gives
3 positions spaced about 1.3 lambda. This is a consistency check against the firmware documentation, not yet a simulation result.</div>""")

    sec("chirp", 5, "The chirp: sweep, samples and timing",
        "What one FMCW chirp of sequence 1A looks like, from the firmware numbers.",
        f"""{fig_chirp()}
<div class='how'>The radar sweeps its frequency linearly (the <b>slope</b>), and the ADC takes <b>512 samples, one every 50 ns</b> during the sweep.
Sweeping 9.785 MHz every microsecond for 25.6 us covers <b>B = 250.5 MHz</b>, which sets the range resolution
<code>dR = c / (2B) = 0.598 m</code>.</div>
<div class='eq'>S = {c.slope_hz_per_s / 1e12:.3f} &times; 10<sup>12</sup> Hz/s &nbsp; B = S &middot; T<sub>sample</sub> = {c.sampled_bandwidth_hz / 1e6:.1f} MHz
&nbsp; dR = c / 2B = {c.range_resolution_m:.3f} m &nbsp; &lambda; = {LAM * MM:.3f} mm @ {f_mean / 1e9:.3f} GHz</div>
{fig_time_budget()}
<div class='warn'><b>Open question for Phase 1.</b> The velocity limits depend on the chirp repetition time T<sub>c</sub>, and two readings of the firmware disagree:
{velocity_table()}
<b>A</b> uses the firmware's own timing fields and fits inside the slot (256 x 32.95 us = 8.4 ms). <b>B</b> divides the slot budget by 256, but
CS 4 (only 84 chirps) is given the same 10 ms budget, so 10 ms looks like a reserved slot rather than 256 chirps exactly. We lean to A, but will confirm it in
Phase 1 by finding where the firmware programs the chirp period, before simulating any moving target.</div>""")

    sec("range", 6, "Range: beat frequency, resolution and maximum range",
        "How a target's distance turns into a beat frequency, and how far each sequence can see.",
        f"""{fig_beat_vs_range()}
<div class='how'>A target at range R returns the chirp delayed by <code>2R/c</code>. Mixed with the transmitted chirp this produces a tone at
<code>f<sub>b</sub> = 2 S R / c</code>. The range FFT turns that tone into a bin. Steeper slopes (CS 2) give a large beat frequency for little range, so they
cover only short distances but with fine resolution. The firmware outputs <b>152 range bins</b> for CS 1A, which lines up with 91 m.</div>
{fig_res_vs_range()}""")

    sec("cube", 7, "Data dimensions through the chain",
        "Size of the data at each stage for CS 1A, and the full table for all sequences.",
        f"""{fig_cube()}
<div class='how'>Per frame, CS 1A collects <b>3 &times; 256 &times; 512 = 393,216 ADC samples</b>. The range FFT keeps 152 of the available bins, and the
Doppler FFT turns the 256 chirps into 256 velocity bins. The result per receive channel is a 152 &times; 256 range-velocity map.</div>
{dims_table()}""")

    sec("cycle", 8, "Measurement cycle: which sequences run when",
        "The four firmware modulation groups, as a schedule.",
        f"""{fig_timeline()}
<div class='warn'>All four groups are extracted from the firmware. <b>Which one the GM03 uses at run time is still open</b> (Phase 1). Group 1 is the simplest:
sequence 1A (long range), then 2 (short range), plus a listen-before-talk check.</div>""")

    sec("open", 9, "Open questions and traceability",
        "Things not yet confirmed, and where every number comes from.",
        f"""<ul>
<li><b>Chirp repetition time</b> (section 5): two candidate values (32.95 us likely, 39.06 us less likely), affects velocity range and resolution.</li>
<li><b>Active modulation group</b> on the GM03 at run time.</li>
<li><b>Range FFT size</b>: assumed a 512-point real FFT (152 bins x 0.598 m = 91 m agrees), not yet confirmed from the SPU configuration.</li>
<li><b>Antenna calibration</b>: only the firmware defaults are known.</li>
<li><b>SPU internals</b> (fixed-point scaling, window details) are in hardware, not in the C sources.</li></ul>
<h3>Firmware source of every table</h3>{source_table()}
<p class='lead'>Generated on {date.today().isoformat()} by <code>tools/make_report.py</code> from <code>config/generated/*.json</code>.
Re-run it after any change to the extracted configuration.</p>""")

    nav = "".join(f"<a href='#{i}'>{n}. {t}</a>" for i, n, t in [
        ("overview", 1, "Overview"), ("antenna", 2, "Antenna layout"), ("usage", 3, "Antenna usage"), ("virtual", 4, "Virtual arrays"),
        ("chirp", 5, "The chirp"), ("range", 6, "Range"), ("cube", 7, "Data dimensions"), ("cycle", 8, "Measurement cycle"),
        ("open", 9, "Open questions")])
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>GM03 radar simulation: Phase 0 overview</title><style>{CSS}</style></head><body>"
            "<header><h1>GM03 radar simulation: Phase 0 overview</h1>"
            "<p>Firmware-derived radar parameters: antennas, chirps, samples and measurement cycles, with diagrams, dimensions and plots.</p></header>"
            f"<div class='wrap'><nav>{nav}</nav><main>{''.join(sections)}</main></div></body></html>")


def main() -> None:
    out = ROOT / "docs" / "phase0_overview.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out}  ({out.stat().st_size / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
