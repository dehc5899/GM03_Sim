"""Phase 0 extractor: Rda chirp sequences and modulation groups  ->  config/generated/*.json

Run:  python tools/fw_extract/extract_rda.py [--fw-root <Source dir>] [--out <dir>]

Everything written is read from the firmware C files. Each object records its source file and
declaration line, and every scalar records its own line in `_lines`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from c_parser import CContext, find_initialised_objects  # noqa: E402

DEFAULT_FW_ROOT = Path(r"C:\Users\dehc5899\Documents\Z_Drive\03_Gamma_Personal\GM03\Source")
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "config" / "generated"


def build_context(rda: Path) -> CContext:
    ctx = CContext()
    # order matters only for #defines referenced by enums; types first
    for rel in [
        "Rda_Types.h",
        "Rda_TypesPublic.h",
        "Rda_Internal/Rda_TypesPrivate.h",
        "Rda_Modulations/Rda_ChirpSequences.h",
        "Rda_Modulations/Rda_ModulationGroups.h",
        "Rda_Modulations/Rda_ChirpSequences.c",
        "Rda_Modulations/Rda_ModulationGroups.c",
    ]:
        ctx.load(rda / rel)
    return ctx


def extract_objects(ctx: CContext, path: Path, type_name: str, fw_root: Path) -> dict:
    sf = ctx.files[path]
    result = {}
    for obj_name, tree, decl_line in find_initialised_objects(sf, type_name):
        lines: dict[str, int] = {}
        data = ctx.bind(tree, type_name, lines)
        data["_source"] = {"file": path.relative_to(fw_root).as_posix(), "object": obj_name, "line": decl_line}
        data["_lines"] = lines
        result[obj_name] = data
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fw-root", type=Path, default=DEFAULT_FW_ROOT)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    rda = args.fw_root / "RadarDataAcquisition" / "Common"
    ctx = build_context(rda)
    args.out.mkdir(parents=True, exist_ok=True)

    meta = {
        "fw_root": str(args.fw_root),
        "rda_types_revision": ctx.evaluate("RDA_TYPES_REVISION") if "RDA_TYPES_REVISION" in ctx.defines else None,
    }

    # ---- chirp sequences -----------------------------------------------------------------
    cs_path = rda / "Rda_Modulations" / "Rda_ChirpSequences.c"
    objs = extract_objects(ctx, cs_path, "Rda_ChirpSequences_Config_t", args.fw_root)
    sequences = {}
    for obj_name, d in objs.items():
        enum_name = d["chirpSequenceId_en"]  # e.g. RDA_CHIRP_SEQUENCE_ID_1A
        key = enum_name.replace("RDA_CHIRP_SEQUENCE_ID_", "")
        d["_id_value"] = ctx.enums["Rda_ChirpSequenceId_t"][enum_name]
        sequences[key] = d
    sequences = dict(sorted(sequences.items(), key=lambda kv: kv[1]["_id_value"]))
    (args.out / "chirp_sequences.json").write_text(
        json.dumps({"_meta": meta, "sequences": sequences}, indent=1), encoding="utf-8")

    # ---- modulation groups ---------------------------------------------------------------
    mg_path = rda / "Rda_Modulations" / "Rda_ModulationGroups.c"
    objs = extract_objects(ctx, mg_path, "Rda_ModulationGroups_Config_t", args.fw_root)
    groups = {}
    for obj_name, d in objs.items():
        key = d["modulationGroupId_en"].replace("RDA_MODULATION_GROUP_ID_", "")
        groups[key] = d
    groups = dict(sorted(groups.items()))
    (args.out / "modulation_groups.json").write_text(
        json.dumps({"_meta": meta, "groups": groups}, indent=1), encoding="utf-8")

    # ---- enum tables (name -> value), so downstream code never hard-codes numbers ---------
    wanted = ["Rda_ChirpSequenceId_t", "Rda_FftWindow_t", "Rda_TxAntennaMode_t", "Rda_VcoBandMode_t",
              "Rda_DynamicPowerMode_t", "Rda_MemorySegment_t", "Rda_AcquisitionSlot_t", "Rda_ModulationGroupId_t"]
    (args.out / "enums.json").write_text(
        json.dumps({n: ctx.enums[n] for n in wanted if n in ctx.enums}, indent=1), encoding="utf-8")

    print(f"chirp sequences : {len(sequences)}  -> {', '.join(sequences)}")
    print(f"modulation groups: {len(groups)}  -> {', '.join(groups)}")
    print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
