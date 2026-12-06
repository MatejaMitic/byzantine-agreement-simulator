# Primeri za odbranu

Komanda `python examples/odbrana.py` pokreće ove primere redom u zasebnim procesima. Svaki koristi `--seed 7 --delay 0`. Puni izlazi nastaju u `runs/odbrana/`. U direktorijumu `izlazi/` sačuvani su glavni logovi, dva zapisa istog primaoca u različitim režimima i konzola nastavka.

| Argumenti iza komande son | Isporuke | Nalaz |
| --- | ---: | --- |
| `run 4 0 honest` | 3 | Izvor 2 šalje bit 0. Sva tri primaoca odlučuju 0. [Log](izlazi/ispravna-mreza/simulation.log) |
| `run 4 1 honest` | 9 | Čvor 2 oštećuje telo na putanji 0 → 2 → 1. Primalac 1 odlučuje −1, a ispravni primalac 3 odlučuje 1. [Log čvora 1](izlazi/ostecenje/node-1.log) |
| `run 4 1 honest --mode authenticated` | 9 | Ista putanja daje istu grešku na isporuci 6. Čvor 1 sada odlučuje 1 nad autentičnim skupom {1}. [Log čvora 1](izlazi/ostecenje-autenticno/node-1.log) |
| `run 3 1 faulty` | 4 | Izvor 1 šalje 0 čvoru 0 i 1 čvoru 2. Oba direktna potpisa su važeća. Nakon prosleđivanja oba primaoca vide {0, 1} i odlučuju −1. [Log](izlazi/ekvivokacija/simulation.log) |
| `run 5 2 faulty` | 38 | Izvor 2 potpisuje dve vrednosti. Posrednik 1 oštećuje jednu poruku. Isporuka 8 je odbijena, a preostale validne putanje se dovršavaju. [Log](izlazi/oba-napada/simulation.log) |

## Demonstracija bonusa

```sh
son run 5 2 faulty --seed 7 --stop-after 8 --delay 0 --checkpoint runs/snimak.json --output runs/prekid
son resume runs/snimak.json --delay 0 --output runs/nastavak
```

Na granici 8 završena je neispravna isporuka. Nastavak u novom procesu ispisuje događaje 9–38 i završnu odluku za svaki od pet čvorova. U njegovom glavnom logu događaji 1–38 pojavljuju se tačno po jednom. Prethodni događaji vidljivi su i ako je izlazni direktorijum prazan. [Konzola nastavka](izlazi/nastavak/konzola.txt)

Skripta dodatno pravi početni snimak pre prve isporuke, iz njega izvodi neprekinutu i prekinutu granu i poredi oba završna snimka i svih šest logova. Svaki deo pokreće posebnim Python procesom. Privremeni snimci sa privatnim ključevima uklanjaju se po završetku poređenja.
