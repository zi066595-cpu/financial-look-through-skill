#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付包完整性复核（v1.2.1-DELIVERY-REPAIR-01）。

独立遍历 root 下全部文件，重算 SHA-256 与字节数，同时对比：
  1) SHA256SUMS.txt（`<sha256>  <relpath>` 每行一条）
  2) VERSION.json（files[] 内 path/size/sha256）
并检查遗漏文件、多余记录、重复路径、大小不符、哈希不符；可选复核 ZIP。

用法：
  python scripts/verify_package.py --root . [--zip ../FLT-v1.2.1-DELIVERY-REPAIR-01.zip] [--out PACKAGE-VERIFY.json]
退出码：0 全部通过；1 存在差异。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

SELF_EXCLUDED = {"SHA256SUMS.txt", "VERSION.json", "reports/PACKAGE-VERIFY.json"}
EXCLUSION_NOTE = ("SHA256SUMS.txt、VERSION.json 与 reports/PACKAGE-VERIFY.json 为清单/复核产物本身，"
                  "不进入自身覆盖范围；ZIP 哈希在打包后单独计算，记录于随包 .sha256 与项目根报告目录。")
IGNORED_DIRS = {"__pycache__", ".pytest_cache", ".git"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_files(root: Path):
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part in IGNORED_DIRS for part in p.parts):
            continue
        if p.name.endswith(".pyc"):
            continue
        yield p


def load_sums(path: Path):
    rows = {}
    duplicates = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        digest, rel = parts[0].lower(), parts[1].strip().lstrip("*").replace("\\", "/")
        if rel in rows:
            duplicates.append(rel)
        rows[rel] = digest
    return rows, duplicates


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--zip", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    root = Path(args.root).resolve()
    sums_path = root / "SHA256SUMS.txt"
    version_path = root / "VERSION.json"
    for required in (sums_path, version_path):
        if not required.exists():
            print(json.dumps({"error": "%s 不存在" % required.name}, ensure_ascii=False))
            return 1

    actual = {}
    on_disk = set()
    for p in iter_files(root):
        rel = p.relative_to(root).as_posix()
        on_disk.add(rel)
        if rel in SELF_EXCLUDED:
            continue
        actual[rel] = {"size": p.stat().st_size, "sha256": sha256_file(p)}

    sums, dup_paths = load_sums(sums_path)
    version = json.loads(version_path.read_text(encoding="utf-8"))
    vfiles = {}
    vdup = []
    for row in version.get("files", []):
        rel = str(row.get("path", "")).replace("\\", "/")
        if rel in vfiles:
            vdup.append(rel)
        vfiles[rel] = {"size": row.get("size"), "sha256": str(row.get("sha256", "")).lower()}

    all_paths = set(actual) | set(sums) | set(vfiles)
    missing_files, extra_records, size_mismatch, sha_mismatch = [], [], [], []
    for rel in sorted(all_paths):
        a = actual.get(rel)
        s = sums.get(rel)
        v = vfiles.get(rel)
        if a is None:
            missing_files.append(rel)
            continue
        if s is None or v is None:
            extra_records.append({"path": rel, "in_sums": s is not None, "in_version": v is not None})
            continue
        if s != a["sha256"] or v["sha256"] != a["sha256"]:
            sha_mismatch.append({"path": rel, "actual": a["sha256"], "sums": s, "version": v["sha256"]})
        if v["size"] not in (None, a["size"]):
            size_mismatch.append({"path": rel, "actual": a["size"], "version": v["size"]})

    payload = {
        "generated_at": "2026-12-12",
        "root": str(root),
        "self_excluded": sorted(SELF_EXCLUDED),
        "self_exclusion_note": EXCLUSION_NOTE,
        "counts": {
            "actual_files": len(actual),
            "sums_records": len(sums),
            "version_records": len(vfiles),
            "actual_total_bytes": sum(x["size"] for x in actual.values()),
        },
        "checks": {
            "missing_files": missing_files,
            "extra_records": extra_records,
            "duplicate_paths": sorted(set(dup_paths) | set(vdup)),
            "size_mismatch": size_mismatch,
            "sha256_mismatch": sha_mismatch,
        },
        "list_hashes": {
            "SHA256SUMS.txt": sha256_file(sums_path),
            "VERSION.json": sha256_file(version_path),
        },
    }

    if args.zip:
        zip_path = Path(args.zip)
        if zip_path.exists():
            with zipfile.ZipFile(zip_path) as zf:
                names = [n for n in zf.namelist() if not n.endswith("/")]
            payload["zip"] = {
                "path": str(zip_path),
                "sha256": sha256_file(zip_path),
                "size_bytes": zip_path.stat().st_size,
                "entry_count": len(names),
            }
            payload["checks"]["zip_entries_not_on_disk"] = sorted(
                n for n in names
                if n not in on_disk and n.split("/", 1)[-1] not in on_disk
            )[:20]
            payload["checks"]["disk_files_not_in_zip"] = sorted(
                rel for rel in on_disk
                if rel not in names and rel not in {
                    n.split("/", 1)[-1] for n in names
                }
            )[:20]

    failed = any(payload["checks"][k] for k in
                 ("missing_files", "extra_records", "duplicate_paths", "size_mismatch", "sha256_mismatch"))
    payload["result"] = "FAIL" if failed else "PASS"
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
