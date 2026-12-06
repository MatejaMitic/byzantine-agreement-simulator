# Organizacija rada

Implementacija je vođena u zasebnom četu arhitekte i koordinatora. Poziv koji je kreirao čet beleži model `gpt-6.2-astra` i rezonovanje `ultra`. Pre raspodele posla arhitekta je pročitao sedam strana originalnog PDF-a i početni plan, definisao semantiku odluka, ponašanje izvora i posrednika, granice događaja i javne interfejse u [arhitekturi](ARCHITECTURE.md).

| Uloga | Model i rezonovanje | Vlasništvo i provera |
| --- | --- | --- |
| Izvođač za potpise | `gpt-6-luna`, high | CA, Ed25519, serijalizacija, korupcija tela, jedinični testovi kriptografije |
| Izvođač za algoritam | `gpt-6-luna`, high | Čvorovi i FIFO, dve vrste napada, dva pravila odlučivanja, izvoz i obnova protokolskog stanja, testovi motora |
| Izvođač za izvršavanje | `gpt-6-luna`, high | Runner, tekstualni logovi, atomski snimci, odloženo snimanje, testovi tih mehanizama |
| Arhitekta i koordinator | `gpt-6.2-astra`, ultra | Integracija ugovora, CLI i pakovanje, provere u odvojenim procesima, demonstracije, matrica, dokumentacija i PDF |
| Nezavisni validator A | `gpt-6.2-astra`, ultra | Svi R01–R19, dodatno sopstveno nabrajanje putanja, provera potpisa u OpenSSL-u i oporavak posle SIGTERM |
| Nezavisni validator B | `gpt-6.2-astra`, ultra | Svi R01–R19, dodatno instalacija van projekta, višestruki preseci u zasebnim procesima, stari snimak i ograničen broj deskriptora |

Izvođači su pokrenuti sa odvojenim kontekstom (`fork_turns=none`). Pri integraciji su usklađeni potpis metode za oštećenje poruke, dodela privatnog ključa na početku, isključivanje čvorova sa putanje, formiranje logova i provera granice nastavka. Test kriptografije posebno proverava da poslednji potpis nad oštećenim telom prolazi dok prethodno potpisan sadržaj pada pri proveri.

Posle integracije pokrenuta su dva nova validatora sa zasebnim kontekstima (`fork_turns=none`). Svaki je pročitao zadatak i nezavisno pokrenuo projektne testove, sopstvene scenarije i komande u odvojenim procesima. Rad je organizovan u fazama, sa najviše četiri istovremeno aktivna agenta zajedno sa arhitektom.

Validator A je otkrio da učitavanje dopušta dodatno oštećen potpis u već planiranoj korupciji i da kopija prijema može da zameni celobrojnu vrednost logičkom. Validator B je proverio isti problem tipova, prijavio nekonačnu pauzu kroz Python API i otkrio prekid kompatibilnosti prolazne verzije sa starijim v1 snimkom. Izvođač motora popravio je proveru omotača i tipova i dodao provereno učitavanje stare kopije prijema. Koordinator je popravio proveru pauze i uveo izolaciju pisaca logova, ograničio otvorene datoteke i proverio da neuspeo atomski upis čuva prethodni snimak.

Oba validatora su ponovila svoje probe i zaključila da su zahtevi R01–R19 pokriveni. Svaki je izvršio 180 scenarija sa 3.174 isporuke. [Izveštaj A](validation/ALGORITAM.md) i [izveštaj B](validation/NASTAVAK.md) čuvaju konkretne komande, nalaze i ponovnu proveru. [Završni zapis](COMPLETION.md) beleži stanje isporučene verzije.
