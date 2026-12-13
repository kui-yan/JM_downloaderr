"""
构建安卓 APK（自动使用 .toolchain 里的便携 JDK / Android SDK / Gradle）：

    .venv\\Scripts\\python.exe android\\tools\\build.py                 # 调试版 + 正式版（debug/release）
    .venv\\Scripts\\python.exe android\\tools\\build.py release        # 只构建 release
    .venv\\Scripts\\python.exe android\\tools\\build.py test           # 运行单元测试
    .venv\\Scripts\\python.exe android\\tools\\build.py --network-test # 运行需要联网的接口测试

环境变量 JAVA_HOME / ANDROID_HOME 已设置时优先使用它们。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ANDROID_DIR = Path(__file__).resolve().parent.parent
ROOT = ANDROID_DIR.parent
TOOLCHAIN = ROOT / ".toolchain"


def find_java_home() -> str | None:
    env = os.environ.get("JAVA_HOME")
    if env and Path(env, "bin", "java.exe").exists():
        return env
    local = TOOLCHAIN / "jdk17"
    if (local / "bin" / "java.exe").exists():
        return str(local)
    return None


def find_android_sdk() -> str | None:
    env = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if env and Path(env, "platform-tools").exists():
        return env
    local = TOOLCHAIN / "android-sdk"
    if (local / "platform-tools").exists():
        return str(local)
    return None


def main(argv: list[str]) -> int:
    java_home = find_java_home()
    sdk = find_android_sdk()
    if java_home is None or sdk is None:
        print("找不到 JDK 17 或 Android SDK，请先运行: python android/tools/setup_toolchain.py")
        return 1

    env = dict(os.environ)
    env["JAVA_HOME"] = java_home
    env["ANDROID_HOME"] = sdk
    env["ANDROID_SDK_ROOT"] = sdk
    env["PATH"] = str(Path(java_home) / "bin") + os.pathsep + env.get("PATH", "")
    (ANDROID_DIR / "local.properties").write_text(f"sdk.dir={Path(sdk).as_posix()}\n", encoding="utf-8")

    gradlew = ANDROID_DIR / ("gradlew.bat" if os.name == "nt" else "gradlew")
    gradle = str(gradlew) if gradlew.exists() else str(
        TOOLCHAIN / "gradle" / "gradle-8.13" / ("bin/gradle.bat" if os.name == "nt" else "bin/gradle"))
    if not gradlew.exists() and not Path(gradle).exists():
        print("找不到 gradlew，请先运行: python android/tools/setup_toolchain.py")
        return 1

    cmd = [gradle]
    if not gradlew.exists():
        cmd += ["wrapper", "--gradle-version", "8.13", "--distribution-type", "bin"]
        subprocess.call(cmd, cwd=str(ANDROID_DIR), env=env)
        cmd = [str(gradlew)]

    args = argv[1:] or ["assembleDebug", "assembleRelease"]
    tasks: list[str] = []
    for arg in args:
        if arg == "release":
            tasks.append(":app:assembleRelease")
        elif arg == "test":
            tasks.append(":app:testDebugUnitTest")
        elif arg == "--network-test":
            tasks.append("-Djm.test.network=true")
        else:
            tasks.append(arg)
    cmd += tasks + ["--console=plain"]
    print(" ".join(cmd))
    code = subprocess.call(cmd, cwd=str(ANDROID_DIR), env=env)

    if code == 0 and any("assemble" in t for t in tasks):
        for variant in ("debug", "release"):
            apk = ANDROID_DIR / "app" / "build" / "outputs" / "apk" / variant / f"app-{variant}.apk"
            if apk.exists():
                print(f"APK: {apk}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
