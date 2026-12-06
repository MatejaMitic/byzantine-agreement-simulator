"""Pokretanje simulacije, tekstualni zapisi i bezbedni checkpoint-i."""

from __future__ import annotations

from collections import deque
from contextlib import closing, contextmanager
import hashlib
import hmac
import json
import logging
import math
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from typing import Any, Callable, TextIO

from .engine import Simulation


CHECKPOINT_FORMAT = "son-checkpoint"
CHECKPOINT_VERSION = 1
LOG_MARKER = ".son-managed-logs.json"
_NODE_LOG = re.compile(r"node-(?:0|[1-9][0-9]*)\.log\Z")


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def _duplicate_free_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Checkpoint sadrži ponovljeno JSON polje.")
        result[key] = value
    return result


def validate_checkpoint_path(output: str | os.PathLike[str],
                             path: str | os.PathLike[str]) -> None:
    """Reject a snapshot path that would overwrite any managed output file."""
    output_path = Path(output).expanduser().resolve()
    target = Path(path).expanduser().resolve()
    name = target.name.casefold()
    same_dir = target.parent == output_path or (
        target.parent.exists() and output_path.exists() and target.parent.samefile(output_path)
    )
    if target == output_path or same_dir and (
        name in {"simulation.log", LOG_MARKER, ".son-writer.lock"} or _NODE_LOG.fullmatch(name)
    ):
        raise ValueError(f"Putanja snimka se preklapa sa upravljanim zapisom: {target}")


def _line_start(sim: Simulation) -> list[str]:
    faulty = ", ".join(str(i) for i in sorted(sim.faulty))
    lines = [
        "SON — simulacija potpisanih poruka",
        "Ulazi simulacije:",
        f"Ulaz: N={sim.n}, m={sim.m}, izvor={sim.source_kind}, režim={sim.mode}, seed={sim.seed}",
        "Podrazumevana vrednost pri neuspešnoj proveri ili nejednoznačnom skupu je −1.",
        f"Početni izbor: izvor čvor {sim.source} ({sim.source_kind}), bit={sim.initial}, neispravni čvorovi=[{faulty}]",
        f"Početni FIFO red: {max(0, sim.n - 1)} dostava",
    ]
    if sim.source_kind == "faulty":
        if sim.equivocation_target is not None:
            lines.append(f"Ekvivokacija: čvor {sim.equivocation_target} dobija bit {1 - sim.initial}, ostali {sim.initial}.")
        elif sim.n < 3:
            lines.append("Ekvivokacija nije izvodljiva: izvor ima manje od dva primaoca.")
        else:
            lines.append("Ekvivokacija nije izvodljiva: svi primaoci su neispravni.")
    if sim.corruptor is not None:
        if sim.n >= 3:
            lines.append(f"Napad posrednika: čvor {sim.corruptor} pri prvom prosleđivanju menja bajt tela.")
        else:
            lines.append("Napad posrednika nije izvodljiv: nema odredišta van putanje.")
    return lines


def _event_lines(record: dict[str, Any]) -> tuple[str, str, int]:
    path = record["path"]
    receiver = path[-1]
    sender = path[-2]
    seq = record["seq"]
    wire = record["wire_value"]
    val = record["value"]
    if record["valid"]:
        check = "potpis i putanja: ispravni"
    else:
        check = "greška potpisa: neispravno; upisana podrazumevana vrednost −1"
    rendered_path = " → ".join(str(node) for node in path)
    return (
        f"Isporuka #{seq}: čvor {sender} šalje čvoru {receiver}; telo={wire}, vrednost={val}; "
        f"cela putanja=[{rendered_path}]; {check}",
        f"Prijem #{seq}: od čvora {sender}; telo={wire}, vrednost={val}; "
        f"cela putanja=[{rendered_path}]; {check}",
        receiver,
    )


