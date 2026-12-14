"""Task 19 — Full 24-Step Isolated Browser End-to-End & Offline Demo Verification.

Starts an isolated Django server backed by a temporary SQLite DB and temporary
CCES_ARTIFACT_ROOT (never modifying official db.sqlite3 or private_artifacts/),
pre-seeds a single compatible ExtractionCache entry for V1_ND135_2_7_6_0 (zero
Gemini API calls), blocks ALL external Internet URLs in Chrome CDP to verify
Offline Demo Readiness, and executes all 24 workflow steps via real browser clicks
with Actual Pellet 2.3.1, Django ORM, CostEngineService, and ReportingService.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tests.e2e_browser_workflow import SimpleCDP, find_browser

OUT_DIR = PROJECT_ROOT / "tmp" / "task19_system_testing"
TEST_PORT = 8019
CDP_PORT = 9239


def _seed_isolated_env(env: dict[str, str], cache_dir: Path) -> None:
    """Run migrate, import_cces_dataset, create temp Analyst user, and seed 1 compatible cache entry."""
    py = sys.executable
    subprocess.run([py, str(PROJECT_ROOT / "manage.py"), "migrate", "--noinput"], env=env, check=True)
    subprocess.run([py, str(PROJECT_ROOT / "manage.py"), "import_cces_dataset"], env=env, check=True)

    seed_script = f"""
import json
from pathlib import Path
from django.contrib.auth import get_user_model
from cces_app.views import ensure_cces_groups
from src.extraction.client import ExtractionCache, ExtractionClientConfig, LLMCompletionResult
from src.extraction.dataset_loader import DatasetLoader, OFFICIAL_DATASET_SHA256
from src.extraction.service import ExtractionService

U = get_user_model()
analyst_g, _ = ensure_cces_groups()
u, _ = U.objects.get_or_create(username='e2e_analyst', defaults={{'first_name': 'E2E', 'last_name': 'Analyst'}})
u.set_password('E2eSyntheticPass!2026')
u.save()
u.groups.add(analyst_g)

loader = DatasetLoader(Path({str(PROJECT_ROOT / 'data' / 'input' / 'Legal_Compliance_Dataset_v2.xlsx')!r}), expected_sha256=OFFICIAL_DATASET_SHA256)
prov = loader.provisions['V1_ND135_2_7_6_0']
cfg = ExtractionClientConfig()

payload = {{
    "is_compliance_cost": True,
    "justification": "Synthetic E2E cache entry grounded verbatim in V1_ND135_2_7_6_0.",
    "needs_context": False,
    "cross_references": [],
    "obligations": [
        {{
            "subjects": [{{"raw": "Tổ chức, cá nhân", "standard": "Enterprise"}}],
            "actions": [{{"raw": "gửi thông báo", "standard": "FilingAction"}}],
            "frequency_raw": "trước khi lắp đặt",
            "frequency_standard": "OneTimeFrequency",
            "documents": ["Mẫu số 04"],
            "submission_methods": ["Hybrid"],
            "deadline": None,
            "legal_conditions": "công suất dưới 100 kW",
            "official_fee_vnd": None,
            "evidence_text": prov.provision_text[:120].strip(),
            "is_compliance_cost": True,
        }}
    ],
}}

class _SeedMock:
    provider = cfg.resolved_provider()
    model_name = cfg.resolved_model_name()
    temperature = 0.0
    def extract_raw(self, s, u): return json.dumps(payload, ensure_ascii=False)
    def extract_completion(self, s, u):
        raw = self.extract_raw(s, u)
        return LLMCompletionResult(raw, self.provider, self.model_name, self.model_name, "seed-1", 100, 80, 180, 1, 0)

