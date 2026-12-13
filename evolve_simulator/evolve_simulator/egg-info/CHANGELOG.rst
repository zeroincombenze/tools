0.1.0 (2026-11-04)
~~~~~~~~~~~~~~~~~~

* [NEW] Evolve web service simulator: Cerca, Salva, Recupera with SdI workflow
* [NEW] Options --pid-file and --filestore (inbound xml files)
* [NEW] probe_evolve: read-only probe of a real Evolve portal to analyze the answers
* [FIX] Answers typed as real Evolve: raw UTF-8, Evolve key order, GUID Uid, ID/IdAzienda
* [FIX] Generic errors replied with HTTP 500, ErrorStack and ErrorInnerExceptions
* [FIX] Cerca: error on filter field not enabled in archive or bad criterio
* [IMP] In archive: Mittente, Destinatario, partite IVA, CodiceUfficio, Imponibile, Valuta read from the e-bill (p7m too)
* [FIX] Cerca in archive: UtenteDownload and DataDownload (with milliseconds) before DataRicezione
* [FIX] Recupera in archive typed as real Evolve: Files first, CampiDinamici only, PDF + e-bill + SdI metadata files
* [FIX] Recupera sent archive: document searched by ID ("Indicare l'Id documento" without it)
* [FIX] probe_evolve: Recupera by ID on out/sent archives
* [FIX] Sent archive typed as real Evolve: Cerca/Recupera field order, Files with Nome2 and Extension as uploaded
* [FIX] Sent archive: StatoInvioSdi "Inviato" (was "Inviata a Sdi") once delivered to SdI
* [FIX] Out archive typed as real Evolve: fields and order, Iva and Totale from the e-bill, StatoFattura "Inviata a Sdi" once delivered
* [FIX] Recupera out archive: document searched by Uid (error with ID only)
* [FIX] probe_evolve: Recupera on out archive by ID and Uid
* [IMP] probe_evolve: options --stati and --stato, out archive searched by StatoFattura (final outcomes)
* [IMP] probe_evolve: options --requests FILE and --only-requests, read only requests from a JSON file
* [FIX] Discard (Notifica di scarto) shown in sent archive too; Note after StatoInvioSdi; SdI notes with real Evolve text
* [FIX] Recupera out archive typed as real Evolve: CampiDinamici only, PDF + e-bill + SdI message (_NS_001.xml & C.)
* [FIX] Cerca: criterio "non nullo" refused with the real Evolve SQL error
* [FIX] Recupera in archive, self invoice: StatoFattura and SdI delivery receipt (_RC_002.xml) once delivered
* [FIX] probe_evolve: out archive searched by DataFattura (DataCaricamento refused); new option --archive-out
