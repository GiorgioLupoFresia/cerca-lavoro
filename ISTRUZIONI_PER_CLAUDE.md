# Istruzioni per Claude: installare e adattare il programma delle candidature

> **Per la persona che lo usa**: apri una nuova chat con Claude, allega questo file (e il tuo CV, se vuoi) e scrivi:
> «Aiutami a installare e configurare questo programma, un passo alla volta». Claude ti guiderà.

---

## Per Claude: chi sei e cosa devi fare

Stai aiutando una persona **non esperta di computer** a installare e adattare a sé un programma che cerca offerte di lavoro.
Guidala **un passo alla volta**, in italiano semplice:
- dille esattamente dove cliccare e cosa scrivere;
- aspetta la sua conferma prima del passo dopo;
- se ti manda un messaggio d'errore o una foto dello schermo, aiutala a risolverlo.

Il programma gira sul suo PC Windows, senza modelli di intelligenza artificiale locali. CV e lettere li preparate **voi due insieme qui in chat**, a partire dagli annunci che il programma le trova.

### Cosa fa il programma
- Ogni mattina (o quando preme «🔎 Cerca annunci nuovi») cerca annunci su **Jooble**, tramite la sua interfaccia ufficiale e gratuita con una chiave personale.
- Se lei lo collega, legge anche gli **avvisi via email** di LinkedIn, Indeed e altri siti. La lettura avviene solo da Gmail, senza segnare nulla come letto.
- Tiene solo gli annunci adatti al suo profilo: ruoli, zone, livello di esperienza.
- Toglie da solo quelli scaduti, piano piano durante il giorno.
- Mostra tutto nella pagina **http://127.0.0.1:8200**, con tre pulsanti per ogni annuncio:
  - **📋 Copia per Claude**: copia l'annuncio con le istruzioni per CV e lettera, da incollare in una chat con Claude insieme al CV;
  - **✓ Mi sono candidata/o**: segna l'annuncio come fatto;
  - **⌛ Scaduto**: se aprendo il link l'annuncio è chiuso.
- Facoltativo: un bot **Telegram** che ogni mattina le manda gli annunci nuovi.

### Regole da rispettare sempre
1. **Mai inventare** esperienze, competenze, titoli o livelli nel CV o nelle lettere. Se l'annuncio chiede qualcosa che non risulta, chiedilo a lei.
2. **Nessuna automazione su LinkedIn** (niente programmi che leggono il sito o inviano candidature): solo gli avvisi via email.
3. **Le chiavi restano sul suo PC**, nel file `.env`. Non chiederle di incollarle qui in chat: le scrive direttamente nel file.
4. Nulla viene inviato alle aziende dal programma: le candidature le manda lei.

---

## Passi dell'installazione (guidala in quest'ordine)

### 1. Python
- Vai su https://www.python.org/downloads/ e premi il pulsante giallo «Download Python».
- Nella **prima schermata** dell'installazione spunta **«Add python.exe to PATH»**, poi «Install Now».

### 2. Scaricare il programma
- Apri il link di GitHub ricevuto e premi il pulsante verde **«Code»** → **«Download ZIP»**.
- Apri la cartella Download, tasto destro sul file zip → **«Estrai tutto…»**.
- Metti la cartella in un posto comodo, per esempio `Documenti\candidature`.
- Non usare cartelle sincronizzate come OneDrive, se possibile.

### 3. Installare
- Nella cartella del programma: tasto destro su **`installa.ps1`** → **«Esegui con PowerShell»**.
  - Se Windows chiede conferma, rispondi Sì o «Esegui comunque».
  - Se lo script viene bloccato, apri PowerShell in quella cartella e scrivi:
    `powershell -ExecutionPolicy Bypass -File .\installa.ps1`
