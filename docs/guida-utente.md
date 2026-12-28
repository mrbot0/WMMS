# Windows Maintenance Manager — Guida per l'utente

Questa guida spiega come usare la console per tenere in forma un PC, senza conoscenze tecniche. Per l'installazione in azienda, i ruoli e il server centrale c'è il [manuale dell'amministratore](manuale-amministratore.md).

## Aprire la console

Fai doppio clic su **Windows Maintenance Manager** nel menu Start: la console si apre nel browser. Tutto resta sul tuo PC: niente viene inviato fuori, a meno che non lo attivi tu (avvisi, aggiornamenti, server centrale).

Se in azienda gli account sono attivi, accedi con il tuo nome utente e la password, oppure con "Accedi con l'account aziendale". Alcune pagine e alcuni strumenti potrebbero non esserci: dipende dal ruolo che ti è stato dato.

## Le sezioni

| Sezione | Pagine | Cosa ci trovi |
|---|---|---|
| **Panoramica** | Dashboard, Consigli | Lo stato del PC in un colpo d'occhio e le cose da sistemare prima, ordinate per effetto. |
| **Ottimizza** | Prestazioni, Pulizia, Archiviazione, Avvio e app, Applicazioni | PC più veloce, più spazio libero, meno programmi all'avvio. |
| **Salute** | Servizi, Integrità del sistema, Sicurezza, Aggiornamenti e driver, Rete, Hardware | Errori di Windows, protezione, aggiornamenti mancanti, dischi e temperature. |
| **Sistema** | Visualizzatore eventi, Gestione attività, Registro, Scanner di rete, Cassetta degli attrezzi | Strumenti per chi vuole guardare più a fondo. |
| **Operazioni** | Attività, Playbook, Pianificazioni, PC, Centro aziendale, Script, Cronologia, Report | Cosa è stato fatto, cosa è programmato, gli altri PC. |
| **Aiuto e impostazioni** | Supporto, Impostazioni, Utenti e ruoli | Assistenza, preferenze, account. |

## Muoversi nella console

- **Cerca (Ctrl K):** scrivi con parole tue, per esempio "il PC è lento" o "stampante". Trova pagine, strumenti, singole impostazioni, programmi e risposte.
- **Nomi semplici:** gli strumenti si chiamano per quello che fanno. Per il nome tecnico passa il mouse sul nome o apri i dettagli; per vederlo sempre, Impostazioni › Aspetto › **Mostra i nomi tecnici**.
- **Schede da disporre:** trascina una scheda dalla maniglia in alto a destra per spostarla: la linea blu mostra dove andrà, Esc annulla. Trascina l'angolo per cambiarne la misura. **Rimettile a posto** annulla tutto.
- **Senza mouse:** Tab passa da un comando all'altro, le frecce si muovono tra le schede della pagina, Esc chiude le finestre. Su una maniglia, le frecce spostano la scheda e Maiusc con le frecce ne cambia la misura.
- **Dal telefono:** nella pagina PC, "Console dal telefono", attiva l'accesso e inserisci il codice sul telefono collegato alla stessa rete. Da lì vedi ogni area, avvii una scansione e gli strumenti sicuri, e segui ciò che è in corso.

## Il percorso più semplice

1. **Dashboard › Scansiona tutto.** In circa un minuto ogni area riceve un punteggio da 0 a 100.
2. **Consigli.** Ogni voce dice cosa cambia e quanto è rischiosa:
   - **sicuro:** si può sempre fare;
   - **moderato:** cambia un'impostazione;
   - **alto:** tocca parti delicate e chiede una conferma.
3. Premi **Esegui** su quello che ti interessa. Prima di una modifica l'app crea un punto di ripristino di Windows, e ogni modifica si può annullare dalla **Cronologia**.

## Tornare indietro

- **Cronologia:** per ogni esecuzione mostra cosa è cambiato e, dove possibile, il pulsante **Annulla**, che rimette i valori di prima.
- **Sicurezza › Punti di ripristino:** riporta Windows a un punto di ripristino.

## Farlo in automatico

- **Pianificazioni:** scegli uno strumento, per esempio la pulizia dei file temporanei, e quando eseguirlo: ogni giorno, ogni settimana, all'avvio o all'accesso. Le pianificazioni funzionano anche con la console chiusa.
- **Playbook:** più strumenti in fila, per esempio una "manutenzione del venerdì".

## Gli agenti

La pagina **Agenti** (Panoramica) ha una squadra di venti agenti, ognuno con un nome e la sua parte del PC: Vesta per lo spazio, Lindo per
la pulizia, Scudo per l'antivirus e così via. Sono spenti finché non premi **Attiva gli agenti…**. Per ognuno scegli:

| Scelta | Che cosa succede |
|---|---|
| **Spento** | Non guarda e non propone niente. |
| **Propone** | Guarda la sua area una volta al giorno e ti dice che cosa farebbe. Non cambia niente finché non rispondi. |
| **Cose sicure** | In più fa da solo le azioni che non ti tolgono niente, come i vecchi rapporti di errore o l'aggiornamento dell'antivirus. |
| **Annullabili** | In più cambia da solo le impostazioni che può riportare esattamente com'erano, e svuota le cache che i programmi ricreano. |

Prima di accettare vedi sempre l'elenco delle azioni. Se il controllo dice che una modifica non è servita, l'agente la annulla da solo.

Ogni proposta dice perché, che cosa ci guadagni, che cosa puoi notare e come tornare indietro. Rispondi **Fallo** o **No**: un no vale
trenta giorni. Aggiornamenti, servizi, programmi di altri e tutto quello che non si può annullare ti vengono sempre chiesti. **Ferma
tutti** è sempre in alto nella pagina. Con **Che cosa sa** leggi il playbook dell'agente e puoi trattenere una singola azione.

### Il registro

Nella scheda **Registro** trovi tutto quello che gli agenti hanno fatto: quando, perché, chi l'ha deciso, com'era prima e com'è dopo, e che
cosa ha portato. **Riporta com'era** annulla una singola azione, **Annulla tutto il giro** tutte quelle di un giro. I file tolti da una pulizia
non tornano. Con **Scarica la tabella** porti tutto in Excel.

### Parlare con gli agenti, e i modelli

Puoi scrivere a un agente o a tutta la squadra: per chiedere qualcosa, far controllare, dare un ordine o un compito per ogni settimana.

Gli agenti funzionano anche senza un modello di intelligenza artificiale. Se vuoi risposte più libere, nella scheda **Modelli**:

1. installa [Ollama](https://ollama.com/download), un programma gratuito, e aprilo (serve Windows 10 22H2 o più recente);
2. premi **Guarda di nuovo**: la pagina segna il modello consigliato per la memoria di questo PC;
3. premi **Scarica** e, alla fine, **Usa questo modello**.

| Memoria del PC | Modelli consigliati | Da scaricare |
|---|---|---|
| 8 GB | Granite 4.2 3B, Qwen 3.5 4B | 2,2 e 3,3 GB |
| 16 GB | Granite 4.2 8B, Ministral 3 8B, Qwen 3.5 9B | da 5,3 a 6,6 GB |
| 24 GB | Gemma 4 12B, Ministral 3 14B | 8,0 e 9,1 GB |
| 32 GB | gpt-oss 20B | 13,8 GB |

Con una scheda grafica che contiene tutto il modello le risposte arrivano in pochi secondi; senza, anche in qualche minuto. Il modello gira
sul tuo PC e niente di quello che scrivi esce. In alternativa puoi usare la chiave di un servizio, come Claude o OpenAI: prima di mandare
qualcosa, gli agenti tolgono nomi, cartelle, indirizzi e chiavi.

## Avvisi

Impostazioni › Avvisi manda un messaggio quando qualcosa non va, per esempio un disco quasi pieno, la protezione spenta o errori gravi. I canali sono email, Telegram o webhook; puoi scegliere quali avvisi ricevere e le ore di silenzio.

## Report

In Report scegli il report e scaricalo in HTML o PDF. Nel Centro aziendale c'è anche il **report per la direzione**: un PDF con salute, lavoro fatto, incidenti e conformità.

## Domande frequenti

**L'app può rompere Windows?**
Gli strumenti ad alto rischio chiedono conferma e spesso l'amministratore li blocca. Prima di ogni modifica c'è un punto di ripristino, e quasi tutto si annulla dalla Cronologia.

**Cosa vuol dire "Il tuo ruolo non lo consente"?**
Il tuo account non ha quel permesso: chiedilo all'amministratore. Il tentativo viene comunque registrato nel registro di controllo.

**Uno strumento dice "Serve l'approvazione".**
In azienda alcuni strumenti richiedono il sì di una seconda persona. La richiesta è già stata inviata: lo strumento parte quando viene approvata.

**La console non si apre.**
Avvia di nuovo l'app dal menu Start. Se la porta 8765 è occupata, l'app ne usa un'altra. La porta si cambia in Impostazioni › App.
