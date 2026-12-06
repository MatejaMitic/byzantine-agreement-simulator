# Završno stanje · 4. decembar 2026.

Isporučena je instalabilna aplikacija `son-abyz` 1.0.0 sa komandama `son run` i `son resume`. Obuhvaćeni su svi R01–R19, uključujući bonus snimanja i nastavka. Završna verzija prolazi **45 od 45 projektnih testova**. Dva nezavisna validatora su pregledala originalni zadatak i pokrenula sopstvene provere. Svi prijavljeni nalazi su zatvoreni. [Matrica zahteva](REQUIREMENTS.md) · [Validacija algoritma](validation/ALGORITAM.md) · [Validacija nastavka](validation/NASTAVAK.md)

## Izvršene završne komande

U ovom lokalnom repozitorijumu instalacija je pripremljena i u `.venv`. Komanda `.venv/bin/son run 4 1 honest --seed 7 --delay 0 --output runs/prvi` izvršena je iz korena projekta. Njena konzola, glavni log i referentni primer sa oštećenjem su bajtovski jednaki.

Komande su pokrenute lokalno na macOS-u sa Python-om 3.12.16 i bibliotekom cryptography 50.0.2. Virtuelno okruženje koristi već prisutne zavisnosti da bi instalacija mogla da se proveri bez pristupa mreži. Sledeći blok ponavlja završne provere iz korena projekta.

```sh
repo="$PWD"
py=/Users/matejamitic/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3
"$py" -m venv --system-site-packages tmp/son-test-venv
tmp/son-test-venv/bin/python -m pip install --disable-pip-version-check --no-index --no-build-isolation .
tmp/son-test-venv/bin/python -m unittest discover -s tests -v
tmp/son-test-venv/bin/python -m compileall -q son tests examples
tmp/son-test-venv/bin/python examples/odbrana.py --output tmp/odbrana-final
cd /private/tmp
"$repo/tmp/son-test-venv/bin/son" run 4 1 honest --seed 7 --delay 0 --output "$repo/tmp/provera-instalacije"
```

| Provera | Rezultat |
| --- | --- |
| Izgradnja i instalacija | Wheel paketa se gradi i instalira. Iz direktorijuma izvan projekta `import son` koristi instalirani `site-packages/son`. Konzolna komanda je izvršila svih 9 očekivanih isporuka. |
| Projektni testovi | 45 uspešnih, uključujući obe semantike, izmenjene potpise, slučaj nemoguće ekvivokacije, kompletne logove, neispravne argumente i snimke, atomski upis i konkurentne pisce. |
| Primeri za odbranu | Pet scenarija je pokrenuto. Osam sačuvanih tekstualnih izlaza u `examples/izlazi/` poklapa se bajt po bajt sa odgovarajućim novim izlazima. |
| Checkpoint | U kombinovanom primeru na granici 8 obrada se prekida. Novi proces nastavlja isporukom 9 i završava isporukom 38. Završni snimak i svih šest logova jednaki su rezultatu neprekinute grane koja je krenula iz istog početnog snimka. |
| Povećana mreža | Sa N=100, m=0 i ograničenjem na 24 otvorena deskriptora završeno je 99 isporuka i napravljena je 101 log datoteka. |
| Nezavisne provere | Svaki validator je posebno izvršio 180 scenarija i proverio 3.174 isporuke. Dodatne provere obuhvatile su stvarnu pauzu od jedne sekunde, višestruke nastavke i raniji v1 format. Validator A je proces prekinuo signalom SIGTERM i ponovio nastavak iz poslednjeg sačuvanog snimka. |

## Tehnički pregled i granice

[Tehnički PDF](../output/pdf/son_tehnicki_pregled.pdf) ima tri strane. Napravljen je ReportLab-om iz isporučenog Python okruženja. Tekst je pročitan pomoću pypdf, a sve tri strane su renderovane komandom `pdftoppm -r 108 -png output/pdf/son_tehnicki_pregled.pdf tmp/pdfs/pregled` i pojedinačno vizuelno proverene. SHA-256 isporučenog PDF-a je `f99bc85c57f0abf1421a65fdc0638ce4b0fc9e83288b39c80e4e2db57cd9aa8e`.

U projektnom režimu `assignment` vrednost −1 za neuspešan prijem ulazi u skup za odlučivanje. U izvršenom primeru sa N=4, m=1, ispravnim izvorom i semenom 7 ispravni primaoci 1 i 3 zato odlučuju −1 i 1. U režimu `authenticated` oba odlučuju 1. Vrednosti, model prosleđivanja i ponašanje izvora bez prijema obrazloženi su u [arhitekturi](ARCHITECTURE.md). Slučajne odluke u simulaciji donose se unapred, a privatni ključevi su deo lokalnog snimka. Za instalaciju na drugom računaru služi [README](../README.md).
