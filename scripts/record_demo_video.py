"""Automated Playwright Demo Walkthrough Recorder using Brave Browser + live FastAPI server."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = ROOT / "artifacts"
VIDEO_TMP_DIR = ARTIFACTS_DIR / "video_tmp"
FINAL_VIDEO = ARTIFACTS_DIR / "demo_walkthrough.webm"
BRAVE_PATH = "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"


def wait_for_server(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError(f"Server did not become ready at {url}")


def main() -> None:
    if not Path(BRAVE_PATH).exists():
        raise FileNotFoundError(f"Brave Browser not found at {BRAVE_PATH}")

    VIDEO_TMP_DIR.mkdir(parents=True, exist_ok=True)
    for old in VIDEO_TMP_DIR.glob("*.webm"):
        old.unlink()

    uvicorn_bin = str(ROOT / ".venv" / "bin" / "uvicorn")
    server = subprocess.Popen(
        [uvicorn_bin, "src.api.app:app", "--host", "127.0.0.1", "--port", "8011"],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_for_server("http://127.0.0.1:8011/api/overview")

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=BRAVE_PATH, headless=True)
            context = browser.new_context(
                viewport={"width": 1280, "height": 720},
                record_video_dir=str(VIDEO_TMP_DIR),
                record_video_size={"width": 1280, "height": 720},
            )
            page = context.new_page()
            page.goto("http://127.0.0.1:8011", wait_until="networkidle")
            page.wait_for_timeout(1500)

            # 1. Overview & Baseline Run
            page.click("#btn-run-clean")
            page.wait_for_timeout(2500)
            page.evaluate("window.scrollTo(0, 350)")
            page.wait_for_timeout(2000)
            page.evaluate("window.scrollTo(0, 0)")

            # 2. Quality Gates & DPDP Probe
            page.click("button[data-tab='quality']")
            page.wait_for_timeout(2200)
            page.evaluate("window.scrollTo(0, 360)")
            page.wait_for_timeout(1200)
            page.select_option("#probe-preset", "pii_conflict")
            page.wait_for_timeout(600)
            page.click("button:has-text('Run Quality Gate Check')")
            page.wait_for_timeout(2500)
            page.evaluate("window.scrollTo(0, 750)")
            page.wait_for_timeout(2000)

            # 3. Feature Store & Safeguards
            page.evaluate("window.scrollTo(0, 0)")
            page.click("button[data-tab='features']")
            page.wait_for_timeout(2500)
            page.evaluate("window.scrollTo(0, 350)")
            page.wait_for_timeout(2000)

            # 4. Personalized Plans, Evaluation Rubrics & RBAC
            page.evaluate("window.scrollTo(0, 0)")
            page.click("button[data-tab='plans']")
            page.wait_for_timeout(2200)
            # Switch RBAC from L&D Partner to Manager
            page.select_option("#plan-role-select", "manager")
            page.wait_for_timeout(2000)
            # Switch through Case 2 (Promotion) and Case 3 (GenAI PoC)
            page.select_option("#plan-emp-select", "EMP-102")
            page.wait_for_timeout(2200)
            page.select_option("#plan-emp-select", "EMP-103")
            page.wait_for_timeout(2200)
            page.select_option("#plan-emp-select", "EMP-101")
            page.wait_for_timeout(1200)
            page.click("button:has-text('Sign Off / Approve Plan (Manager)')")
            page.wait_for_timeout(2000)

            # 5. Live Work-Schedule Disruption Recalculation & Rollback
            page.click("button[data-tab='schedule']")
            page.wait_for_timeout(1500)
            page.select_option("#evt-emp", "EMP-101")
            page.select_option("#evt-type", "RELEASE_CRUNCH")
            page.fill("#evt-weeks", "2,3")
            page.fill("#evt-hours", "1.5")
            page.wait_for_timeout(800)
            page.click("#btn-trigger-event")
            page.wait_for_timeout(3200)
            page.click("button:has-text('Rollback Active Plan to v1')")
            page.wait_for_timeout(2200)

            # 6. Versioning, Lineage & Drift Monitor
            page.click("button[data-tab='governance']")
            page.wait_for_timeout(2200)
            page.evaluate("window.scrollTo(0, 400)")
            page.wait_for_timeout(2500)

            video_path = page.video.path()
            context.close()
            browser.close()

        shutil.move(video_path, FINAL_VIDEO)
        shutil.rmtree(VIDEO_TMP_DIR, ignore_errors=True)
        print(f"Recorded demo walkthrough video: {FINAL_VIDEO} ({FINAL_VIDEO.stat().st_size / 1024:.1f} KB)")
    finally:
        server.terminate()
        server.wait(timeout=5)


if __name__ == "__main__":
    main()
