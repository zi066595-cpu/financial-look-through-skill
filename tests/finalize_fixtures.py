#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试夹具定稿工具。

为每个证据生成可归档的文本副本、计算 SHA-256 并写回 dossier，
使 V15（档案完整性）可在离线环境复算。夹具全部为虚构教学数据。

用法：python tests/finalize_fixtures.py
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scripts"))
import flt_core as core

# 故意制造哈希错误的证据（用于 F017 用例）
BAD_HASH = {
    "case-004-data-quality": {"EV-0002"},
}


def main():
    fixtures = HERE / "fixtures"
    for path in sorted(fixtures.glob("case-*.json")):
        dossier = json.loads(path.read_text(encoding="utf-8"))
        case = path.stem
        ev_dir = fixtures / "evidence" / case
        ev_dir.mkdir(parents=True, exist_ok=True)
        for ev in dossier.get("evidence", []):
            eid = ev["evidence_id"]
            body = (
                "FLT FIXTURE EVIDENCE (SYNTHETIC, NOT REAL DATA)\n"
                "evidence_id: %s\nsource_name: %s\nsource_type: %s\nreport_date: %s\n"
                "page_number: %s\n---\n%s\n"
                % (eid, ev.get("source_name"), ev.get("source_type"),
                   ev.get("report_date"), ev.get("page_number"), ev.get("original_text"))
            )
            target = ev_dir / ("%s.txt" % eid)
            target.write_text(body, encoding="utf-8", newline="\n")
            digest = core.sha256_file(target)
            if eid in BAD_HASH.get(case, set()):
                digest = "f" * 64
            ev["archive"] = {
                "file_path": "evidence/%s/%s.txt" % (case, eid),
                "sha256": digest,
                "captured_at": "2026-12-10T10:00:00+08:00",
                "mime_type": "text/plain",
                "bytes": target.stat().st_size,
            }
            ev.setdefault("status", "ARCHIVED")
        path.write_text(json.dumps(dossier, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
        coverage = core.compute_coverage(dossier)
        print("%-28s 证据 %2d 条；重算覆盖率 已识别=%s 已穿透=%s 未穿透=%s 未披露=%s" % (
            case, len(dossier.get("evidence", [])),
            coverage["identified_ratio"], coverage["penetrated_ratio"],
            coverage["unpenetrable_ratio"], coverage["undisclosed_ratio"]))
    print("完成。所有证据副本位于 tests/fixtures/evidence/<case>/。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
