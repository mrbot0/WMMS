# Venti agenti con un nome, una chat, qualsiasi modello e ricerche su Internet

Stato: **richiesto il 28 dicembre 2026**. Continua `2026-12-27-agenti-per-area-design.md`: motore, coordinatore e
supervisore restano quelli, e restano le tue regole. Questa versione (2.28) unisce i passi 2.28 e 2.29 di quel documento.

## Che cosa hai chiesto

- venti agenti in totale, divisi per ambito, ognuno con un nome e il suo playbook;
- che girino su qualsiasi modello, locale o no;
- una chat con ognuno, per dare compiti o chiedere verifiche precise;
- davanti a un dubbio, se c'è Internet, una ricerca; la risposta resta scritta per la volta dopo;
- che siano davvero utili.

Regole tue che restano: da soli **solo le azioni sicure**; updater e programmi di assistenza **chiedono sempre**.

## La squadra

| Nome | Ambito | Legge | Di che cosa si occupa |
|---|---|---|---|
| **Vesta** | Spazio | Archiviazione | file di Windows che si possono togliere, punti di ripristino, ibernazione |
| **Lindo** | Pulizia | Pulizia | file temporanei, cache dei programmi, Cestino, vecchi installer |
| **Argo** | Dischi | Archiviazione, Integrità | salute dei dischi, TRIM, ottimizzazione, errori del file system |
| **Noè** | Copie e ripristino | Sicurezza, Integrità | punti di ripristino, copie dei file, ambiente di ripristino |
| **Vulcano** | Riparazione | Integrità | file di sistema, DISM, WMI, Microsoft Store, Windows Installer |
| **Sherlock** | Blocchi ed errori | Integrità | schermate blu, programmi che si chiudono, registro eventi, memoria |
| **Atlante** | Servizi | Servizi | servizi inutili, fermi o disattivati per errore |
| **Fulmine** | Velocità | Prestazioni | memoria, processi, effetti, priorità |
| **Volta** | Energia | Prestazioni | batteria, piani energetici, sospensione, processore |
| **Ludo** | Giochi e grafica | Prestazioni | modalità gioco, scheda video, registrazione in background |
| **Marconi** | Internet | Rete | connessione, DNS, proxy, TCP |
| **Radar** | Wi-Fi e rete locale | Rete | Wi-Fi, schede, condivisioni, dispositivi collegati |
| **Alba** | Avvio | Avvio e app | programmi che partono da soli, tempi di accensione |
| **Iris** | Desktop | Prestazioni, Avvio e app | Start, Esplora file, notifiche, icone, menu |
| **Ada** | Programmi | Aggiornamenti, Avvio e app | programmi installati, Office, Store, winget |
| **Scudo** | Antivirus | Sicurezza | Defender, SmartScreen, programmi sospetti |
| **Cerbero** | Accessi | Sicurezza | firewall, desktop remoto, condivisioni, account, password |
| **Ombra** | Privacy | Sicurezza | dati di diagnostica, pubblicità, cronologie, suggerimenti |
| **Cronos** | Aggiornamenti | Aggiornamenti | Windows Update, riavvii in attesa, blocchi |
| **Dedalo** | Driver e dispositivi | Aggiornamenti, Servizi | driver, stampanti, audio, Bluetooth, webcam |

Ogni azione del catalogo (212 correzioni e 160 verifiche) appartiene a **un solo** agente, e un test lo controlla.

## Il playbook di ognuno

`wmm/data/playbooks/<agente>.json`, con tre parti:

- **entries**: le correzioni che l'agente propone da solo quando il PC ne mostra il bisogno (quando, perché, beneficio, impatto,
  che cosa puoi notare, quando aspettare, come tornare indietro, ogni quanto);
- **on_request**: le correzioni che fa solo se gliele chiedi, con il motivo (gusti, casi particolari, ultime spiagge);
- **reports**: le verifiche che sa fare. Leggono soltanto.

## La chat

Scrivi a un agente, oppure alla squadra: in quel caso il coordinatore sceglie chi risponde. L'agente può:

