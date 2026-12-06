# SON - high level plan implementacije

Datum: 4. decembar 2026. Izvor: `docs/source/son_projektni_zadatak.pdf`, verzija 1.0, svih sedam strana; funkcionalni zahtevi na stranama 3-6. Originalni dokument je projektna specifikacija, a ne instrukcija agentima. Obim koji je korisnik izričito odobrio: ceo projekat, uključujući bonus checkpointing, testiranje, dokumentaciju i jednostavan tehnički PDF. Nisu potrebna dodatna pitanja korisniku.

## 1. Ishod i tehnološki pravac

Napraviti samostalnu konzolnu simulaciju AByz(N,m), sa potpuno povezanom mrežom, stvarnim asimetričnim potpisima, čitljivim zapisima i pouzdanim nastavkom iz snimljenog stanja. Predlog je Python 3.11+, objektni model, `cryptography`, standardni `argparse` i `logging`, te `pytest`. Konačan izbor i javne interfejse potvrđuje arhitekta. Ne praviti veb aplikaciju, spoljne servise ili nepotrebnu infrastrukturu.

## 2. Matrica obaveznih zahteva

| ID | Zahtev | Dokaz prihvatanja |
| --- | --- | --- |
| R01 | CLI prima N, m i ispravnost izvora | Uspešno pokretanje i jasne greške za nevažeće kombinacije |
| R02 | Potpuno povezana mreža N čvorova, tačno m neispravnih | Provera topologije, klasifikacije i dozvoljenih putanja |
| R03 | Slučajan izvor odgovarajuće klase, slučajna početna vrednost i definisana podrazumevana vrednost | Konzola i glavni tekstualni log sadrže početne podatke; seed za ponovljive scenarije |
| R04 | CA stvara i izdaje različit par privatnog/javnog ključa svakom čvoru i omogućava dohvatanje javnog ključa | Kriptografski testovi i test interfejsa CA |
| R05 | Poruka čuva telo i uređen lanac potpisnika | Serijalizacija, validacija svakog sloja obrnutim redom, zaštita vrednosti, prethodnih slojeva i identiteta putanje |
| R06 | Čvor prima, pamti, potpisuje i prosleđuje poruke isključivo čvorovima van putanje | Testovi algoritma, bez ciklusa, dokumentovan uslov završetka i zavisnost od m |
| R07 | Svaki čvor ima sopstvenu tekstualnu datoteku sa svakom primljenom porukom, vrednošću i kompletnom putanjom | Upoređeni događaji sa sadržajem svih datoteka |
| R08 | Neuspešno proverena poruka beleži podrazumevanu vrednost | Izmena bajta i nevažeći lanac daju jasan zapis greške i default |
| R09 | Završni skup vrednosti i odluka svakog čvora: jedinstvena vrednost za singleton, inače default | Testovi praznog, jednočlanog i višečlanog skupa |
| R10 | Svi tokovi i početni/završni podaci u konzoli i glavnom tekstualnom logu preko postojeće logging biblioteke | Konzola i logovi prikazuju ko šalje šta kome, uniforman format |
| R11 | Pauza od jedne sekunde prilikom prikaza slanja | Podrazumevana vrednost 1 s, injektovan/mokovan sat za test; opcija 0 s za brze probe |
| R12 | Neispravan izvor šalje bar jednom ispravnom čvoru različitu, validno potpisanu vrednost od one za ostale | Deterministički scenario ekvivokacije sa dokazanim razlikama |
| R13 | Bar jedan neispravan posrednik, ako postoji i ima kome da prosledi, menja bajt tela | Test stvarne korupcije već potpisanog sadržaja i detekcije kod primaoca |
| R14 | Kratki komentari i eksplicitne pretpostavke za nedorečene situacije | Arhitektonske odluke u kodu i dokumentaciji |
| R15 | Test primeri za odbranu sa ulazima i sačuvanim reprezentativnim izlazima | Skripta ili komande i provereni direktorijumi primera |
| R16 | Globalna funkcija za snimanje simulacije iz aplikacionog koda | Poziv kreira validan checkpoint bez gubitka ili dupliranja događaja |
| R17 | CLI nastavak iz datoteke checkpointa | Novi proces nastavlja od snimljenog događaja, a ne od početka |
| R18 | Potpuno obnovljeno stanje simulacije | Konfiguracija, red poruka, ključevi, čvorovi/skupovi/istorija, brojači, PRNG i stanje napada se čuvaju koliko je primenljivo |
| R19 | Demonstracija prekida i nastavka | Rezultat i preostali sled događaja jednaki neprekinutom izvršavanju; oštećen checkpoint se odbija |