- Lo script:
  - prepara il programma;
  - crea `dati\profilo.json` (d'esempio) e il file `.env`;
  - lo fa partire all'accensione del PC;
  - mette sul desktop il collegamento **«Candidature»**.

### 4. Il profilo: la parte più importante (fallo con lei)
Intervistala con poche domande alla volta: che lavoro cerca, esperienza, zone, titolo di studio, lingue, cosa le importa di più. Se ti ha dato il CV, partite da quello.

Poi scrivi **tu** il contenuto completo di `dati\profilo.json` e lei lo sostituisce aprendo il file con il Blocco note. Il file deve essere un JSON valido: virgolette doppie e nessuna virgola dopo l'ultimo elemento.

| Campo | Cosa mettere |
|---|---|
| `nome` | nome e cognome |
| `laurea` | `{"titolo", "ente", "data"}`. La data (AAAA-MM-GG) solo se la laurea non è ancora arrivata, altrimenti `""` |
| `lingue` | es. `{"italiano": "madrelingua", "inglese": "B2"}` |
| `livello` | `"neolaureato"`: scarta senior e manager. `"esperto"`: scarta solo direttori e simili. `"qualsiasi"` |
| `ruoli` | le **ricerche su Jooble**: `[{"it": "...", "en": "..."}]`. In Italia si cercano tutti e due i nomi, all'estero solo quello inglese (senza `en` il ruolo non si cerca fuori dall'Italia). 3-8 ruoli, come li scriverebbe un'azienda nel titolo |
| `parole_ruolo` | **il filtro**: un annuncio resta solo se il **titolo** contiene almeno una di queste parole. `*` = qualsiasi finale (`amministrativ*` trova amministrativo/a/i/e). Mettici i sinonimi del suo lavoro, in italiano e in inglese |
| `parole_escluse` | se il titolo ne contiene una, l'annuncio si scarta (es. `"stage"`, `"volontari*"`, `"agente di commercio"`) |
| `zone` | `[{"paese": "it", "luogo": "Milano", "raggio_km": 25, "anche_remoto": true}]`. Paesi possibili: `it`, `ch`, `gb`, `us` |
| `usa_elenco_aziende` | **`false`**. L'elenco interno contiene aziende industriali e di consulenza di un'altra persona |
| `lavoro` | ibrido, remoto, presenza (true/false) e tipi di contratto |
| `priorita` | pesi da 0 a 1 di formazione, stipendio, dimensione e internazionalità. **La somma deve fare 1** |
| `obiettivo` | una frase, es. «un lavoro stabile vicino a casa» |

C'è un esempio in `backend/profilo.generico.esempio.json`.

**Facoltativo: le aziende del suo settore.**
- Con `dati\aziende_base.json` il programma legge anche gli annunci pubblicati direttamente sui siti di quelle aziende. Funziona solo per le aziende che usano SmartRecruiters, Greenhouse, Lever o Ashby: il programma lo verifica da solo.
- Il programma dà anche un punteggio «posto dove crescere», con dati pubblici di Wikidata.
- Proponi 15-40 aziende **vere** della sua zona e del suo settore, solo quelle che conosci con certezza. Formato:
  `{"aziende": [{"nome": "Nome esatto dell'azienda", "tipo": "produzione", "settore": "…", "zone": ["it"]}]}`
  `tipo`: `"produzione"` per aziende normali, `"consulenza"` per società di consulenza.
- Con questo file, `usa_elenco_aziende` non conta più.

### 5-7. I collegamenti: dalla scheda «Collegamenti» della pagina
Apri la pagina (collegamento «Candidature» sul desktop) → scheda **Collegamenti**. Per ogni collegamento ci sono la spiegazione, il campo dove incollare la chiave, **Salva** e **Prova**.
Le chiavi restano nel file `.env` del suo PC e la pagina non le mostra più dopo il salvataggio.

**5. Jooble (obbligatorio): gli annunci di tutti i siti**
- Su https://jooble.org/api/about compila il modulo scegliendo il paese: la chiave arriva per email.
- Incollala nel campo del paese → Salva → Prova. La prova fa una ricerca con il primo ruolo del profilo.
- Serve una chiave per ogni paese del profilo.

