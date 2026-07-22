"""解压所有压缩包到临时目录，准备归类到 knowledge/。"""

import hashlib
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
TEMP_DIR = PROJECT_ROOT / "data" / "_extracted"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
KNOWLEDGE_DIR = PROJECT_ROOT / "knowledge"

# 7z 路径
SZ_PATH = "C:/Users/zero1/scoop/shims/7z.exe"


def extract_zip(zip_path: Path, output_dir: Path):
    """解压 zip 文件。"""
    try:
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(output_dir)
        return True
    except Exception as e:
        print(f"  ❌ ZIP 解压失败: {e}")
        return False


def extract_rar(rar_path: Path, output_dir: Path):
    """用 7z 解压 rar 文件。"""
    try:
        subprocess.run(
            [SZ_PATH, "x", str(rar_path), f"-o{output_dir}", "-y"],
            capture_output=True, timeout=120,
        )
        return True
    except Exception as e:
        print(f"  ❌ RAR 解压失败: {e}")
        return False


def find_all_archives() -> list[Path]:
    """找到所有需要解压的压缩包。"""
    archives = []
    # 根目录的 .zip/.rar
    for ext in ("*.zip", "*.rar"):
        archives.extend(PROJECT_ROOT.glob(ext))
    # data/raw/ 下的 .zip/.rar
    for ext in ("*.zip", "*.rar"):
        archives.extend(RAW_DIR.rglob(ext))
    # 排除已解压过的产物
    return sorted(set(archives))


def extract_all():
    """第一轮解压所有压缩包。"""
    archives = find_all_archives()
    print(f"找到 {len(archives)} 个压缩包\n")

    for i, archive in enumerate(archives, 1):
        rel = archive.relative_to(PROJECT_ROOT)
        size = archive.stat().st_size / 1024 / 1024
        print(f"[{i}/{len(archives)}] {rel} ({size:.1f} MB)")

        # 输出目录保持相对路径结构
        out_dir = TEMP_DIR / archive.parent.relative_to(PROJECT_ROOT) / archive.stem
        if out_dir.exists():
            print(f"  → 已存在，跳过")
            continue

        out_dir.mkdir(parents=True, exist_ok=True)

        if archive.suffix == ".zip":
            ok = extract_zip(archive, out_dir)
        elif archive.suffix == ".rar":
            ok = extract_rar(archive, out_dir)
        else:
            ok = False

        if ok:
            print(f"  → 解压到 {out_dir.relative_to(TEMP_DIR)}")

    print(f"\n第一轮解压完成。临时目录: {TEMP_DIR}")


def extract_nested(output_dir: Path):
    """递归解压嵌套的压缩包。"""
    extracted = 0
    for archive in list(output_dir.rglob("*.zip")) + list(output_dir.rglob("*.rar")):
        try:
            # 跳过已存在的
            target = archive.parent / f"_{archive.stem}"
            if target.exists():
                continue

            print(f"  嵌套解压: {archive.relative_to(output_dir)}")
            target.mkdir(exist_ok=True)

            if archive.suffix == ".zip":
                with zipfile.ZipFile(archive) as z:
                    z.extractall(target)
            elif archive.suffix == ".rar":
                subprocess.run(
                    [SZ_PATH, "x", str(archive), f"-o{target}", "-y"],
                    capture_output=True, timeout=120,
                )

            # 解压后删除原压缩包
            archive.unlink()
            extracted += 1
        except Exception as e:
            print(f"  ❌ 嵌套解压失败: {archive.name}: {e}")

    return extracted


def process_nested():
    """递归处理嵌套压缩包直到全部解压。"""
    total = 0
    while True:
        n = extract_nested(TEMP_DIR)
        if n == 0:
            break
        total += n
        print(f"  本轮解压 {n} 个嵌套包")
    print(f"共解压 {total} 个嵌套压缩包")

    # 统计解压后的文件
    all_files = list(TEMP_DIR.rglob("*"))
    files = [f for f in all_files if f.is_file()]
    print(f"\n解压后共 {len(files)} 个文件")


if __name__ == "__main__":
    extract_all()
    process_nested()
