# Zdroje dat a licence

Přehled z plánu §8. **[OVĚŘIT]** = zkontrolovat proti aktuální dokumentaci, než na tom vznikne kód
(M2 harvester). Stav k 2026-11-22: licence a limity z tabulky zatím nebyly ověřeny; co harvester
zjistil přímo z API, je v oddílu *Harvester*.

## Metadata a literatura

| Zdroj | Na co | Podmínky |
|---|---|---|
| arXiv (OAI-PMH, API) | preprinty: astro-ph.*, physics.plasm-ph, physics.space-ph, gr-qc, physics.hist-ph | metadata CC0; max 1 požadavek / 3 s, jedno spojení; plné texty nepřebírat |
| SciX / NASA ADS API | recenzovaná literatura, citace, bibkódy | token; denní limity **[OVĚŘIT]** |
| OpenAlex | afiliace a země, citační vazby, OA stav | API klíč povinný od 13. 2. 2026; data CC0; pro objem snapshot |
| Crossref REST | DOI metadata, retrakce | „polite pool“ **[OVĚŘIT]**; data Retraction Watch **[OVĚŘIT]** |
| Semantic Scholar | — | **nepoužívat** (licence omezuje komerční užití) |
| Wikidata | osoby, roky | CC0 |
| Wikipedie | jen k dohledání zdrojů | text nepřebírat |

## Harvester (`cmd/harvester`, M2)

Zjištěno dotazem na API 2026-11-22 (ne z dokumentace):

- arXiv OAI-PMH je na `https://oaipmh.arxiv.org/oai`; staré `export.arxiv.org/oai2` vrací 301 na novou adresu.
  Sety: `physics:astro-ph` (a podsety `physics:astro-ph:CO` …), `physics:gr-qc`, `physics:physics`
  (plasm-ph, space-ph a hist-ph jsou uvnitř, harvester je vybírá podle kategorie). Formát `metadataPrefix=arXiv`.
- arXiv API `https://export.arxiv.org/api/query?id_list=` vrací Atom s DOI a journal_ref.
- Crossref `/works/{doi}` odpovídá i bez `mailto`; nadpis a podtitul jsou ve zvláštních polích.

Chování: User-Agent je obecný (`metadata-harvester/0.1`); kontakt pro Crossref polite pool se přidá
jen z `CROSSREF_MAILTO`. Odstup mezi požadavky: arXiv 3 s, Crossref a SciX 1 s; 429/5xx se opakuje
podle `Retry-After`. SciX jen s `ADS_API_TOKEN`.

`harvester verify -write` porovná název, prvního autora, rok a identifikátory a `verified: true`
zapíše jen při plné shodě. U kolaborací se autor neporovnává (zdroje uvádějí buď kolaboraci, nebo
abecedně prvního člena) a výpis to uvede. Retrakce a neshody jen hlásí.

### Triage (plán §9, krok 2)

```
go run ./cmd/harvester triage-export            # → out/triage/works.jsonl + nodes.json (katalog karet, en)
LLM_BASE_URL=… LLM_MODEL=… python3 pipeline/triage.py   # → out/triage/candidates.jsonl (navazuje)
go run ./cmd/harvester triage-import            # ověří id karet a uloží do tabulky candidates
go run ./cmd/harvester candidates [-kind update]
```

Model u každého díla s abstraktem rozhodne `update` (týká se existující karty), `new` (patří do
KosmoMatu, ale karta chybí) nebo `ignore`. Prompt preferuje záchyt: `update` i `new` projde člověk,
`ignore` už nikdo. Neznámé id karet se zahodí; `update` bez platné karty a nečitelná odpověď
skončí jako `new`, aby je někdo viděl. Verdikty jsou klíčované dílem a verzí promptu
(`model/triage-v1`), nový prompt tedy může projít stejná díla znovu.

### Extract (plán §9, krok 3)

```
go run ./cmd/harvester candidates -works out/extract/works.jsonl   # díla update/new kandidátů
LLM_BASE_URL=… LLM_MODEL=… python3 pipeline/extract.py out/extract/works.jsonl   # → out/extract/claims.jsonl
```

Z abstraktu nejvýš 6 tvrzení `{text, kind, quantities, method, dataset, evidence_span}`. Kód zahodí
tvrzení, jehož `evidence_span` není doslova v abstraktu, a veličiny, které ve své pasáži nejsou;
zahozené zůstanou ve výstupu pod `dropped`. Plný text se zatím nečte (jen CC BY, plán §9).

První běh (2026-12-10, Qwen3.6 na SPARKu přes broker, 236 děl z arXivu): triage 33 `update`,
44 `new`, 159 `ignore` (~10 min); extract-v2 331 tvrzení ze 74 ze 77 děl, zahozeno 18 tvrzení
(úsek v abstraktu není) a 29 veličin. Veličiny, které model převede z LaTeXu na Unicode (`10⁻¹⁶`),
kód zatím nepozná a zahodí; tvrzení samo zůstane.

## Obrázky — allowlist licencí (linter L5)

Hodnota `license` v `content/media/media.yaml` musí být jedna z těchto:

| `license` | Zdroj | Podmínky |
|---|---|---|
| `PD-NASA` | NASA Image and Video Library, NASA/STScI Hubble a Webb | kredit (např. „NASA, ESA, CSA, STScI“); pozor na díla třetích stran; žádná loga, žádný dojem podpory |
| `CC-BY-SA-3.0-IGO` | ESA — jen položky výslovně pod touto licencí | kredit + odkaz na licenci; share-alike |
| `CC-BY-4.0` | ESA/Hubble, ESA/Webb **[OVĚŘIT]**, ESO (VLT, ALMA) | plný kredit; úpravy označit; agenturní snímky AI neupravovat |
| `CC-BY-SA-4.0` | jednotlivě ověřená díla | kredit + share-alike |
| `CC0-1.0` | volná díla | — |
| `PD-old` | historická díla po uplynutí práv | skeny a překlady mívají vlastní práva **[OVĚŘIT kus od kusu]** |
| `own` | vlastní diagramy KosmoMatu | — |

Rubin Observatory: licence **[OVĚŘIT]**, do té doby se nepoužívá.

## Dizertace a regionální zdroje (M2+)

OATD, NDLTD, DART-Europe, HAL, Shodhganga, BDTD a SciELO, Repositorio UChile, ChinaXiv a RAA —
**[OVĚŘIT dostupnost a API každého]**. ProQuest a CNKI jsou uzavřené.

Zeměpisný původ se řeší metadatem (`country` u díla, z OpenAlex), ne oddělenými sběrači.
Podíl zdrojů podle regionu je ukazatel, ne kvóta.

## Efemeridy (osa I)

- AstroMat (`../Astro`) počítá polohy balíčkem **`astronomia` 1.1.1** (čistý Dart, VSOP87B + Meeus);
  Pluto z tabulky JPL DE440. **Swiss Ephemeris se do appky nelinkuje**, používá se jen v nástroji
  na referenční testovací vektory (`tools/golden/`). Licenční riziko AGPL tedy neexistuje.
- Licence `astronomia` 1.1.1: **MIT** (ověřeno v `LICENSE` balíčku, 2026-11-22).
- Viz `docs/AXIS-I.md` k volbě mezi `astronomia` a Astronomy Engine pro `sky_core`.
