import base64
import json
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from son.crypto import Authority, Message


class AuthorityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ca = Authority.generate(4)

    def test_issues_distinct_ed25519_pairs(self) -> None:
        private_keys = [self.ca.issue(node) for node in range(4)]
        public_keys = [self.ca.public_key(node) for node in range(4)]
        self.assertTrue(all(isinstance(key, Ed25519PrivateKey) for key in private_keys))
        self.assertTrue(all(isinstance(key, Ed25519PublicKey) for key in public_keys))
        encoded = [key.private_bytes_raw() for key in private_keys]
        self.assertEqual(len(encoded), len(set(encoded)))
        self.assertIs(private_keys[0], self.ca.issue(0))

    def test_rejects_unknown_or_invalid_node(self) -> None:
        for node in (-1, 4, True, "0"):
            with self.subTest(node=node), self.assertRaises(ValueError):
                self.ca.issue(node)
        with self.assertRaises(ValueError):
            Authority.generate(True)

    def test_round_trip_and_pair_integrity(self) -> None:
        restored = Authority.from_dict(json.loads(json.dumps(self.ca.to_dict())))
        for node in range(4):
            self.assertEqual(
                self.ca.public_key(node).public_bytes_raw(),
                restored.public_key(node).public_bytes_raw(),
            )
        damaged = self.ca.to_dict()
        damaged["public_keys"]["1"] = damaged["public_keys"]["0"]
        with self.assertRaises(ValueError):
            Authority.from_dict(damaged)

    def test_rejects_duplicate_json_fields_and_unknown_schema(self) -> None:
        with self.assertRaises(ValueError):
            Authority.from_dict('{"version":1,"version":1}')
        data = self.ca.to_dict()
        data["extra"] = 1
        with self.assertRaises(ValueError):
            Authority.from_dict(data)


class MessageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ca = Authority.generate(5)
        self.message = (
            Message.origin(1, 0, self.ca.issue(0))
            .append(2, self.ca.issue(2))
            .append(4, self.ca.issue(4))
        )

    def test_multilayer_verification_and_immutability(self) -> None:
        self.assertEqual(self.message.verify(self.ca, 0), 1)
        self.assertEqual(self.message.path, (0, 2, 4))
        self.assertEqual(self.message.wire_value, 1)
        self.assertEqual(self.message.append(3, self.ca.issue(3)).path, (0, 2, 4, 3))
        self.assertEqual(self.message.path, (0, 2, 4))

    def test_body_signature_path_and_order_tampering_fail(self) -> None:
        changed_body = self.message.to_dict()
        changed_body["wire_value"] = 0
        changed_signature = self.message.to_dict()
        changed_signature["layers"][1]["signature"] = "A" * 88
        changed_path_order = self.message.to_dict()
        changed_path_order["layers"][1], changed_path_order["layers"][2] = (
            changed_path_order["layers"][2],
            changed_path_order["layers"][1],
        )
        for data in (changed_body, changed_signature, changed_path_order):
            with self.subTest(data=data), self.assertRaises(ValueError):
                Message.from_dict(data).verify(self.ca, 0)
        with self.assertRaises(ValueError):
            self.message.verify(self.ca, 1)

    def test_duplicate_and_unknown_signers_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.message.append(2, self.ca.issue(2))
        duplicate = self.message.to_dict()
        duplicate["layers"][2]["node"] = 2
        with self.assertRaises(ValueError):
            Message.from_dict(duplicate)

        unknown = Message.origin(1, 0, self.ca.issue(0)).append(99, Ed25519PrivateKey.generate())
        with self.assertRaises(ValueError):
            unknown.verify(self.ca, 0)

    def test_corrupt_flips_wire_byte_and_preserves_inner_layers(self) -> None:
        corrupted = self.message.corrupt()
        self.assertEqual(corrupted.wire_value, 0)
        self.assertEqual(corrupted.path, self.message.path)
        self.assertEqual(corrupted.to_dict()["layers"], self.message.to_dict()["layers"])
        damaged = corrupted.append(3, self.ca.issue(3))
        self.assertEqual(damaged.path, (0, 2, 4, 3))
        # Spoljni potpis napadača važi za izmenjeno telo i postojeći lanac.
        outer = damaged.to_dict()["layers"][-1]
        self.ca.public_key(3).verify(
            base64.b64decode(outer["signature"]),
            json.dumps(
                {"node": 3, "value": 0, "previous": self.message.to_dict()["layers"]},
                sort_keys=True,
                separators=(",", ":"),
            ).encode("ascii"),
        )
        with self.assertRaises(ValueError):
            damaged.verify(self.ca, 0)

    def test_round_trip_and_strict_parsing(self) -> None:
        restored = Message.from_dict(json.loads(json.dumps(self.message.to_dict())))
        self.assertEqual(restored.to_dict(), self.message.to_dict())
        self.assertEqual(restored.path, (0, 2, 4))
        self.assertEqual(restored.verify(self.ca, 0), 1)
        for invalid in (
            {"version": 1, "wire_value": True, "layers": self.message.to_dict()["layers"]},
            {"version": 1, "wire_value": 1, "layers": [], "extra": 4},
            '{"version":1,"version":1}',
            "[]",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Message.from_dict(invalid)


if __name__ == "__main__":
    unittest.main()
