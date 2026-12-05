# GM03 Radar Signal-Chain Simulation: Architecture

Goal: a Python simulation of the GM03 (`Variant_DAS_GM_03`, Infineon AURIX TC3xx, 76-77 GHz FMCW)
radar signal chain whose **configuration is taken directly from the firmware** (antennas, chirps,
samples, FFT sizes, windows, thresholds), and whose outputs can be **checked against the firmware**.

Firmware source root (read-only reference): `...\03_Gamma_Personal\GM03\Source`

---

## 1. Design principles

1. **Firmware is the single source of truth for parameters.** No hand-typed radar numbers in
   Python. Parameters are extracted from the C sources into generated config files, with the
   source file and line recorded for each value.
2. **Mirror the firmware's stage boundaries.** Python modules map 1:1 to firmware modules
   (`Rda_*` -> acquisition, `Rsp_*` -> processing), so a difference can be traced to one stage.
3. **Every stage is independently testable.** Each stage takes a typed input and returns a typed
   output, so it can be fed with firmware reference data and compared on its own.
4. **Three fidelity levels, chosen per stage** (see section 3). Start at level 1 and move up
   only where the firmware comparison shows it matters.
5. **Build step by step.** Each phase (section 6) ends with a runnable demo and an acceptance test.

---

## 2. What the firmware tells us (facts found in the source)

| Item | Where in firmware | Notes |
|---|---|---|
| 15 chirp sequences (CS): 1A, 1B, 1C, 2, 3A, 3B, 3C, 4A, 4B, 5A, 5B, 5C, 6, LBT_1, LBT_2 | `RadarDataAcquisition/Common/Rda_Modulations/Rda_ChirpSequences.c` | One `Rda_ChirpSequences_Config_t` table per CS |
| Per-CS values: antenna setup, center frequencies (up to 4), sample period, samples, chirps, FFT bins, chirp steepness, dwell/settle/jump-back/reset/idle times, window type, FFT scaling | same | Example **CS1A**: 50 ns sample period (20 MHz), 512 samples, 256 chirps, 152 range bins, 256 velocity bins, Hann windows, 76.256 / 76.586 / 76.804 GHz, slope 9.78 MHz/us |
| Example **CS2** (short range) | same | 512 samples, 16 chirps, 32 range bins, slope 29.1 MHz/us |
| Modulations / modulation groups (which CS run in which cycle) | `Rda_Modulations.c`, `Rda_ModulationGroups.c` | Defines the sequence of CS inside one measurement cycle |
| Range-velocity (RV) image is a **log2 power image, Q7.9, uint16** | `Rsp_FftChannelData_t.RvImageLog2_Q79_pu16` | The input to the software processing is the RV image, not raw ADC |
| FFTs are **not in the C sources**: configured via the SPU (signal processing unit) | `Hal_Spu`, `HwAccelerator/HwAc_Spu`, `Rda_RadarMeasure` | Python must model the SPU; it cannot be copied from C |
| Per-CS software pipeline | `Rsp_Main.c` | `FftCsProcess` -> `PeakDetectionCsProcess` -> `RawTargetBasicCsProcess` -> `RawTargetPostCsProcess` -> `FinalProcess` |
| Antenna positions for angle estimation | `Rsp_Aoa_Types.h`, antenna layout read from NVM (`Rsp_Main_GetAntennaLayoutFromNvm`) | Azimuth layouts: 4 Rx at 0, 2, 5, 6 x lambda/2; MIMO 7 virtual positions 0, 2, 4, 5, 6, 7, 8 x lambda/2; elevation 3 Rx at 1.31 x lambda |
| Tuning parameters (thresholds etc.) | `*_NvDefaults.c`, `*_TypesNv*.h`, `Rsp_NvParam` | Defaults live in C; actual values may be overridden by NVM/calibration data |

### Not available in the repository (must come from elsewhere)

