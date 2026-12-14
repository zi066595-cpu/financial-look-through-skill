#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SHA-256 清单生成与校验。"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core

SKIP_DIRS = {"__pycache__", ".git", ".idea"}
SKIP_NAMES = {
    "SHA256SUMS.txt", "SHA256SUMS-external.txt", "VERSION.json",
    # 复核产物自身不进入清单，避免"生成即改变清单"的哈希循环
    "PACKAGE-VERIFY.json",
    "ACCEPTANCE-REPORT.docx", "financial-look-through-v1.1.0.zip",
}


def collect_files(root):
    files = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name == "PACKAGE-VERIFY.json":
            continue
        if path.name in SKIP_NAMES and path.parent == root:
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.as_posix())


def relative(path, root):
    return path.relative_to(root).as_posix()


def write_manifest(root, out_path):
    lines = []
    for path in collect_files(root):
        lines.append("%s  %s" % (core.sha256_file(path), relative(path, root)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(lines)


def check_manifest(root, manifest_path):
    entries = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        digest, rel = line.split("  ", 1)
        entries[rel] = digest
    problems = []
    actual = set()
    for path in collect_files(root):
        rel = relative(path, root)
        actual.add(rel)
        expected = entries.get(rel)
        if expected is None:
            problems.append("清单缺少文件：%s" % rel)
            continue
        if core.sha256_file(path) != expected:
            problems.append("哈希不符：%s" % rel)
    for rel in sorted(set(entries) - actual):
        problems.append("文件缺失：%s" % rel)
    return len(entries), problems


def write_version_json(root, out_path, version="1.2.1", revision="DELIVERY-REPAIR-01", created_at=None):
    """生成 VERSION.json：覆盖除自身与 SHA256SUMS.txt 之外的全部文件。"""
    files = []
    for path in collect_files(root):
        files.append({
            "path": relative(path, root),
            "size": path.stat().st_size,
            "sha256": core.sha256_file(path),
        })
    if created_at is None:
        from datetime import date
        created_at = date.today().isoformat()
    payload = {
        "project": "Financial Look-through",
        "version": version,
        "revision": revision,
        "created_at": created_at,
        "file_count": len(files),
        "total_size_bytes": sum(f["size"] for f in files),
        "files": files,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return len(files), payload["total_size_bytes"]


def main():
    parser = argparse.ArgumentParser(description="FLT SHA-256 清单")
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="SHA256SUMS.txt")
    parser.add_argument("--check", action="store_true", help="校验已有清单")
    parser.add_argument("--version-json", default=None,
                        help="同时生成 VERSION.json（逐文件 path/size/sha256）")
    parser.add_argument("--version", default="1.2.1")
    parser.add_argument("--revision", default="DELIVERY-REPAIR-01")
    parser.add_argument("--created-at", default=None,
                        help="VERSION.json 的 created_at；默认取本机当天日期")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    manifest = Path(args.out)
    if not manifest.is_absolute():
        manifest = root / args.out

    if args.check:
        if not manifest.exists():
            print("清单不存在：%s" % manifest, file=sys.stderr)
            return 2
        count, problems = check_manifest(root, manifest)
        print("校验 %d 条记录：%s" % (count, "通过" if not problems else "失败"))
        for item in problems:
            print("  - %s" % item)
        return 0 if not problems else 1

    count = write_manifest(root, manifest)
    print("已生成 %s（%d 个文件）" % (manifest, count))
    if args.version_json:
        vpath = Path(args.version_json)
        if not vpath.is_absolute():
            vpath = root / args.version_json
        vcount, vbytes = write_version_json(root, vpath, args.version, args.revision, args.created_at)
        print("已生成 %s（%d 个文件 / %d 字节）" % (vpath, vcount, vbytes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
