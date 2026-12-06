"""Komandna linija za pokretanje i nastavak jednog scenarija."""

import argparse
import math
from pathlib import Path
import sys

from .engine import Simulation
from .run import Runner, load_checkpoint, save_checkpoint, validate_checkpoint_path


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="son", description="Simulacija AByz(N, m) sa potpisanim porukama.")
    commands = cli.add_subparsers(dest="command", required=True, title="komande")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--output", type=Path, default=Path("runs/son"), metavar="DIR",
                        help="direktorijum za glavni zapis i zapise čvorova (runs/son)")
    common.add_argument("--delay", type=float, default=1.0, metavar="SEC",
                        help="pauza pri svakom slanju u sekundama (1, za brzi prikaz 0)")
    common.add_argument("--stop-after", type=int, metavar="K",
                        help="zaustavi se posle ukupno K isporuka, uključujući one iz snimka")
    common.add_argument("--checkpoint", type=Path, metavar="FILE",
                        help="sačuvaj snimak nakon zaustavljanja ili završetka")
    start = commands.add_parser("run", parents=[common], help="pokreni novi scenario")
    start.add_argument("n", type=int, metavar="N", help="broj čvorova")
    start.add_argument("m", type=int, help="broj neispravnih čvorova")
    start.add_argument("source_kind", choices=["honest", "faulty"], help="ispravan ili neispravan izvor")
    start.add_argument("--seed", type=int, help="seme za izbor scenarija")
    start.add_argument("--mode", choices=["assignment", "authenticated"], default="assignment",
                       help="skup za odlučivanje (podrazumevano assignment)")
    resume = commands.add_parser("resume", parents=[common], help="nastavi simulaciju iz snimka")
    resume.add_argument("snapshot", type=Path, metavar="FILE", help="putanja do sačuvanog snimka")
    return cli


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    if not math.isfinite(args.delay) or args.delay < 0:
        cli.error("--delay mora biti konačan nenegativan broj.")
    if args.stop_after is not None and args.stop_after < 0:
        cli.error("--stop-after mora biti nenegativan ceo broj.")
    try:
        if args.checkpoint is not None:
            validate_checkpoint_path(args.output, args.checkpoint)
        if args.command == "run":
            sim = Simulation.new(args.n, args.m, args.source_kind, args.seed, args.mode)
        else:
            validate_checkpoint_path(args.output, args.snapshot)
            sim = load_checkpoint(args.snapshot)
        if args.stop_after is not None and args.stop_after < len(sim.history):
            raise ValueError("--stop-after je manji od broja isporuka u snimku.")
        runner = Runner(sim, args.output, delay=args.delay)
        runner.run(until=args.stop_after)
        if args.checkpoint is not None:
            save_checkpoint(runner, args.checkpoint)
            print(f"Snimak posle {len(sim.history)} isporuka: {args.checkpoint}")
    except (ValueError, OSError, OverflowError) as error:
        print(f"son: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Izvršavanje prekinuto.", file=sys.stderr)
        return 130
    return 0
