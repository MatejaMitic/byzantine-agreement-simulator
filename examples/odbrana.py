"""Pokreni scenarije za odbranu i uporedi dve grane istog izvršavanja."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile


SEED = "7"
SCENARIOS = [
    ("ispravna-mreza", 4, 0, "honest", "assignment"),
    ("ostecenje", 4, 1, "honest", "assignment"),
    ("ostecenje-autenticno", 4, 1, "honest", "authenticated"),
    ("ekvivokacija", 3, 1, "faulty", "assignment"),
    ("oba-napada", 5, 2, "faulty", "assignment"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("runs/odbrana"))
    root = parser.parse_args().output.resolve()

    def invoke(folder, *args):
        out = root / folder
        cmd = [sys.executable, "-m", "son", *map(str, args), "--delay", "0", "--output", str(out)]
        return subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1],
                              check=True, stdout=subprocess.PIPE, text=True).stdout

    for folder, n, m, source_kind, mode in SCENARIOS:
        invoke(folder, "run", n, m, source_kind, "--mode", mode, "--seed", SEED)
        print(f"{folder}  {root / folder / 'simulation.log'}")

    # Ista početna tačka čuva iste ključeve u oba odvojena procesa.
    with tempfile.TemporaryDirectory() as temp:
        zero, cut = (Path(temp) / name for name in ("pocetak.json", "presek.json"))
        a, b = (Path(temp) / name for name in ("zavrsni-a.json", "zavrsni-b.json"))
        invoke("pocetak", "run", 5, 2, "faulty", "--seed", SEED, "--stop-after", 0, "--checkpoint", zero)
        invoke("neprekinuto", "resume", zero, "--checkpoint", a)
        invoke("prekid", "resume", zero, "--stop-after", 8, "--checkpoint", cut)
        console = invoke("nastavak", "resume", cut, "--checkpoint", b)
        if a.read_bytes() != b.read_bytes():
            raise RuntimeError("Završni snimci dve grane se razlikuju.")
        for name in ("simulation.log", *(f"node-{i}.log" for i in range(5))):
            if (root / "neprekinuto" / name).read_bytes() != (root / "nastavak" / name).read_bytes():
                raise RuntimeError(f"Razlika između grana u {name}")
        # Završni status CLI sadrži privremenu putanju; izdvajamo samo konzolu simulatora.
        console = "\n".join(line for line in console.splitlines() if not line.startswith("Snimak posle "))
        (root / "nastavak" / "konzola.txt").write_text(console + "\n", encoding="utf-8")
    print("Prekid posle 8 isporuka. Novi proces je proizveo identičan završni snimak i svih 6 logova.")


if __name__ == "__main__":
    main()
