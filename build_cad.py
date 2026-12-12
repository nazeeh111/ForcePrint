"""Rebuild and check the released synthetic case in a fresh destination.

Run from the repository root with build123d installed. For field work use
field.py export with the independently witnessed digest of the real lock.
"""
from pathlib import Path
import sys

from cad_model import checks, export, import_step, mesh
from field import register, seal, sha, verify_lock
from challenge import write
from forceprint import read, require, strokes


def replay(out):
    # Only the two historical demo times are taken from the saved commitments.
    # A simulation replay does not witness the time of a physical experiment.
    meta = read("transfer/demo-meta.json")
    require(meta["source"] == "simulation", "demo must be synthetic")
    plan = register(meta, read("examples/request.json"),
                    stamp=read("transfer/demo-plan.json")["created"])
    lock = seal(plan, plan["sha256"], read("transfer/synthetic.json"),
                stamp=read("transfer/demo-lock.json")["created"])
    for label, obj in (("demo-plan.json", plan), ("demo-lock.json", lock)):
        write(out / label, obj)
        require(sha(out / label) == sha(Path("transfer") / label),
                f"{label} differs from release")
    lock = read(out / "demo-lock.json")
    verify_lock(lock, lock["sha256"])
    require(lock["prediction"]["status"] == "proposed", "demo refused")
    print("Replayed synthetic lock", lock["sha256"])
    return lock


def verify_part(stem, geometry):
    step = stem.with_suffix(".step")
    stl = stem.with_suffix(".stl")
    report = read(stem.with_suffix(".check.json"))
    files = (step, stl, Path("cad_model.py"), Path("forceprint.py"))
    require({p.name: sha(p) for p in files} == report["sha256"], f"{stem} hashes")
    require(geometry == report["geometry"] and report["solids"] == 1,
            f"{stem} specification")
    solid = import_step(step)
    dims = checks(solid, geometry)
    v = mesh(stl)
    require(len(report["mm"]) == 3 and
            all(abs(got - ref) < .001 for got, ref in zip(dims, report["mm"])),
            f"{stem} dimensions")
    require(abs(v - solid.volume) < .0002 * solid.volume and
            abs(report["step_mm3"] - solid.volume) < .001 and
            abs(report["stl_mm3"] - v) < .001, f"{stem} volumes")
    return solid


def main(out):
    out.mkdir(parents=True, exist_ok=False)
    lock = replay(out)
    design = read("transfer/expanded-design.json")
    gs = design["chosen"]
    require(gs == lock["plan"]["coupon"] and
            [list(strokes(tuple(g))) for g in gs] == design["strokes"],
            "coupon or travel mismatch")
    for stem, geometry in ((Path("transfer/cad/coupon"), gs),
                           (Path("transfer/cad/target"), [lock["prediction"]["geometry"]]),
                           (Path("cad/jaw"), None)):
        reference = verify_part(stem, geometry)
        dest = out / stem.name
        export(dest, geometry)
        rebuilt = verify_part(dest, geometry)
        # STEP embeds creation dates. Compare measured material in world
        # coordinates and independently check the released mesh bytes.
        delta = reference.volume + rebuilt.volume - 2 * (reference & rebuilt).volume
        require(abs(delta) < .001, f"{stem} STEP volume difference")
        require(sha(stem.with_suffix(".stl")) == sha(dest.with_suffix(".stl")),
                f"{stem} STL differs, inspect CAD runtime and geometry")
    print("Verified release CAD and new exports. Physical validation pending.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python build_cad.py NEW_DIRECTORY")
    main(Path(sys.argv[1]))