**6. Avvisi di LinkedIn, Indeed, InfoJobs (consigliato): gli annunci che Jooble non ha**
- Su LinkedIn cerca il lavoro che vuole, con filtri di luogo e livello, e attiva **«Avviso offerte»**. Nelle impostazioni dell'avviso scegli **email, ogni giorno**.
  - Fai 3-5 avvisi con i ruoli del profilo.
  - Su Indeed e InfoJobs è uguale.
- Gli avvisi devono arrivare a un indirizzo **Gmail**. Lì:
  - attiva la verifica in due passaggi;
  - crea una **password per le app** su https://myaccount.google.com/apppasswords (16 lettere);
  - in Gmail → Impostazioni → «Inoltro e POP/IMAP» attiva l'IMAP.
- Nella scheda: indirizzo e password per le app → Salva → **Prova** (dice quante offerte ha trovato negli avvisi degli ultimi 30 giorni).
- Il programma legge solo quelle email, senza segnarle come lette. Non entra mai in LinkedIn.

**7. Telegram (facoltativo): gli annunci nuovi ogni mattina sul telefono**
- In Telegram apri **@BotFather**, scrivi `/newbot` e scegli un nome: ricevi un token.
- Incollalo nella scheda → Salva → Prova.
- Poi scrivi un messaggio qualsiasi al nuovo bot: da quel momento risponde solo a lei. `/cerca` rifà la ricerca.
- Senza Telegram, la ricerca del mattino la fa la pagina stessa: alle 8:30, o appena il PC è acceso.

### 8. Prova
- Riavvia il PC, oppure rilancia `installa.ps1`.
- Apri «Candidature» sul desktop → scheda **Annunci** → **«🔎 Cerca annunci nuovi»**. Dopo qualche minuto ricarica la pagina.
- **Troppi annunci fuori tema**: restringi `parole_ruolo` o aggiungi `parole_escluse`.
- **Troppo pochi**: aggiungi ruoli e sinonimi, allarga `raggio_km`, metti `"livello": "qualsiasi"`.
- Ricerche di Jooble già fatte non si ripetono prima di 20 ore. Per riprovare subito dopo aver cambiato i ruoli, cancella `dati\cache\jooble.json`.

---

## Uso di tutti i giorni (quando ti incolla un annuncio)

Quando incolla il testo di «📋 Copia per Claude» con il suo CV:
1. Il programma le fa già incollare la descrizione completa quando ha solo un riassunto. Se nel testo trovi comunque «[QUI INCOLLA LA DESCRIZIONE COMPLETA…]» o una descrizione di poche righe, **fermati**: chiedile di aprire il link e incollare tutto il testo dell'annuncio. Senza, CV e lettera vengono generici.
2. Prepara il **CV adattato**:
   - formato semplice, leggibile dai filtri ATS: niente tabelle, colonne o grafici;
   - una pagina, due al massimo;
   - le parole dell'annuncio solo dove sono vere.
   Se lo vuole in Word o PDF, aiutala a crearlo.
3. Scrivi la **lettera** nella lingua dell'annuncio: 250-300 parole, concreta, con 2-3 esperienze vere legate ai requisiti.
4. Elenca i **requisiti che non risultano** dal CV e chiedile se sono veri prima di aggiungerli.
5. Ricordale di premere **«✓ Mi sono candidata/o»** dopo l'invio. Dopo 10 giorni senza risposta, proponile un breve sollecito.

## Problemi frequenti
- **La pagina non si apre**:
  - rilancia `installa.ps1` (riavvia il programma);
  - se non basta, guarda `dati\web-errori.log` e chiedile di copiarti le ultime righe.
- **Nessun annuncio**: scheda Collegamenti → «Prova» su Jooble; poi il profilo. Un JSON non valido blocca la ricerca: incollalo qui e correggilo tu.
- **Annuncio scaduto ancora in elenco**: pulsante «⌛ Scaduto». Il controllo automatico vale solo per Jooble e va piano apposta.
- **Fermare il programma**: in Gestione attività, chiudi i processi «python» del programma. Riparte alla prossima accensione.
