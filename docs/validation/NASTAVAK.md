# Nezavisna validacija B — nastavak, komandna linija i pakovanje

**4. decembar 2026.** Provereni su R01–R19 iz [plana](../HIGH_LEVEL_PLAN.md) prema [originalnom zadatku](../source/son_projektni_zadatak.pdf), posebno strane 3–6. Pregledani su kod simulatora, matrica zahteva, README, arhitektura, primeri za odbranu i tri strane tehničkog PDF-a. Validacija koristi odvojene probne podatke i zasebnu kopiju instaliranog paketa.

**Svih 19 zahteva ima izvršnu ili dokumentacionu potvrdu.** Na završenom kodu prošlo je svih 45 projektnih testova i sve nezavisne provere. Tri nalaza o ulazima i kompatibilnosti snimaka su otklonjena i ponovo proverena.

## Okruženje i reprodukcija

Provera je izvršena na macOS-u uz Python 3.12.16 i cryptography 50.0.2. Od izvora je sagrađen običan wheel `son_abyz-1.0.0-py3-none-any.whl` i instaliran u privremeni virtuelni prostor. Završni test koristio je instalaciju, izvršnu komandu i radni direktorijum izvan radnog stabla. Putanja uvoza završavala se na `venv/lib/python3.12/site-packages/son/__init__.py`. Bajtovi svih šest Python modula u tom paketu upoređeni su sa kopijom za isporuku.

Osnovne provere mogu se ponoviti sledećim komandama iz korena projekta. Za oflajn instalaciju bazni Python treba već da ima cryptography, setuptools i podršku za izgradnju wheel paketa.

```sh
project_dir="$PWD"
probe_dir="$(mktemp -d)"
python3 -m unittest discover -s tests -v
python3 examples/odbrana.py --output "$probe_dir/odbrana"
python3 -m venv --system-site-packages "$probe_dir/venv"
"$probe_dir/venv/bin/python" -m pip install --no-index --no-build-isolation "$project_dir"
cd "$probe_dir"
son_cli="$probe_dir/venv/bin/son"
"$son_cli" run 4 1 honest --seed 7 --delay 0 --output projektni
"$son_cli" run 4 1 honest --seed 7 --delay 0 --mode authenticated --output autenticni
```

Za proveru višestrukog nastavka svaki poziv pokreće nov proces. Poređenje polazi od istog početnog snimka jer novi `run` generiše sveže ključeve. U nastavku se ista imena logova koriste više puta.

```sh
set -e
for mode in assignment authenticated
do
    d="$probe_dir/$mode"
    "$son_cli" run 5 2 faulty --seed 7 --mode "$mode" --delay 0 \
        --stop-after 0 --checkpoint "$d/start.json" --output "$d/start"
    "$son_cli" resume "$d/start.json" --delay 0 \
        --checkpoint "$d/sve.json" --output "$d/sve"
    snapshot="$d/start.json"
    for k in 1 4 7 8 37 38 38
    do
        "$son_cli" resume "$snapshot" --delay 0 --stop-after "$k" \
            --checkpoint "$d/k-$k.json" --output "$d/nastavak"
        snapshot="$d/k-$k.json"
    done
    cmp "$d/sve.json" "$snapshot"
    for log in simulation.log node-0.log node-1.log node-2.log node-3.log node-4.log
    do
        cmp "$d/sve/$log" "$d/nastavak/$log"
    done
done
```

U oba režima redovi konzole po presecima pokrili su isporuke 1–38 tačno jednom. Posle preseka 37 stigla je samo isporuka 38. Učitavanje završenog snimka ponovo je prikazalo konačne odluke bez nove isporuke. Svih šest logova i konačni JSON bili su identični bajt po bajt u obe grane svakog režima. Na svakom preseku istorija je jednaka odgovarajućem prefiksu neprekinute istorije i svih pet parova ključeva očuvano je bez promene.

## Pokrivenost R01–R19

