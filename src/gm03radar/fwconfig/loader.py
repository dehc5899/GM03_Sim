"""Load generated firmware configuration and compute derived radar quantities.

Raw field values come straight from the C tables (see config/generated/*.json). Everything
computed here is labelled as *derived* and carries its formula, so it can be checked.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

SPEED_OF_LIGHT = 299_792_458.0  # m/s

GENERATED_DIR = Path(__file__).resolve().parents[3] / "config" / "generated"


def _read(name: str, base: Path | None = None) -> dict:
    return json.loads(((base or GENERATED_DIR) / name).read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------ chirp sequence

@dataclass(frozen=True)
class ChirpSequence:
    """One entry of the firmware table Rda_ChirpSequences_Config_t (field names without C suffixes)."""

    name: str                                  # "1A", "2", "LBT_1", ...
    id_value: int                              # Rda_ChirpSequenceId_t numeric value
    # antennas (index 0 = first antenna from PCB centre)
    rx_enabled: tuple[bool, ...]
    tx_enabled: tuple[bool, ...]
    tx_antenna_mode: str                       # ALL_ON or TOGGLE_CHIRP_WISE
    tx_start_delay_ns: tuple[int, ...]
    # frequency
    center_frequencies_khz: tuple[int, ...]    # only the first `n_center_frequencies` are valid
    n_center_frequencies: int
    tx_center_frequency_increment_hz: int
    rx_highpass_corner_khz: int
    chirp_steepness_hz_per_us: int
    # sampling / dimensions
    sample_period_ns: int
    n_samples: int
    n_chirps: int
    n_velocity_fft_v_bins: int
    n_velocity_fft_r_bins: int
    first_velocity_fft_r_bin: int
    n_range_fft_out_bins: int
    rv_image_linear_power_offset: int
    # chirp timing
    dwell_time_ns: int
    settle_time_ns: int
    jump_back_time_ns: int
    reset_time_ns: int
    idle_time_ns: int
    pll_loop_filter_bw_khz: int
    vco_band_mode: str
    dynamic_power_mode: str
    # FFT setup
    range_window: str
    velocity_window: str
    range_fft_scaling: float
    velocity_fft_scaling: float
    rv_image_scaling: float
    # processing configuration
    rv_image_output_enable: bool
    rv_image_rx_used: tuple[bool, ...]
    rv_image_tx_used: tuple[bool, ...]
    v_fft_data_output_enable: bool
    histogram_output_enable: bool
    interference_suppress_enable: bool
    disturber_output_enable: bool
    memory_segment: str
    source: str                                # "file:line" in the firmware tree

    # ---- derived (DERIVED = computed here, not read from the firmware) ----------------------
    @property
    def sample_rate_hz(self) -> float:
        """fs = 1 / samplePeriod"""
        return 1e9 / self.sample_period_ns

    @property
    def sampling_window_s(self) -> float:
        """T_sample = n_samples * samplePeriod"""
        return self.n_samples * self.sample_period_ns * 1e-9

    @property
    def slope_hz_per_s(self) -> float:
        """S = chirpSteepness [Hz/us] * 1e6"""
        return self.chirp_steepness_hz_per_us * 1e6

    @property
    def sampled_bandwidth_hz(self) -> float:
        """B = S * T_sample  (bandwidth swept while the ADC is sampling)"""
        return self.slope_hz_per_s * self.sampling_window_s

    @property
    def range_resolution_m(self) -> float:
        """dR = c / (2 B).  NaN for a fixed-frequency sequence (slope 0)."""
        if self.slope_hz_per_s == 0:
            return float("nan")
        return SPEED_OF_LIGHT / (2.0 * abs(self.sampled_bandwidth_hz))

    @property
    def range_bin_m(self) -> float:
        """Range per FFT bin = c * fs / (2 S N)  (N = n_samples; equals dR for a rectangular window).
        NaN for a fixed-frequency sequence (slope 0)."""
        if self.slope_hz_per_s == 0:
            return float("nan")
        return SPEED_OF_LIGHT * self.sample_rate_hz / (2.0 * abs(self.slope_hz_per_s) * self.n_samples)

    @property
    def max_output_range_m(self) -> float:
        """Last output range bin * range_bin_m"""
        return self.n_range_fft_out_bins * self.range_bin_m

    @property
    def max_beat_frequency_hz(self) -> float:
        """Highest beat frequency that is output: bins * fs / N"""
        return self.n_range_fft_out_bins * self.sample_rate_hz / self.n_samples

    @property
    def rx_indices(self) -> tuple[int, ...]:
        return tuple(i for i, e in enumerate(self.rx_enabled) if e)

    @property
    def tx_indices(self) -> tuple[int, ...]:
        return tuple(i for i, e in enumerate(self.tx_enabled) if e)

    @property
    def valid_center_frequencies_hz(self) -> tuple[float, ...]:
        return tuple(f * 1e3 for f in self.center_frequencies_khz[: self.n_center_frequencies])

    @property
    def wavelength_m(self) -> float:
        """lambda at the mean valid centre frequency"""
        f = self.valid_center_frequencies_hz
        return SPEED_OF_LIGHT / (sum(f) / len(f))

    @property
    def timing_fields_sum_ns(self) -> int:
        """Sum of dwell+settle+jump-back+reset+idle plus the sampling window.
        HYPOTHESIS ONLY: this may be the chirp repetition time; to be confirmed in Phase 1."""
        return (self.dwell_time_ns + self.settle_time_ns + self.jump_back_time_ns
                + self.reset_time_ns + self.idle_time_ns + self.n_samples * self.sample_period_ns)


def _b(seq: Sequence) -> tuple[bool, ...]:
    return tuple(bool(x) for x in seq)


def _short(enum_name: str, prefix: str) -> str:
    return enum_name.removeprefix(prefix)


def load_chirp_sequences(base: Path | None = None) -> dict[str, ChirpSequence]:
    raw = _read("chirp_sequences.json", base)["sequences"]
    out: dict[str, ChirpSequence] = {}
    for name, d in raw.items():
        ant = d["antennaSetup_st"]
        rx = ant["rxAntenna_st"]
        tx = ant["txAntenna_st"]
        td = ant["txAntennaStartTimeDelay_st"]
        fw = d["fftWindowSetup_st"]
        pc = d["processingConfiguration_st"]
        rvs = pc["rvImageSetup_st"]
        src = d["_source"]
        out[name] = ChirpSequence(
            name=name,
            id_value=d["_id_value"],
            rx_enabled=_b([rx["firstAntennaFromPcbCenterEnabled_b"], rx["secondAntennaFromPcbCenterEnabled_b"],
                           rx["thirdAntennaFromPcbCenterEnabled_b"], rx["fourthAntennaFromPcbCenterEnabled_b"]]),
            tx_enabled=_b([tx["firstAntennaFromPcbCenterEnabled_b"], tx["secondAntennaFromPcbCenterEnabled_b"],
                           tx["thirdAntennaFromPcbCenterEnabled_b"]]),
            tx_antenna_mode=_short(ant["txAntennaMode_en"], "RDA_TX_ANTENNA_MODE_"),
            tx_start_delay_ns=(td["firstAntennaFromPcbCenterNs_u32"], td["secondAntennaFromPcbCenterNs_u32"],
                               td["thirdAntennaFromPcbCenterNs_u32"]),
            center_frequencies_khz=tuple(d["measureWindowCenterFrequencyKHz_au32"]),
            n_center_frequencies=d["numberOfSupportedCenterFrequencies_u16"],
            tx_center_frequency_increment_hz=d["txCenterFrequencyIncrementHz_s32"],
            rx_highpass_corner_khz=d["rxHighPassFilterCornerFrequencyKHz_u16"],
            chirp_steepness_hz_per_us=d["chirpSteepnessHzPerUs_s32"],
            sample_period_ns=d["samplePeriodNs_u16"],
            n_samples=d["numberOfSamples_u16"],
            n_chirps=d["numberOfChirpsMeasured_u16"],
            n_velocity_fft_v_bins=d["numberOfVelocityFftOutputVBins_u16"],
            n_velocity_fft_r_bins=d["numberOfVelocityFftOutputRBins_u16"],
            first_velocity_fft_r_bin=d["firstVelocityFftOutputRBin_u16"],
            n_range_fft_out_bins=d["numberOfRangeFftOutputBins_u16"],
            rv_image_linear_power_offset=d["rvImageLinearPowerOffset_s32"],
            dwell_time_ns=d["dwellTimeNs_u32"],
            settle_time_ns=d["settleTimeNs_u32"],
            jump_back_time_ns=d["jumpBackTimeNs_u32"],
            reset_time_ns=d["resetTimeNs_u32"],
            idle_time_ns=d["idleTimeNs_u32"],
            pll_loop_filter_bw_khz=d["pllLoopFilterBandWidthKHz_u16"],
            vco_band_mode=_short(d["vcoBandMode_en"], "RDA_VCO_BAND_MODE_"),
            dynamic_power_mode=_short(d["dynamicPowerMode_en"], "RDA_DYNAMIC_POWER_MODE_"),
            range_window=_short(fw["rangeFftWindow_en"], "RDA_FFT_WINDOW_"),
            velocity_window=_short(fw["velocityFftWindow_en"], "RDA_FFT_WINDOW_"),
            range_fft_scaling=fw["rangeFftScalingFactor_fl32"],
            velocity_fft_scaling=fw["velocityFftScalingFactor_fl32"],
            rv_image_scaling=fw["rvImageScalingFactor_fl32"],
            rv_image_output_enable=bool(rvs["rvImageOutputEnable_b"]),
            rv_image_rx_used=_b([rvs["firstRxAntennaFromPcbCenterUsed_b"], rvs["secondRxAntennaFromPcbCenterUsed_b"],
                                 rvs["thirdRxAntennaFromPcbCenterUsed_b"], rvs["fourthRxAntennaFromPcbCenterUsed_b"]]),
            rv_image_tx_used=_b([rvs["firstTxAntennaFromPcbCenterUsed_b"], rvs["secondTxAntennaFromPcbCenterUsed_b"],
                                 rvs["thirdTxAntennaFromPcbCenterUsed_b"]]),
            v_fft_data_output_enable=bool(pc["vFftDataOutputEnable_b"]),
            histogram_output_enable=bool(pc["histogramOutputEnable_b"]),
            interference_suppress_enable=bool(pc["interferenceSuppressEnable_b"]),
            disturber_output_enable=bool(pc["disturberOutputEnable_b"]),
            memory_segment=_short(d["memorySegment_en"], "RDA_MEMORY_SEGMENT_"),
            source=f"{src['file']}:{src['line']}",
        )
    return out


# ------------------------------------------------------------------------------ modulation group

@dataclass(frozen=True)
class ModulationGroup:
    """Rda_ModulationGroups_Config_t: which chirp sequences run in one measurement cycle.

    `sequences[d][p]` is the chirp sequence at cycle position p for cyclic-diversity d
    (None = unused). A cycle runs positions 0..n_positions-1; for position p there are
    `n_diversities[p]` alternatives that are cycled through from one cycle to the next.
    """

    name: str
    n_positions: int
    n_diversities: tuple[int, ...]
    sequences: tuple[tuple[str | None, ...], ...]
    start: tuple[tuple[tuple[str, int], ...], ...]   # (acquisition slot, start offset ns) per [d][p]
    source: str

    def sequence_at(self, position: int, diversity: int) -> str | None:
        return self.sequences[diversity][position]

    def cycle(self, diversity_index: int = 0) -> list[str]:
        """Chirp sequences of one cycle; position p uses diversity (diversity_index % n_diversities[p])."""
        out = []
        for p in range(self.n_positions):
            d = diversity_index % max(1, self.n_diversities[p])
            cs = self.sequences[d][p]
            if cs is not None:
                out.append(cs)
        return out


def load_modulation_groups(base: Path | None = None) -> dict[str, ModulationGroup]:
    raw = _read("modulation_groups.json", base)["groups"]
    out = {}
    for name, d in raw.items():
        seq = tuple(tuple(None if s == "RDA_CHIRP_SEQUENCE_ID_NONE" else s.removeprefix("RDA_CHIRP_SEQUENCE_ID_")
                          for s in row) for row in d["chirpSequenceId_aaen"])
        start = tuple(tuple((s["acquisitionSlot_en"].removeprefix("RDA_ACQUISITION_SLOT_"),
                             s["startOffsetToAcquisitionSlotNs_u32"]) for s in row)
                      for row in d["chirpSequenceStart_aast"])
        out[name] = ModulationGroup(
            name=name,
            n_positions=d["numberOfChirpSequencesPerCylce_u8"],
            n_diversities=tuple(d["numberOfCyclicDiversities_au8"]),
            sequences=seq,
            start=start,
            source=f"{d['_source']['file']}:{d['_source']['line']}",
        )
    return out


# ------------------------------------------------------------------------------ antenna layout

@dataclass(frozen=True)
class AntennaLayout:
    """Electrical antenna positions (metres). Index 0 = first antenna from PCB centre.
    Y = azimuth direction, Z = elevation direction. Firmware *default* values."""

    n_tx: int
    n_rx: int
    tx_y_m: tuple[float, ...]
    tx_z_m: tuple[float, ...]
    rx_y_m: tuple[float, ...]
    rx_z_m: tuple[float, ...]
    source: str

    def rx_y_in_half_wavelengths(self, wavelength_m: float) -> tuple[float, ...]:
        return tuple(y / (wavelength_m / 2.0) for y in self.rx_y_m[: self.n_rx])

    def tx_y_in_half_wavelengths(self, wavelength_m: float) -> tuple[float, ...]:
        return tuple(y / (wavelength_m / 2.0) for y in self.tx_y_m[: self.n_tx])


def load_antenna_layout(base: Path | None = None) -> AntennaLayout:
    d = _read("antenna_layout.json", base)
    return AntennaLayout(
        n_tx=d["numberOfTxAntennas"], n_rx=d["numberOfRxAntennas"],
        tx_y_m=tuple(d["tx_y"]["metres"]), tx_z_m=tuple(d["tx_z"]["metres"]),
        rx_y_m=tuple(d["rx_y"]["metres"]), rx_z_m=tuple(d["rx_z"]["metres"]),
        source=f"{d['_source']['file']}:{d['_source']['line']}",
    )
