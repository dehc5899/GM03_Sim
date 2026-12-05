"""Phase 0 acceptance tests.

1. Spot values below were read by hand from the C source (file:line noted) and must be reproduced.
2. Every extracted scalar must appear on the C source line the extractor claims it came from.
3. The extractor is deterministic (re-running it reproduces the committed JSON).
"""
from __future__ import annotations

import json
import math
import re
import subprocess
import sys
from pathlib import Path

import pytest

from gm03radar.fwconfig import (SPEED_OF_LIGHT, load_antenna_layout, load_chirp_sequences,
                                load_modulation_groups)
from gm03radar.fwconfig.loader import GENERATED_DIR

FW_ROOT = Path(r"C:\Users\dehc5899\Documents\Z_Drive\03_Gamma_Personal\GM03\Source")
ROOT = Path(__file__).resolve().parents[2]

needs_fw = pytest.mark.skipif(not FW_ROOT.exists(), reason="firmware source tree not available")


# ---------------------------------------------------------------- 1. hand-checked spot values

def test_all_15_chirp_sequences_present():
    cs = load_chirp_sequences()
    assert len(cs) == 15  # RDA_CHIRP_SEQUENCES_NUMBER_OF_CONFIGS_U8 = 15 (Rda_ChirpSequences.c)
    assert set(cs) == {"1A", "1B", "1C", "2", "3A", "3B", "3C", "4A", "4B",
                       "5A", "5B", "5C", "6", "LBT_1", "LBT_2"}


def test_cs1a_matches_c_source():
    # Rda_ChirpSequences.c, Rda_ChirpSequences_Config1a_st (line 252 ff.)
    c = load_chirp_sequences()["1A"]
    assert c.rx_enabled == (False, True, True, True)
    assert c.tx_enabled == (False, True, False)
    assert c.tx_antenna_mode == "ALL_ON"
    assert c.n_center_frequencies == 3
    assert c.center_frequencies_khz[:3] == (76256000, 76586000, 76804000)
    assert c.sample_period_ns == 50
    assert c.n_samples == 512
    assert c.n_chirps == 256
    assert c.n_velocity_fft_v_bins == 256
    assert c.n_velocity_fft_r_bins == 152
    assert c.n_range_fft_out_bins == 152
    assert c.chirp_steepness_hz_per_us == 9784698
    assert (c.dwell_time_ns, c.settle_time_ns, c.jump_back_time_ns, c.reset_time_ns, c.idle_time_ns) == \
           (650, 4975, 275, 1450, 0)
    assert (c.range_window, c.velocity_window) == ("HANN", "HANN")
    assert (c.range_fft_scaling, c.velocity_fft_scaling, c.rv_image_scaling) == (16.0, 16.0, 8388608.0)
    assert c.rv_image_rx_used == (False, True, True, True)
    assert c.rv_image_tx_used == (False, True, False)


def test_cs2_matches_c_source():
    # Rda_ChirpSequences.c, Rda_ChirpSequences_Config2_st (line 411 ff.)
    c = load_chirp_sequences()["2"]
    assert (c.n_samples, c.n_chirps, c.n_range_fft_out_bins, c.n_velocity_fft_v_bins) == (512, 16, 32, 16)
    assert c.chirp_steepness_hz_per_us == 29096603
    assert c.center_frequencies_khz[0] == 76586000 and c.n_center_frequencies == 1
    assert c.vco_band_mode == "WIDE"


def test_derived_quantities_cs1a():
    c = load_chirp_sequences()["1A"]
    assert c.sample_rate_hz == pytest.approx(20e6)
    assert c.sampling_window_s == pytest.approx(25.6e-6)
    assert c.sampled_bandwidth_hz == pytest.approx(9784698e6 * 25.6e-6)       # ~250.5 MHz
    assert c.range_resolution_m == pytest.approx(SPEED_OF_LIGHT / (2 * c.sampled_bandwidth_hz))
    # one range bin equals the resolution when N samples span the bandwidth
    assert c.range_bin_m == pytest.approx(c.range_resolution_m, rel=1e-9)
    assert 0.59 < c.range_bin_m < 0.60
    assert 90.0 < c.max_output_range_m < 92.0


def test_cs6_is_fixed_frequency():
    c = load_chirp_sequences()["6"]
    assert c.chirp_steepness_hz_per_us == 0 and c.n_chirps == 1
    assert math.isnan(c.range_resolution_m)