Nezavisna provera je izvršila **180 scenarija i 3.174 isporuke**. Obuhvaćeni su N od 1 do 5, svaki dozvoljeni m, obe dostupne klase izvora, oba režima i semena 3, 7 i 12. Potpisi su proveravani zasebno pozivom Ed25519 javnog ključa iz biblioteke cryptography, nad samostalno sastavljenim potpisanim sadržajem svakog sloja. Očekivane putanje, klasifikacija prijema i odluke izračunate su odvojeno od metoda za sažetak.

| Zahtev | Izvršena provera i rezultat |
| --- | --- |
| R01 | Instalirana komanda i `python -m son` prihvataju N, m i klasu izvora. Pet nevažećih kombinacija i tri nevažeće pauze dale su kod 2 pre kreiranja logova. |
| R02 | Svaki scenario je imao N različitih čvorova, tačno m neispravnih i direktno odredište za svaki čvor osim izvora. Obuhvaćene su mreže sa jednim čvorom i mreže sa svim čvorovima neispravnim. |
| R03 | Izvor je u traženoj klasi u svakom slučaju. Za N=5 pojavili su se svih pet identiteta i oba bita. Početna konfiguracija, izvor, bit i podrazumevana vrednost −1 vide se na konzoli i u glavnom logu. |
| R04 | Svaki scenario je imao N različitih Ed25519 javnih ključeva. Svaki očekivano autentičan sloj potvrđen je javnim ključem njegovog potpisnika. |
| R05 | Lanac 3 → 0 → 2 prošao je posle serijalizacije i učitavanja. Promenjeni bit ili potpis, zamenjen redosled, pogrešan izvor, izmenjen, ponovljen ili nepoznat potpisnik odbijeni su. |
| R06 | U svakoj isporuci putanja sadrži različite čvorove. Svaka validna putanja koja sme dalje dala je sve dozvoljene produžetke, tačno jednom. Nijedna nije duža od min(N−1, m+1) potpisa, a sve simulacije ispraznile su red. |
| R07 | U oba kombinovana scenarija svih 38 isporuka nezavisno je povezano sa logom konkretnog primaoca. Provereni su redni broj, prethodni pošiljalac, putanja, usvojena vrednost i završni red svakog čvora. |
| R08 | U uzorku je bilo 108 oštećenih isporuka. U svakoj je poslednji potpis posrednika validan, izvorni potpis pada, isporuka upisuje −1 i sa te putanje nema dalje isporuke. |
| R09 | Za svaki čvor iz njegove istorije izvedeni su skup svih usvojenih vrednosti i skup autentičnih vrednosti. Odluke u obe varijante poklapaju se sa pravilom jedinstvenog elementa ili −1, uključujući prazan skup izvora. |
| R10 | `logging` ispisuje početne podatke, slanja i odluke. Za puno izvršavanje u oba režima sadržaj konzole simulatora identičan je glavnom logu. Pri traženom snimku CLI dodaje na konzolu i putanju snimka. |
| R11 | Instalirana komanda `son run 3 0 honest --seed 19` sa dve isporuke i podrazumevanom pauzom trajala je 2,684 s sa troškom pokretanja procesa. Projektni test sa zamenljivim satom broji tačan poziv od 1 s po novoj isporuci. |
| R12 | Za svaku fizički izvodljivu ekvivokaciju tačno jedan ispravan primalac dobio je alternativni bit, a ostali početni bit. Oba su prošla proveru porekla. |
| R13 | Za svaki slučaj sa neispravnim posrednikom i bar jednim slobodnim odredištem pronađena je jedna isporuka promenjenog tela. Javni ključ posrednika potvrđuje novu spoljašnju omotnicu. |
| R14 | Pročitani su komentari o izboru izvora, granici prosleđivanja, evidenciji nevažećeg prijema i obnovi. Dokumentovane pretpostavke o izvoru bez prijema, m=0, izostanku mete, iscrpljenoj putanji i dva skupa odluke odgovaraju izvršenjima. |
| R15 | Skripta za odbranu je ponovo izvršena. Pet glavnih logova, dva loga čvora 1 i transkript nastavka, ukupno osam priloženih datoteka, identični su novim izlazima. |
| R16 | Globalna funkcija snimila je stanje pre prve isporuke. Dva poziva unutar osmog koraka upisala su dva identična konzistentna snimka sa osam potvrđenih prijema. Obnova nastavlja prijemom 9. |
| R17 | Svaka granica 0, 1, 4, 7, 8, 37 i 38 prošla je kroz novu instancu instalirane komande. Ponovljeni nastavak na granici 38 radi i u već korišćenom direktorijumu. |
| R18 | Krajnja poređenja obuhvataju identitete, stanje napada, sve ključeve, potpise i red događaja, istoriju i izvedene odluke. Generator se posle inicijalizacije više ne koristi. Uprkos svežem procesu svi preostali događaji reprodukovani su tačno. |
| R19 | Oba poređenja po granama prošla su. Odsečeni JSON, pogrešna verzija, neodgovarajući SHA-256, nespareni ključevi i pogrešan red čekanja odbijeni su pre otvaranja izlaza. Kod poslednja dva slučaja spoljni kontrolni zbir odgovara sadržaju, pa se proverila i unutrašnja struktura. |

