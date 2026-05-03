from __future__ import annotations

import platform
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.schemas.build_verification import ToolchainStatus


def detect_toolchain(root: Path | None = None) -> ToolchainStatus:
    os_raw = platform.system()
    os_name = _normalized_os(os_raw)
    warnings: list[str] = []
    git_available = _available("git")
    java_available = _available("java")
    gradle_available = _available("gradle")
    xcodebuild_available = _available("xcodebuild")
    xcrun_available = _available("xcrun")
    ios_simulator_available = False

    if os_name == "macos" and xcrun_available:
        ios_simulator_available = _ios_simulator_available()
    if os_name == "windows":
        warnings.append("iOS build verification is skipped on Windows; macOS + Xcode are required.")
    if os_name != "macos":
        warnings.append("xcodebuild verification requires macOS.")
    elif not xcodebuild_available:
        warnings.append("xcodebuild was not found; install Xcode command line tools.")
    if not java_available:
        warnings.append("Java was not found; Android/KMP command builds are unavailable.")
    if not gradle_available:
        warnings.append("Gradle was not found globally; generated Gradle wrappers may still work if present.")

    wrapper_available = _wrapper_available(root) if root else False
    android_build_possible = java_available and (gradle_available or wrapper_available)
    kmp_build_possible = android_build_possible
    ios_build_possible = os_name == "macos" and xcodebuild_available

    return ToolchainStatus(
        os_name=os_name,
        os_raw=os_raw,
        architecture=platform.machine(),
        python_version=sys.version.split()[0],
        is_windows=os_name == "windows",
        is_macos=os_name == "macos",
        is_linux=os_name == "linux",
        git_available=git_available,
        java_available=java_available,
        gradle_available=gradle_available,
        xcodebuild_available=xcodebuild_available,
        xcrun_available=xcrun_available,
        ios_simulator_available=ios_simulator_available,
        android_build_possible=android_build_possible,
        ios_build_possible=ios_build_possible,
        kmp_build_possible=kmp_build_possible,
        warnings=warnings,
        detected_at=datetime.now(UTC).isoformat(),
    )


def _normalized_os(value: str) -> str:
    lowered = value.lower()
    if lowered.startswith("win"):
        return "windows"
    if lowered == "darwin":
        return "macos"
    if lowered == "linux":
        return "linux"
    return "unknown"


def _available(command: str) -> bool:
    return shutil.which(command) is not None


def _wrapper_available(root: Path | None) -> bool:
    if not root or not root.exists():
        return False
    return any((root / name).exists() for name in ["gradlew", "gradlew.bat"])


def _ios_simulator_available() -> bool:
    try:
        result = subprocess.run(
            ["xcrun", "simctl", "list", "devices", "available"],
            cwd=str(Path.cwd()),
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and "iPhone" in result.stdout
