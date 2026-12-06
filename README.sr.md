# Simulacija vizantijskog dogovora sa potpisanim porukama

Konzolna aplikacija prikazuje kako čvorovi potpuno povezane mreže donose odluku kada izvor pošalje dve različite potpisane vrednosti ili posrednik ošteti već potpisanu poruku. Svako slanje ima redni broj i putanju. Simulacija može da se zaustavi i nastavi u drugom procesu iz snimka stanja.

## Instalacija i prvi primer

Potreban je Python 3.11 ili noviji. Iz korena projekta na macOS-u ili Linuxu pokreni sledeće komande.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
son run 4 1 honest --seed 7 --delay 0 --output runs/prvi
```

Otvori `runs/prvi/simulation.log` za ceo tok i `runs/prvi/node-1.log` za prijeme i odluku jednog čvora. Sa podrazumevanom pauzom svako slanje traje još jednu sekundu. Opcija `--delay 0` omogućava brze demonstracije. Sve komande rade i u obliku `python -m son`.

## Argumenti i izlaz

| Argument | Značenje |
| --- | --- |
| `run N m honest` ili `run N m faulty` | Pokreni novu mrežu sa N čvorova i tačno m neispravnih. Poslednji argument određuje klasu izvora. |
| `--seed S` | Ponovi izbor čvorova, početnog bita i scenarija. Sveži ključevi nastaju pri svakom novom pokretanju. Izabrano seme se beleži i kada ga program sam odabere. |
| `--mode assignment` | Podrazumevani režim. U skup za odluku ulazi i −1 za svaki neuspešan prijem. |
| `--mode authenticated` | U skup za odluku ulaze samo uspešno proverene vrednosti. Svaka greška se i dalje beleži u istoriji. |
| `--output DIR` | Direktorijum za `simulation.log` i `node-ID.log` svakog čvora. Podrazumevano je `runs/son`. |
| `--delay SEC` | Konačan nenegativan broj sekundi između prikaza slanja. Podrazumevano 1. |
| `--stop-after K` | Zaustavi se na ukupno K isporuka ili na kraju reda ako ga pre toga isprazniš. Brojanje se nastavlja iz snimka. |
| `--checkpoint FILE` | Sačuvaj stanje na mestu zaustavljanja ili na kraju. |
| `resume FILE` | Učitaj snimak i nastavi. Podaci o scenariju i režimu dolaze iz datoteke. |

Dozvoljeni su N ≥ 1 i 0 ≤ m ≤ N. U mreži mora postojati čvor iz tražene klase izvora. Na primer, `run 3 1 faulty` je ispravan ulaz. Ekvivokacija zahteva najmanje dva primaoca, među njima bar jednog ispravnog. Korupcija zahteva neispravnog posrednika i slobodno odredište.

## Šta pokazati na odbrani

```sh
python examples/odbrana.py
```

Skripta pokreće pet scenarija i proverava nastavak u novim procesima. Sačuvani primeri sa istim argumentima nalaze se u [vodiču za odbranu](examples/README.md).

U prvom primeru iz instalacije ispravan izvor 0 šalje bit 1. Čvor 2 oštećuje telo kada prosleđuje čvoru 1. Čvor 1 beleži i 1 i −1. U režimu `assignment` odlučuje −1, dok drugi ispravan primalac odlučuje 1. Ponovi iste argumente sa `--mode authenticated --output runs/autenticno` i uporedi poslednje redove logova. Oba ispravna primaoca tada odlučuju 1.

Izvor ne prima sopstvenu poruku, pa je njegov skup prazan i prikazana odluka nad tim skupom je −1. Njegov izvorni bit stoji u početnom zapisu. Saglasnost ispravnih primalaca (IC1) i poštovanje naredbe ispravnog izvora (IC2) odnose se na primaoce.

## Prekid i nastavak

```sh
son run 5 2 faulty --seed 7 --delay 0 --stop-after 8 \
  --checkpoint runs/stanje.json --output runs/pre
son resume runs/stanje.json --delay 0 --output runs/posle
```

Druga komanda prvi put prikazuje isporuku 9. Krajnje tekstualne datoteke sadrže i prvih osam isporuka iz istorije. One se pri nastavku upisuju u logove bez ponovnog protokolskog slanja. Isti direktorijum može se ponovo koristiti za isti niz komandi. `.son-managed-logs.json` označava logove prethodnog pokretanja kojima aplikacija upravlja. Za dva nezavisna prikaza odaberi različite direktorijume.

Snimak sadrži privatne ključeve simulacije i čuva se u datoteci dostupnoj vlasniku. SHA-256 služi za otkrivanje promene sadržaja. Za nastavak koristi lokalni snimak iz poznatog izvora. Poziv iz aplikacionog koda izgleda ovako.

```python
from son.engine import Simulation
from son.run import Runner, load_checkpoint, save_checkpoint

sim = Simulation.new(5, 2, "faulty", seed=7)
runner = Runner(sim, "runs/api", delay=0)
runner.run(until=8)
save_checkpoint(runner, "runs/api.json")

nastavak = Runner(load_checkpoint("runs/api.json"), "runs/api-nastavak", delay=0)
nastavak.run()
```

## Testovi i dokumentacija

```sh
python -m unittest discover -s tests -v
```

- [Tehnički pregled u PDF-u](output/pdf/son_tehnicki_pregled.pdf) daje sažeto objašnjenje rada i demonstracije.
- [Arhitektura](docs/ARCHITECTURE.md) opisuje ponašanje, pretpostavke i interfejse.
- [Matrica R01–R19](docs/REQUIREMENTS.md) povezuje svaku stavku zadatka sa kodom i proverom.
- [Izveštaji nezavisnih validatora](docs/validation/) i [završne provere](docs/COMPLETION.md) beleže stvarno izvršene komande i rezultate.
- [Organizacija rada](docs/AGENT_WORKFLOW.md) prati zadatke izvođača, integraciju i validaciju.
- [Originalni projektni zadatak](docs/source/son_projektni_zadatak.pdf) i [početni plan](docs/HIGH_LEVEL_PLAN.md) su u repozitorijumu.
