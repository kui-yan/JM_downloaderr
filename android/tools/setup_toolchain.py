"""
一次性准备安卓开发环境（全部放在项目根目录的 .toolchain 下，不改动系统环境）：

    .venv\\Scripts\\python.exe android\\tools\\setup_toolchain.py

会下载并解压：
  - JDK 17（Temurin，清华镜像）
  - Android SDK 命令行工具 → 再安装 platform-tools / platforms;android-35 / build-tools;35.0.0
  - Gradle 8.13（腾讯镜像）
"""

from __future__ import annotations

import os
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TOOLCHAIN = ROOT / ".toolchain"

JDK_URL = "https://mirrors.tuna.tsinghua.edu.cn/Adoptium/17/jdk/x64/windows/OpenJDK17U-jdk_x64_windows_hotspot_17.0.21.1_2.zip"
CMDLINE_TOOLS_URL = "https://dl.google.com/android/repository/commandlinetools-win-11076708_latest.zip"
GRADLE_URL = "https://mirrors.cloud.tencent.com/gradle/gradle-8.13-bin.zip"


def download(url: str, target: Path) -> None:
    if target.exists() and target.stat().st_size > 1_000_000:
        print(f"已存在，跳过下载: {target.name}")
        return
    print(f"下载 {url}")
    tmp = target.with_suffix(".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(target)


def unzip(zip_path: Path, dest: Path) -> None:
    print(f"解压 {zip_path.name} → {dest}")
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(dest)


def main() -> int:
    dl = TOOLCHAIN / "dl"
    dl.mkdir(parents=True, exist_ok=True)
    jdk = TOOLCHAIN / "jdk17"
    sdk = TOOLCHAIN / "android-sdk"
    gradle = TOOLCHAIN / "gradle" / "gradle-8.13"

    if not (jdk / "bin" / "java.exe").exists():
        archive = dl / "jdk17.zip"
        download(JDK_URL, archive)
        tmp = TOOLCHAIN / "tmp-jdk"
        unzip(archive, tmp)
        inner = next(p for p in tmp.iterdir() if p.is_dir())
        inner.replace(jdk)
        tmp.rmdir()
    java = jdk / "bin" / "java.exe"
    print("JDK:", subprocess.check_output([str(java), "-version"], text=True, stderr=subprocess.STDOUT).splitlines()[0])

    if not (sdk / "platform-tools" / "adb.exe").exists():
        archive = dl / "cmdline-tools.zip"
        download(CMDLINE_TOOLS_URL, archive)
        tmp = TOOLCHAIN / "tmp-cmd"
        unzip(archive, tmp)
        latest = sdk / "cmdline-tools" / "latest"
        latest.parent.mkdir(parents=True, exist_ok=True)
        (tmp / "cmdline-tools").replace(latest)
        tmp.rmdir()
        env = dict(os.environ, JAVA_HOME=str(jdk))
        sdkmanager = latest / "bin" / "sdkmanager.bat"
        print("接受 SDK 许可证并安装 platform-tools / android-35 / build-tools 35.0.0")
        licenses = subprocess.run(f'yes | "{sdkmanager}" --sdk_root="{sdk}" --licenses', shell=True, env=env, capture_output=True)
        install = subprocess.run(
            [str(sdkmanager), f"--sdk_root={sdk}", "platform-tools", "platforms;android-35", "build-tools;35.0.0"],
            env=env, capture_output=True,
        )
        if install.returncode != 0:
            print(install.stdout.decode("utf-8", "ignore"))
            print(install.stderr.decode("utf-8", "ignore"))
            return install.returncode

    if not (gradle / "bin" / "gradle.bat").exists():
        archive = dl / "gradle.zip"
        download(GRADLE_URL, archive)
        tmp = TOOLCHAIN / "tmp-gradle"
        unzip(archive, tmp)
        (tmp / "gradle-8.13").replace(gradle)
        tmp.rmdir()

    for archive in dl.glob("*.zip"):
        archive.unlink()
    print("完成。现在可以运行: python android/tools/build.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
