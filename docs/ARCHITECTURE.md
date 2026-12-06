# Arhitektura simulacije AByz(N, m)

## Granice modela

Simulacija u jednom procesu modeluje pouzdane veze potpunog grafa, poznate identitete i jedan izbor izvora. Svaki korak obrađuje jednu isporuku iz FIFO reda. Čvorovi imaju identifikatore od 0 do N−1. Slučajni izbor neispravnih čvorova, izvora i bita obavlja se na početku pomoću lokalnog generatora sa semenom. Ključevi koriste sistemski izvor entropije. Isti seed ponavlja scenario i čitljive zapise. Snimak čuva i ključeve istog izvršavanja.

Dozvoljeni su N ≥ 1 i 0 ≤ m ≤ N ako postoji tražena klasa izvora. Sa jednim primaocem nema dve destinacije kojima bi izvor poslao različite bitove. Ako nema ispravnog primaoca, nema mete za ekvivokaciju. Bez čvora izvan putanje nema posredničkog slanja. Simulacija objašnjava ove slučajeve. Vrednosti su 0 i 1, a podrazumevana vrednost je −1.

## Potpisi i isporuka

CA izdaje zasebne Ed25519 ključeve. Poruka ima telo i uređene slojeve. Svaki potpis vezuje identitet novog potpisnika, telo i prethodne slojeve. Primalac proverava spoljašnji sloj, zatim svaki unutrašnji, do očekivanog izvora. Potpis omogućava proveru integriteta i identiteta. Telo je čitljivo.

Izvor potpisuje početni bit i šalje ga svima. Kada je neispravan i postoji ispravan primalac i najmanje još jedan primalac, izabranom ispravnom šalje suprotan potpisani bit. Posrednik prosleđuje svaku validnu putanju dok ima slobodnih primalaca i broj potpisa pre dodavanja sopstvenog ne premašuje m. Primaoci su poređani po identifikatoru. Tako je dubina najviše min(m+1, N−1) potpisa na isporuci. Različite putanje do iste vrednosti ostaju vidljive. To omogućava praćenje poruka prema zadatku, uz cenu koja kod velikog m raste faktorijelno. Poruka sa neuspelom proverom ostaje u istoriji i završava tu putanju.

Određeni neispravan posrednik, pri prvoj prilici, jednom od primalaca prosleđuje primljeno telo sa izmenjenim bajtom i dodaje sopstveni ispravan potpis. Unutrašnji potpis tako stvarno pada. Primalac pamti −1. U režimu `assignment` odlučuje nad skupom svih zabeleženih vrednosti, u režimu `authenticated` nad vrednostima uspešno proverenih poruka. Jednočlan skup daje svoj element, svaki drugi daje −1. Izvor nema prijeme i dobija −1 po istom pravilu. Njegov originalni bit se prikazuje posebno. Saglasnost (IC1) posmatra se među ispravnim primaocima, a očuvanje ispravnog izvora (IC2) poredi njihove odluke sa originalnim bitom. Pri tumačenju treba uvažiti praznu klasu ili odsustvo dva primaoca za poređenje.

## Ugovori između modula

- `son.crypto` poseduje `Authority.generate(n)`, `issue(node)`, `public_key(node)`, `to_dict()` i `Authority.from_dict(data)`. Nepromenljiva `Message` nudi `Message.origin(value, node, key)`, `append(node, key)`, `corrupt()`, `verify(ca, source) -> int`, `path: tuple[int, ...]`, `to_dict()` i `Message.from_dict(data)`. Neispravan sadržaj ili potpis odbija se sa `ValueError`.
- `son.engine` poseduje `Simulation.new(n, m, source_kind, seed, mode)`, gde je vrsta izvora `honest` ili `faulty`. Objekat izlaže `n, m, source_kind, seed, mode, source, initial, faulty, history, queue`. `step()` vraća novi prijem kao rečnik sa poljima `seq` (od 1), `path` (lista svih ID uključujući primaoca), `wire_value`, `value`, `valid`; poziv na praznom redu je greška. `summary(node)` vraća sortirane liste `received, authenticated, considered` i ceo broj `decision`. `to_dict()/from_dict()` izvoze i obnavljaju sve protokolsko stanje, uz proveru konzistentnosti. `history` je hronološka lista prijema. Slanje je vidljivo kada se isporuka skine sa reda; nedostavljene poruke su u snimku.
- `son.run` koordinira granice događaja i ispise. `Runner(sim, output, delay=1.0, ...)` ima `run(until=None)` do apsolutnog broja isporuka ili pražnjenja reda. `save_checkpoint(runner, path)` može se pozvati iz aplikacionog koda i iz povratnog poziva tokom isporuke. Zapis tada čeka prvu konzistentnu granicu. `load_checkpoint(path) -> Simulation` proverava verziju, integritet i strukturu pre pokretanja. Novi proces generiše prefiks tekstualnih datoteka iz istorije i nastavlja red. Ispis na konzolu tokom nastavka prati samo preostale isporuke. Ključevi su prisutni samo u lokalnom snimku režima 0600.
- `son.cli`, komanda `son` i `python -m son` nude `run N m {honest,faulty}` i `resume FILE`, uz `--output DIR`, `--delay SEC`, `--checkpoint FILE` i `--stop-after K` (apsolutni K). Novi scenario prihvata i `--seed` i `--mode {assignment,authenticated}`. Glavni zapis je `simulation.log`, a svaki čvor ima `node-ID.log`.

