"""Regression checks for clear failed health-test reports."""
import unittest
from pathlib import Path
from video_rip_studio.diagnostics import check_comparison_results

ROOT = Path(__file__).resolve().parents[1]

class DiagnosticsSourceTests(unittest.TestCase):
    def test_health_failure_has_stage_and_traceback(self):
        text = (ROOT / 'video_rip_studio' / 'diagnostics.py').read_text(encoding='utf-8')
        self.assertIn("error=str(exc) or repr(exc)", text)
        self.assertIn("traceback=details", text)
        self.assertIn("stage=stage", text)

    def test_comparison_count_supports_multiple_gpu_encoders(self):
        text = (ROOT / 'video_rip_studio' / 'diagnostics.py').read_text(encoding='utf-8')
        self.assertIn("window.gpu_capabilities.values()", text)
        self.assertNotIn("(3 if window.gpu.available else 2)", text)


    def test_cpu_comparison_failure_has_useful_details(self):
        jobs = [
            {'status': 'completed', 'encoder': 'libx265'},
            {'status': 'failed', 'encoder': 'libx265', 'error': 'FFmpeg exit 1; example.log'},
            {'status': 'completed', 'encoder': 'hevc_nvenc'},
        ]
        with self.assertRaisesRegex(RuntimeError, 'FFmpeg exit 1; example.log'):
            check_comparison_results(jobs)

    def test_gpu_failure_is_reported_but_not_cpu_failure(self):
        jobs = [
            {'status': 'completed', 'encoder': 'libx265'},
            {'status': 'completed', 'encoder': 'libx265'},
            {'status': 'failed', 'encoder': 'hevc_qsv', 'error': 'driver unavailable'},
        ]
        warnings = check_comparison_results(jobs)
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]['error'], 'driver unavailable')

    def test_missing_comparison_jobs_fails(self):
        with self.assertRaisesRegex(RuntimeError, 'eksik'):
            check_comparison_results([{'status': 'completed', 'encoder': 'libx265'}])

    def test_windows_script_prints_health_report(self):
        text = (ROOT / 'test-windows.ps1').read_text(encoding='utf-8')
        self.assertIn("delivery\\test-artifacts\\self-test.json", text)
        self.assertIn("Get-Content -LiteralPath $reportFile", text)

if __name__ == '__main__':
    unittest.main()
