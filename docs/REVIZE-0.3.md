# OCR Studio 0.3.0 · kritická revize

13. prosince 2026 · [výchozí verze 0.2.0](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/tree/95859db06f972801137d345ba6cb0acf9b23720b) · [testy oprav](../tests/test_workspace.py) · [test rozhraní](../scripts/check_ui.py)

**Nejhorší chyba v předchozí verzi byla tichá změna významu tabulky.** Jednu částku ve svisle sloučené buňce Wordu aplikace zopakovala na dvou řádcích. Nadpis přes tři sloupce se objevil třikrát. Kontrola jednotlivých znaků by obě chyby minula. Proto teď kontroluji i adresu, počet výskytů a datový typ po uložení a opětovném otevření.

![Kontrola tabulky s vybranou buňkou B2 a výřezem dodacího listu](tabulky.png)

## Kde se ztrácely údaje

| Co mohlo selhat | Oprava a důkaz | Zbývající riziko |
|---|---|---|
| Text sloučené buňky se opakoval ve všech obsazených pozicích | Import Wordu sleduje totožnost prvku XML. Výstup do DOCX i XLSX uloží rozsah a obsah jednou. Test zachová i dvě různé sousední buňky se stejnou částkou. | Sloučení přebíráme ze struktury Wordu a Excelu. Fotografii členité nebo vnořené tabulky je potřeba zkontrolovat. |
| Náhled rozdělil dlouhý list na samostatné tabulky | Při stránkování zůstanou spojené řádky pohromadě. Uložení z druhé strany obnoví celý list bez sousedních listů. Kontrola ověřuje 85 řádků, sloučení B33 až B36 a poslední hodnotu. | Jedna souvislá sloučená oblast musí vejít na stranu náhledu. Přímý převod Office má limit 40 sloupců a 50 000 pozic na tabulku či list. |
| Zalomil se kód bez mezer nebo zmizel tabulátor | U textu Office se ukládají původní oddělovače. Kontrola zahrnuje kód o 220 číslicích, tabulátor, ruční zalomení a změnu jediného řádku buňky. | Nadpisy, zalomení stránek a velikosti písem v náhledu jsou zjednodušené. Vzorce zůstanou textem. Při úplném přepsání strany novým OCR se původní struktura té strany ztratí. |
| Druhá tabulka bez linek zmizela z exportu | Každá oddělená skupina řádků prochází vlastním testem zarovnání. Zkouška obsahuje dvě tabulky pod sebou i kombinaci jedné s linkami a druhé bez nich. | Odhad vyžaduje alespoň tři řádky, tři opakované sloupce a dostatek číselných údajů. Nepravidelná sazba, tabulky vedle sebe a chybějící okraje mohou selhat. |
| Oba motory vynechaly část textu a nebylo co opravit | Na kartě **Tabulky** lze vyplnit i prázdnou buňku. **Doplnit řádek** nad předlohou umožní označit vynechaný řádek, ověřit čtení a zvolit pořadí odstavce. Test ověřuje i přepočet souřadnic otočené stránky. | Chybějící oblast musí člověk postřehnout. Přidání odstavce nevytváří nový sloupec ani nemění hranice tabulky. |
| Výběrem jiného řádku nebo karty zmizela rozepsaná oprava | Rozpracovaný přepis zůstává u dokumentu. Před exportem lze úpravu schválit, odložit do kontroly nebo zahodit. Ctrl+Z a Ctrl+Y pracují až s 20 kroky přepisu v této relaci. Celá hromadná náhrada je jeden krok. | Záznam změn neslouží jako záloha. Projekt je nutné uložit ručně. Úpravy sestavy PDF mají vlastní historii. |
| Předloha a výstup se při přidání tlačítka rozcházely svisle přibližně o 9 px | Obě záhlaví používají stejnou výšku. Automatická kontrola souřadnic a šířek na ukázce běží při šířce okna 820, 1024 a 1360 px. | U šikmé stránky může mít narovnaný výstup odlišný poměr stran. |

## Jak zkontrolovat přepis

