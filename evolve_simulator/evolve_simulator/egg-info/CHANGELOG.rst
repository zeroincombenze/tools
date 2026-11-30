0.1.0 (2026-11-04)
~~~~~~~~~~~~~~~~~~

* [NEW] Evolve web service simulator: Cerca, Salva, Recupera with SdI workflow
* [NEW] Options --pid-file and --filestore (inbound xml files)
* [NEW] probe_evolve: read-only probe of a real Evolve portal to analyze the answers
* [FIX] Answers typed as real Evolve: raw UTF-8, Evolve key order, GUID Uid, ID/IdAzienda
* [FIX] Generic errors replied with HTTP 500, ErrorStack and ErrorInnerExceptions
* [FIX] Cerca: error on filter field not enabled in archive or bad criterio
* [IMP] In archive: Mittente, Destinatario, partite IVA, CodiceUfficio, Imponibile, Valuta read from the e-bill (p7m too)