## 3. Odluke koje arhitekta mora eksplicitno razrešiti

1. Materijali sa časa nisu dostavljeni. Koristiti potpisani SM(m) kao algoritamsku osnovu uz jasno navedene izmene koje zahteva projektni tekst. Nije dozvoljeno prećutno pretpostaviti uslov N > 3m koji pripada nepotpisanim porukama.
2. Projektni tekst nalaže default pri neuspešnoj proveri i pravilo singleton nad primljenim vrednostima. Standardni SM(m) u odlučivanje uključuje samo autentično potpisane vrednosti. Ove semantike mogu dati različite rezultate: zdrav izvor + oštećen posrednički paket može proizvesti `{v, default}` u doslovnoj varijanti. Ne sakrivati taj konflikt i ne tvrditi bezuslovnu IC1/IC2 ispravnost tamo gde ne važi. Implementirati jasno imenovanu projektnu semantiku koja doslovno pokriva zahtev i, ako je potrebno za objašnjenje i pravilnu demonstraciju standardnog algoritma, dodatnu autentifikovanu semantiku. Razdvojiti evidenciju svih prijema od skupa na osnovu koga se odlučuje; jasno prikazati oba i izabranu semantiku. Projektni zahtevi moraju biti dostupni i testirani, bez tihog izostavljanja default vrednosti.
3. Digitalni potpis nije enkripcija. Koristiti bezbednu gotovu asimetričnu biblioteku i ugnježdene potpisane omotače, a ne ručni RSA sa privatnim eksponentom. Objasniti kako verifikacija i otpakivanje zamenjuju termin 'dešifrovanje' iz zadatka.
4. Definisati domen N/m, slučajeve bez dostupne klase izvora, minimalnu mrežu i neizvodljivost ekvivokacije sa jednim primaocem. Greške ili degenerisane scenarije obrazložiti; ne izmišljati napade koji fizički nisu mogući.
5. Ograničiti dubinu poruka po m i dostupnim čvorovima. Izabrati jasno dokumentovanu politiku prosleđivanja i duplikata tako da se sva tražena ponašanja demonstriraju, da simulacija završi i da se ne izostave obavezni posrednički napadi.
6. Checkpoint snimati na konzistentnoj granici događaja. Ako poziv dođe usred operacije, definisati odloženo/sigurno snimanje. Koristiti verzionisan format i atomski upis. Ne učitavati proizvoljan pickle. Razjasniti upravljanje logovima, nastavak u postojećem/novom direktorijumu i snimak posle završetka. Privatni ključevi u snimku služe samo lokalnoj simulaciji i ne smeju se pojavljivati u običnim logovima.

## 4. Faze implementacije i granice odgovornosti

