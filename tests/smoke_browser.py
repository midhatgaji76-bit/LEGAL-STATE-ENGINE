"""Optional real-browser smoke test. Install playwright and use installed Microsoft Edge."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = {**os.environ, "LSE_DATA_DIR": tmp}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "src.api:app",
            "--host", "127.0.0.1", "--port", str(port), "--no-access-log"],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Server exited during startup.")
                try:
                    urllib.request.urlopen(url + "/health", timeout=1).close()
                    break
                except OSError:
                    time.sleep(.2)
            else:
                raise RuntimeError("Server did not start.")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True)
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                page.get_by_role("link", name="Start assessment").first.click()
                page.locator("#companyName").fill("Example Business")
                page.locator("#businessType").select_option(label="Technology / Software")
                page.locator("#website").fill("https://example.com")
                page.locator("#dataContext").fill("Customer contact details")
                for radio in page.locator('#rule3QuestionList input[value="true"]').all():
                    page.locator('label[for="' + radio.get_attribute("id") + '"]').click()
                page.locator("#noticeFile").set_input_files({
                    "name": "notice.txt", "mimeType": "text/plain",
                    "buffer": b"Withdraw consent using the settings button. Visit our website at https://example.com."
                })
                page.locator("#submitButton").click()
                page.get_by_text("Your report is saved in this browser session.").wait_for()
                assert page.locator("#findingsList article").count() == 12
                with page.expect_download() as download:
                    page.locator("#downloadReport").click()
                assert download.value.suggested_filename == "rule3-assessment.html"
                page.reload()
                page.get_by_role("link", name="Report history").click()
                page.get_by_role("button", name="Open report").click()
                page.locator("#findingsList article").first.wait_for()
                assert page.locator("#companyName").input_value() == "Example Business"
                assert page.locator("#findingsList article").count() == 12
                other = browser.new_context()
                other_page = other.new_page()
                other_page.goto(url)
                other_page.get_by_text("No reports in this session yet.").wait_for()
                assert not errors, errors
                browser.close()
            print("Browser smoke passed: intake, 12 answers, upload, findings, download, history and isolation.")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
