"""环境自检脚本（Phase 0 交付物，D-03：用 .venv/bin/python 运行）。

检查 PRD §6 记录的环境基线是否仍然成立，输出事实清单。
"""

import importlib.metadata as im
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))


def check(label: str, ok: bool, detail: str = "") -> bool:
    mark = "OK " if ok else "FAIL"
    print(f"[{mark}] {label}" + (f" — {detail}" if detail else ""))
    return ok


def main() -> int:
    failures = 0

    print("== Python 环境 ==")
    venv = PROJECT_ROOT / ".venv"
    in_venv = Path(sys.prefix).resolve() == venv.resolve()
    failures += not check(
        "Python 在 .venv 内", in_venv, f"sys.prefix={sys.prefix}"
    )
    failures += not check(
        "Python 3.12.x", sys.version_info[:2] == (3, 12), sys.version.split()[0]
    )

    print("\n== 关键依赖 ==")
    for pkg, spec in [
        ("torch", "2.10"),
        ("transformers", "5.2"),
        ("fastapi", None),
        ("sqlalchemy", None),
        ("alembic", None),
        ("psycopg", None),
        ("pydantic", None),
    ]:
        try:
            ver = im.version(pkg)
            ok = spec is None or ver.startswith(spec)
            failures += not check(pkg, ok, ver)
        except im.PackageNotFoundError:
            failures += not check(pkg, False, "未安装")

    print("\n== 系统工具（PRD §16.3：显式使用 /usr/bin/ffmpeg、/usr/bin/ffprobe）==")
    for tool, expect in [("ffmpeg", "8."), ("ffprobe", "8.")]:
        path = f"/usr/bin/{tool}"
        if not Path(path).exists():
            failures += not check(path, False, "未找到")
            continue
        out = subprocess.run(
            [path, "-version"], capture_output=True, text=True, check=False
        ).stdout
        ver = out.splitlines()[0] if out else "?"
        failures += not check(path, expect in ver, ver)
        shadow = shutil.which(tool)
        if shadow and Path(shadow).resolve() != Path(path).resolve():
            print(f"[WARN] PATH 中的 {tool} 指向 {shadow}，与 {path} 不同，调用时须用绝对路径")

    print("\n== GPU ==")
    smi = shutil.which("nvidia-smi")
    if smi is None:
        failures += not check("nvidia-smi", False, "未找到")
    else:
        out = subprocess.run(
            [smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
        failures += not check("GPU", bool(out), out.replace("\n", "; "))

    print("\n== 数据库 ==")
    try:
        import psycopg

        from app.config import get_settings

        url = get_settings().database_url.replace("+psycopg", "", 1)
        with psycopg.connect(url) as conn:
            ver = conn.execute("SELECT version()").fetchone()[0]
        failures += not check("PostgreSQL 连接", True, ver.split(" on ")[0])
    except Exception as exc:
        failures += not check("PostgreSQL 连接", False, str(exc))

    print("\n== 模型缓存 ==")
    hf_cache = Path.home() / ".cache" / "huggingface" / "hub"
    wemm = hf_cache / "models--tencent--WeMM-Video-2B"
    failures += not check("WeMM-Video-2B 缓存", wemm.exists(), str(wemm))

    print("\n== 测试素材 ==")
    test_mov = PROJECT_ROOT / "tests" / "fixtures" / "media" / "test.mov"
    failures += not check("tests/fixtures/media/test.mov", test_mov.exists())

    print(f"\n结果：{'全部通过' if failures == 0 else f'{failures} 项失败'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
