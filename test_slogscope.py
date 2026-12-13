"""Unit + end-to-end tests for SlogScope. Run: python3 -m unittest discover -s tests -v"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import slogscope as ss  # noqa: E402


class TestParsing(unittest.TestCase):
    def test_slog2info_named_severity(self):
        r = ss.parse_line(
            "Dec 12 08:00:03.123    620    2  ERROR     sensorhub       "
            "i2c read timeout", 1)
        self.assertTrue(r.parsed)
        self.assertEqual(r.severity, 2)
        self.assertEqual(r.process, "sensorhub")
        self.assertEqual(r.pid, 620)
        self.assertEqual(r.message, "i2c read timeout")
        self.assertEqual(r.timestamp.hour, 8)

    def test_slog2info_numeric_severity(self):
        r = ss.parse_line(
            "Dec 12 08:00:03.000    410    1  3         io-pkt          "
            "link flap", 1)
        self.assertEqual(r.severity, 3)
        self.assertEqual(r.severity_name, "WARNING")

    def test_iso_format(self):
        r = ss.parse_line(
            "2026-12-12T08:00:01.500Z [CRITICAL] sensorhub(620/1): stalled", 1)
        self.assertTrue(r.parsed)
        self.assertEqual(r.severity, 1)
        self.assertEqual(r.pid, 620)
        self.assertEqual(r.tid, 1)

    def test_bracket_format(self):
        r = ss.parse_line("[08:00:01.000] <WARNING> canbus: frame dropped", 1)
        self.assertEqual(r.severity, 3)
        self.assertEqual(r.process, "canbus")

    def test_json_lines(self):
        r = ss.parse_line(json.dumps({
            "timestamp": "2026-12-12T08:00:01", "severity": "ERROR",
            "process": "ota-agent", "pid": 700, "message": "checksum mismatch"}), 1)
        self.assertTrue(r.parsed)
        self.assertEqual(r.severity, 2)
        self.assertEqual(r.process, "ota-agent")

    def test_unparsed_fallback_keeps_line(self):
        r = ss.parse_line("something odd happened, error while reading", 7)
        self.assertFalse(r.parsed)
        self.assertEqual(r.severity, 2)
        self.assertEqual(r.line_no, 7)

    def test_severity_names_roundtrip(self):
        for value, name in ss.SEVERITY_NAMES.items():
            self.assertEqual(ss.parse_severity(name), value)
            self.assertEqual(ss.parse_severity(str(value)), value)
        self.assertIsNone(ss.parse_severity("banana"))
        self.assertIsNone(ss.parse_severity("9"))

    def test_normalize_groups_volatile_numbers(self):
        a = ss.normalize_message("can frame dropped, error counter 40")
        b = ss.normalize_message("can frame dropped, error counter 75")
        self.assertEqual(a, b)


class TestAnalysis(unittest.TestCase):
    def _fault_records(self):
        text = (ROOT / "samples" / "sensor-fault.log").read_text()
        return ss.parse_log(text)

    def test_healthy_log_scores_high_no_anomalies(self):
        records = ss.parse_log((ROOT / "samples" / "boot-healthy.log").read_text())
        a = ss.analyze(records, "boot-healthy.log")
        self.assertGreaterEqual(a.health_score, 90)
        self.assertEqual(a.health_grade, "A")
        self.assertEqual(a.anomalies, [])

    def test_fault_log_detects_all_anomaly_kinds(self):
        a = ss.analyze(self._fault_records(), "sensor-fault.log")
        kinds = {x.kind for x in a.anomalies}
        for expected in ("burst", "repeat", "gap", "escalation",
                         "watchdog", "deadline", "log-loss"):
            self.assertIn(expected, kinds, f"missing anomaly kind {expected}")
        self.assertLess(a.health_score, 55)

    def test_severity_and_process_counts(self):
        a = ss.analyze(self._fault_records(), "x")
        self.assertGreater(a.severity_counts["ERROR"], 10)
        self.assertEqual(max(a.process_counts, key=a.process_counts.get),
                         "sensorhub")
        self.assertTrue(a.timeline)

    def test_health_score_bounds(self):
        from collections import Counter
        self.assertEqual(ss.health_score(Counter(), []), 100)
        self.assertEqual(ss.health_score(Counter({0: 99, 1: 99, 2: 999}), []), 0)

    def test_baseline_diff_new_and_resolved(self):
        healthy = ss.parse_log((ROOT / "samples" / "boot-healthy.log").read_text())
        fault = self._fault_records()
        diff = ss.diff_baseline(fault, healthy)
        self.assertGreater(len(diff["new_errors"]), 0)
        diff2 = ss.diff_baseline(healthy, fault)
        self.assertEqual(diff2["new_errors"], [])
        self.assertGreater(len(diff2["resolved_errors"]), 0)

    def test_redact(self):
        out = ss.redact("lease 192.168.1.50 mac aa:bb:cc:dd:ee:ff /home/jef/x")
        self.assertNotIn("192.168", out)
        self.assertNotIn("aa:bb", out)
        self.assertNotIn("/home/jef", out)


class TestWritersAndCli(unittest.TestCase):
    def _run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "slogscope.py"), *args],
            capture_output=True, text=True)

    def test_cli_writes_all_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            proc = self._run_cli(
                "analyze", str(ROOT / "samples" / "sensor-fault.log"),
                "--baseline", str(ROOT / "samples" / "boot-healthy.log"),
                "--out", str(out), "--redact")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            for name in ("report.html", "report.json", "summary.md",
                         "annotated.log", "timeline.csv"):
                self.assertTrue((out / name).is_file(), name)
            payload = json.loads((out / "report.json").read_text())
            self.assertIn("baseline_diff", payload)
            self.assertGreater(len(payload["anomalies"]), 0)
            annotated = (out / "annotated.log").read_text()
            self.assertIn(">>> [ANOMALY:", annotated)
            self.assertIn("Health score", (out / "summary.md").read_text())
            self.assertIn("SlogScope report", (out / "report.html").read_text())

    def test_ci_gate_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            fault = str(ROOT / "samples" / "sensor-fault.log")
            healthy = str(ROOT / "samples" / "boot-healthy.log")
            self.assertEqual(self._run_cli(
                "analyze", fault, "--out", tmp, "--fail-on", "error"
            ).returncode, 2)
            self.assertEqual(self._run_cli(
                "analyze", healthy, "--out", tmp, "--fail-on", "error"
            ).returncode, 0)
            self.assertEqual(self._run_cli(
                "analyze", fault, "--baseline", healthy, "--out", tmp,
                "--fail-on", "new-errors").returncode, 2)
            self.assertEqual(self._run_cli(
                "analyze", healthy, "--baseline", fault, "--out", tmp,
                "--fail-on", "new-errors").returncode, 0)

    def test_missing_file_is_clean_error(self):
        proc = self._run_cli("analyze", "/nonexistent/nope.log")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("cannot read input", proc.stderr)

    def test_empty_log_is_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty.log"
            empty.write_text("\n\n")
            proc = self._run_cli("analyze", str(empty), "--out", tmp)
            self.assertEqual(proc.returncode, 1)


if __name__ == "__main__":
    unittest.main()