1. **Znovu přečíst** použije pouze vybraný výřez v rozlišení pracovní stránky. Tesseract čte šedý obraz jako řádek, pak zkusí práh Otsu a režim RAW_LINE. Je-li aktivní druhý motor, připne se i RapidOCR. Stejné návrhy se seskupí a u každého je původ. Dvě varianty Tesseractu jsou dva pokusy téhož motoru.
2. Vybraná možnost se nejdřív přenese do pole. **Schválit** zapíše výsledek. **Ověřit a doplnit** prochází nejisté a prázdné pozice ve zvolené tabulce. Prázdné pole může být v pořádku. V jednom políčku s více řádky zvolte jednotlivý řádek.
3. **Ctrl+S** uloží jediný aktivní dokument jako `.ocrstudio`. Obsahuje i strany předlohy, které jsou vyřazené ze sestavy PDF. Z Office se ukládá náhled s textem. Komentáře, zvýraznění, pořadí stran, rotace a vložené strany sestavy jsou součástí souboru. Rozepsané změny se vrátí jako řádky ke kontrole.
4. **Projekt je nešifrovaný.** Obsahuje i původní hodnoty opravených řádků. Pro předání výsledku zkontrolujte také komentáře v XLSX a původní čtení v JSON. Soubory otevírejte z důvěryhodných zdrojů. Aplikace čte povolené položky archivu v paměti, ověřuje jejich velikosti, otisky binárních podkladů, odkazy na řádky a souřadnice. Otisk uvnitř souboru nepotvrzuje jeho původ. Projekt může mít až 160 MiB. Historie změn a časová osa zůstanou v relaci.

## Co se podařilo změřit

Linux x64, Python 3.12.14, Tesseract 5.5.4 přes tesserocr 2.13.0, RapidOCR ONNX Runtime 1.4.4 s latinkovým PP-OCRv5, ONNX Runtime 1.32.0, PDFium přes pypdfium2 5.15.2. Čeština s angličtinou, běžné nastavení s vyrovnáním a oběma motory. Stav k 13. prosinci 2026.

| Rozsah | Výsledek bez zásahu člověka |
|---|---|
| [6 vývojových předloh](MERENI.md) | 7 úprav na 660 znaků, chybovost 1,06 %. Přesných 40 ze 44 řádků, 9 ze 12 sledovaných polí a 12 ze 12 buněk. |
| [Nezávislá sada Dot](DOT_QA.md) | 9 z 11 případů splnilo všechny podmínky. Obě tabulky měly 4 × 3 pozice a 11 z 12 doslovně správných hodnot. V B2 se místo `−0,05` objevilo `—0,05`. Excel dostal správné číslo a poznámku. |
| [Historický tisk](REALNY_VZOREK.md) | 9 úprav na 36 znaků, chybovost 25 %. Oba motory vynechaly tečku za PRIDE. Slovo „by“ vypadlo celé. |
| [Proměnlivý sklon](../scripts/check_local_skew.py) | Nalezeny čtyři řádky ze čtyř. Přesné byly tři přepisy. U všech čtyř byl správný návrh ke kontrole. |

Po výslovném převzetí návrhu mínusu ve dvou případech Dot se v uloženém DOCX objevilo `−0,05`. V XLSX bylo číslo −0,05 a v JSON zůstalo i původní čtení. Tento krok do přesnosti automatického čtení nezapočítávám. Uložení a otevření projektu zachovalo všechna data přepisu a polohy na 18 vstupech z prvních tří sad. Test sestavy s pěti stranami ověřil i pořadí, vloženou stranu, poznámku a zvýraznění.

Na historickém listu jsem v rozhraní vyznačila oblast slova „by“ podle obdélníku nezávislé reference. Ani při opakovaném čtení nebyl nabídnut správný návrh. Po ručním dopsání a otevření DOCX bylo slovo na čtvrtém řádku, mezi názvem a jménem autorky.

**99,9 % se nepodařilo prokázat.** Na vývojové sadě je chyba celého citlivého pole mnohem častější než chyba jednotlivého znaku. Prioritu má slepá zkouška na dosud nepoužitých fakturách, účtenkách a fotografiích. Odděleně je třeba počítat chybné hodnoty bez varování a zcela chybějící řádky.

## Co odhalil tisk

LibreOfficeDev 26.8 na Linuxu otevřel oba nové exporty. Zdrojová tabulka má nadpis přes tři sloupce, částku 12 000 Kč přes dva řádky, identifikátory 00107 a 00108 a dvakrát počet 2. Writer zobrazil tabulku na jedné straně. Calc původně přesunul poslední sloupec na druhou stranu, přestože kontrola obsahu jednotlivých buněk prošla. Oprava nastavuje v XLSX šířku tisku na jednu stranu A4, výšku nechává volnou a u více než šesti sloupců volí orientaci na šířku.