## Kriterijumi integracije

U testovima se odvojeno proveravaju autentičnost svih slojeva, svaka odluka i svako slanje, tačan red i stanje između dva procesa, bajt-po-bajt jednakost krajnjih tekstualnih datoteka, kontrolisan poziv sata i bezbedno odbijanje oštećenih snimaka. Izvršeni primeri i dva nezavisna izveštaja dopunjuju matricu R01–R19.

## Šta se nalazi na granici događaja

Svaki događaj obuhvata proveru potpisa, upis prijema i dodavanje svih njegovih izlaznih poruka na kraj reda. Poziv `save_checkpoint` pre koraka, uključujući pauzu za prikaz, čuva prethodnu završenu isporuku. Poziv iz unutrašnjosti koraka dodaje zahtev na čekanje. Nakon završetka koraka izvršavaju se svi takvi zahtevi redom. Snimak sadrži i poruke koje je upravo dodao poslednji obrađeni primalac.

| Polje datoteke | Kako se koristi pri obnovi |
| --- | --- |
| `format`, `version` | Oznaka `son-checkpoint` i ceo broj 1 određuju format. |
| `simulation` | Verzija motora, N, m, klasa izvora, režim, seed, rezultati izbora, tabela ključeva, potpisane poruke sa odredištima u FIFO poretku, istorija i stanje napada. |
| `sha256` | Kontrolni zbir kanonskog JSON-a prethodna tri polja, sa sortiranim ključevima bez razmaka. Služi proveri integriteta pri čuvanju i prenosu. |

Program najpre upisuje privremenu datoteku u odredišni direktorijum, poziva `fsync` i zamenjuje cilj pomoću `os.replace`. Čvorovi dobijaju originalne ključeve iz snimka i svoje prijeme iz istorije. Iz broja završenih isporuka izvodi se sledeći redni broj. Provera podataka poredi istoriju i sačuvani red sa očekivanim redosledom putanja, proverava potpise u redu i proverava da je namerno oštećena poruka identična očekivanoj oštećenoj poruci. Prethodne isporuke pritom se ne šalju niti ponovo dodaju u istoriju. Stariji v1 zapis može sadržati i kopiju prijema svakog čvora u polju `nodes`. Prihvata se samo ako odgovara istoriji i po vrednostima i po tipovima.

Tok logovanja ima jednog pisca po izlaznom direktorijumu. Svaki poziv `run` pod bravom obnovi prefiks iz istorije i potom ispisuje nove isporuke. Na konzoli prikazuje parametre aktuelnog scenarija, nove isporuke i konačni rezultat ako je red ispražnjen. Zasebni direktorijumi omogućavaju uporedan rad. Za svaki novi prijem potrebne su otvorene samo glavna datoteka i datoteka njegovog primaoca.

## Odnos prema SM(m)

U izvornom SM(m) primalac ažurira skup i prosleđuje naredbu kada prvi put vidi novu autentičnu vrednost. Ovde projektni zahtev za vidljivim putanjama znači da validne kopije iste vrednosti mogu ponovo biti prosleđene do granice dubine. Projekat dodatno propisuje zamenu neuspešnog prijema podrazumevanom vrednošću. Zbog tog pravila kontraprimer sa ispravnim izvorom u režimu `assignment` narušava i IC1 i IC2. U režimu `authenticated` obe vrste prijema ostaju u logu, a za odluku se uzimaju autentične vrednosti. Izvršene provere u oba [validatorska izveštaja](validation/) odnose se na ovde opisane modele napada. [Lamport, Shostak i Pease, odeljak 4](https://lamport.azurewebsites.net/pubs/byz.pdf)
