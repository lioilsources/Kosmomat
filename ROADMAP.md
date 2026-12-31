# ROADMAP — Kosmomat

Offline mobilní encyklopedie vesmíru se zdroji u každého tvrzení (Go nástroje + Python LLM kroky + Flutter čtečka)

Rozdíl mezi plánem a skutečným stavem k **31. 12. 2026**, ověřeno proti hlavní větvi repa. Co z repa ověřit nejde, je označené „neověřeno“.

## Stav

- Stav: rozestavěné (M0–M1 hotové, M2 no-go)
- Poslední commit 2026-12-19
- Sdílené balíčky: žádné; chybí Ol1n Pass, telemetrie, žádost o hodnocení

## Zbývá

- [ ] M2 brána: první běh na L40S je no-go (přesnost citací 34 % vs. práh 95 %); Ol1n nastaví `expected` u pravých položek, opraví karty s chybnou citací a znovu spustí `score` (`docs/EVAL.md`)
- [ ] M2: opravit 5 vět s neshodou čísel (`numcheck`), druhá iterace; při nesplnění zúžit rozsah na osy B+C+D+I (~100 uzlů) (`Prompts/00-KOSMOMAT_PLAN.md` §10)
- [ ] M2: oslovit externího recenzenta (doktorand MFF/AsÚ) (plán §9, §10) (neověřeno)
- [ ] M3: obsahový sprint na ~170 uzlů (dnes 15 karet), redakční UI, média s licencemi, 23 uzlů osy I a balíček `sky_core` (plán §10)
- [ ] M4–M5: 12 sporů, 20 případů, Astro web, univerzální odkazy z AstroMatu, vydání cs/en (plán §10)
- [ ] M6 + monetizace: týdenní běh linky „Co se změnilo“, IAP, volitelně „Zeptej se“ (plán §10–11)
- [ ] Neimplementováno z mapy: `cmd/reviewd`, `review/` (Svelte), `web/` (Astro) (`CLAUDE.md`)

## Údržba

Po milníku odškrtni hotové, doplň nové a oprav datum. Podrobnosti patří do plánů, tady je jen výtah.