Po opravě se v PDF z Calcu zobrazily všechny tři sloupce pohromadě na jedné straně. List o 85 řádcích se rozdělil svisle na tři strany. Kontrola ověřila poslední dvojici 00085 a 585 i to, že částka ze sloučené buňky je ve výstupu jednou. U velmi širokých tabulek může být tisk drobný. V Microsoft Office jsem tisk neověřovala.

## Doplňková kontrola po označení verze

[Test dvou tabulek při otáčení PDF](../scripts/check_table_rotations.py) používá jedno vygenerované české PDF, dvě tabulky po 6 × 4 buňkách a čtyři hodnoty rotace stránky. Ve stejném prostředí 13. prosince 2026 zůstaly po uložení a otevření projektu obě mřížky zachované. Kód `00068` byl ve všech čtyřech případech správně v nabídce čtení buňky A5 druhé tabulky i jako text v A14 exportovaného listu.

| Otočení PDF | Přesné buňky | Chyby bez upozornění |
|---|---:|---:|
| 0° | 46/48 | 0 |
| 90° | 47/48 | 0 |
| 180° | 46/48 | 0 |
| 270° | 47/48 | 0 |

Ve všech chybných buňkách se kód formátu papíru A1 změnil na Al. Každý byl označen k ověření. Tato zkouška měří stabilitu jediné předlohy při otáčení. Výsledky nelze vydávat za čtyři nezávislé dokumenty. Test se vrátí s chybou při více než dvou odchylkách v orientaci, neoznačené chybě, ztrátě tabulky nebo poškození kontrolního kódu. Hranice vychází z tohoto měření a slouží ke sledování zhoršení.

### Opakování kontrol

```sh
python -m unittest discover -s tests -v
python -m ocrstudio --self-test
python -m ocrstudio --desktop-test
python -m ocrstudio.benchmark --require-dual --output vlastni-mereni.json
python -m ocrstudio.benchmark --require-dual --corpus benchmarks/external/corpus.json
python scripts/check_local_skew.py
python scripts/check_table_rotations.py
python scripts/qa_dot.py OCR-ChatGPT_QA.zip --report dot-report.json --predictions dot-predictions.json
```

Poslední příkaz potřebuje původní neveřejnou přílohu a při uvedeném výsledku vrací kód 1. Ruční kontrolu rozhraní lze zopakovat automaticky pomocí Playwrightu. V jednom terminálu spusťte `python -m ocrstudio --no-browser --port 3987` a ve druhém `python scripts/check_ui.py --port 3987 --chromium /usr/bin/chromium`. Test používá dočasnou relaci a vlastní dokumenty. Kontroly Wordu a Excelu využívají python-docx a openpyxl. Vzhled v konkrétní instalaci Microsoft Office zůstává k ověření.

## Co pomohlo z veřejných zdrojů

- [GitHub · Unstructured #2106](https://github.com/Unstructured-IO/unstructured/issues/2106) popisuje opakování textu sloučených buněk. [Stack Overflow · 48105910](https://stackoverflow.com/a/48105910) vysvětluje sdílený prvek v python-docx. Vlastní kontrola pokrývá obě osy a nezávislé buňky se shodným textem.
- [GitHub · pdfplumber #1370](https://github.com/jsvine/pdfplumber/issues/1370) a [#1357](https://github.com/jsvine/pdfplumber/issues/1357) upozorňují na neuzavřené řádky a vložené obdélníky. [Rozestupy řádků](https://stackoverflow.com/a/57301737) a [oddělená detekce čar](https://stackoverflow.com/a/55824433) pomohly posoudit, kdy vycházet z geometrie a kdy z pozic textu. Zůstává opatrný odhad pravidelných skupin.
- Reddit zpřístupnil pouze veřejně indexované úryvky. [r/dataengineering](https://www.reddit.com/r/dataengineering/comments/19832la/pdf_table_extraction/) popisuje oddělení detekce hranic od získání textu, [r/computervision](https://www.reddit.com/r/computervision/comments/173wbpk/ocr_need_help_extracting_table_data_from_scanned/) převod skenu do Excelu a [r/LocalLLaMA](https://www.reddit.com/r/LocalLLaMA/comments/17ue9in/extract_tables_from_pdfs/) finanční tabulky. Tyto příklady určily scénáře pro zkoušky. Četnost problémů z nich odvodit nelze.