- SPU FFT internals (fixed-point behaviour, scaling, windowing details). Needs the Infineon
  documentation or measured reference data.
- Actual per-sensor calibration: antenna phase/gain calibration, angle correction tables, mounting.
- RF front-end behaviour (MMIC noise figure, phase noise, gain), which the simulation must
  model from datasheet or estimated values.
- A reference recording from a real sensor (raw ADC, RV image or raw target list). **This is the
  most valuable thing to obtain for validation.**

---

## 3. Fidelity levels

| Level | Meaning | Used for |
|---|---|---|
| **L1: Parameter-exact** | Same dimensions, timing, windows, scaling and algorithm structure, in float64/float32 | Waveform, ADC, FFTs, most of the processing |
| **L2: Algorithm-exact** | Python port reproduces the firmware's float32 behaviour and ordering (same thresholds, tie-breaking, sorting) | Peak detection, target selection, AoA, matching |
| **L3: Bit-exact** | The firmware C file itself is compiled for the PC and called from Python (`cffi`/`ctypes`), with TriCore-specific parts stubbed | Optional "oracle" to validate L2 ports; selected `Rsp_*` stages only |

The SPU stage can reach L1 only, unless real reference data allows calibrating it further.

---

## 4. Pipeline (mirrors firmware)

```
 Scene            Waveform          RF/ADC front-end          SPU model
(targets,   ->   (CS table:   ->   (beat signal, noise,  ->   (window, range FFT,
 clutter,         chirps, slope,     HPF, ADC, Rx x Tx)        Doppler FFT, RV image
 ego motion)      timing, fc)                                    log2 Q7.9)
                                                                    |
   +----------------------------------------------------------------+
   v
 RSP (software, per chirp sequence)
   Pcp   precalculated parameters (bin -> range/velocity scaling)
   Ni    noise level + interference estimation
   Bc    bias compensation / near field
   Td    peak detection  ->  raw target selection  ->  nearest reflection point
   Aoa   angle of arrival (azimuth / elevation, MIMO, angle correction)
   Tm    target matching across CS (ambiguity resolution)  +  smoothing
   Ts    target statistics, plausibilisation, dimensions
   Final sort, reduce, raw target list
   |
   v
 Raw target list  ->  (later) EnvironmentDetection, Tracking, WarnAlgo
```

---

## 5. Python project layout

```
GM03_Radar/
├── ARCHITECTURE.md
├── pyproject.toml
├── config/
│   ├── generated/                 # produced by the extractor, never hand-edited
│   │   ├── chirp_sequences.json   # 15 CS tables (+ source file:line per value)
│   │   ├── modulation_groups.json       # CS order per cycle / modulation group
│   │   ├── antenna_layout.json    # Rx/Tx positions, virtual array
│   │   └── rsp_params.json (later)        # NV defaults per RSP module
│   └── scenarios/                 # hand-written test scenes (targets, SNR, ego speed)
├── tools/
│   └── fw_extract/                # C-header/table parser -> config/generated
├── src/gm03radar/
│   ├── fwconfig/                  # loads generated YAML into typed dataclasses
│   ├── scene/                     # targets, clutter, ego motion, multipath (optional)
│   ├── waveform/                  # chirp timing, instantaneous frequency, cycle builder
│   ├── frontend/                  # beat-signal synthesis, noise, HPF, ADC, antenna array
│   ├── spu/                       # window, range FFT, Doppler FFT, RV image (log2 Q7.9)
│   ├── rsp/
│   │   ├── pcp.py                 # Rsp_PreCalculatedParameters
│   │   ├── noise_interf.py        # Rsp_NoiseLevelAndInterferenceEstimation
│   │   ├── bias.py                # Rsp_FrequencyDomainProcessing / bias compensation
│   │   ├── target_detection.py    # Rsp_TargetDetection
│   │   ├── aoa.py                 # Rsp_AngleOfArrival
│   │   ├── matching.py            # Rsp_TargetMatching
│   │   ├── statistics.py          # Rsp_TargetStatistics, plausibilisation
│   │   └── final.py               # Rsp_Final
│   ├── pipeline.py                # chains stages per CS, per cycle
│   ├── oracle/                    # optional: build + cffi wrapper of firmware C files (L3)
│   └── viz/                       # RD map, point cloud, angle spectrum plots
├── tests/
│   ├── unit/                      # analytic checks (range/velocity/angle of synthetic targets)
│   ├── regression/                # firmware parity tests using reference data
│   └── data/                      # reference vectors from firmware/measurements
└── notebooks/                     # one demo notebook per phase
```

