"""Ed25519 identiteti i potpisane poruke za SON simulaciju."""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def _node_id(value: object) -> bool:
    return type(value) is int and value >= 0


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(value: object) -> bytes:
    if not isinstance(value, str):
        raise ValueError("Base64 vrednost mora biti tekst.")
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("Neispravan Base64 zapis.") from exc


def _json_object(data: object) -> Mapping[str, Any]:
    if isinstance(data, str):
        def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError("JSON sadrži ponovljeno polje.")
                result[key] = value
            return result

        try:
            data = json.loads(data, object_pairs_hook=unique_pairs)
        except (json.JSONDecodeError, TypeError) as exc:
            raise ValueError("Neispravan JSON.") from exc
    if not isinstance(data, dict) or any(not isinstance(key, str) for key in data):
        raise ValueError("Očekivan je JSON objekat.")
    return data


def _fields(data: Mapping[str, Any], expected: set[str]) -> None:
    if set(data) != expected:
        raise ValueError("Nepoznata ili nedostajuća polja.")


def _private_bytes(key: Ed25519PrivateKey) -> bytes:
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError("Očekivan je Ed25519 privatni ključ.")
    return key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )


def _public_bytes(key: Ed25519PublicKey) -> bytes:
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Očekivan je Ed25519 javni ključ.")
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class Authority:
    """Izdaje i čuva jedinstven Ed25519 par za svaki čvor."""

    def __init__(self, private_keys: Mapping[int, Ed25519PrivateKey]):
        keys = dict(private_keys)
        if not keys or any(not _node_id(node) for node in keys):
            raise ValueError("CA mora imati ključeve za nenegativne ID-jeve čvorova.")
        if set(keys) != set(range(len(keys))):
            raise ValueError("ID-jevi čvorova moraju biti neprekidni od nule.")
        if any(not isinstance(key, Ed25519PrivateKey) for key in keys.values()):
            raise ValueError("Očekivani su Ed25519 privatni ključevi.")
        public_values = [_public_bytes(key.public_key()) for key in keys.values()]
        if len(set(public_values)) != len(public_values):
            raise ValueError("Svaki čvor mora imati različit ključ.")
        self._private_keys = keys

    def __len__(self) -> int:
        return len(self._private_keys)

    @classmethod
    def generate(cls, n: int) -> Authority:
        if type(n) is not int or n < 1:
            raise ValueError("Broj čvorova mora biti pozitivan ceo broj.")
        return cls({node: Ed25519PrivateKey.generate() for node in range(n)})

    def issue(self, node: int) -> Ed25519PrivateKey:
        if not _node_id(node) or node not in self._private_keys:
            raise ValueError("Nepoznat ID čvora.")
        return self._private_keys[node]

    def public_key(self, node: int) -> Ed25519PublicKey:
        return self.issue(node).public_key()

    def to_dict(self) -> dict[str, object]:
        return {
            "version": 1,
            "private_keys": {str(node): _b64(_private_bytes(key)) for node, key in sorted(self._private_keys.items())},
            "public_keys": {str(node): _b64(_public_bytes(key.public_key())) for node, key in sorted(self._private_keys.items())},
        }

    @classmethod
    def from_dict(cls, data: object) -> Authority:
        obj = _json_object(data)
        _fields(obj, {"version", "private_keys", "public_keys"})
        if type(obj["version"]) is not int or obj["version"] != 1:
            raise ValueError("Nepodržana verzija CA zapisa.")
        private_map, public_map = obj["private_keys"], obj["public_keys"]
        if not isinstance(private_map, dict) or not isinstance(public_map, dict) or not private_map:
            raise ValueError("Neispravne mape ključeva.")
        if set(private_map) != set(public_map):
            raise ValueError("Privatni i javni ključevi nemaju iste identitete.")
        keys: dict[int, Ed25519PrivateKey] = {}
        for raw_node, encoded_private in private_map.items():
            if not isinstance(raw_node, str) or not raw_node.isdecimal() or str(int(raw_node)) != raw_node:
                raise ValueError("Neispravan ID čvora u CA zapisu.")
            node = int(raw_node)
            private_raw = _unb64(encoded_private)
            public_raw = _unb64(public_map[raw_node])
            if len(private_raw) != 32 or len(public_raw) != 32:
                raise ValueError("Ed25519 ključevi moraju imati 32 bajta.")
            try:
                private = Ed25519PrivateKey.from_private_bytes(private_raw)
                derived = _public_bytes(private.public_key())
            except (TypeError, ValueError) as exc:
                raise ValueError("Neispravan Ed25519 privatni ključ.") from exc
            if derived != public_raw:
                raise ValueError("Javni ključ ne odgovara privatnom ključu.")
            keys[node] = private
        return cls(keys)


