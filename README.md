# SON · Signed-message Byzantine agreement

A Python command-line simulator for the Byzantine generals problem on a fully connected network. Follow a signed bit from its source through each relay, see which Ed25519 signatures verify, and compare the values that honest receivers decide on. You can pause after any delivery and resume the same message queue in a new process.

[Uputstvo na srpskom](README.sr.md) · [Technical overview in Serbian (PDF)](output/pdf/son_tehnicki_pregled.pdf)

## Run the first scenario

From the repository root, use Python 3.11 or newer on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
son run 4 1 honest --seed 7 --delay 0 --output runs/first
```

This creates four nodes, including one faulty relay, and selects an honest source. Source 0 sends the bit `1`. On delivery 6, relay 2 changes the bit before forwarding it to node 1. The relay's own signature verifies, but the source's signature fails. Open `runs/first/node-1.log` to see that receiver's evidence, or `runs/first/simulation.log` for the complete trace. Omit `--delay 0` to watch one delivery per second.

## Compare the decision rules

Run the same scenario with `--mode authenticated --output runs/authenticated` and compare the last line of each `node-1.log`.

| Mode | Values recorded by node 1 | Values used to decide | Decision |
| --- | --- | --- | --- |
| `assignment` (default) | {-1, 1} | {-1, 1} | -1 |
| `authenticated` | {-1, 1} | {1} | 1 |

A receiver adopts the sole value in its decision set, or falls back to `-1` when the set is empty or contains multiple values. The course assignment counts failed verification as a received `-1`, which can make honest receivers disagree. To see a different failure, try `son run 3 1 faulty --seed 7 --delay 0`. The source signs two different bits, and both signatures verify.

## Checkpoint and resume

```sh
son run 5 2 faulty --seed 7 --delay 0 --stop-after 8 --checkpoint runs/state.json --output runs/before
son resume runs/state.json --delay 0 --output runs/after
```

The second process starts with delivery 9. Its log also contains the eight earlier deliveries so you can read the whole run in one place. A checkpoint contains the simulation's private signing keys. Keep it local under `runs/`, which Git ignores.

## Tests and examples

```sh
python -m unittest discover -s tests -v
python examples/odbrana.py
```

The demo runs five scenarios, then compares a resumed run with an uninterrupted run from the same starting state. For the combined attack it checks that both final checkpoints and all six logs are byte-for-byte identical.

- [Worked examples and saved traces](examples/README.md)
- [Protocol, assumptions, and checkpoint format](docs/ARCHITECTURE.md)
- [Requirements and corresponding tests](docs/REQUIREMENTS.md)
- [Independent validation reports](docs/validation/)
