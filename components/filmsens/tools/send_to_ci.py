#!/usr/bin/env python3
"""命令行交接工具：导出 FilmSens 交接包，或直接幂等发送到 CI。

示例：
  python tools/send_to_ci.py ../../data/filmsens/projects/film_xxx \
      --export-only out/handoff.json
  python tools/send_to_ci.py ../../data/filmsens/projects/film_xxx \
      --ci-url http://127.0.0.1:8000 --token "$FILMSENS_CI_TOKEN"
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ci_handoff import (  # noqa: E402
    HandoffError,
    build_handoff,
    export_handoff_file,
    get_ci_import,
    send_to_ci,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="FilmSens → Cinematic Intelligence 交接")
    parser.add_argument("project_dir", help="FilmSens 项目目录（含 meta.json / shots.json）")
    parser.add_argument("--ci-url", default=os.environ.get("FILMSENS_CI_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--token", default=os.environ.get("FILMSENS_CI_TOKEN", ""))
    parser.add_argument("--export-only", metavar="FILE", help="仅导出交接 JSON，不发送")
    parser.add_argument("--media-uri", help="覆盖发送的媒体路径（跨 Windows/WSL 时使用）")
    parser.add_argument("--status", metavar="EXPORT_ID", help="查询先前发送的 CI 导入状态")
    args = parser.parse_args()
    try:
        if args.status:
            print(json.dumps(get_ci_import(args.status, args.ci_url, token=args.token), ensure_ascii=False, indent=2))
            return 0
        if args.export_only:
            payload = export_handoff_file(args.project_dir, args.export_only, media_uri=args.media_uri)
            print(json.dumps({
                "export_id": payload["export_id"],
                "shots": len(payload["shots"]),
                "transcription": payload["transcription"]["status"],
                "segments": len(payload["transcription"]["segments"]),
                "output": args.export_only,
            }, ensure_ascii=False, indent=2))
            return 0
        payload = build_handoff(args.project_dir, media_uri=args.media_uri)
        response = send_to_ci(payload, args.ci_url, token=args.token or None)
        print(json.dumps({
            "export_id": payload["export_id"],
            "shots": len(payload["shots"]),
            "transcription": payload["transcription"]["status"],
            "ci": response,
        }, ensure_ascii=False, indent=2))
        return 0
    except HandoffError as exc:
        print(f"交接失败: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