@contextmanager
def _exclusive_output(output: Path):
    """OS oslobađa bravu i kada se proces sa simulacijom prekine."""
    output.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        import msvcrt
        with (output / ".son-writer.lock").open("a+b") as guard:
            guard.seek(0)
            msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                guard.seek(0)
                msvcrt.locking(guard.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fd = os.open(output, os.O_RDONLY)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError(f"Drugi proces već piše logove u {output}") from exc
            yield
        finally:
            os.close(fd)


class _FileLog(logging.FileHandler):
    def handleError(self, record):
        # Greška diska treba da stigne do pozivaoca koji može nastaviti iz snimka.
        raise


def _set_text(values: list[int]) -> str:
    return "{" + ", ".join(map(str, values)) + "}"


class Runner:
    """Jednonitna simulacija; until označava apsolutni broj isporuka."""

    def __init__(self, sim: Simulation, output: str | os.PathLike[str], delay: float = 1.0,
                 *, sleeper: Callable[[float], Any] = time.sleep,
                 stream: TextIO | None = None):
        if not isinstance(sim, Simulation):
            raise TypeError("sim mora biti Simulation")
        if type(delay) not in (int, float) or not math.isfinite(delay) or delay < 0:
            raise ValueError("delay mora biti konačan nenegativan broj")
        if not callable(sleeper):
            raise TypeError("sleeper mora biti pozivljiv")
        self.sim = sim
        self.output = Path(output).expanduser()
        self.delay = float(delay)
        self.sleeper = sleeper
        self.stream = stream if stream is not None else sys.stdout
        self._busy = False
        self._pending_checkpoints: deque[Path] = deque()
        self._log_names = {"simulation.log", *(f"node-{i}.log" for i in range(sim.n))}
        self._old_logs()  # Proveri kolizije pre bilo kakvog upisa.

    def _old_logs(self) -> set[str]:
        marker = self.output / LOG_MARKER
        if marker.is_symlink():
            raise ValueError(f"Marker vlasništva ne sme biti simbolička veza: {marker}")
        previous = set()
        if marker.exists():
            if not marker.is_file():
                raise ValueError(f"Marker vlasništva mora biti obična datoteka: {marker}")
            try:
                data = json.loads(marker.read_text(encoding="utf-8"), object_pairs_hook=_duplicate_free_object)
            except (ValueError, RecursionError) as exc:
                raise ValueError(f"Neispravan marker vlasništva logova: {marker}") from exc
            if (not isinstance(data, dict) or set(data) != {"version", "files"}
                    or type(data["version"]) is not int or data["version"] != 1
                    or not isinstance(data["files"], list)
                    or any(not isinstance(n, str) or not (n == "simulation.log" or _NODE_LOG.fullmatch(n))
                           for n in data["files"]) or len(set(data["files"])) != len(data["files"])):
                raise ValueError(f"Neispravan marker vlasništva logova: {marker}")
            previous = set(data["files"])
        for name in previous | self._log_names:
            path = self.output / name
            if path.is_symlink() or path.exists() and not path.is_file():
                raise ValueError(f"SON log mora biti obična datoteka: {path}")
            if path.exists() and name not in previous:
                raise FileExistsError(f"Postojeća datoteka nije u vlasništvu simulacije: {path}")
        return previous

    def _prepare_output(self) -> None:
        # Provera se ponavlja unutar brave: drugi proces je mogao završiti u međuvremenu.
        for name in self._old_logs():
            (self.output / name).unlink(missing_ok=True)
        marker = {"version": 1, "files": sorted(self._log_names)}
        _atomic_write(self.output / LOG_MARKER, _canonical(marker) + b"\n")
        for name in self._log_names:
            (self.output / name).touch(exist_ok=False)

    def _node_line(self, node: int, text: str) -> None:
        # Samo trenutni log čvora je otvoren, nezavisno od veličine mreže.
        with closing(_FileLog(self.output / f"node-{node}.log", encoding="utf-8")) as handler:
            handler.handle(logging.makeLogRecord({"msg": text, "levelno": logging.INFO}))

    def _save_pending(self) -> None:
        while self._pending_checkpoints:
            _write_checkpoint(self.sim, self.output, self._pending_checkpoints[0])
            self._pending_checkpoints.popleft()

    def run(self, until: int | None = None) -> Simulation:
        if until is not None and (type(until) is not int or until < len(self.sim.history)):
            raise ValueError("until mora biti ceo broj barem jednak broju već obavljenih isporuka")
        with _exclusive_output(self.output):
            self._prepare_output()
            with closing(_FileLog(self.output / "simulation.log", encoding="utf-8")) as file_handler:
                main = logging.Logger("son", logging.INFO)
                main.addHandler(file_handler)
                console = logging.StreamHandler(self.stream)
                main.addHandler(console)
                for line in _line_start(self.sim):
                    main.info(line)
                main.removeHandler(console)
                for record in self.sim.history:
                    line, node_line, receiver = _event_lines(record)
                    main.info(line)
                    self._node_line(receiver, node_line)
                main.addHandler(console)
                self._save_pending()
                while self.sim.queue and (until is None or len(self.sim.history) < until):
                    if self.delay:
                        self.sleeper(self.delay)
                    self._busy = True
                    try:
                        record = self.sim.step()
                    finally:
                        self._busy = False
                    line, node_line, receiver = _event_lines(record)
                    main.info(line)
                    self._node_line(receiver, node_line)
                    self._save_pending()
                if not self.sim.queue:
                    main.info("Završni skupovi i odluke:")
                    for node in range(self.sim.n):
                        summary = self.sim.summary(node)
                        line = (f"Čvor {node}: primljeno={_set_text(summary['received'])}, "
                                f"autentično={_set_text(summary['authenticated'])}, "
                                f"skup za odluku ({self.sim.mode})={_set_text(summary['considered'])}, "
                                f"odluka={summary['decision']}")
                        main.info(line)
                        self._node_line(node, line)
        return self.sim


def _write_checkpoint(sim: Simulation, output: Path, path: Path) -> None:
    validate_checkpoint_path(output, path)
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    payload = sim.to_dict()
    signed = {"format": CHECKPOINT_FORMAT, "version": CHECKPOINT_VERSION, "simulation": payload}
    envelope = dict(signed)
    envelope["sha256"] = hashlib.sha256(_canonical(signed)).hexdigest()
    encoded = _canonical(envelope) + b"\n"
    _atomic_write(path, encoded)


def _atomic_write(path: Path, encoded: bytes) -> None:
    parent = path.parent
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(encoded)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
        try:
            directory_fd = os.open(parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def save_checkpoint(runner: Runner, path: str | os.PathLike[str]) -> None:
    """Save now, or queue the request until the active delivery commits."""
    if not isinstance(runner, Runner):
        raise TypeError("runner mora biti Runner")
    target = Path(path).expanduser()
    validate_checkpoint_path(runner.output, target)
    if runner._busy:
        runner._pending_checkpoints.append(target)
        return
    _write_checkpoint(runner.sim, runner.output, target)


def load_checkpoint(path: str | os.PathLike[str]) -> Simulation:
    """Validate the complete JSON envelope before constructing any simulation."""
    raw = Path(path).expanduser().read_bytes()
    try:
        envelope = json.loads(raw.decode("utf-8"), object_pairs_hook=_duplicate_free_object)
    except (ValueError, RecursionError) as exc:
        raise ValueError("Neispravan JSON checkpoint.") from exc
    if (not isinstance(envelope, dict)
            or set(envelope) != {"format", "version", "simulation", "sha256"}
            or envelope.get("format") != CHECKPOINT_FORMAT
            or type(envelope.get("version")) is not int
            or envelope.get("version") != CHECKPOINT_VERSION
            or not isinstance(envelope.get("sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", envelope["sha256"])):
        raise ValueError("Nepoznat ili neispravan format checkpoint-a.")
    signed = {key: envelope[key] for key in ("format", "version", "simulation")}
    try:
        expected = hashlib.sha256(_canonical(signed)).hexdigest()
    except (ValueError, RecursionError) as exc:
        raise ValueError("Neispravan sadržaj checkpoint-a.") from exc
    if not hmac.compare_digest(expected, envelope["sha256"]):
        raise ValueError("Checkpoint integritet nije ispravan (SHA256 se ne poklapa).")
    try:
        return Simulation.from_dict(envelope["simulation"])
    except (TypeError, KeyError, ValueError, OverflowError) as exc:
        raise ValueError("Neispravna struktura simulacije u checkpoint-u.") from exc

