# Nezavisna validacija A · algoritam i kriptografija

**Ishod, 4. decembar 2026.** Svih 19 stavki prolazi nakon dve ispravke pri učitavanju kontrolne tačke. Na 180 lokalnih simulacija proverene su sve 3.174 isporuke i 8.262 sloja potpisa. U sedam odvojenih nastavaka i posle prinudnog prekida procesa završni snimak i svih šest logova odgovaraju neprekinutom izvršavanju, bajt po bajt.

Kriterijume sam pročitao iz svih sedam strana [originalnog zadatka](../source/son_projektni_zadatak.pdf), naročito strana 3–6, i iz [početnog plana](../HIGH_LEVEL_PLAN.md). Pročitao sam izvorni kod, README, arhitekturu i vodič za odbranu. Provere su izvršene na macOS-u sa Python-om 3.12.16, bibliotekom `cryptography` 50.0.2 i programom OpenSSL 4.0.3. Prvo pokretanje projektnog skupa dalo je 38 uspešnih testova. Posle popravki prošle su ponovljene nezavisne provere opisane ispod. Na zaključenom kodu završna komanda `python -m unittest discover -s tests -q` izvršila je svih 45 testova za 1,686 s sa rezultatom `OK`.

## Provera prema zahtevima

| ID | Samostalna provera | Rezultat |
| --- | --- | --- |
| R01 | Oba CLI oblika, `python -m son` iz repozitorijuma i instalirani `son` iz drugog direktorijuma. Nevažeći ulazi uključivali su N=0, negativan/prevelik m, nepostojeću klasu izvora, pogrešan režim i NaN za pauzu. | Ispravni ulazi pokreću simulaciju. Svih devet nevažećih poziva završilo se kodom 2 i porukom na stderr. |
| R02 | Za svaki N od 1 do 5, svaki m od 0 do N, svaku izvodljivu klasu izvora, oba režima i semena 2, 7 i 37 proverio sam tačno m neispravnih i prvu isporuku svakom drugom čvoru. | Svih 180 scenarija odgovara zadatoj klasi i potpunom grafu. |
| R03 | Uporedio sam izbor, bit, podrazumevanu vrednost i seme sa konzolom i glavnim logom. Scenario bez eksplicitnog semena ponovljen je ispisanim semenom. | U matrici se pojavljuju oba bita i svih pet mogućih identiteta izvora. Ponovljeni scenario ima jednake izbore i sveže ključeve. |
| R04 | Iz tabele CA učitao sam javne ključeve nezavisno od `Message.verify`. Uporedio sam pripadnost svakom identitetu, različitost ključeva i odbijanje potpisa ključevima druge CA. | Svaki očekivani potpis proverava se odgovarajućim Ed25519 ključem. Druga CA odbija lanac. |
| R05 | Za svaki sloj zasebno sam sastavio potpisani niz iz bita, identiteta i prethodnih slojeva. Pored direktnih provera bibliotekom, sedam potpisa proverio sam zasebnim OpenSSL procesom. | Na zdravom lancu važe sva tri sloja. Posle promene tela i potpisa četvrtog čvora važi samo spoljni sloj. Osam negativnih proba poruke je odbijeno. |
| R06 | Nezavisno sam enumerisao permutacije primalaca po rastućoj dužini do min(m+1, N−1), sa prekidom grane iza oštećene poruke. Uporedio sam svaku putanju, pošiljaoca, primaoca, bit i zastavicu sa redom motora. | Svih 3.174 događaja odgovaraju očekivanju. Nema petlji ni nedostajućih odredišta. Poslednji događaj prazni red. |
| R07 | Za svih 38 događaja kombinovanog scenarija razvrstao sam glavnu istoriju po krajnjem primaocu i uporedio brojeve, pošiljaoca, telo, usvojenu vrednost i celu putanju sa svih pet datoteka čvorova. | Svaki prijem je tačno jednom u datoteci primaoca. Poslednji red svake datoteke odgovara jednoj odluci u glavnom logu. |
| R08 | Na svakom oštećenom paketu zasebno sam proverio slojeve i da li korak upisuje −1. | Tačno 108 odbijenih isporuka u 180 scenarija. Svaka beleži izmenjeno telo i usvojenu vrednost −1. |
| R09 | Za svaki čvor iz osnovnog niza isporuka nezavisno sam formirao skup svih vrednosti i skup autentičnih vrednosti. Proverio sam pravilo izbora nad praznim, jednočlanim i višečlanim skupom. | Svi skupovi i odluke se slažu. U devet projektnih scenarija bar dva ispravna primaoca odlučuju različito. U isprobanim autentifikovanim scenarijima svi ispravni primaoci se slažu i poštuju bit ispravnog izvora. |
| R10 | Uporedio sam konzolu svežeg procesa sa celim `simulation.log`, izuzimajući završnu CLI potvrdu sa putanjom snimka. Pregledao sam upotrebu `logging.FileHandler` i `logging.StreamHandler`. | Početne informacije, svih 38 isporuka i sve završne odluke su jednake. Privatni ključevi iz snimka se ne pojavljuju ni u jednom od šest logova. |
| R11 | Pokrenuo sam CLI bez opcije `--delay` i merio vreme između dva uzastopna reda isporuke iz cevi procesa. Brza matrica i primeri koriste nulu. | Izmeren razmak između dve poruke bio je 1,004 s. |
| R12 | Proverio sam da izdvojeni primalac neispravnog izvora pripada ispravnoj grupi, da dobija suprotan bit, a ostali standardni, sa važećim potpisom. | U primeru `3 1 faulty --seed 7` čvor 1 direktno šalje bit 0 čvoru 0 i bit 1 čvoru 2. Oba primaoca na kraju imaju {0, 1}. |
| R13 | Proverio sam promenu bita na prvoj mogućoj izlaznoj putanji posrednika, ispravan spoljni potpis i neuspešnu unutrašnju proveru. Proverio sam i mreže bez mogućnosti posredničkog slanja. | Stvarna promena tela objašnjava svako odbijanje. U primeru `4 1 honest --seed 7` oštećena je isporuka 6 sa putanjom 0 → 2 → 1. |
| R14 | Uporedio sam komentare i arhitekturu sa m=0, N=1, svim neispravnim čvorovima, jednom dostupnom destinacijom i istom vrednošću koja stiže raznim putanjama. | Uslov dubine, prazna istorija izvora, prekid neispravne putanje i uslovi za napade odgovaraju ponašanju. |
| R15 | Ponovo sam izvršio skriptu za odbranu i uporedio svaki sačuvani primer sa njegovim novim izlazom. Pročitao sam komande i rezultate u PDF-u, README-u i vodiču. | Svih osam referentnih datoteka iz `examples/izlazi` identično je novim izlazima. |
| R16 | Pozvao sam globalni `save_checkpoint` iz metode prijema tokom aktivnog događaja, proverio da datoteka tada još ne postoji, pustio događaj da se završi i učitao snimak. | Posle prve isporuke stanje učitanog snimka u potpunosti odgovara stanju živog motora. |
| R17 | Iz istog početnog snimka pokretao sam novi OS proces na presecima posle 1, 3, 4, 7, 8, 37 i 38 isporuka. | Prvi novi broj je K+1. Posle 38. nema novih isporuka. U izlaznim datotekama ima tačno 38 događaja. |
| R18 | Za svaki presek uporedio sam ključeve, završni JSON i logove. Dodatno sam nastavio 24 snimka neposredno posle ubacivanja oštećene poruke u red. | Ključevi, poruke, napadi, red, istorija i izvedene odluke daju identične krajeve. Prava pristupa snimka su 0600. Dve otkrivene greške su zatvorene. |
| R19 | Podigao sam proces iz snimka 3, prekinuo ga signalom SIGTERM nakon prikaza isporuke 5 i ponovo ga pokrenuo iz trajno sačuvanog snimka 3 u istom izlaznom direktorijumu. | Prekinuti proces završio je kodom −15. Novi proces prikazuje 4–38. Krajnji snimak i svih šest logova bajtovski su identični neprekinutoj grani. |

