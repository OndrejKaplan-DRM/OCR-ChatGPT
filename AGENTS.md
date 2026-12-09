# Navázání na vývoj OCR Studio

Rozhraní, souborové formáty a zavedené příkazy jsou v [README](README.md). Před prací otevři [paměť projektu](docs/PAMET.md), [výtah deníku](.std/digest.md) a [ověřené lekce](.std/lessons.md). Rozhodnutí, která mají ovlivnit další verze, zapiš při vzniku do lokálního vývojového deníku STANDARDS.

- `ocrstudio/` obsahuje znovupoužitelné jádro a lokální aplikaci. Sdílenou reprezentaci textu a polohy měň společně s jejími exporty a kontrolami.
- `ocrstudio/static/` obsahuje rozhraní pro porovnání zdroje, výstupu a nejistot.
- `benchmarks/corpus.json` a `benchmarks/images/` obsahují referenční sadu. Změnu reference doprovoď důvodem. Vlastní dokumenty pro ruční ověření měj mimo git.
- `tests/` obsahuje automatické kontroly chování. Při opravě dolož konkrétní vstup a výsledek, který původní chybu zachytí.
- `docs/RESERSE.md` obsahuje zdroje k motorům a uživatelským scénářům.

Rozlišuj laboratorní měření, zkoušku na nezávislých dokumentech, shodu mezi motory a lidské potvrzení. Do poznámky k měření patří rozsah, jazyky, verze motorů, datum a odkaz na opakovatelný příkaz. Do vývojového deníku ukládej souhrny bez rozpoznaného obsahu soukromých dokumentů.
