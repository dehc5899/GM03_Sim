"""Phase 0 extractor: antenna layout (electrical positions) -> config/generated/antenna_layout.json

Source: RawSignalProcessing/Common/Rsp_NvParam/Rsp_NvDefaults.c, block Rsp_NvBlock_Common_Ro_Dataset_st
        (fields Rsp_Al_*). Values are stored as sint16 with a scale factor from Rsp_TypesNvDefines.h
        (physical = raw * FACTOR + OFFSET, see Rsp_Nvm_AntennaLayout_Init in Rsp_NvParameter.c).

NOTE: these are the firmware *default* values. On a real sensor the read-only dataset is
      programmed per sensor/variant, so real positions may differ slightly.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from c_parser import CContext, find_initialised_objects  # noqa: E402
from extract_rda import DEFAULT_FW_ROOT, DEFAULT_OUT  # noqa: E402

TYPE = "Rsp_NvBlock_Common_Ro_Dataset_t"
OBJ = "Rsp_NvBlock_Common_Ro_Dataset_st"

# (nv field name, define suffix used for FACTOR/OFFSET/MIN/MAX in Rsp_TypesNvDefines.h)
POS_FIELDS = {
    "tx_y": ("Rsp_Al_TxAntennasElectricalYpos_sint16a", "RSP_AL_TXANTENNASELECTRICALYPOS_FL32"),
    "tx_z": ("Rsp_Al_TxAntennasElectricalZpos_sint16a", "RSP_AL_TXANTENNASELECTRICALZPOS_FL32"),
    "rx_y": ("Rsp_Al_RxAntennasElectricalYpos_sint16a", "RSP_AL_RXANTENNASELECTRICALYPOS_FL32"),
    "rx_z": ("Rsp_Al_RxAntennasElectricalZpos_sint16a", "RSP_AL_RXANTENNASELECTRICALZPOS_FL32"),
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, default=DEFAULT_FW_ROOT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    nv = args.fw_root / "RawSignalProcessing" / "Common" / "Rsp_NvParam"
    ctx = CContext()
    ctx.load(nv / "Rsp_TypesNvDefines.h")
    ctx.load(nv / "Rsp_TypesNv.h")
    defaults = ctx.load(nv / "Rsp_NvDefaults.c")

    found = [(n, t, l) for n, t, l in find_initialised_objects(defaults, TYPE) if n == OBJ]
    if len(found) != 1:
        raise SystemExit(f"expected exactly one {OBJ}, found {len(found)}")
    _, tree, decl_line = found[0]
    lines: dict[str, int] = {}
    ds = ctx.bind(tree, TYPE, lines)

    def scale(key: str):
        field, suffix = POS_FIELDS[key]
        f = ctx.evaluate(f"RSP_NV_COMMON_RO_DS_FACTOR_{suffix}")
        o = ctx.evaluate(f"RSP_NV_COMMON_RO_DS_OFFSET_{suffix}")
        lo = ctx.evaluate(f"RSP_NV_COMMON_RO_DS_MIN_{suffix}")
        hi = ctx.evaluate(f"RSP_NV_COMMON_RO_DS_MAX_{suffix}")
        raw = ds[field]
        metres = [r * f + o for r in raw]
        assert all(lo <= m <= hi for m in metres), f"{key}: value outside the firmware's own range"
        return {"raw_sint16": raw, "factor_m_per_lsb": f, "offset_m": o, "metres": metres,
                "nv_field": field, "line": lines[field + "[0]"]}

    n_tx = ds["Rsp_Al_NumberOfTxAntennas_uint8"]
    n_rx = ds["Rsp_Al_NumberOfRxAntennas_uint8"]
    out = {
        "_source": {"file": defaults.path.relative_to(args.fw_root).as_posix(), "object": OBJ, "line": decl_line},
        "_note": "Firmware default values; physical = raw*factor+offset; index 0 = 'first antenna from PCB centre'.",
        "numberOfTxAntennas": n_tx,
        "numberOfRxAntennas": n_rx,
        **{k: scale(k) for k in POS_FIELDS},
    }
    assert len(out["tx_y"]["metres"]) >= n_tx and len(out["rx_y"]["metres"]) >= n_rx

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "antenna_layout.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"antennas: {n_tx} Tx, {n_rx} Rx")
    for k in POS_FIELDS:
        print(f"  {k}: {[round(m * 1000, 3) for m in out[k]['metres']]} mm")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