def test_modulation_group_1_cycle():
    # Rda_ModulationGroups.c, Rda_ModulationGroups_Config1_st (line 172 ff.)
    g = load_modulation_groups()["1"]
    assert g.n_positions == 3
    assert g.n_diversities[:3] == (3, 1, 1)
    assert g.cycle(0) == ["1A", "2", "LBT_1"]
    assert g.cycle(1)[0] == "1B" and g.cycle(2)[0] == "1C"


def test_macro_derived_start_offsets_group_1():
    # CS2 start = CS2_DELAY 0.1ms + CS1_DELAY 0.4ms + PREP_ONE_PROFILE 0.8ms + ACQ_CS1 10ms + PREP_CS2 0.4ms + 0
    # (Rda_ModulationGroups.c lines 63-83 and 186)
    g = load_modulation_groups()["1"]
    assert g.start[0][0] == ("1", 800000)
    assert g.start[0][1] == ("1", 100000 + 400000 + 800000 + 10_000_000 + 400_000 + 0)


def test_every_group_references_existing_sequences():
    cs = load_chirp_sequences()
    for g in load_modulation_groups().values():
        for row in g.sequences:
            for s in row:
                assert s is None or s in cs


def test_antenna_layout_defaults():
    # Rsp_NvDefaults.c line ~188: raw 0x076C=1900, 0x0ED8=3800, 0x128E=4750, 0x1644=5700, factor 2e-6 m
    a = load_antenna_layout()
    assert (a.n_tx, a.n_rx) == (3, 4)
    assert a.tx_y_m[:3] == pytest.approx((0.0, 3.8e-3, 7.6e-3))
    assert a.rx_y_m[:4] == pytest.approx((0.0, 3.8e-3, 9.5e-3, 11.4e-3))
    assert a.tx_z_m[0] == pytest.approx(-5.1e-3) and a.rx_z_m[0] == pytest.approx(-5.1e-3)


def test_rx_layout_is_0_2_5_6_half_wavelengths():
    # Rsp_Aoa_Types.h documents the azimuth layout as "positions 0, 2, 5, 6 (times half of wavelength)"
    cs = load_chirp_sequences()["1A"]
    a = load_antenna_layout()
    pos = a.rx_y_in_half_wavelengths(cs.wavelength_m)
    assert [round(p) for p in pos] == [0, 2, 5, 6]


# ---------------------------------------------------------------- 2. traceability to C lines

def _walk(obj, prefix=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.startswith("_"):
                continue
            yield from _walk(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, f"{prefix}[{i}]")
    elif obj is not None:
        yield prefix, obj


def _literal_ok(value, c_line: str) -> bool:
    """True if `value` is visible on the C line, either as a literal or (for macro-based values) as a macro name."""
    if isinstance(value, str):                                   # enum member name
        return value in c_line
    if re.search(r"(?<![\w.])[A-Z][A-Z0-9_]{4,}", c_line.split("/*")[0]):
        return True                                              # value comes from a macro; checked separately
    text = repr(abs(value))
    if text.endswith(".0"):
        text = text[:-2]
    return re.search(rf"(?<![\w.]){re.escape(text)}(?:\.0*)?[uUlLfF]*(?![\w.])", c_line) is not None


@needs_fw
@pytest.mark.parametrize("fname,key", [("chirp_sequences.json", "sequences"), ("modulation_groups.json", "groups")])
def test_every_value_is_found_on_its_recorded_c_line(fname, key):
    objs = json.loads((GENERATED_DIR / fname).read_text(encoding="utf-8"))[key]
    checked = 0
    for name, d in objs.items():
        src = FW_ROOT / d["_source"]["file"]
        c_lines = src.read_text(encoding="latin-1").splitlines()
        for path, value in _walk(d):
            line_no = d["_lines"].get(path)
            assert line_no is not None, f"{name}.{path}: no source line recorded"
            assert _literal_ok(value, c_lines[line_no - 1]), \
                f"{name}.{path} = {value!r} not found on {src.name}:{line_no}: {c_lines[line_no - 1].strip()}"
            checked += 1
    assert checked > (500 if key == "sequences" else 200)


# ---------------------------------------------------------------- 3. determinism

@needs_fw
def test_extractor_is_reproducible(tmp_path):
    for script in ("extract_rda.py", "extract_antenna.py"):
        subprocess.run([sys.executable, str(ROOT / "tools" / "fw_extract" / script), "--out", str(tmp_path)],
                       check=True, capture_output=True)
    for f in ("chirp_sequences.json", "modulation_groups.json", "antenna_layout.json", "enums.json"):
        assert json.loads((tmp_path / f).read_text()) == json.loads((GENERATED_DIR / f).read_text()), f