Key data contracts (dataclasses, with units in the name, e.g. `range_m`, `velocity_mps`):

- `ChirpSequenceConfig` (one per CS, mirrors `Rda_ChirpSequences_Config_t`)
- `CycleConfig` (ordered list of CS for one measurement cycle)
- `AdcCube` : `[rx, chirp, sample]` complex or real, per Tx mode
- `RvImage` : `[rx(, tx), range_bin, doppler_bin]` complex + log2 power Q7.9
- `PeakList`, `RawTarget`, `RawTargetList` mirroring the firmware structs

---

## 6. Phases (step by step)

Each phase has a deliverable and an acceptance check. We do not start the next phase until the
current one passes.

### Phase 0: Project skeleton and parameter extraction
- Create the package layout, `pyproject.toml`, test runner.
- Write `fw_extract` to parse `Rda_ChirpSequences.c`, modulations, and antenna types into
  `config/generated/*.yaml`, recording source file and line for every value.
- Resolve enum names (`RDA_FFT_WINDOW_HANN`, `RDA_TX_ANTENNA_MODE_ALL_ON`) via the header files.
- **Accept:** all 15 CS load; a printed table matches the C source for every field; derived
  values (bandwidth = slope x sample window, range resolution, max range, unambiguous
  velocity) are computed and listed per CS.

### Phase 1: Waveform and timing model
- Chirp timing from the CS fields (sample window, settle, dwell, jump-back, reset, idle).
- Cycle builder from modulation groups (CS order, center-frequency selection).
- **Accept:** timing diagram per CS; chirp repetition time and cycle time cross-checked against
  firmware constants (open item: confirm how settle/dwell/reset add up to the chirp period).

### Phase 2: Scene and front-end -> ADC cube
- Point targets (range, velocity, azimuth, RCS), simple ego motion, optional clutter.
- Beat-signal synthesis per Rx and Tx, MIMO handling per `txAntennaMode`, thermal noise,
  high-pass filter corner (`rxHighPassFilterCornerFrequencyKHz`), ADC quantization.
- **Accept:** analytic test: a single target appears at the expected beat frequency and Doppler
  phase slope.

### Phase 3: SPU model -> RV image
- Windows (Hann), range FFT (512 real samples -> `numberOfRangeFftOutputBins`), Doppler FFT
  (`numberOfVelocityFftOutputVBins`), scaling factors, non-coherent Rx integration,
  log2 Q7.9 RV image (scale 2^23).
- **Accept:** target lands in the correct bin; bin spacing matches the firmware's derived range
  and velocity resolution; shapes match the CS table (e.g. CS1A -> 152 x 256).

### Phase 4: RSP detection chain
- Port in order: `Pcp` -> `Ni` -> `Bc` -> `Td` (peak detect, raw target selection).
- **Accept:** detection of synthetic targets at expected range/velocity, false-alarm rate
  against noise-only input; if oracle available, per-stage match with the compiled C.

### Phase 5: Angle of arrival
- Antenna layout, virtual array for MIMO, estimation methods from `Rsp_Aoa_EstimationMethods`,
  angle correction tables (start with ideal/no correction, add calibration later).
- **Accept:** azimuth error vs SNR curves; ambiguity behavior at the field-of-view edge.