@dataclass(frozen=True)
class _Layer:
    node: int
    signature: bytes

    def to_dict(self) -> dict[str, object]:
        return {"node": self.node, "signature": _b64(self.signature)}


@dataclass(frozen=True, init=False)
class Message:
    """Nepromjenljiva vrednost i uređeni lanac potpisa."""

    wire_value: int
    _layers: tuple[_Layer, ...]

    def __init__(self, wire_value: int, layers: tuple[_Layer, ...]):
        if type(wire_value) is not int or wire_value not in (0, 1):
            raise ValueError("Telo poruke mora biti jedan bajt vrednosti 0 ili 1.")
        if not layers or any(not _node_id(layer.node) for layer in layers):
            raise ValueError("Poruka mora imati potpisane slojeve sa validnim ID-jevima.")
        if len({layer.node for layer in layers}) != len(layers):
            raise ValueError("Putanja poruke ne sme sadržati duplirane čvorove.")
        object.__setattr__(self, "wire_value", wire_value)
        object.__setattr__(self, "_layers", tuple(layers))

    @property
    def path(self) -> tuple[int, ...]:
        return tuple(layer.node for layer in self._layers)

    @classmethod
    def origin(cls, value: int, node: int, key: Ed25519PrivateKey) -> Message:
        if type(value) is not int or value not in (0, 1) or not _node_id(node) or not isinstance(key, Ed25519PrivateKey):
            raise ValueError("Neispravna vrednost ili ID izvora.")
        layer = _Layer(node, key.sign(_canonical({"node": node, "value": value, "previous": []})))
        return cls(value, (layer,))

    def append(self, node: int, key: Ed25519PrivateKey) -> Message:
        if not _node_id(node) or node in self.path or not isinstance(key, Ed25519PrivateKey):
            raise ValueError("Neispravan ili ponovljen ID potpisnika.")
        prior = [layer.to_dict() for layer in self._layers]
        layer = _Layer(node, key.sign(_canonical({"node": node, "value": self.wire_value, "previous": prior})))
        return Message(self.wire_value, self._layers + (layer,))

    def corrupt(self) -> Message:
        """Flipne telo bez menjanja prethodno potpisanih slojeva."""
        return Message(self.wire_value ^ 1, self._layers)

    def verify(self, ca: Authority, source: int) -> int:
        if not isinstance(ca, Authority) or not _node_id(source):
            raise ValueError("Neispravan CA ili ID izvora.")
        if not self._layers or self.path[0] != source:
            raise ValueError("Putanja ne počinje očekivanim izvorom.")
        for index in range(len(self._layers) - 1, -1, -1):
            layer = self._layers[index]
            previous = [item.to_dict() for item in self._layers[:index]]
            payload = _canonical({"node": layer.node, "value": self.wire_value, "previous": previous})
            try:
                ca.public_key(layer.node).verify(layer.signature, payload)
            except (InvalidSignature, ValueError) as exc:
                raise ValueError("Nevažeći potpis ili nepoznat potpisnik.") from exc
        return self.wire_value

    def to_dict(self) -> dict[str, object]:
        return {"version": 1, "wire_value": self.wire_value, "layers": [layer.to_dict() for layer in self._layers]}

    @classmethod
    def from_dict(cls, data: object) -> Message:
        obj = _json_object(data)
        _fields(obj, {"version", "wire_value", "layers"})
        if type(obj["version"]) is not int or obj["version"] != 1:
            raise ValueError("Nepodržana verzija poruke.")
        raw_layers = obj["layers"]
        if not isinstance(raw_layers, list) or not raw_layers:
            raise ValueError("Slojevi poruke moraju biti neprazna lista.")
        layers: list[_Layer] = []
        for raw in raw_layers:
            if not isinstance(raw, dict):
                raise ValueError("Neispravan potpisni sloj.")
            _fields(raw, {"node", "signature"})
            if not _node_id(raw["node"]):
                raise ValueError("Neispravan ID potpisnika.")
            signature = _unb64(raw["signature"])
            if len(signature) != 64:
                raise ValueError("Ed25519 potpis mora imati 64 bajta.")
            layers.append(_Layer(raw["node"], signature))
        return cls(obj["wire_value"], tuple(layers))
