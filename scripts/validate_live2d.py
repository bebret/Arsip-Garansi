"""Cek apakah sebuah folder Live2D bisa dipakai sebagai avatar /ask.

Pakai: python scripts/validate_live2d.py app/static/live2d/hiyori
       python scripts/validate_live2d.py app/static/live2d/hiyori/runtime/hiyori_free_t08.model3.json

Yang diperiksa: versi Cubism, semua file yang dirujuk model3.json ada dan tidak
korup, grup motion (Idle/Tap), dan hit area.
"""

import json
import sys
from pathlib import Path

# Bundel yang di-vendor: Cubism 4 saja (mencakup Cubism 3).
SUPPORTED_VERSIONS = {3, 4}


def find_model(target: Path) -> Path:
    if target.is_file():
        return target
    candidates = sorted(target.rglob("*model3.json")) + sorted(target.rglob("*model.json"))
    if not candidates:
        raise SystemExit(f"Tidak ada *model3.json di {target}")
    if len(candidates) > 1:
        print(f"! ada {len(candidates)} model, dipakai yang pertama")
    return candidates[0]


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)

    model_path = find_model(Path(sys.argv[1]))
    base = model_path.parent
    # utf-8-sig: banyak model3.json hasil unduh/Windows menyimpan BOM.
    data = json.loads(model_path.read_text(encoding="utf-8-sig"))

    problems: list[str] = []
    notes: list[str] = []

    version = data.get("Version")
    if version == 3:
        print("[ok] Cubism 3/4 (model3.json) — didukung")
    else:
        problems.append(
            f"Version field = {version!r}; file ini bukan model3.json Cubism 3/4."
        )

    if "FileReferences" not in data:
        problems.append("Tidak ada FileReferences — ini bukan format yang didukung.")
        print("\n".join("  " + p for p in problems))
        return 1

    refs = data["FileReferences"]

    # Cubism 2 memakai .moc + .mtn; bundel kita hanya Cubism 4.
    if refs.get("Moc", "").endswith(".moc"):
        problems.append(
            "Model Cubism 2 (.moc + .mtn) TIDAK didukung bundel ini. "
            "Butuh pixi-live2d-display/lib/cubism2 + live2d.min.js."
        )

    required = ["Moc"]
    optional = ["Physics", "Pose", "DisplayInfo", "UserData"]
    for key in required:
        if not refs.get(key):
            problems.append(f"FileReferences.{key} kosong (wajib)")
    for key in optional:
        if not refs.get(key):
            notes.append(f"{key} tidak ada (opsional)")

    to_check: list[tuple[str, str]] = []
    for key in ("Moc", "Physics", "Pose", "DisplayInfo", "UserData"):
        if refs.get(key):
            to_check.append((key, refs[key]))
    for i, tex in enumerate(refs.get("Textures", [])):
        to_check.append((f"Textures[{i}]", tex))
    for i, exp in enumerate(refs.get("Expressions", []) or []):
        to_check.append((f"Expressions[{i}]", exp["File"]))
    for group, motions in (refs.get("Motions") or {}).items():
        for i, m in enumerate(motions):
            to_check.append((f"Motions.{group}[{i}]", m["File"]))

    if not refs.get("Textures"):
        problems.append("Tidak ada Textures — model tidak akan terlihat")

    for label, rel in to_check:
        path = base / rel
        if not path.is_file():
            problems.append(f"{label} hilang: {rel}")
            continue
        blob = path.read_bytes()
        if len(blob) == 0:
            problems.append(f"{label} kosong (0 byte): {rel}")
        elif blob[:5] in (b"<!DOC", b"<html"):
            problems.append(f"{label} berisi HTML (unduhan gagal): {rel}")

    groups = list((refs.get("Motions") or {}).keys())
    if not groups:
        problems.append("Tidak ada motion — karakter akan diam total")
    else:
        print(f"[ok] motion: {', '.join(groups)}")
        if not any(g in groups for g in ("Idle",)):
            notes.append("Tidak ada grup 'Idle'; karakter akan diam sampai di-tap")
        if not any(g.lower().startswith("tap") for g in groups):
            notes.append("Tidak ada grup 'Tap*'; klik tidak akan bereaksi")

    hits = [h.get("Name") for h in data.get("HitAreas", [])]
    print(f"[ok] hit area: {hits or 'tidak ada (klik tidak bereaksi)'}")
    print(f"[ok] {len(to_check)} file dirujuk")

    if notes:
        print("\ncatatan:")
        for n in notes:
            print("  -", n)

    if problems:
        print("\nMASALAH:")
        for p in problems:
            print("  x", p)
        return 1

    print(f"\nSIAP DIPAKAI. Set ASSISTANT_AVATAR=/static/live2d/<folder>/<file>.model3.json")
    print(f"  path model: {model_path.as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
