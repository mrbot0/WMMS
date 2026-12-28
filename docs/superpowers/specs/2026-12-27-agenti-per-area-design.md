# Agenti per area, con playbook e livelli di orchestrazione

Stato: **approvato il 27 dicembre 2026**. Il primo passo è la 2.27 (`docs/superpowers/plans/2026-12-27-agenti-2.27.md`).

## Che cosa vuoi, e perché

Lasciare che il sistema si migliori da solo: un agente per ogni area che osserva il PC, propone miglioramenti ed esegue
quelli sicuri. Ogni agente ha un playbook che gli dice come ottimizzare e che cosa può avere conseguenze. Sopra gli agenti,
uno o più livelli che li coordinano.

Decisioni già prese da te:

- **cervello**: il playbook, più un modello a scelta, locale o esterno. La console mostra quelli disponibili, scegli tu;
- **autonomia**: da soli solo le azioni sicure, verificate e scritte in Cronologia. Tutto il resto aspetta il tuo sì;
- **programmi di aggiornamento e di assistenza** (updater, helper): conferma sempre, senza eccezioni.

## Da dove si parte

Quasi tutti i pezzi esistono già. Manca chi li usa insieme.

| Serve | C'è già |
|---|---|
| Leggere lo stato di un'area | scansioni, punteggi e consigli (`collectors.py`, `advisor.py`), Boost, analisi dei servizi |
| Azioni con rischio e avvertenza | catalogo: 212 correzioni e 160 report |
| Sapere se ha funzionato | verifica prima/dopo (`verify.py`), misura di velocità (`speed.py`) |
| Tornare indietro | annullamento (`undo.py`), anche automatico se la verifica dice "peggio" |
| Un lavoro alla volta | `jobs.py` |
| Approvazioni, ruoli, registro | `governance.py`, `accounts.py` |
| Partire quando il PC è inattivo | `scheduler.py` |
| Un modello che consiglia e non esegue | assistente (`assistant.py`), oggi solo Claude |

**Un numero da conoscere.** Delle 212 correzioni, 30 sono classificate sicure. Di queste, 17 hanno già una verifica
automatica. Con la tua regola gli agenti all'inizio faranno da soli quelle 17 e proporranno le altre. Gli agenti Servizi
e Avvio non hanno nessuna azione sicura: possono solo proporre. Pulizia, Prestazioni e Integrità ne hanno una a testa.

## Le strade possibili

**A. Playbook come dati, un solo motore (consigliata).** Ogni agente è un file di regole letto da un motore comune. Il
modello, se c'è, consiglia dentro i confini del playbook. Funziona senza internet e senza modello, si può provare con test
veri e ogni decisione si spiega. Costa il lavoro di scrivere i playbook.

**B. Ogni agente è un modello con strumenti.** È più flessibile davanti a problemi nuovi. Però senza modello non fa niente,
due giri uguali possono dare risultati diversi, e un testo malevolo letto in un report può influenzarlo. Per un programma
che lavora come amministratore è un rischio che non vale la flessibilità.

**C. Allargare le regole "quando succede X, esegui Y".** È la più veloce, ma le regole non si conoscono tra loro: niente
priorità, conflitti o impatti. Non risponde alla tua richiesta di orchestrazione.

Consiglio **A**: prende da B il modello, ma solo come consigliere.

## I livelli

```
 4  Più PC           server centrale: quali PC prima, uno di prova, poi gli altri      (dopo)
 ─────────────────────────────────────────────────────────────────────────────────────
 3  Supervisore      può dire no a tutti: autonomia, orari, approvazioni, arresto
 2  Coordinatore     mette insieme le proposte: doppioni, conflitti, ordine, limiti
 1  Agenti           Pulizia · Integrità · Servizi · Prestazioni · Archiviazione
                     Rete · Avvio · Sicurezza · Aggiornamenti
 ─────────────────────────────────────────────────────────────────────────────────────
    Consigliere      modello locale o esterno, facoltativo: riordina, rimanda, spiega
```

### 1. Agenti

Uno per ciascuna delle nove aree della console: stessi nomi, punteggi e permessi delle pagine. Un agente legge, confronta
con il suo playbook e consegna proposte. **Non esegue mai niente direttamente.** Ogni proposta dice: che cosa, perché su
questo PC, che beneficio ci si aspetta, che impatto può avere, come si torna indietro.

### 2. Coordinatore

Riceve le proposte di tutti e ne fa un piano solo:

- toglie i doppioni (Pulizia e Archiviazione vedono gli stessi file);
- ferma i contrari (piano energetico alto e bilanciato, ibernazione accesa e spenta) e ne tiene uno, spiegando perché;
- pesa gli impatti tra aree: una riparazione della rete non parte durante un download di Windows Update;
- ordina: protezione, riparazione, aggiornamenti, pulizia, ottimizzazione;
- rispetta i limiti di un giro: al massimo 5 azioni automatiche e 20 minuti, mai un riavvio da solo.

### 3. Supervisore

Regole fisse nel codice, che né un playbook né un modello possono allentare. Un'azione parte da sola solo se **tutte**
queste cose sono vere:

1. è classificata sicura nel catalogo;
2. ha una verifica prima/dopo;
3. si può annullare, oppure non c'è niente da annullare (file temporanei);
4. non riguarda updater, helper o programmi di terzi, e non installa aggiornamenti di Windows, app o driver;
5. il suo agente è impostato su "Fa le cose sicure";
6. nessuna condizione "evita quando" è vera adesso;
7. le tue regole la permettono (approvazioni, finestra di manutenzione).

Dopo ogni azione guarda l'esito. Se è "peggio" la annulla e quell'azione torna a chiedere sempre. Dopo due esiti cattivi
l'agente si ferma e te lo dice. Un pulsante **Ferma tutti gli agenti** vale subito.