### Phase 6: Multi-CS matching and final list
- Target matching across CS (ambiguity resolution), smoothing, statistics, final raw target list.
- **Accept:** full cycle simulation outputs a raw target list in the firmware's structure.

### Phase 7 (optional): Downstream
- `EnvironmentDetection`, `TrackingObj`, `WarnAlgo*` on top of the raw target list.

### Cross-cutting: Validation harness (starts in Phase 0, grows each phase)
- `tests/regression` loads reference data (firmware dumps, logs, XCP measurements) and compares
  stage outputs with tolerances per fidelity level.
- Optional oracle: compile selected `Rsp_*` C files with host `gcc`/`clang`, stub TriCore
  intrinsics and the assembly routines, call via `cffi`.

---

## 7. Risks and open questions

| # | Risk / question | Impact | Mitigation |
|---|---|---|---|
| 1 | SPU FFT is hardware, not in repo | RV image cannot be bit-exact | Model at L1, calibrate with reference RV images if available |
| 2 | No reference data yet | Cannot prove "exactly the same as firmware" | Ask for raw ADC / RV-image / raw-target dumps from a real or HIL run |
| 3 | Antenna positions and calibration come from NVM/EOL data | Angle accuracy | Use the layout enum defaults first; request the sensor's calibration data later |
| 4 | Tuning values may differ from NV defaults at runtime | Detection differences | Treat NV defaults as baseline; allow override from a real NVM dump |
| 5 | `Rda_Modulations.c` in `Variant_IFX_TC35` is marked obsolete (`#error`); the Common version is used | Wrong file extracted | Extract from `Common`, confirm which modulation set is active for GM03 |
| 6 | The `{0,1,1,1}` Rx flags vs 5 `nthRxAntennaFromPcbCenterUsed` entries | Antenna count / order ambiguity | Read `Rda_RxAntenna_t`, `Rda_TxAntenna_t` definitions in Phase 0 |
| 7 | Rhapsody-generated code: model may differ from final firmware | Low | Treat C sources as truth |
| 8 | Confidential Hella source | Handling | Keep generated configs and code in this private folder; don't publish |

---

## 8. Decisions (confirmed)

1. **No reference data.** Synthetic raw ADC data is generated in Python from known targets (range, velocity, angle, RCS) and then processed.
2. **Step by step**, understanding each stage before the next.
3. **Priority chirp sequence:** none chosen yet. Firmware modulation groups use 1A/1B/1C (long range, 91 m), 2 (short range, 6.4 m), 3A-C (194 m), 4A/B (MIMO, 25 m), 5A-C, 6 (fixed frequency) and LBT_1/2 (listen-before-talk). Suggested first target: **CS1A** (the default group-1 cycle).
4. **Simulation only** for now: no C oracle. Fidelity levels L1/L2 (section 3) only.

## 9. Phase 0 status (done)

- `tools/fw_extract/` parses the C sources (`c_parser.py`, `extract_rda.py`, `extract_antenna.py`) and writes `config/generated/*.json` with the source file and line of every value.
- `src/gm03radar/fwconfig` loads them as typed objects with derived quantities; `python -m gm03radar.fwconfig` prints the summary table.
- `tests/unit/test_fwconfig.py`: 13 tests (hand-checked values, line traceability of every value, reproducible extraction).
- Resolved risk 6: the CS tables have **4 Rx** and **3 Tx** flags ("first..fourth from PCB centre"). CS1A uses Rx 2,3,4 and Tx 2 only.
- Antenna positions (firmware defaults): Rx y = 0, 3.8, 9.5, 11.4 mm = 0, 2, 5, 6 x lambda/2; Tx y = 0, 3.8, 7.6 mm.
- Open for Phase 1: which modulation group is active on GM03; real chirp repetition time (sum of timing fields = 32.95 us is only a hypothesis); whether the range FFT is a 512-point real FFT.
