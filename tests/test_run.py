"""Provere pokretanja, pauze, determinističkih logova i checkpoint-a."""

from contextlib import redirect_stdout
import hashlib
import json
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from son.engine import Simulation
from son.run import Runner, load_checkpoint, save_checkpoint, validate_checkpoint_path


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def sim(self, n=5, m=0, kind="honest", seed=14):
        return Simulation.new(n, m, kind, seed, "assignment")

    def test_delay_once_per_new_delivery_and_absolute_until(self):
        sim = self.sim()
        pauses = []
        runner = Runner(sim, self.root / "out", sleeper=pauses.append)
        runner.run(until=0)
        self.assertEqual(pauses, [])
        runner.run(until=2)
        self.assertEqual(pauses, [1.0, 1.0])
        runner.run(until=4)
        self.assertEqual(pauses, [1.0] * 4)
        self.assertEqual(len(sim.history), 4)
        with self.assertRaises(ValueError):
            runner.run(until=3)

    def test_zero_delay_skips_sleeper(self):
        calls = []
        runner = Runner(self.sim(3, 0), self.root / "fast", delay=0, sleeper=calls.append)
        runner.run()
        self.assertEqual(calls, [])

    def test_faulty_intermediary_error_is_logged_with_full_path(self):
        sim = self.sim(n=5, m=2)
        output = self.root / "attack"
        runner = Runner(sim, output, delay=0, stream=io.StringIO())
        runner.run()
        log = (output / "simulation.log").read_text()
        self.assertIn("greška potpisa", log)
        self.assertIn("cela putanja=[", log)
        self.assertIn(f"Napad posrednika: čvor {sim.corruptor}", log)
        self.assertTrue(any("greška potpisa" in p.read_text()
                            for p in output.glob("node-*.log")))

    def test_checkpoint_during_sleeper_is_consistent_and_repeatable(self):
        sim = self.sim()
        snap = self.root / "sleep.json"
        calls = []
        runner = None

        def sleeper(delay):
            calls.append(delay)
            if len(calls) == 1:
                save_checkpoint(runner, snap)

        runner = Runner(sim, self.root / "out", sleeper=sleeper)
        runner.run(until=2)
        restored = load_checkpoint(snap)
        self.assertEqual(len(restored.history), 0)
        self.assertEqual(len(restored.queue), 4)
        runner.run(until=3)
        self.assertEqual(len(sim.history), 3)
        self.assertEqual(calls, [1.0, 1.0, 1.0])

    def test_checkpoint_requested_inside_step_waits_for_commit_and_multiple_requests_survive(self):
        sim = self.sim()
        first, second = self.root / "one.json", self.root / "two.json"
        runner = Runner(sim, self.root / "out", delay=0)
        original = sim.step
        requested = False

        def step():
            nonlocal requested
            record = original()
            if not requested:
                requested = True
                save_checkpoint(runner, first)
                save_checkpoint(runner, second)
            return record

        sim.step = step
        runner.run(until=1)
        self.assertEqual(len(load_checkpoint(first).history), 1)
        self.assertEqual(len(load_checkpoint(second).history), 1)
        self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_empty_and_completed_simulation_writes_empty_node_logs_and_summaries(self):
        sim = self.sim(n=1, m=1, kind="faulty")
        runner = Runner(sim, self.root / "empty", delay=0)
        runner.run()
        self.assertEqual(sim.history, [])
        self.assertFalse(sim.queue)
        self.assertTrue((self.root / "empty" / "node-0.log").exists())
        text = (self.root / "empty" / "simulation.log").read_text()
        self.assertIn("Završni skupovi i odluke", text)
        self.assertIn("skup za odluku (assignment)={}", text)

    def test_resume_logs_are_byte_identical_and_console_only_shows_new_deliveries(self):
        complete_dir, split_dir = self.root / "complete", self.root / "split"
        whole = self.sim()
        full_runner = Runner(whole, complete_dir, delay=0)
        full_runner.run()

        partial = self.sim()
        first = Runner(partial, split_dir, delay=0)
        first.run(until=2)
        snapshot = self.root / "part.json"
        save_checkpoint(first, snapshot)
        resumed_sim = load_checkpoint(snapshot)
        console = io.StringIO()
        resumed = Runner(resumed_sim, split_dir, delay=0, stream=console)
        resumed.run()
        self.assertEqual(console.getvalue().count("Isporuka #"), len(resumed_sim.history) - 2)
        names = ["simulation.log", *(f"node-{i}.log" for i in range(whole.n))]
        for name in names:
            self.assertEqual((complete_dir / name).read_bytes(), (split_dir / name).read_bytes(), name)

    def test_corrupt_format_integrity_and_structure_are_rejected(self):
        runner = Runner(self.sim(), self.root / "out", delay=0)
        snapshot = self.root / "state.json"
        save_checkpoint(runner, snapshot)
        valid = json.loads(snapshot.read_text())

        bad_format = dict(valid, format="other")
        path = self.root / "format.json"
        path.write_text(json.dumps(bad_format))
        with self.assertRaises(ValueError):
            load_checkpoint(path)

        bad_hash = dict(valid, sha256="0" * 64)
        path = self.root / "hash.json"
        path.write_text(json.dumps(bad_hash))
        with self.assertRaisesRegex(ValueError, "integritet"):
            load_checkpoint(path)

        changed = json.loads(snapshot.read_text())
        changed["simulation"]["n"] = -2
        signed = {key: changed[key] for key in ("format", "version", "simulation")}
        changed["sha256"] = hashlib.sha256(
            json.dumps(signed, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        ).hexdigest()
        path = self.root / "structure.json"
        path.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "struktura"):
            load_checkpoint(path)

    def test_snapshot_is_private_atomic_style_json_and_rejects_managed_collisions(self):
        runner = Runner(self.sim(), self.root / "out", delay=0)
        snapshot = self.root / "private.json"
        save_checkpoint(runner, snapshot)
        self.assertEqual(stat.S_IMODE(snapshot.stat().st_mode), 0o600)
        self.assertEqual(json.loads(snapshot.read_text())["format"], "son-checkpoint")
        for name in ("simulation.log", "node-0.log", ".son-managed-logs.json"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_checkpoint_path(self.root / "out", self.root / "out" / name)

    def test_new_runner_preserves_unrelated_files_and_refuses_unowned_log_collision(self):
        out = self.root / "out"
        out.mkdir()
        extra = out / "notes.txt"
        extra.write_text("keep")
        runner = Runner(self.sim(), out, delay=0)
        runner.run(until=1)
        Runner(self.sim(), out, delay=0)
        self.assertEqual(extra.read_text(), "keep")

        other = self.root / "other"
        other.mkdir()
        (other / "simulation.log").write_text("not ours")
        with self.assertRaises(FileExistsError):
            Runner(self.sim(), other, delay=0)
        self.assertEqual((other / "simulation.log").read_text(), "not ours")

    def test_console_and_each_node_log_include_initial_data_default_and_final_decision(self):
        console = io.StringIO()
        sim = self.sim(n=2, m=0)
        runner = Runner(sim, self.root / "out", delay=0, stream=console)
        runner.run()
        rendered = console.getvalue()
        self.assertIn("Ulazi simulacije", rendered)
        self.assertIn("Početni izbor", rendered)
        self.assertIn("Podrazumevana vrednost", rendered)
        self.assertIn("Završni skupovi", rendered)
        self.assertIn("odluka=", (self.root / "out" / "node-0.log").read_text())
        self.assertIn("odluka=", (self.root / "out" / "node-1.log").read_text())

    def test_dangling_log_and_marker_symlinks_are_rejected(self):
        for name in ("simulation.log", ".son-managed-logs.json"):
            with self.subTest(name=name):
                out = self.root / name.replace(".", "")
                out.mkdir()
                (out / name).symlink_to(out / "missing-target")
                with self.assertRaises(ValueError):
                    Runner(self.sim(), out, delay=0)

    def test_non_finite_delay_rejected_before_creating_logs(self):
        for invalid in (float("nan"), float("inf"), -0.5):
            with self.subTest(delay=invalid), self.assertRaises(ValueError):
                Runner(self.sim(), self.root / "never-created", delay=invalid)
        self.assertFalse((self.root / "never-created").exists())

    def test_failed_atomic_replace_retains_previous_checkpoint(self):
        runner = Runner(self.sim(), self.root / "logs", delay=0)
        dest = self.root / "state.json"
        save_checkpoint(runner, dest)
        before = dest.read_bytes()
        runner.run(until=1)
        with patch("son.run.os.replace", side_effect=OSError("prekid upisa")), self.assertRaises(OSError):
            save_checkpoint(runner, dest)
        self.assertEqual(dest.read_bytes(), before)
        self.assertFalse(load_checkpoint(dest).history)
        self.assertEqual(list(self.root.glob(".state.json.*.tmp")), [])

    def test_simultaneous_writer_cannot_mix_two_sets_of_logs(self):
        out = self.root / "shared"
        other = Runner(self.sim(n=2), out, delay=0)
        def try_second_writer(_):
            with self.assertRaises((ValueError, OSError)):
                other.run()
        first = Runner(self.sim(n=4), out, sleeper=try_second_writer)
        first.run()
        self.assertIn("N=4", (out / "simulation.log").read_text())
        other.run()
        self.assertIn("N=2", (out / "simulation.log").read_text())
        self.assertFalse((out / "node-2.log").exists())


if __name__ == "__main__":
    unittest.main()