## Dva otkrivena i zatvorena nalaza

**Dodatno oštećenje potpisa u redu.** Posle drugog događaja u `4 1 honest --seed 7`, red sadrži legitimno oštećeni paket sa putanjom 0 → 2 → 1. Na lokalnoj kopiji snimka promenio sam dodatno jedan bajt potpisa izvora. U zasebnoj kopiji promenio sam jedan bajt potpisa posrednika. Pre popravke učitavanje je prihvatalo oba snimka. Završna verzija proverava tačan očekivani omotač ove jedine predviđene korupcije. Ponovio sam obe probe preko `son resume` sa ponovo izračunatim kontrolnim zbirom. Proces odbija obe datoteke kodom 2. Svih 24 izvorno valjanih snimka sa oštećenim paketom na čekanju nastavljaju se do istog rezultata kao neprekinuta grana.

**Pogrešan tip evidentirane vrednosti.** U početnom formatu mogao sam da u duplikatu prijema čvora zamenim ceo broj 1 sa JSON vrednošću `true`. Učitavanje je prihvatilo tip i vratilo odluku `True`. Završni format rekonstruiše prijeme čvora iz jedne istorije sa strogom proverom tipova. Posebno sam potvrdio da legitimni raniji v1 snimak sa odeljkom `nodes` daje istovetno stanje i odluke kada se učita. Ponovljene probe odbile su raniji v1 sa neispravnom kopijom prijema u `nodes`, logičke vrednosti u poljima `seq`, `value` i `wire_value`, decimalnu vrednost `1.0` u polju `value` i decimalni ID posrednika. Osam pojedinačnih regresionih proba za oba nalaza prošlo je preko novog CLI procesa. Posebno je odbijeno pet snimaka sa oštećenom JSON strukturom, pogrešnim SHA-256, nepoznatom verzijom, pogrešnim redosledom FIFO-a ili nepodudarnim parom ključeva.

