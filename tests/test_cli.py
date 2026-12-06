"""Integracione provere kroz javnu komandnu liniju i odvojene procese."""

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def launch(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-m", "son", *map(str, args)],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True, text=True, timeout=30,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)
        return result

    def test_new_process_resumes_same_keys_messages_order_and_result(self):
        zero = self.root / "zero.json"
        middle = self.root / "middle.json"
        whole = self.root / "whole"
        split = self.root / "split"
        self.launch("run", 5, 2, "faulty", "--seed", 17, "--delay", 0,
                    "--output", self.root / "start", "--stop-after", 0, "--checkpoint", zero)
        self.launch("resume", zero, "--output", whole, "--delay", 0,
                    "--checkpoint", self.root / "whole.json")
        for limit, src in [(1, zero), (8, middle)]:
            self.launch("resume", src, "--output", split, "--delay", 0,
                        "--stop-after", limit, "--checkpoint", middle)
        self.launch("resume", middle, "--output", split, "--delay", 0,
                    "--checkpoint", self.root / "split.json")
        self.assertEqual((self.root / "whole.json").read_bytes(), (self.root / "split.json").read_bytes())
        expected_names = {"simulation.log", *(f"node-{i}.log" for i in range(5))}
        self.assertEqual({f.name for f in split.glob("*.log")}, expected_names)
        for name in expected_names:
            self.assertEqual((whole / name).read_bytes(), (split / name).read_bytes(), name)

    def test_invalid_command_inputs(self):
        for args in [
            ("run", 0, 0, "honest"), ("run", 1, 1, "honest"),
            ("run", 2, 0, "faulty"), ("run", 3, 4, "faulty"),
            ("run", 3, -1, "honest"), ("run", 3, 0, "honest", "--delay", "nan"),
            ("run", 3, 0, "honest", "--delay", "inf"),
            ("run", 3, 0, "honest", "--stop-after", -1),
            ("run", 2, 0, "honest", "--mode", "other"),
            ("resume", self.root / "missing.json"),
        ]:
            with self.subTest(args=args):
                self.launch(*args, "--output", self.root / "logs", ok=False)
        self.assertFalse((self.root / "logs").exists())

    def test_checkpoint_before_requested_position_is_required_for_earlier_stop(self):
        snap = self.root / "state.json"
        self.launch("run", 3, 0, "honest", "--seed", 1, "--delay", 0,
                    "--output", self.root / "logs", "--stop-after", 1, "--checkpoint", snap)
        self.launch("resume", snap, "--delay", 0, "--output", self.root / "out",
                    "--stop-after", 0, ok=False)
        self.assertFalse((self.root / "out").exists())

    def test_checkpoint_and_log_path_collision_is_rejected_before_running(self):
        out = self.root / "out"
        for name in ("simulation.log", "node-0.log", ".son-managed-logs.json"):
            self.launch("run", 1, 0, "honest", "--output", out, "--checkpoint", out / name, ok=False)
        self.assertFalse(out.exists())

    def test_completed_snapshot_works_in_new_directory(self):
        snap = self.root / "done.json"
        out = self.root / "result"
        self.launch("run", 1, 1, "faulty", "--delay", 0, "--checkpoint", snap, "--output", out)
        clone = self.root / "clone"
        self.launch("resume", snap, "--output", clone, "--delay", 0)
        for name in ("simulation.log", "node-0.log"):
            self.assertEqual((out / name).read_bytes(), (clone / name).read_bytes())

    def test_console_and_node_logs_account_for_each_delivery(self):
        out = self.root / "all"
        result = self.launch("run", 5, 2, "faulty", "--seed", 7, "--output", out, "--delay", 0)
        self.assertEqual(result.stdout, (out / "simulation.log").read_text(encoding="utf-8"))
        deliveries = {}
        for line in result.stdout.splitlines():
            match = re.match(r"Isporuka #(\d+): čvor (\d+) šalje čvoru (\d+); (.*)", line)
            if match:
                seq, sender, receiver, detail = match.groups()
                deliveries[int(seq)] = (int(receiver), sender, detail)
        self.assertEqual(list(deliveries), list(range(1, 39)))
        for node in range(5):
            lines = (out / f"node-{node}.log").read_text(encoding="utf-8").splitlines()
            expected = [f"Prijem #{seq}: od čvora {sender}; {detail}"
                        for seq, (receiver, sender, detail) in deliveries.items() if receiver == node]
            self.assertEqual([line for line in lines if line.startswith("Prijem #")], expected)
            self.assertIn(lines[-1], result.stdout.splitlines())
            self.assertIn(f"Čvor {node}:", lines[-1])
