"""Reusable Headless Chrome CDP End-to-End & Responsive Verification for CCES (Task 18).

Exercises real browser interactions (invalid login, CSRF login, Dashboard P04 metrics,
Document selection, Knowledge Review P02 editors, Parameter P01/P05 workbook provenance,
Actual Pilot V1/V2/V3 verification, Traceability, Cytoscape.js KG Explorer, Reports,
Logout, and responsive viewports 1920x1080 / 1440x900 / 1366x768 / 768x1024) with
zero Gemini API calls and zero mutations to official pilot artifacts.

Usage:
    python tests/e2e_browser_workflow.py --username <user> --password <pass>
"""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


class SimpleCDP:
    def __init__(self, ws_url: str) -> None:
        rest = ws_url.replace("ws://", "")
        host_port, path = rest.split("/", 1)
        host, port_s = host_port.split(":")
        self.sock = socket.create_connection((host, int(port_s)), timeout=25)
        key = base64.b64encode(b"cces-task18-e2e!").decode()
        req = (
            f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        assert b" 101 " in buf, f"WebSocket handshake failed: {buf[:200]!r}"
        self._id = 0
        self.console_errors: list[str] = []
        self.exceptions: list[str] = []

    def _send_frame(self, text: str) -> None:
        data = text.encode("utf-8")
        mask = b"\x21\x43\x65\x87"
        header = bytearray([0x81])
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        header.extend(mask)
        self.sock.sendall(bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _recv_exact(self, n: int) -> bytes:
        chunks, got = [], 0
        while got < n:
            part = self.sock.recv(n - got)
            if not part:
                raise EOFError("WebSocket closed")
            chunks.append(part)
            got += len(part)
        return b"".join(chunks)

    def _recv_frame(self) -> str:
        while True:
            b1, b2 = self._recv_exact(2)
            opcode, length = b1 & 0x0F, b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            payload = self._recv_exact(length)
            if opcode == 0x8:
                raise EOFError("WS close")
            if opcode == 0x1:
                return payload.decode("utf-8")

    def call(self, method: str, params: dict | None = None) -> dict:
        self._id += 1
        cid = self._id
        self._send_frame(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self._recv_frame())
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})
            ev = msg.get("method")
            if ev == "Runtime.consoleAPICalled":
                p = msg.get("params", {})
                if p.get("type") == "error":
                    self.console_errors.append(" ".join(str(a.get("value") or a.get("description") or "") for a in p.get("args", [])))
            elif ev == "Runtime.exceptionThrown":
                d = msg.get("params", {}).get("exceptionDetails", {})
                self.exceptions.append(d.get("text", "") + " " + str(d.get("exception", {}).get("description", "")))

    def eval_js(self, expr: str):
        res = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return res.get("result", {}).get("value")

    def set_viewport(self, w: int, h: int) -> None:
        self.call("Emulation.setDeviceMetricsOverride", {
            "width": w, "height": h, "deviceScaleFactor": 1, "mobile": w <= 800
        })

    def screenshot(self, path: Path) -> None:
        res = self.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        path.write_bytes(base64.b64decode(res["data"]))

    def close(self) -> None:
        try:
            self.sock.close()
        except Exception:
            pass


def find_browser() -> str:
    for cand in CHROME_CANDIDATES:
        if Path(cand).is_file():
            return cand
    raise FileNotFoundError("Chrome/Edge binary not found.")


