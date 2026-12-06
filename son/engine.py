"""Deterministic event engine for the signed-message AByz(N, m) simulation."""

from __future__ import annotations

import random
import secrets
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Iterable
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .crypto import Authority, Message


DEFAULT_VALUE = -1
MODES = ("assignment", "authenticated")
SOURCE_KINDS = ("honest", "faulty")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _strict_equal(left: Any, right: Any) -> bool:
    """Compare serialized state while distinguishing JSON booleans from integers."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(_strict_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(_strict_equal(a, b) for a, b in zip(left, right))
    return left == right


def _draw_scenario(n: int, m: int, source_kind: str, seed: int) -> tuple[list[int], int, int, int | None]:
    """Make every seeded scenario choice through one shared deterministic routine."""
    rng = random.Random(seed)
    faulty = sorted(rng.sample(range(n), m))
    source_pool = sorted(set(faulty) if source_kind == "faulty" else set(range(n)) - set(faulty))
    if not source_pool:
        raise ValueError(f"no {source_kind} node exists for n={n}, m={m}")
    source = rng.choice(source_pool)
    initial = rng.randrange(2)
    target = None
    if source_kind == "faulty" and n >= 3:
        candidates = sorted(set(range(n)) - {source})
        honest_candidates = [i for i in candidates if i not in faulty]
        if honest_candidates and len(candidates) >= 2:
            target = rng.choice(honest_candidates)
    return faulty, source, initial, target


@dataclass
class Node:
    """A process in the complete network; deliveries are retained verbatim."""

    id: int
    faulty: bool
    private_key: Ed25519PrivateKey = field(repr=False, compare=False)
    received: list[dict[str, Any]] = field(default_factory=list)

    def receive(self, delivery: dict[str, Any]) -> None:
        self.received.append(dict(delivery))

    def send(self, message: Message) -> Message:
        return message.append(self.id, self.private_key)


class Simulation:
    """FIFO, one-delivery-per-step simulation with serializable protocol state."""

    def __init__(self, *, n: int, m: int, source_kind: str, seed: int,
                 mode: str, source: int, initial: int, faulty: Iterable[int],
                 authority: Authority, queue: Iterable[dict[str, Any]] | None = None,
                 history: list[dict[str, Any]] | None = None,
                 nodes: list[Node] | None = None, corruptor: int | None = None,
                 corruption_used: bool = False, corruption_delivery: int | None = None,
                 equivocation_target: int | None = None, equivocation_sent: bool = False):
        self.n, self.m = n, m
        self.source_kind, self.seed, self.mode = source_kind, seed, mode
        self.source, self.initial = source, initial
        self.faulty = set(faulty)
        self.authority = authority
        self.queue = deque(queue or ())
        self.history = history or []
        # Per-node keys come from the CA once; they are not duplicated in snapshots.
        self.nodes = nodes or [Node(i, i in self.faulty, authority.issue(i)) for i in range(n)]
        self.corruptor = corruptor
        self.corruption_used = corruption_used
        self.corruption_delivery = corruption_delivery
        self.equivocation_target = equivocation_target
        self.equivocation_sent = equivocation_sent
        # Sequence numbers are fully determined by the retained delivery history.
        self._next_seq = len(self.history) + 1

    @classmethod
    def new(cls, n: int, m: int, source_kind: str, seed: int | None = None,
            mode: str = "assignment") -> "Simulation":
        if not _is_int(n) or n < 1:
            raise ValueError("n must be an integer >= 1")
        if not _is_int(m) or not 0 <= m <= n:
            raise ValueError("m must be an integer in [0, n]")
        if source_kind not in SOURCE_KINDS:
            raise ValueError("source_kind must be 'honest' or 'faulty'")
        if mode not in MODES:
            raise ValueError("mode must be 'assignment' or 'authenticated'")
        effective_seed = secrets.randbits(64) if seed is None else seed
        if not _is_int(effective_seed):
            raise ValueError("seed must be an integer or None")
        faulty_list, source, initial, equivocation_target = _draw_scenario(n, m, source_kind, effective_seed)
        faulty = set(faulty_list)
        authority = Authority.generate(n)

        # Resolve all adversarial choices now. The event loop never draws randomness,
        # which makes continuation deterministic even though signatures use fresh keys.
        corruptors = sorted(faulty - {source})
        corruptor = corruptors[0] if corruptors else None
        sim = cls(n=n, m=m, source_kind=source_kind, seed=effective_seed, mode=mode,
                  source=source, initial=initial, faulty=faulty, authority=authority,
                  corruptor=corruptor, equivocation_target=equivocation_target,
                  equivocation_sent=equivocation_target is not None)
        origin = Message.origin(initial, source, sim.nodes[source].private_key)
        other_value = 1 - initial
        for receiver in range(n):
            if receiver == source:
                continue
            value = other_value if receiver == equivocation_target else initial
            msg = origin if value == initial else Message.origin(value, source, sim.nodes[source].private_key)
            sim.queue.append({"sender": source, "receiver": receiver, "message": msg})
        sim._check_internal()
        return sim

    def _forward(self, receiver: int, message: Message) -> None:
        # The signed-message depth bound permits at most m prior signatures before
        # this receiver appends its own. Path membership prevents cycles.
        if len(message.path) > self.m:
            return
        recipients = [i for i in range(self.n) if i != receiver and i not in message.path]
        if not recipients:
            return
        corrupt_first = receiver == self.corruptor and not self.corruption_used
        regular = self.nodes[receiver].send(message)
        damaged = None
        if corrupt_first:
            damaged = self.nodes[receiver].send(message.corrupt())
            self.corruption_used = True
        for index, target in enumerate(recipients):
            outgoing = damaged if index == 0 and damaged is not None else regular
            self.queue.append({"sender": receiver, "receiver": target, "message": outgoing})

    def step(self) -> dict[str, Any]:
        if not self.queue:
            raise RuntimeError("cannot step an empty delivery queue")
        event = self.queue.popleft()
        receiver = event["receiver"]
        message = event["message"]
        try:
            wire_value = message.verify(self.authority, self.source)
            valid = True
            value = wire_value
        except ValueError:
            # The rejected wire value is still visible in the event history.
            wire_value = message.wire_value
            valid = False
            value = DEFAULT_VALUE
        record = {"seq": self._next_seq, "path": [*message.path, receiver],
                  "wire_value": wire_value, "value": value, "valid": valid}
        self._next_seq += 1
        self.history.append(record)
        self.nodes[receiver].receive(record)
        if not valid and self.corruptor is not None and len(message.path) > 1 and message.path[-1] == self.corruptor:
            self.corruption_delivery = record["seq"]
        if valid:
            # Append happens after delivery; the receiver is not included in the
            # forwarded message path until its outgoing signature is added.
            self._forward(receiver, message)
        return dict(record, path=record["path"].copy())

    def summary(self, node: int) -> dict[str, Any]:
        if not _is_int(node) or not 0 <= node < self.n:
            raise ValueError("node must be a valid node id")
        received = sorted({r["value"] for r in self.nodes[node].received})
        authenticated = sorted({r["value"] for r in self.nodes[node].received if r["valid"]})
        considered = received if self.mode == "assignment" else authenticated
        decision = considered[0] if len(considered) == 1 else DEFAULT_VALUE
        return {"received": received, "authenticated": authenticated,
                "considered": list(considered), "decision": decision}

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1, "n": self.n, "m": self.m,
            "source_kind": self.source_kind, "seed": self.seed, "mode": self.mode,
            "source": self.source, "initial": self.initial,
            "faulty": sorted(self.faulty), "authority": self.authority.to_dict(),
            "queue": [{"sender": e["sender"], "receiver": e["receiver"],
                       "message": e["message"].to_dict()} for e in self.queue],
            "history": [dict(r, path=r["path"].copy()) for r in self.history],
            "attack": {"corruptor": self.corruptor,
                       "corruption_used": self.corruption_used,
                       "corruption_delivery": self.corruption_delivery,
                       "equivocation_target": self.equivocation_target,
                       "equivocation_sent": self.equivocation_sent},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Simulation":
        if not isinstance(data, dict) or not _is_int(data.get("version")) or data.get("version") != 1:
            raise ValueError("invalid simulation snapshot version")
        required = {"version", "n", "m", "source_kind", "seed", "mode", "source",
                    "initial", "faulty", "authority", "queue", "history", "attack"}
        if set(data) not in (required, required | {"nodes"}):
            raise ValueError("invalid simulation snapshot fields")
        n, m, seed = data["n"], data["m"], data["seed"]
        if not _is_int(n) or n < 1 or not _is_int(m) or not 0 <= m <= n:
            raise ValueError("invalid n or m")
        if not _is_int(seed) or data["source_kind"] not in SOURCE_KINDS or data["mode"] not in MODES:
            raise ValueError("invalid simulation configuration")
        source, initial = data["source"], data["initial"]
        if not _is_int(source) or not 0 <= source < n or initial not in (0, 1) or not _is_int(initial):
            raise ValueError("invalid source or initial value")
        faulty_raw = data["faulty"]
        if (not isinstance(faulty_raw, list) or any(not _is_int(i) for i in faulty_raw)
                or len(set(faulty_raw)) != m or faulty_raw != sorted(faulty_raw)
                or any(i < 0 or i >= n for i in faulty_raw)):
            raise ValueError("invalid faulty node set")
        faulty = set(faulty_raw)
        if (data["source_kind"] == "faulty") != (source in faulty):
            raise ValueError("source class does not match source_kind")
        # Proveri stvarni broj ključeva pre rezervisanja memorije za navedeno N.
        authority_data = data["authority"]
        if (not isinstance(authority_data, dict)
                or not isinstance(authority_data.get("private_keys"), dict)
                or len(authority_data["private_keys"]) != n):
            raise ValueError("authority key count does not match n")
        # The seed fixes every protocol choice. Replaying initialization draws checks
        # the snapshot links without replaying any already recorded delivery.
        seeded_faulty, seeded_source, seeded_initial, seeded_target = _draw_scenario(
            n, m, data["source_kind"], seed
        )
        if faulty_raw != seeded_faulty or source != seeded_source or initial != seeded_initial:
            raise ValueError("seed does not match initialized fault, source, or value")
        try:
            authority = Authority.from_dict(data["authority"])
        except (TypeError, KeyError, ValueError) as exc:
            raise ValueError("invalid authority snapshot") from exc
        if len(authority) != n:
            raise ValueError("authority key count does not match n")

        attack = data["attack"]
        attack_fields = {"corruptor", "corruption_used", "corruption_delivery",
                         "equivocation_target", "equivocation_sent"}
        if not isinstance(attack, dict) or set(attack) != attack_fields:
            raise ValueError("invalid attack state")
        corruptor = attack["corruptor"]
        expected_corruptor = min(faulty - {source}) if faulty - {source} else None
        if ((corruptor is not None and not _is_int(corruptor))
                or corruptor != expected_corruptor):
            raise ValueError("invalid corruptor")
        for k in ("corruption_used", "equivocation_sent"):
            if type(attack[k]) is not bool:
                raise ValueError("invalid attack flag")
        delivery = attack["corruption_delivery"]
        if delivery is not None and (not _is_int(delivery) or delivery < 1):
            raise ValueError("invalid corruption delivery number")
        if delivery is not None and not attack["corruption_used"]:
            raise ValueError("inconsistent corruption state")
        target = attack["equivocation_target"]
        if target is not None and (not _is_int(target) or target == source or not 0 <= target < n or target in faulty):
            raise ValueError("invalid equivocation target")
        if target is not None and (data["source_kind"] != "faulty" or n < 3):
            raise ValueError("equivocation is impossible for this scenario")
        if attack["equivocation_sent"] != (target is not None):
            raise ValueError("inconsistent equivocation state")
        if target != seeded_target:
            raise ValueError("equivocation target does not match seed")

        raw_history = data["history"]
        if not isinstance(raw_history, list):
            raise ValueError("history must be a list")
        history: list[dict[str, Any]] = []
        for i, rec in enumerate(raw_history, 1):
            if not isinstance(rec, dict) or set(rec) != {"seq", "path", "wire_value", "value", "valid"}:
                raise ValueError("invalid history entry")
            path = rec["path"]
            if (not _is_int(rec["seq"]) or rec["seq"] != i or not isinstance(path, list) or len(path) < 2
                    or any(not _is_int(x) or x < 0 or x >= n for x in path)
                    or len(set(path)) != len(path) or path[0] != source):
                raise ValueError("invalid history sequence or path")
            if type(rec["valid"]) is not bool or not _is_int(rec["value"]) or not _is_int(rec["wire_value"]):
                raise ValueError("invalid history value")
            if rec["valid"]:
                if rec["value"] not in (0, 1) or rec["wire_value"] != rec["value"]:
                    raise ValueError("valid delivery has inconsistent value")
            elif rec["value"] != DEFAULT_VALUE or rec["wire_value"] not in (0, 1):
                raise ValueError("invalid delivery must use the default value")
            history.append(dict(rec, path=path.copy()))

        # Node receive lists and keys are derived from history and the CA. A legacy
        # v1 `nodes` mirror is accepted only when it strictly matches that derivation.
        by_receiver: list[list[dict[str, Any]]] = [[] for _ in range(n)]
        for rec in history:
            by_receiver[rec["path"][-1]].append(rec)
        if "nodes" in data:
            expected_nodes = [{"id": i, "faulty": i in faulty, "received": by_receiver[i]} for i in range(n)]
            raw_nodes = data["nodes"]
            if not isinstance(raw_nodes, list) or not _strict_equal(raw_nodes, expected_nodes):
                raise ValueError("legacy node receive history is inconsistent")
        nodes = [Node(i, i in faulty, authority.issue(i), [dict(x) for x in by_receiver[i]])
                 for i in range(n)]

        raw_queue = data["queue"]
        if not isinstance(raw_queue, list):
            raise ValueError("queue must be a list")
        queue: list[dict[str, Any]] = []
        actual_tail: list[dict[str, Any]] = []
        corrupt_queue_count = 0
        for entry in raw_queue:
            if not isinstance(entry, dict) or set(entry) != {"sender", "receiver", "message"}:
                raise ValueError("invalid queue entry")
            sender, receiver = entry["sender"], entry["receiver"]
            if not isinstance(entry["message"], dict):
                raise ValueError("queued message must be an object")
            if (not _is_int(sender) or not _is_int(receiver) or not 0 <= sender < n
                    or not 0 <= receiver < n or sender == receiver):
                raise ValueError("invalid queue endpoints")
            try:
                msg = Message.from_dict(entry["message"])
            except (TypeError, KeyError, ValueError) as exc:
                raise ValueError("invalid queued message") from exc
            if (not msg.path or msg.path[0] != source or msg.path[-1] != sender
                    or len(msg.path) > m + 1 or len(set(msg.path)) != len(msg.path)
                    or any(not 0 <= node < n for node in msg.path)
                    or receiver in msg.path):
                raise ValueError("invalid queued path")
            try:
                wire = msg.verify(authority, source)
                message_valid = True
            except ValueError:
                corrupt_queue_count += 1
                if (not attack["corruption_used"] or sender != corruptor
                        or msg.path[-1] != corruptor):
                    raise ValueError("unexpected invalid queued signature")
                expected_corruption = (
                    Message.origin(initial, source, authority.issue(source))
                    .corrupt().append(corruptor, authority.issue(corruptor))
                )
                if msg.to_dict() != expected_corruption.to_dict():
                    raise ValueError("queued corruption differs from the expected envelope")
                wire = msg.wire_value
                message_valid = False
            if wire not in (0, 1):
                raise ValueError("invalid queued message body")
            queue.append({"sender": sender, "receiver": receiver, "message": msg})
            actual_tail.append({"sender": sender, "receiver": receiver,
                               "message_path": list(msg.path), "wire_value": wire,
                               "valid": message_valid})
        if corrupt_queue_count > 1:
            raise ValueError("multiple queued corruptions")
        invalid_history = [r for r in history if not r["valid"]]
        if len(invalid_history) > 1 or len(invalid_history) + corrupt_queue_count > 1:
            raise ValueError("corruption must be a single delivery")
        if invalid_history:
            rec = invalid_history[0]
            if (not attack["corruption_used"] or corruptor is None
                    or len(rec["path"]) < 3 or rec["path"][-2] != corruptor
                    or delivery != rec["seq"]):
                raise ValueError("invalid corruption history")
        elif delivery is not None:
            raise ValueError("corruption delivery has no invalid history record")
        if attack["corruption_used"] != bool(invalid_history or corrupt_queue_count):
            raise ValueError("corruption flag does not match protocol state")

        # Replay only the small delivery metadata, not `step()` or signature work.
        # This validates both the historical FIFO prefix and the exact pending tail.
        expected: deque[dict[str, Any]] = deque()
        for receiver in range(n):
            if receiver != source:
                value = 1 - initial if receiver == target else initial
                expected.append({"sender": source, "receiver": receiver,
                                 "message_path": [source], "wire_value": value, "valid": True})
        replay_corruption_used = False
        for rec in history:
            if not expected:
                raise ValueError("history contains a delivery outside the FIFO protocol")
            item = expected.popleft()
            event_path = item["message_path"] + [item["receiver"]]
            if (rec["path"] != event_path or rec["wire_value"] != item["wire_value"]
                    or rec["valid"] != item["valid"]
                    or rec["value"] != (item["wire_value"] if item["valid"] else DEFAULT_VALUE)):
                raise ValueError("history does not match FIFO delivery order")
            receiver = item["receiver"]
            if not item["valid"] or len(item["message_path"]) > m:
                continue
            recipients = [i for i in range(n) if i not in event_path]
            corrupt_first = receiver == corruptor and not replay_corruption_used
            for index, recipient in enumerate(recipients):
                damaged = corrupt_first and index == 0
                expected.append({"sender": receiver, "receiver": recipient,
                                 "message_path": event_path,
                                 "wire_value": item["wire_value"] ^ int(damaged),
                                 "valid": not damaged})
            if corrupt_first and recipients:
                replay_corruption_used = True
        if list(expected) != actual_tail:
            raise ValueError("pending queue is not the expected FIFO suffix")
        if replay_corruption_used != attack["corruption_used"]:
            raise ValueError("corruption flag does not match forwarded messages")

        sim = cls(n=n, m=m, source_kind=data["source_kind"], seed=seed, mode=data["mode"],
                  source=source, initial=initial, faulty=faulty, authority=authority,
                  queue=queue, history=history, nodes=nodes, corruptor=corruptor,
                  corruption_used=attack["corruption_used"], corruption_delivery=delivery,
                  equivocation_target=target, equivocation_sent=attack["equivocation_sent"])
        sim._check_internal()
        return sim

    def _check_internal(self) -> None:
        if len(self.nodes) != self.n or len(self.history) != sum(len(x.received) for x in self.nodes):
            raise ValueError("inconsistent simulation state")