### 4. Più PC (in seguito)

Il server centrale ha già le campagne. Il livello in più sceglie un PC di prova, guarda l'esito e poi passa agli altri.

## Il playbook

Un file per area in `wmm/data/playbooks/`. Per ogni azione:

| Voce | Esempio: svuotare la cache DNS |
|---|---|
| obiettivo | nomi dei siti che non si risolvono |
| quando | la scansione della rete segnala errori DNS |
| beneficio atteso, come si misura | verifica "Internet e risoluzione dei nomi" |
| impatto | nessuno: la prima apertura di un sito è un attimo più lenta |
| evita quando | una chiamata o un download in corso |
| usa | rete (per non sovrapporsi ad altri) |
| torna indietro | non serve |
| non ripetere prima di | 24 ore |

Gli impatti hanno quattro livelli: **nessuno**, **si nota** (qualche secondo), **interrompe** (chiude programmi, cade la
rete, serve un riavvio), **toglie qualcosa** (una funzione, una cronologia, spazio di ripristino). Solo i primi due possono
essere automatici.

Dalla console puoi spegnere una voce o farla diventare "chiedi sempre". Il contrario no: non si può rendere automatica
un'azione che il supervisore non ammette.

## Il modello

Impostazioni › Agenti › Consigliere mostra quello che trova, e niente viene usato finché non scegli.

- **Nessuno** (predefinito): decidono playbook e coordinatore.
- **Su questo PC**: Ollama, LM Studio e qualunque programma con la stessa interfaccia. La console guarda solo le porte
  locali note ed elenca i modelli già scaricati.
- **Esterno**: Claude (già presente) o un servizio compatibile con l'interfaccia di OpenAI, con la tua chiave, cifrata.

Che cosa fa: spiega con parole semplici, riordina il piano, consiglia di rimandare. Che cosa non fa: aggiungere azioni fuori
dal playbook, renderle automatiche, eseguire. Risponde scegliendo dall'elenco delle proposte; una risposta fuori elenco si
scarta e vale l'ordine del coordinatore. Così anche un modello ingannato da un testo può solo cambiare l'ordine.

Prima di mandare qualcosa a un modello esterno, la console toglie nomi del PC e degli utenti, percorsi personali, indirizzi e
numeri di serie, e ti mostra un esempio esatto di quello che partirà. Un tetto mensile di richieste evita sorprese di costo.

## Che cosa vedi

```
 Agenti                                             [ Cerca adesso ]  [ Ferma tutti ]
 ───────────────────────────────────────────────────────────────────────────────────
 Oggi: 3 cose fatte, 2 ti aspettano, 1 rimandata (eri in chiamata)

 TI ASPETTANO
 ▸ Avvio        Togliere 2 programmi dall'avvio       Si nota · si annulla
                perché: +11 secondi all'accensione        [ Fallo ] [ No ] [ Dettagli ]
 ▸ Servizi      Fermare un programma di aggiornamento  Toglie qualcosa · chiede sempre

 AGENTI                               Spento  |  Propone  |  Fa le cose sicure
 Archiviazione      91                                        ●
 Servizi            78                             ●     (nessuna azione sicura)
```

Un "No" vale 30 giorni. In Cronologia ogni azione dice quale agente l'ha voluta e perché.

## Quando lavorano

Una volta al giorno a PC inattivo, dopo un avviso della console, oppure con **Cerca adesso**. Non restano a girare: leggono,
decidono, finiscono. Dopo l'aggiornamento sono tutti spenti finché non premi **Attiva gli agenti**.

## Che cosa non è

- Non è un antivirus e non sostituisce le approvazioni.
- Non installa programmi e non scarica modelli.
- Non riavvia il PC, non cancella documenti, non cambia password.
- Sarebbe un fallimento, anche se tecnicamente funziona, se ti trovassi una cosa cambiata senza sapere chi e perché.

## Dove va nel codice

- `wmm/agent/agents/`: `playbook.py` (lettura e controllo), `observe.py`, `coordinator.py`, `supervisor.py`, `advisers.py`
  (modelli). Le azioni passano sempre da `JobManager`.
- `wmm/data/playbooks/<area>.json`; le tue modifiche in `dati/agents.json`.
- `wmm.db`: tabelle `agent_rounds` e `agent_proposals` (in attesa, approvata, fatta, rifiutata, scaduta).
- Permessi nuovi: vedere gli agenti, configurarli. Approvare segue i permessi di oggi sull'azione.

## Come si prova

- Ogni correzione del catalogo è in un playbook oppure dichiarata "non usata", e un test lo controlla.
- Un test prova ogni azione contro il supervisore: quelle non ammesse non partono mai, neanche con un playbook sbagliato.
- Conflitti, ordine e limiti su PC simulati. Modelli finti che rispondono male, tardi o con azioni inventate.
- Una prova vera in Windows Sandbox: un giro completo, poi l'annullamento.

## In quanti passi

1. **2.27** – motore, coordinatore, supervisore, pagina Agenti; playbook di Archiviazione, Rete e Sicurezza: hanno 14 delle 17
   azioni sicure già verificabili.
2. **2.28** – gli altri sei playbook, e le verifiche che mancano alle 13 azioni sicure che oggi non ne hanno.
3. **2.29** – consigliere: modelli locali, poi esterni.
4. **2.30** – livello per più PC.

Ogni passo è utile da solo, con la sua PR.

## Scelte mie, correggile se non vanno

- Nove agenti, uno per area della console, invece di meno agenti più larghi.
- Tutti spenti finché non li attivi.
- Al massimo 5 azioni automatiche e 20 minuti per giro.
- Un "No" vale 30 giorni.
- I modelli arrivano al terzo passo: prima deve funzionare bene tutto senza.