svc = ExtractionService(client=_SeedMock(), cache=ExtractionCache(Path({str(cache_dir)!r})))
res = svc.extract_provision(prov, analysis_run_id="seed_warmup")
assert res["validation_status"] in ("VALID", "REVIEW_REQUIRED"), res.get("validation_errors")
print("SEEDED_CACHE_OK", _SeedMock.provider, _SeedMock.model_name, res["validation_status"])
"""
    subprocess.run([py, str(PROJECT_ROOT / "manage.py"), "shell", "-c", seed_script], env=env, check=True)


def _wait_js(cdp: SimpleCDP, expr: str, timeout: float = 35.0, poll: float = 0.5):
    try:
        return _wait_js_inner(cdp, expr, timeout, poll)
    except TimeoutError as exc:
        err_txt = cdp.eval_js("document.getElementById('new-calc-error')?.innerText || ''")
        main_txt = (cdp.eval_js("document.getElementById('results-main')?.innerText || document.body.innerText") or "")[:300]
        raise TimeoutError(f"{exc} | err={err_txt!r} | body={main_txt!r}") from exc


def _wait_js_inner(cdp: SimpleCDP, expr: str, timeout: float = 35.0, poll: float = 0.5):
    deadline = time.time() + timeout
    while time.time() < deadline:
        val = cdp.eval_js(expr)
        if val:
            return val
        time.sleep(poll)
    raise TimeoutError(f"Timed out waiting for JS condition: {expr}")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cces_task19_iso_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        iso_db = tmp_path / "isolated_e2e.sqlite3"
        iso_artifacts = tmp_path / "private_artifacts"
        iso_cache = iso_artifacts / "extraction_cache"
        iso_artifacts.mkdir(parents=True, exist_ok=True)

        env = os.environ.copy()
        env["CCES_DB_PATH"] = str(iso_db)
        env["CCES_ARTIFACT_ROOT"] = str(iso_artifacts)
        env["CCES_EXTRACTION_CACHE_DIR"] = str(iso_cache)
        env["DJANGO_DEBUG"] = "true"

        _seed_isolated_env(env, iso_cache)

        server = subprocess.Popen(
            [sys.executable, str(PROJECT_ROOT / "manage.py"), "runserver", f"127.0.0.1:{TEST_PORT}", "--noreload"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        chrome_proc = None
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            for _ in range(30):
                try:
                    with opener.open(f"http://127.0.0.1:{TEST_PORT}/api/health/", timeout=2) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.3)

            user_data = tempfile.mkdtemp(prefix="cces_t19_chrome_")
            chrome_proc = subprocess.Popen(
                [
                    find_browser(), "--headless=new", "--disable-gpu", "--no-first-run",
                    "--no-default-browser-check", f"--remote-debugging-port={CDP_PORT}",
                    f"--user-data-dir={user_data}", "--window-size=1440,900", "about:blank",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            ws_url = None
            for _ in range(30):
                try:
                    with opener.open(f"http://127.0.0.1:{CDP_PORT}/json", timeout=2) as r:
                        page = next((t for t in json.loads(r.read().decode()) if t.get("type") == "page"), None)
                        if page and page.get("webSocketDebuggerUrl"):
                            ws_url = page["webSocketDebuggerUrl"]
                            break
                except Exception:
                    time.sleep(0.3)
            assert ws_url, "Chrome CDP failed to start"

            cdp = SimpleCDP(ws_url)
            cdp.call("Page.enable")
            cdp.call("Runtime.enable")
            cdp.call("Network.enable")
            # OFFLINE DEMO VERIFICATION: block ALL external CDN/font URLs
            cdp.call("Network.setBlockedURLs", {"urls": ["https://*", "*cdn.jsdelivr.net*", "*fonts.googleapis.com*", "*fonts.gstatic.com*"]})
            cdp.set_viewport(1440, 900)

            base = f"http://127.0.0.1:{TEST_PORT}"
            steps_log: dict[str, object] = {"offline_external_blocked": True, "synthetic_workflow": True}

            # Step 1: Login via real form + CSRF
            cdp.call("Page.navigate", {"url": f"{base}/login/"})
            _wait_js(cdp, "document.readyState === 'complete' && Boolean(window.CCES) && Boolean(document.getElementById('login-submit'))")
            time.sleep(0.5)
            cdp.eval_js("""
                document.getElementById('username').value = 'e2e_analyst';
                document.getElementById('password').value = 'E2eSyntheticPass!2026';
                document.getElementById('login-submit').click();
            """)
            _wait_js(cdp, "window.location.pathname === '/'")
            steps_log["step01_login"] = "PASS"

            # Steps 2-4: Select Document Version -> Select V1_ND135_2_7_6_0 -> Create AnalysisRun
            cdp.call("Page.navigate", {"url": f"{base}/documents/"})
            _wait_js(cdp, "Boolean(document.querySelector('input.prov-chk[value=\"V1_ND135_2_7_6_0\"]'))")
            cdp.eval_js("""
                const chk = document.querySelector('input.prov-chk[value="V1_ND135_2_7_6_0"]');
                chk.click();
                document.getElementById('btn-create-run').click();
            """)
            _wait_js(cdp, "window.location.pathname.startsWith('/analyses/ar_')")
            run_id = cdp.eval_js("window.location.pathname.split('/').filter(Boolean).pop()")
            steps_log["step02_04_create_run"] = run_id

            # Steps 5-9: Prepare Legal Knowledge (CACHE_ONLY -> ExtractionService -> KG -> ACTUAL PELLET 2.3.1 -> READY)
            _wait_js(cdp, "Boolean(document.getElementById('btn-run-prepare'))")
            cdp.eval_js("document.getElementById('btn-run-prepare').click();")
            _wait_js(cdp, "document.body.innerText.includes('Sẵn sàng') && Boolean(document.querySelector('a[href^=\"/review/rev_\"]'))", timeout=45.0)
            rev1_href = cdp.eval_js("document.querySelector('a[href^=\"/review/rev_\"]').getAttribute('href')")
            rev1_id = rev1_href.strip("/").split("/")[-1]
            steps_log["step05_09_prepare_actual_pellet"] = rev1_id
            cdp.screenshot(OUT_DIR / "e2e_01_workspace_ready_offline.png")

            # Steps 10-13: Open Knowledge Review -> Edit fact -> Save & Re-run Actual Pellet -> New Revision
            cdp.call("Page.navigate", {"url": base + rev1_href})
            _wait_js(cdp, "Boolean(document.querySelector('.edit-cond'))")
            cdp.eval_js("""
                const inp = document.querySelector('.edit-cond');
                inp.value = 'công suất dưới 100 kW (đã rà soát E2E)';
                inp.dispatchEvent(new Event('input', {bubbles: true}));
                document.getElementById('btn-save-edits').click();
            """)
            _wait_js(cdp, f"document.getElementById('revision-selector').value && document.getElementById('revision-selector').value !== {json.dumps(rev1_id)}", timeout=45.0)
            rev2_id = cdp.eval_js("document.getElementById('revision-selector').value")
            steps_log["step10_13_review_edit_pellet_refresh"] = {"rev1": rev1_id, "rev2": rev2_id}

            # Steps 14-15: Select CONFIRMED_COST + scope_complete -> Confirm Revision
            _wait_js(cdp, "Boolean(document.getElementById('prov-decision-select'))")
            cdp.eval_js("""
                const sel = document.getElementById('prov-decision-select');
                sel.value = 'CONFIRMED_COST';
                sel.dispatchEvent(new Event('change', {bubbles: true}));
                document.getElementById('chk-scope-complete').click();
                document.getElementById('confirm-notes').value = 'E2E synthetic verification';
                document.getElementById('btn-confirm-revision').click();
            """)
            _wait_js(cdp, "document.body.innerText.includes('Đã xác nhận')", timeout=20.0)
            steps_log["step14_15_confirm_revision"] = rev2_id
            cdp.screenshot(OUT_DIR / "e2e_02_review_confirmed_offline.png")

            # Steps 16-17: Configure Parameters -> Save ParameterConfiguration
            cdp.call("Page.navigate", {"url": f"{base}/parameters/{rev2_id}/"})
            _wait_js(cdp, "Boolean(document.querySelector('.param-val-input[data-key=\"hourly_wage\"]'))")
            cdp.eval_js("""
                const vals = {hourly_wage: '80000', preparation_time_hours: '3', travel_time_hours: '1', service_cost: '50000'};
                for (const [k, v] of Object.entries(vals)) {
                  const inp = document.querySelector(`.param-val-input[data-key="${k}"]`);
                  inp.value = v;
                  inp.dispatchEvent(new Event('input', {bubbles: true}));
                }
                document.getElementById('scenario-name').value = 'E2E Production Scenario';
                document.getElementById('btn-save-config').click();
            """)
            _wait_js(cdp, "Boolean(document.querySelector('a[href^=\"/results/?configuration_id=\"]'))", timeout=15.0)
            results_href = cdp.eval_js("document.querySelector('a[href^=\"/results/?configuration_id=\"]').getAttribute('href')")
            steps_log["step16_17_save_params"] = results_href

            # Steps 18-19: Run PRODUCTION CalculationRun -> Verify 370.000 VND (Complete)
            cdp.call("Page.navigate", {"url": base + results_href})
            _wait_js(cdp, "Boolean(document.getElementById('new-calc-config')?.value) && !document.querySelector('#new-calc-mode option[value=\"PRODUCTION\"]').disabled")
            cdp.eval_js("""
                document.getElementById('new-calc-mode').value = 'PRODUCTION';
                document.getElementById('new-calc-basis').value = 'PER_EVENT_PER_ENTITY';
                document.getElementById('btn-run-calc').click();
            """)
            _wait_js(cdp, "document.getElementById('results-main').innerText.includes('370.000')", timeout=25.0)
            calc_id = cdp.eval_js("document.getElementById('calc-run-selector').value")
            steps_log["step18_19_production_calculation"] = {"calc_id": calc_id, "amount_shown": "370.000 VND"}
            cdp.screenshot(OUT_DIR / "e2e_03_results_production_offline.png")

            # Step 20: Traceability
            trace_href = cdp.eval_js("document.querySelector('a[href^=\"/trace/\"]').getAttribute('href')")
            cdp.call("Page.navigate", {"url": base + trace_href})
            _wait_js(cdp, "document.querySelectorAll('.cces-trace-node').length === 5 && document.body.innerText.includes('370.000')")
            steps_log["step20_traceability"] = "PASS (5 nodes, 370.000 VND)"
            cdp.screenshot(OUT_DIR / "e2e_04_traceability_offline.png")

            # Step 21: KG Explorer (Cytoscape.js offline!)
            cdp.call("Page.navigate", {"url": f"{base}/graph/{calc_id}/"})
            _wait_js(cdp, "document.getElementById('graph-stats').textContent.includes('thực thể') && !document.getElementById('graph-stats').textContent.startsWith('0 thực thể')")
            steps_log["step21_kg_explorer_offline"] = cdp.eval_js("document.getElementById('graph-stats').textContent")
            cdp.screenshot(OUT_DIR / "e2e_05_graph_explorer_offline.png")

            # Step 22: Verify CSV & JSON export via browser fetch (same session)
            export_check = cdp.eval_js(f"""(async () => {{
                const c = await fetch('/api/calculation-runs/{calc_id}/export/?format=csv');
                const j = await fetch('/api/calculation-runs/{calc_id}/export/?format=json');
                const ct = await c.text();
                return {{csv_ok: c.ok && ct.includes('370000') && ct.includes('CONFIRMED'), json_ok: j.ok}};
            }})()""")
            assert export_check["csv_ok"] and export_check["json_ok"], f"Export check failed: {export_check}"
            steps_log["step22_exports"] = export_check

            # Step 23: Reopen History (/reports/)
            cdp.call("Page.navigate", {"url": f"{base}/reports/"})
            _wait_js(cdp, f"document.body.innerText.includes({json.dumps(calc_id)})")
            steps_log["step23_reports_history"] = "PASS"

            # Step 24: Logout
            cdp.eval_js("document.getElementById('cces-logout-btn').click();")
            _wait_js(cdp, "window.location.pathname.startsWith('/login')")
            steps_log["step24_logout"] = "PASS"

            steps_log["console_errors"] = cdp.console_errors
            steps_log["exceptions"] = cdp.exceptions
            assert not cdp.console_errors, f"Console errors in offline E2E: {cdp.console_errors}"
            assert not cdp.exceptions, f"JS exceptions in offline E2E: {cdp.exceptions}"
            cdp.close()

            # Verify DB records & on-disk artifacts inside isolated temp dir
            verify_db = subprocess.check_output(
                [
                    sys.executable, str(PROJECT_ROOT / "manage.py"), "shell", "-c",
                    "from cces_app.models import AnalysisRun, KnowledgeRevision, ParameterConfiguration, CalculationRun; "
                    "print(AnalysisRun.objects.count(), KnowledgeRevision.objects.count(), "
                    "KnowledgeRevision.objects.filter(review_status='SUPERSEDED').count(), "
                    "KnowledgeRevision.objects.filter(review_status='CONFIRMED').count(), "
                    "ParameterConfiguration.objects.count(), CalculationRun.objects.count())",
                ],
                env=env,
                text=True,
            ).strip().splitlines()[-1]
            steps_log["isolated_db_counts"] = verify_db
            assert verify_db == "1 2 1 1 1 1", f"Unexpected DB counts: {verify_db}"

            (OUT_DIR / "e2e_full_24step_offline_result.json").write_text(
                json.dumps(steps_log, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(json.dumps(steps_log, ensure_ascii=False, indent=2))
        finally:
            if chrome_proc:
                chrome_proc.terminate()
                try:
                    chrome_proc.wait(timeout=5)
                except Exception:
                    chrome_proc.kill()
            server.terminate()
            try:
                server.wait(timeout=5)
            except Exception:
                server.kill()


if __name__ == "__main__":
    main()
