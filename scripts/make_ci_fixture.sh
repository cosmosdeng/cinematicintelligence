#!/usr/bin/env bash
# 合成 CI 测试素材（.github/workflows/ci.yml 调用）。
#
# 真实标注素材 test.mov 不入 Git（tests/fixtures/MANIFEST.md，CI-FIX-001）。
# 本脚本生成同规格替代品，仅供管线机制测试：
#   1920x1080 / 24fps / h264 / pcm_s24le / 1544 帧（64.333333s）/ 4 段硬切
# 断言该规格的用例：test_api_flow.test_full_media_flow、
# test_ffprobe_adapter.test_probe_real_video。
# 涉及真实标注真值的评估（scripts/evaluate_shot_boundaries.py 等）不在此复现。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FFMPEG="${FFMPEG:-/usr/bin/ffmpeg}"
FFPROBE="${FFPROBE:-/usr/bin/ffprobe}"
OUT="${1:-$ROOT/tests/fixtures/media/test.mov}"

mkdir -p "$(dirname "$OUT")"

# 4 段 x 386 帧 = 1544 帧 @24fps = 64.333333s；段间为硬切（场景检测应得 >=4 shots）
"$FFMPEG" -hide_banner -loglevel error -y \
  -f lavfi -i "testsrc2=size=1920x1080:rate=24" \
  -f lavfi -i "smptehdbars=size=1920x1080:rate=24" \
  -f lavfi -i "mandelbrot=size=1920x1080:rate=24" \
  -f lavfi -i "rgbtestsrc=size=1920x1080:rate=24" \
  -f lavfi -i "sine=frequency=440:sample_rate=48000" \
  -filter_complex \
    "[0:v]trim=end_frame=386,setpts=PTS-STARTPTS[a];\
     [1:v]trim=end_frame=386,setpts=PTS-STARTPTS[b];\
     [2:v]trim=end_frame=386,setpts=PTS-STARTPTS[c];\
     [3:v]trim=end_frame=386,setpts=PTS-STARTPTS[d];\
     [a][b][c][d]concat=n=4:v=1:a=0[v]" \
  -map "[v]" -map 4:a \
  -frames:v 1544 -t 64.333333 \
  -c:v libx264 -preset veryfast -crf 28 -pix_fmt yuv420p \
  -c:a pcm_s24le -ar 48000 \
  "$OUT"

"$FFPROBE" -hide_banner "$OUT" 2>&1 | tail -5
echo "合成完成: $OUT"