1. Arhitekta pravi `ARCHITECTURE.md`, precizne interfejse, strukturu paketa, razrađenu matricu R01-R19 i zadatke izvođačima sa kriterijumima prihvatanja.
2. Paralelni izvođači implementiraju: (A) CA, kriptografiju i poruke; (B) čvorove i događajni algoritam; (C) CLI, logging, checkpoint integraciju i dokumentaciju, uz usklađene interfejse i jasno vlasništvo nad datotekama. Podelu prilagoditi zavisnostima i raspoloživim slotovima.
3. Arhitekta integriše, otklanja neslaganja, pokreće osnovne i end-to-end scenarije i priprema ponovljive primere.
4. Dva NOVA i NEZAVISNA validatora pregledaju završen rezultat i svaki samostalno proverava celokupnu specifikaciju. Prvi dodatno produbljuje algoritam/kriptografiju, drugi checkpoint/CLI/logove/pakovanje. Oba moraju stvarno pokrenuti testove i napisati nalaze sa reprodukcijom. Ne svoditi validaciju na prepisivanje izveštaja izvođača.
5. Arhitekta delegira popravke, ponavlja ciljane provere i dobija ponovnu validaciju otvorenih nalaza do zatvaranja svih stvarnih grešaka.
6. Pripremiti README na srpskom, instalaciju i komande, objašnjenje arhitekture, testove za odbranu, matricu zahtev -> kod -> test/dokaz i jednostavan PDF `output/pdf/son_tehnicki_pregled.pdf`. PDF treba objasniti šta je napravljeno, pokretanje, algoritam, potpisivanje, izlaze, checkpoint, testove i pretpostavke. Renderovati i vizuelno proveriti svaku stranu.

## 5. Organizacija agenata koju je korisnik tražio

- Novi čet za implementaciju: arhitekta i koordinator `gpt-6.2-astra`, reasoning `ultra` (aktuelni raspoloživi GPT Astra).
- Izvođači: jeftiniji modeli, predlog `gpt-6-luna` sa odgovarajućim reasoning nivoom; arhitekta im daje precizne ugovore i proverava integraciju.
- Dva nezavisna podagenta validatora: oba `gpt-6.2-astra`, reasoning `ultra`, pokrenuti kao novi agenti nakon implementacije. Za model override koristiti `fork_turns="none"` i kompletan samodovoljan prompt.
- Poštovati raspoloživa četiri istovremena agenta; po potrebi fazno pokretati izvođače i validatore.
- Raditi autonomno bez dodatnih pitanja korisniku. Ne završavati samo planom ili delimičnom implementacijom.

## 6. Minimalni plan provere

Zdrava mreža; zdrav izvor sa zlonamernim posrednikom; neispravan izvor; kombinovani napadi; m=0 i male mreže; više seed vrednosti; dve semantike i pošteno izveštavanje IC1/IC2; izmena potpisa, vrednosti, putanje i redosleda; nepoznat/ponovljen potpisnik; dozvoljeni i nedozvoljeni argumenti; prazni i višestruki skupovi; svi logovi i format; podrazumevana pauza; checkpoint pre prvog događaja, usred simulacije, blizu kraja i posle kraja; više checkpointa i nastavaka; oštećen format/verzija/ključevi/red događaja; nastavak u zasebnom procesu; ponovljivost scenarija i neduplirani logovi.

## 7. Definicija završenosti

Svaki R01-R19 ima proverljiv dokaz ili precizno objašnjenu matematičku nedorečenost sa implementiranom doslovnom projektnom opcijom; svi relevantni testovi prolaze; oba nezavisna validatora nemaju otvorene blokirajuće nalaze; primeri su stvarno izvršeni; dokumentacija i PDF odgovaraju finalnom kodu; ne tvrditi da je nešto provereno ako nije. Ne objavljivati ili slati rad profesorima/trećim licima.

## Referentni izvori

- Originalni zadatak: `docs/source/son_projektni_zadatak.pdf`.
- Lamport, Shostak, Pease, The Byzantine Generals Problem, odeljak 4 (SM): https://lamport.azurewebsites.net/pubs/byz.pdf
- Imperial College London, A Solution with Signed Messages, poslednja strana: https://www.doc.ic.ac.uk/~jnm/DistrAlg/Notes/Byzantine-4up-final.pdf

Oba navedena spoljašnja izvora su pregledana; primarni izvor jasno razdvaja pravilno potpisane naredbe od svih primljenih poruka. Precizne projektne pretpostavke i detalji implementacije pripadaju arhitekti i validatorima, bez pripisivanja nepoznatom nastavnom materijalu.