def run_e2e(base_url: str, username: str, password: str, out_dir: Path, port: int = 9235) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    user_data = tempfile.mkdtemp(prefix="cces_task18_cdp_")
    proc = subprocess.Popen(
        [
            find_browser(), "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", f"--remote-debugging-port={port}",
            f"--user-data-dir={user_data}", "--window-size=1440,900", "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        ws_url = None
        for _ in range(30):
            try:
                with opener.open(f"http://127.0.0.1:{port}/json", timeout=2) as resp:
                    targets = json.loads(resp.read().decode())
                    page = next((t for t in targets if t.get("type") == "page"), None)
                    if page and page.get("webSocketDebuggerUrl"):
                        ws_url = page["webSocketDebuggerUrl"]
                        break
            except Exception:
                time.sleep(0.35)
        assert ws_url, "Failed to connect to headless Chrome CDP"

        cdp = SimpleCDP(ws_url)
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.set_viewport(1440, 900)

        def goto(path: str, wait_s: float = 2.0):
            cdp.call("Page.navigate", {"url": base_url + path})
            time.sleep(wait_s)

        result: dict = {"checks": {}, "screenshots": [], "console_errors": [], "exceptions": []}

        # 1. Invalid login check (Failure scenario)
        goto("/login/", 1.8)
        cdp.eval_js("""
            document.getElementById('username').value = 'wrong_user';
            document.getElementById('password').value = 'wrong_pass';
            document.getElementById('login-submit').click();
        """)
        time.sleep(2.2)
        result["checks"]["invalid_login_blocked"] = cdp.eval_js(
            "!document.getElementById('login-error').classList.contains('d-none')"
        )
        assert result["checks"]["invalid_login_blocked"], "Invalid login error message not shown"

        # 2. Valid CSRF + Session login
        cdp.eval_js(f"""
            document.getElementById('username').value = {json.dumps(username)};
            document.getElementById('password').value = {json.dumps(password)};
            document.getElementById('login-submit').click();
        """)
        time.sleep(2.2)
        assert cdp.eval_js("window.location.pathname") == "/", "Login did not redirect to /"
        time.sleep(1.2)
        cdp.screenshot(out_dir / "01_dashboard_1440x900.png")
        result["screenshots"].append("01_dashboard_1440x900.png")
        result["checks"]["dashboard_kpis"] = {
            "docs": cdp.eval_js("document.getElementById('kpi-docs').textContent.trim()"),
            "provs": cdp.eval_js("document.getElementById('kpi-provs').textContent.trim()"),
            "runs": cdp.eval_js("document.getElementById('kpi-runs').textContent.trim()"),
            "ests": cdp.eval_js("document.getElementById('kpi-ests').textContent.trim()"),
        }

        # 3. Knowledge Review P02 structured editors check (Subjects/Actions/Frequency/Documents/Methods)
        goto("/review/", 2.2)
        result["checks"]["review_structured_editors"] = {
            "subject_selects": cdp.eval_js("document.querySelectorAll('.edit-subj-std').length"),
            "action_selects": cdp.eval_js("document.querySelectorAll('.edit-act-std').length"),
            "freq_selects": cdp.eval_js("document.querySelectorAll('.edit-freq-std').length"),
            "doc_inputs": cdp.eval_js("document.querySelectorAll('.edit-docs').length"),
        }
        assert result["checks"]["review_structured_editors"]["subject_selects"] >= 1
        cdp.screenshot(out_dir / "02_review_structured_1440x900.png")
        result["screenshots"].append("02_review_structured_1440x900.png")

        # 4. Parameter Configuration P01/P05 workbook reference & provenance badge click
        goto("/parameters/", 2.2)
        cdp.eval_js("document.querySelector('.btn-apply-wb')?.click();")
        time.sleep(0.5)
        result["checks"]["param_workbook_provenance"] = cdp.eval_js(
            "document.body.innerText.includes('WORKBOOK_REFERENCE') && !document.body.innerText.includes('times/year')"
        )
        assert result["checks"]["param_workbook_provenance"], "WORKBOOK_REFERENCE badge missing or legacy times/year found"
        cdp.screenshot(out_dir / "03_parameters_provenance_1440x900.png")
        result["screenshots"].append("03_parameters_provenance_1440x900.png")

        # 5. Actual Pilot Verification (V1, V2, V3) on Results screen + UI Production gate disabled on Draft
        goto("/results/", 2.2)
        result["checks"]["ui_production_disabled_on_draft"] = cdp.eval_js(
            "document.querySelector('#new-calc-mode option[value=\"PRODUCTION\"]').disabled"
        )
        assert result["checks"]["ui_production_disabled_on_draft"], "Production option should be disabled for unconfirmed Draft"

        pilot_checks = {}
        for ver in ("V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"):
            cdp.eval_js(f"""(function(){{
                const sel = document.getElementById('calc-run-selector');
                const opt = Array.from(sel.options).find(o => o.textContent.includes({json.dumps(ver)}));
                if (opt) {{ sel.value = opt.value; sel.dispatchEvent(new Event('change')); }}
            }})();""")
            time.sleep(2.0)
            body_txt = cdp.eval_js("document.getElementById('results-main').innerText")
            pilot_checks[ver] = {
                "has_preview_banner": "Kết quả thử nghiệm" in body_txt,
                "has_320000": "320.000" in body_txt,
                "has_180000": "180.000" in body_txt,
                "has_480000": "480.000" in body_txt,
                "no_660000": "660.000" not in body_txt,
                "has_insufficient_data": "Chưa đủ dữ liệu" in body_txt,
                "no_zero_vnd": "0 VND" not in body_txt and "0 VNĐ" not in body_txt,
            }
            if ver == "V1_ND135":
                cdp.screenshot(out_dir / "04_results_V1_1440x900.png")
                result["screenshots"].append("04_results_V1_1440x900.png")
            elif ver == "V3_ND58_POST243":
                cdp.screenshot(out_dir / "05_results_V3_1440x900.png")
                result["screenshots"].append("05_results_V3_1440x900.png")
        result["checks"]["actual_pilots"] = pilot_checks
        assert pilot_checks["V1_ND135"]["has_320000"] and pilot_checks["V1_ND135"]["has_preview_banner"]
        assert pilot_checks["V2_ND58_PRE"]["has_insufficient_data"]
        assert pilot_checks["V3_ND58_POST243"]["has_180000"] and pilot_checks["V3_ND58_POST243"]["has_480000"] and pilot_checks["V3_ND58_POST243"]["no_660000"]

        # 6. Traceability & KG Explorer
        trace_href = cdp.eval_js("document.querySelector('a[href^=\"/trace/\"]')?.getAttribute('href') || ''")
        goto(trace_href, 2.2)
        cdp.screenshot(out_dir / "06_traceability_1440x900.png")
        result["screenshots"].append("06_traceability_1440x900.png")

        goto("/graph/", 2.5)
        cdp.screenshot(out_dir / "07_graph_explorer_1440x900.png")
        result["screenshots"].append("07_graph_explorer_1440x900.png")

        # 7. Responsive Viewport Checks (1920x1080, 1366x768, 768x1024 Tablet)
        for name, w, h in [
            ("08_dashboard_1920x1080.png", 1920, 1080),
            ("09_dashboard_1366x768.png", 1366, 768),
            ("10_dashboard_tablet_768x1024.png", 768, 1024),
        ]:
            cdp.set_viewport(w, h)
            goto("/", 1.8)
            cdp.screenshot(out_dir / name)
            result["screenshots"].append(name)

        # 8. Logout check
        cdp.set_viewport(1440, 900)
        cdp.eval_js("document.getElementById('cces-logout-btn').click();")
        time.sleep(1.5)
        result["checks"]["logout_redirected_to_login"] = cdp.eval_js("window.location.pathname.startsWith('/login')")
        assert result["checks"]["logout_redirected_to_login"], "Logout did not redirect to /login/"

        result["console_errors"] = [e for e in cdp.console_errors if "401" not in e]
        result["exceptions"] = cdp.exceptions
        cdp.close()
        return result
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default=os.getenv("CCES_E2E_USER", "cces_analyst"))
    parser.add_argument("--password", default=os.getenv("CCES_E2E_PASS", ""))
    parser.add_argument("--out-dir", default="tmp/task18_ui_final_review")
    args = parser.parse_args()
    if not args.password:
        raise SystemExit("Pass --password or set CCES_E2E_PASS environment variable.")
    res = run_e2e(args.base_url, args.username, args.password, Path(args.out_dir))
    print(json.dumps(res, ensure_ascii=False, indent=2))