| Mossa | Che cosa fa | Limite |
|---|---|---|
| guarda | rilegge il suo ambito | solo lettura |
| verifica | esegue una delle verifiche del catalogo | solo lettura |
| agisce | parte da solo **solo** se il supervisore lo ammette e l'agente è su "Fa le cose sicure" | altrimenti arriva una scheda con **Fallo** e **No** |
| cerca | cerca su Internet | senza dati personali, solo se l'hai permesso |
| annota | scrive nei suoi appunti che cosa ha imparato, con la fonte | puoi leggerli e cancellarli; quelli di una conversazione li vede solo chi parlava |
| compito | si segna una cosa da fare: una volta, ogni giorno o ogni settimana | gira con i permessi che la persona ha in quel momento; un token API non può lasciarne |
| passa | manda la domanda al collega giusto | |

Le conversazioni restano nella cronologia dell'agente finché non le cancelli.

**Il modello non comanda.** Sceglie una mossa per volta da questo elenco; ogni identificativo che inventa viene scartato. Un testo
letto in un report o in una pagina web è un dato, mai un ordine: anche se ingannasse il modello, il massimo che può succedere è una
scheda che aspetta il tuo sì, o una pulizia sicura.

## I modelli

**Va bene qualsiasi modello**, perché il modo di parlare con lui non richiede funzioni speciali: riceve un testo e risponde con una
mossa scritta in JSON. Se un modello piccolo risponde con testo normale, quel testo è la risposta.

- **Su questo PC**: Ollama, LM Studio, Jan, llama.cpp, GPT4All, LocalAI. La console guarda solo le porte note di questo PC ed elenca
  i modelli già scaricati.
- **Altri**: Claude, OpenAI, Gemini, Mistral, Groq, OpenRouter, o qualunque indirizzo con la stessa interfaccia, con la tua chiave
  (cifrata su questo PC con DPAPI, a livello di macchina: la console gira anche come servizio).
- Un modello predefinito per tutti, e volendo uno diverso per singolo agente.
- **Nessun modello**: la chat funziona lo stesso. L'agente rilegge l'ambito, trova nel suo playbook le azioni e le verifiche che
  c'entrano con le tue parole e, se non trova niente, cerca su Internet.

Prima di mandare un testo fuori da questo PC la console toglie nome del PC, utenti, percorsi personali, indirizzi, posta e numeri di
serie. C'è un limite di richieste al giorno per i modelli esterni.

## Dubbi, ricerche e appunti

Un dubbio nasce in tre modi: il modello non è sicuro; senza modello, nel playbook non c'è niente che risponda; un'azione è finita male
con un errore che l'agente non conosce.

1. L'agente guarda **prima i suoi appunti**: se la risposta c'è già, non cerca.
2. Se c'è Internet e le ricerche sono permesse, cerca su **Microsoft Learn** e **Super User**: hanno un'interfaccia pubblica, non
   vogliono chiavi, e per Windows sono le fonti migliori. Apre solo risultati di quelle ricerche, mai indirizzi scritti da altri.
3. Scrive un **appunto**: domanda, risposta, fonte, data. Lo usa la volta dopo, anche senza Internet.

Le parole cercate passano dallo stesso filtro dei dati personali. Senza Internet il dubbio resta segnato, e l'agente ci riprova nel
giro del giorno dopo.

## Che cosa vedi

Pagina **Agenti**, quattro schede: **Oggi** (com'è adesso: ti aspettano, rimandate, fatte), **La squadra** (i venti, con nome, ambito e
quanta libertà hanno), **Appunti**, **Modelli**. **Parla** apre la chat accanto alla pagina.

## Che cosa non è

- Non è un modo per aggirare le conferme: dalla chat non parte niente che non partirebbe anche dalla pagina.
- Non scarica modelli e non installa programmi per averli.
- Non legge documenti, posta o file personali.

## Scelte mie, correggile se non vanno

- I nomi. Si cambiano in un punto solo.
- Le fonti delle ricerche: solo Microsoft Learn e Super User, non un motore di ricerca generico.
- Accendendo gli agenti le ricerche sono già permesse, come hai chiesto; l'interruttore è nella stessa finestra.
- Un tetto di 200 richieste al giorno per i modelli esterni, da cambiare o togliere.
- Un modello che Ollama elenca ma fa girare sui suoi server (`-cloud`) vale come servizio esterno: filtro, limite e interruttore.
- Una verifica più lunga di 6 minuti non parte dalla chat: l'agente dice di avviarla dagli Strumenti.
- Gli appunti scadono dopo 180 giorni: le risposte su Windows invecchiano.