## Reprodukcija

Komande su pokrenute iz korena projekta. `PY` označava korišćeni Python, a `T` prazan privremeni direktorijum. U istom direktorijumu mogu se ponoviti testovi, render PDF-a i poređenje dve grane istog izvršavanja.

```sh
PY=/Users/matejamitic/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3
T=$(mktemp -d)
"$PY" -m unittest discover -s tests -v
"$PY" examples/odbrana.py --output "$T/odbrana"
pdftoppm -r 95 -png output/pdf/son_tehnicki_pregled.pdf "$T/strana"
"$PY" -m son run 5 2 faulty --seed 19 --mode authenticated --delay 0 --stop-after 0 --checkpoint "$T/start.json" --output "$T/pocetak"
"$PY" -m son resume "$T/start.json" --delay 0 --checkpoint "$T/ref.json" --output "$T/referenca"
"$PY" -m son resume "$T/start.json" --delay 0 --stop-after 7 --checkpoint "$T/rez.json" --output "$T/rez"
"$PY" -m son resume "$T/rez.json" --delay 0 --checkpoint "$T/kraj.json" --output "$T/rez"
cmp "$T/ref.json" "$T/kraj.json"
diff -r "$T/referenca" "$T/rez"
```

Sledeći kratak primer ponavlja nezavisnu proveru očekivanih putanja za sve slučajeve iz matrice, bez oslanjanja na skup testova projekta. Na proveravanoj verziji rezultat je `180 3174`.

```python
from itertools import permutations, product
from son.engine import Simulation

scenariji = isporuke = 0
for n in range(1, 6):
    for m, izvor, seed, rezim in product(range(n + 1), ("honest", "faulty"),
                                        (2, 7, 37), ("assignment", "authenticated")):
        if (izvor == "honest" and m == n) or (izvor == "faulty" and m == 0):
            continue
        s = Simulation.new(n, m, izvor, seed, rezim)
        ostali = sorted(set(range(n)) - {s.source})
        posrednik = min(s.faulty - {s.source}, default=None)
        kvar = None
        if posrednik is not None and n >= 3:
            kvar = (s.source, posrednik, min(set(ostali) - {posrednik}))
        for d in range(1, min(m + 1, n - 1) + 1):
            for nastavak in permutations(ostali, d):
                put = (s.source, *nastavak)
                if len(put) > 3 and put[:3] == kvar:
                    continue
                zapis = s.step()
                assert tuple(zapis["path"]) == put
                assert zapis["valid"] == (put != kvar)
                isporuke += 1
        assert not s.queue
        scenariji += 1
print(scenariji, isporuke)
```

Za nezavisnu proveru potpisa koristio sam kanonski JSON objekta `{"node": id, "previous": prethodni_slojevi, "value": bit}`, sa sortiranim ključevima, bez razmaka i sa UTF-8/ASCII kodiranjem. Uz PEM javni ključ, dekodiran 64-bajtni potpis i tako pripremljeni fajl, izvršena komanda je bila `openssl pkeyutl -verify -pubin -inkey key.pem -rawin -in payload.bin -sigfile sig.bin`. Na zdravoj poruci povratni kodovi redom od izvora bili su 0, 0, 0. Na poruci sa promenjenim telom i novim četvrtim potpisom bili su 1, 1, 1, 0.

Instalaciju sam proverio iz kopije isporučenog paketa komandom `python -m pip install --no-index --no-build-isolation --no-deps PUTANJA` u privremenom virtuelnom okruženju sa postojećim zavisnostima. Skripta `son run 3 1 faulty --seed 4 --delay 0` učitala je modul iz instaliranog `site-packages` i prikazala četiri isporuke. Mrežno preuzimanje paketa nije bilo deo ove lokalne provere.

Sve tri strane [tehničkog PDF-a](../../output/pdf/son_tehnicki_pregled.pdf) sam otvorio kao raster nakon renderovanja alatom Poppler. Komande, tabela odluka, putanja 0 → 2 → 1, paginacija i slova č, ć, š, đ i ž čitljivi su. Uputstva za pokretanje i nastavak odgovaraju stvarnom CLI-u.

Projektno pravilo `assignment` namerno uključuje −1 za odbijeni paket. Uz ispravan izvor zbog toga je moguća različita odluka dva ispravna primaoca, kao u sačuvanom primeru sa semenom 7. Režim `authenticated` u isprobanim scenarijima otklanja taj efekat. Rezultati matrice važe za opisane modele napada i predstavljaju izvršene provere konačnog broja slučajeva.
