import copy
import base64
import unittest

from son.engine import DEFAULT_VALUE, Simulation


def exhaust(sim):
    while sim.queue:
        sim.step()


class SimulationTests(unittest.TestCase):
    def test_configuration_validation_and_effective_seed(self):
        with self.assertRaises(ValueError):
            Simulation.new(0, 0, "honest")
        with self.assertRaises(ValueError):
            Simulation.new(3, 4, "honest")
        with self.assertRaises(ValueError):
            Simulation.new(2, 0, "faulty")
        with self.assertRaises(ValueError):
            Simulation.new(2, 2, "honest")
        with self.assertRaises(ValueError):
            Simulation.new(3, 1, "honest", mode="other")
        sim = Simulation.new(2, 0, "honest", seed=None)
        self.assertIs(type(sim.seed), int)
        self.assertGreaterEqual(sim.seed, 0)
        one_faulty = Simulation.new(1, 1, "faulty", seed=9)
        self.assertEqual(one_faulty.source, 0)
        self.assertEqual(one_faulty.faulty, {0})
        self.assertIsNone(one_faulty.equivocation_target)

    def test_fault_count_and_source_class(self):
        for seed in range(12):
            honest = Simulation.new(6, 2, "honest", seed)
            faulty = Simulation.new(6, 2, "faulty", seed)
            self.assertEqual(len(honest.faulty), 2)
            self.assertNotIn(honest.source, honest.faulty)
            self.assertIn(faulty.source, faulty.faulty)
            self.assertEqual(honest.initial in (0, 1), True)

    def test_fifo_direct_deliveries_and_empty_queue(self):
        sim = Simulation.new(5, 1, "honest", seed=4)
        expected = [i for i in range(sim.n) if i != sim.source]
        self.assertEqual([entry["receiver"] for entry in sim.queue], expected)
        for seq, receiver in enumerate(expected, 1):
            event = sim.step()
            self.assertEqual(event["seq"], seq)
            self.assertEqual(event["path"], [sim.source, receiver])
        exhausted = Simulation.new(1, 0, "honest", seed=1)
        self.assertEqual(list(exhausted.queue), [])
        with self.assertRaises(RuntimeError):
            exhausted.step()

    def test_delivery_count_and_signature_depth_bound(self):
        # Each delivery is one ordered simple path from the source, with at most
        # min(m+1, n-1) signatures. This count also checks all fan-out branches.
        for n, m in ((2, 0), (4, 0), (4, 1), (5, 2)):
            sim = Simulation.new(n, m, "honest", seed=10)
            exhaust(sim)
            max_edges = min(m + 1, n - 1)
            expected_count = sum(
                self._permutations(n - 1, edges) for edges in range(1, max_edges + 1)
            )
            if m <= 1:
                self.assertEqual(len(sim.history), expected_count)
            else:
                self.assertLess(len(sim.history), expected_count)
            self.assertTrue(all(len(event["path"]) <= max_edges + 1 for event in sim.history))
            self.assertTrue(all(len(event["path"]) == len(set(event["path"])) for event in sim.history))
            self.assertEqual(sum(not event["valid"] for event in sim.history), int(m > 0))

    @staticmethod
    def _permutations(n, k):
        result = 1
        for factor in range(n - k + 1, n + 1):
            result *= factor
        return result

    def test_faulty_intermediary_causes_one_real_signature_failure(self):
        sim = Simulation.new(5, 2, "honest", seed=5)
        self.assertIsNotNone(sim.corruptor)
        while sim.queue and not sim.corruption_used:
            sim.step()
        self.assertTrue(sim.corruption_used)
        # First tampered envelope was enqueued for the lowest-ID faulty intermediary's
        # first destination; it contains a valid corruptor signature over changed bytes.
        while sim.queue and sim.corruption_delivery is None:
            sim.step()
        invalid = [event for event in sim.history if not event["valid"]]
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0]["value"], DEFAULT_VALUE)
        self.assertEqual(invalid[0]["wire_value"], 1 - sim.initial)
        self.assertEqual(invalid[0]["seq"], sim.corruption_delivery)
        self.assertEqual(invalid[0]["path"][-2], sim.corruptor)

    def test_equivocation_and_unphysical_small_case(self):
        sim = Simulation.new(5, 1, "faulty", seed=3)
        self.assertIsNotNone(sim.equivocation_target)
        initial = {e["receiver"]: e["message"].wire_value for e in sim.queue}
        self.assertEqual(initial[sim.equivocation_target], 1 - sim.initial)
        self.assertTrue(all(value == sim.initial for node, value in initial.items()
                            if node != sim.equivocation_target))
        self.assertTrue(sim.equivocation_sent)

        two = Simulation.new(2, 1, "faulty", seed=3)
        self.assertIsNone(two.equivocation_target)
        self.assertEqual(len(two.queue), 1)

    def test_assignment_and_authenticated_decisions_differ_on_corruption(self):
        chosen = None
        for seed in range(100):
            assignment = Simulation.new(5, 2, "honest", seed, "assignment")
            authenticated = Simulation.new(5, 2, "honest", seed, "authenticated")
            exhaust(assignment)
            exhaust(authenticated)
            for node in range(5):
                a, b = assignment.summary(node), authenticated.summary(node)
                if a["decision"] != b["decision"]:
                    chosen = (assignment, authenticated, node)
                    break
            if chosen:
                break
        self.assertIsNotNone(chosen, "expected a receiver to see only the rejected extra value")
        assignment, authenticated, node = chosen
        self.assertEqual(assignment.summary(node)["considered"], [-1, assignment.initial])
        self.assertEqual(authenticated.summary(node)["considered"], [authenticated.initial])
        self.assertEqual(assignment.summary(node)["decision"], DEFAULT_VALUE)
        self.assertEqual(authenticated.summary(node)["decision"], authenticated.initial)

    def test_decision_singleton_and_empty_set(self):
        sim = Simulation.new(3, 0, "honest", seed=8)
        self.assertEqual(sim.summary(sim.source)["decision"], DEFAULT_VALUE)
        exhaust(sim)
        for node in range(sim.n):
            summary = sim.summary(node)
            if node == sim.source:
                self.assertEqual(summary["considered"], [])
                self.assertEqual(summary["decision"], DEFAULT_VALUE)
            else:
                self.assertEqual(summary["considered"], [sim.initial])
                self.assertEqual(summary["decision"], sim.initial)
        with self.assertRaises(ValueError):
            sim.summary(-1)
        with self.assertRaises(ValueError):
            sim.summary(3)

    def test_snapshot_round_trip_continues_without_replaying_history(self):
        original = Simulation.new(5, 2, "honest", seed=5)
        for _ in range(4):
            original.step()
        snapshot = original.to_dict()
        restored = Simulation.from_dict(copy.deepcopy(snapshot))
        self.assertEqual(restored.history, original.history)
        self.assertEqual(len(restored.history), 4)
        self.assertEqual(list(restored.queue), list(original.queue))
        exhaust(original)
        exhaust(restored)
        self.assertEqual(restored.history, original.history)
        for node in range(original.n):
            self.assertEqual(restored.summary(node), original.summary(node))
        self.assertEqual(restored.to_dict(), original.to_dict())

    def test_exported_history_paths_are_detached_from_both_simulations(self):
        original = Simulation.new(4, 1, "honest", seed=7)
        receipt = original.step()
        expected = list(receipt["path"])
        receipt["path"].clear()
        snapshot = original.to_dict()
        restored = Simulation.from_dict(snapshot)
        snapshot["history"][0]["path"].clear()
        self.assertEqual(original.history[0]["path"], expected)
        self.assertEqual(restored.history[0]["path"], expected)

    def test_snapshot_rejects_inconsistent_types_paths_fifo_and_attacks(self):
        base = Simulation.new(5, 2, "honest", seed=5).to_dict()
        malformed = []
        bad = copy.deepcopy(base)
        bad["source"] = True
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["faulty"].append(5)
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["queue"][0]["receiver"] = bad["source"]
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["history"] = [{"seq": 2, "path": [bad["source"], 1], "wire_value": 0,
                            "value": 0, "valid": True}]
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["attack"]["equivocation_target"] = bad["source"]
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["seed"] += 1
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["authority"]["private_keys"].pop(str(bad["n"] - 1))
        bad["authority"]["public_keys"].pop(str(bad["n"] - 1))
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["queue"][0]["message"]["layers"][0]["signature"] = "AAAA"
        malformed.append(bad)
        bad = copy.deepcopy(base)
        bad["queue"].reverse()
        if len(bad["queue"]) > 1:
            malformed.append(bad)
        for snapshot in malformed:
            with self.subTest(snapshot=snapshot):
                with self.assertRaises(ValueError):
                    Simulation.from_dict(snapshot)

        one_delivery = Simulation.new(4, 0, "honest", seed=1)
        one_delivery.step()
        bad_value = one_delivery.to_dict()
        bad_value["history"][0]["value"] = True
        with self.assertRaises(ValueError):
            Simulation.from_dict(bad_value)

    def test_restore_accepts_pending_corruption(self):
        sim = Simulation.new(5, 2, "honest", seed=5)
        while sim.queue and not sim.corruption_used:
            sim.step()
        self.assertTrue(sim.corruption_used)
        restored = Simulation.from_dict(sim.to_dict())
        self.assertTrue(restored.corruption_used)
        self.assertIsNone(restored.corruption_delivery)
        exhaust(restored)
        self.assertEqual(sum(not x["valid"] for x in restored.history), 1)

    def test_legacy_v1_nodes_mirror_is_accepted_only_when_type_exact(self):
        sim = Simulation.new(4, 0, "honest", seed=1)
        sim.step()
        legacy = sim.to_dict()
        legacy["nodes"] = [{"id": node.id, "faulty": node.faulty,
                            "received": copy.deepcopy(node.received)} for node in sim.nodes]
        restored = Simulation.from_dict(copy.deepcopy(legacy))
        self.assertEqual(restored.history, sim.history)
        self.assertNotIn("nodes", restored.to_dict())

        malformed = copy.deepcopy(legacy)
        received = next(node["received"] for node in malformed["nodes"] if node["received"])
        received[0]["value"] = bool(received[0]["value"])
        with self.assertRaises(ValueError):
            Simulation.from_dict(malformed)

    def test_legacy_corruption_rejects_changed_outer_signature(self):
        self._assert_corrupt_envelope_signature_rejected(layer_index=-1)

    def test_legacy_corruption_rejects_changed_original_signature(self):
        self._assert_corrupt_envelope_signature_rejected(layer_index=0)

    def _assert_corrupt_envelope_signature_rejected(self, layer_index):
        sim = Simulation.new(5, 2, "honest", seed=5)
        while sim.queue and not sim.corruption_used:
            sim.step()
        snapshot = sim.to_dict()
        corrupted = next(entry["message"] for entry in snapshot["queue"]
                         if entry["sender"] == sim.corruptor
                         and entry["message"]["wire_value"] == 1 - sim.initial)
        corrupted["layers"][layer_index]["signature"] = base64.b64encode(bytes(64)).decode("ascii")
        with self.assertRaises(ValueError):
            Simulation.from_dict(snapshot)


if __name__ == "__main__":
    unittest.main()
