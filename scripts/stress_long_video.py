"""长视频压力测试（PRD Phase 8 步骤 1/5，机制验证为主）。

1. 用 ffmpeg 把 tests/fixtures/media/test.mov 循环拼接并重编码 480p，
   合成约 target_minutes 分钟的长视频（data/stress/，不进 Git）；
2. 通过真实 API 创建 Shot 分析任务，验证：
   - POST 立即返回（长任务不阻塞 API）；
   - 任务进行中 GET /api/projects 等只读端点延迟 < 1s；
   - 任务完成后结构完整（shots 数量随长度增长）。

模型阶段不在此跑（假 Port 单测已覆盖）。
用法：先启动 uvicorn，再 .venv/bin/python scripts/stress_long_video.py
"""

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000/api"
STRESS_DIR = PROJECT_ROOT / "data" / "stress"


def api(method: str, path: str, body: dict | None = None, timeout: float = 30):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read())
    return payload, (time.perf_counter() - t0)


def build_long_video(target_minutes: float) -> Path:
    STRESS_DIR.mkdir(parents=True, exist_ok=True)
    out = STRESS_DIR / f"long_{int(target_minutes)}min_480p.mov"
    if out.is_file():
        print(f"[skip] 合成素材已存在: {out}")
        return out
    src = PROJECT_ROOT / "tests/fixtures/media/test.mov"
    copies = max(2, int(target_minutes * 60 / 64.33 + 0.5))
    print(f"[gen] concat {copies} 段（约 {copies * 64.33 / 60:.1f} 分钟）→ {out}")
    lst = STRESS_DIR / "concat.txt"
    lst.write_text("".join(f"file '{src}'\n" for _ in range(copies)), encoding="utf-8")
    cmd = [
        "/usr/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-f", "concat", "-safe", "0", "-i", str(lst),
        "-vf", "scale=-2:480", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "28", "-an", str(out),
    ]
    t0 = time.perf_counter()
    subprocess.run(cmd, check=True, capture_output=True)
    print(f"[gen] done in {time.perf_counter() - t0:.1f}s, {out.stat().st_size / 1e6:.1f}MB")
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target-minutes", type=float, default=20)
    parser.add_argument("--skip-generate", action="store_true")
    args = parser.parse_args()

    video = build_long_video(args.target_minutes)

    print("\n[1] 创建项目/媒体/探测")
    project, dt = api("POST", "/projects", {"name": f"stress {args.target_minutes}min"})
    media, dt = api(
        "POST", f"/projects/{project['id']}/media", {"source_uri": str(video)}
    )
    print(f"    media={media['id'][:8]}… import={dt*1000:.0f}ms")
    _, dt = api("POST", f"/media/{media['id']}/probe", timeout=120)
    print(f"    probe={dt*1000:.0f}ms")

    print("\n[2] 启动 Shot 分析，测 POST 响应与在跑期间 API 延迟")
    t0 = time.perf_counter()
    run, dt_post = api("POST", f"/media/{media['id']}/analysis-runs", {})
    print(f"    POST analysis-runs = {dt_post*1000:.0f}ms（应 <1000ms）")

    latencies = []
    status = "queued"
    while status in ("queued", "running"):
        for path in ("/projects", f"/analysis-runs/{run['id']}"):
            _, dt = api("GET", path, timeout=30)
            latencies.append(dt)
        time.sleep(0.4)
        payload, _ = api("GET", f"/analysis-runs/{run['id']}")
        status = payload["status"]
    total = time.perf_counter() - t0

    print(f"\n[3] 完成: status={status} 总耗时={total:.1f}s 轮询次数={len(latencies)}")
    if latencies:
        print(f"    在跑期间 GET 延迟: mean={statistics.fmean(latencies)*1000:.0f}ms "
              f"max={max(latencies)*1000:.0f}ms")
    scenes, _ = api("GET", f"/analysis-runs/{run['id']}/scenes")
    print(f"    scenes={len(scenes)}")

    ok = (
        status == "succeeded"
        and dt_post < 1.0
        and latencies
        and max(latencies) < 1.0
        and len(scenes) > 100  # 20min 素材应有数百 shot
    )
    print(f"\n结果: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