## Nalazi koji su ponovo provereni

- **Nekonačna pauza kroz Python API.** Prvobitni konstruktor prihvatao je `float("nan")` i `float("inf")`. Posle popravke `Runner(sim, nov_direktorijum, delay=vrednost)` za obe vrednosti vraća `ValueError` pre kreiranja izlaza.
- **Tip identiteta posrednika i kopije prijema.** Python izjednačava `True` i 1 pri običnom poređenju. Učitavanje sada razlikuje tipove identiteta i stare kopije evidencije. Broj koji je zamenio logičko polje `valid` u staroj kopiji prijema odbijen je. Aktuelni snimak izvodi sve istorije čvorova iz jedne proverene evidencije.
- **Kompatibilnost sa prvobitnim v1 snimkom.** Sačuvan je autentičan snimak starijeg paketa na granici 8, koji sadrži i polje `nodes`. Prolazna revizija ga je odbijala. Završni kod učitava taj isti snimak, sledeća isporuka je 9, a protokolsko stanje na granici 38 jednako je neprekinutom rezultatu starijeg paketa.

## Dodatne provere

1. Za ispravan izvor, N=4, m=1 i seed 7, ispravni primaoci 1 i 3 odlučuju (−1, 1) u režimu `assignment` i (1, 1) u režimu `authenticated`. Isporuka 6 ima istu grešku potpisa u oba slučaja. Za neispravan izvor, N=5, m=2 i isti seed, oba napada su vidljiva i sva tri ispravna primaoca odlučuju −1 u oba režima. Dokumentacija objašnjava zašto se IC1 i IC2 u prvom projektnom slučaju narušavaju.
2. Kontrolisani neuspeh atomskog preimenovanja ostavio je raniji snimak čitljivim i bajtovski nepromenjenim. Privremena datoteka je uklonjena. Običan snimak je imao režim 0600. Nijedan od pet privatnih ključeva nije pronađen u šest tekstualnih logova.
3. Dok je jedan proces ispisivao tri čvora, drugi proces je pokušao pisanje u isti direktorijum. Drugi je dobio kod 2, a prvi je dovršio sve isporuke sa glavnim logom identičnim svojoj konzoli. Sa ograničenjem od 24 otvorena deskriptora instalirana komanda je izvela 63 isporuke i napisala svih 64 loga čvorova za `run 64 0 honest`.
4. Original od sedam strana i tehnički pregled od tri strane pročitani su pomoću pypdf. Sve tri strane tehničkog pregleda renderovane su komandom `pdftoppm -r 85 -png output/pdf/son_tehnicki_pregled.pdf pregled` i vizuelno pregledane. Komande, putanja 0 → 2 → 1, tabela oba režima i komande za nastavak su čitljive. Brojevi strana i srpska slova prikazani su ispravno.

Validacija potvrđuje ponašanje na navedenom sistemu i verziji Pythona. Nastavni materijali sa časova nisu bili deo priloga. Algoritamske provere prate zahtev za potpisanim porukama i pretpostavke navedene u projektnoj arhitekturi.
