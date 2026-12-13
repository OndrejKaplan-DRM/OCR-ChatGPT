# Nezávislá sada od Dot

Vstupem je původní soubor `OCR-ChatGPT_QA.zip` se SHA-256 `823086cb666c03d8ed7c9a075b8196b2e2340fcb053a99af62b96bc31ffe3970`. Obsahuje 11 syntetických případů, celkem 12 stran. Archiv poskytl uživatel odděleně. Nástroj čte manifest a ověří hash každého dokumentu. OCR dostane pouze soubor. Hodnoty z manifestu se použijí až při hodnocení. Skripty z archivu se nespouštějí.

## Spuštění

Následující příkazy předpokládají Python s nainstalovanými závislostmi projektu a platné modely. První spustí samostatný proces `python -m ocrstudio --convert` pro každý vstup. Druhý spustí konverzi rozbaleným EXE. Testovací Python pouze řídí pokus, načítá JSON/XLSX a kontroluje kopii PDF.

```sh
python scripts/qa_dot.py OCR-ChatGPT_QA.zip --report dot-report.json --predictions dot-predictions.json
```

```powershell
python scripts/qa_dot.py OCR-ChatGPT_QA.zip --executable ".\OCR-Studio\OCR-Studio.exe" --cases 01 06 10 11 --report dot-priority.json
```

Kód 0 znamená úspěch nastavených bran, 1 změřenou odchylku a 2 neúspěšný běh. Dočasné vstupy i vytvořené převody jsou v cestě s mezerami a diakritikou. JSON z přepínače `--predictions` obsahuje skutečné přepisy a normalizované souřadnice vůči originálu, vhodné pro `evaluate.py` z archivu. Výstup v `--report` zachycuje i otevřené hodnoty a datové typy XLSX. Oba soubory patří do lokálního pracovního adresáře.

## Nové ověření verze 0.2.0

13. prosince 2026 jsme zopakovali první příkaz pro všech 11 případů na Linuxu x64. Použili jsme `ces+eng`, narovnání, Tesserocr 2.13.0, RapidOCR 1.4.4, ONNX Runtime 1.32.0 a pypdfium2 5.15.2. Změna v případě 07 je podstatná. Dříve se četly tři oddělené sloupce, nyní existuje tabulka se čtyřmi řádky a třemi sloupci včetně prázdné C3. Výsledek bez linek má příznak `inferred` a pokyn ke kontrole.

Případy 06 i 07 mají 11/12 přesných surových hodnot a v obou prošlo ověření typů a hodnot XLSX. U obou má B2 chybný znak mínusu a kontrola úplné shody buněk zůstává nesplněná. Celkem prošlo 9/11 případů. V devíti netabulkových případech zůstává 33 změn na 621 referenčních znacích. Nedochází ke změně referencí ani zpětnému započtení ručních oprav mezi úspěchy automatického rozpoznání. [Revize a omezení](REVIZE-0.2.md)

## Výsledky čtyř prioritních případů

Měřeno 10. prosince 2026 při vývoji oprav nad revizí `ec49441` (SHA-256 adaptéru `1c9d15101541552a83697bc49b8148f4ecb68138f09889da6e9c12546dae3a01`), na Linuxu x86-64, CPU AMD EPYC 9V45, přes skutečný CLI. Nastavení `ces+eng`, oba motory, automatické narovnání. Tesserocr 2.13.0 s Tesseractem 5.5.4, RapidOCR 1.4.4 s ONNX Runtime 1.32.0. SHA-256 jednotlivých vah určuje [instalační skript](../scripts/fetch_models.py). Přiložený Windows příkaz umožňuje samostatné měření rozbaleného programu.

| Případ | Zjištění |
|---|---|
| 01 · čistá čeština | ID `00123` přesně. Matematické mínus U+2212 v `−0,05` přečetl Tesseract jako U+2014 a RapidOCR jako U+2013. Pracovní přepis obsahuje `—0,05`, důvod kontroly výslovně zmiňuje znaménko. Výřez dotčeného řádku má ve zdroji 1400 × 850 px souřadnice [87, 226, 487, 264]. Na stránce bylo 6 editačních operací na 96 referenčních znacích včetně zalomení. |
| 06 · tabulka | Jedna tabulka 4 × 3, 11/12 přesných přepisů buněk. B2 opakuje záměnu znaménka a má důvod k revizi. V XLSX znovu načteném knihovnou openpyxl je B2 číslo `-0.05` s komentářem k původnímu čtení, A2/A3/A4 text s počátečními nulami, C3 prázdná, C4 text `=1+1`. Žádný vzorec v XML listu. Kontrola typů a číselné hodnoty prošla. Brána přesné shody každé surové buňky zůstává červená kvůli B2. |
| 10 · chybná neviditelná vrstva | PDF obsahuje nativní hodnotu `00999`. OCR na vykreslených pixelech vrátilo `00123`; ve výsledku se chybná hodnota neobjevila. Na kopii se programově odstranily textové objekty, ověřil se prázdný nativní přepis a stejný otisk obrazu při 220 dpi. Obě verze prošly CLI a poskytly identický JSON. Jedna chyba v titulku (Q/O), označená ke kontrole. |
| 11 · smíšené PDF | Dvě výstupní stránky v pořadí vstupu. První má právě jeden řádek s nativním nadpisem, druhá má tři řádky včetně viditelného ID `00123`. Nadpis první strany se neopakuje. Text druhé obsahuje stejnou záměnu Q/O jako případ 10. |

První průchod před úpravami vracel v 01 obecný důvod „Přepisy se liší.“ a v XLSX případu 06 byl B2 text `—0,05`. Následný běh ověřil konkrétní důvod ke kontrole i číselný export. Přepis řádku a číselná interpretace pro Excel se měří zvlášť.

## Další případy při témže měření

| Případ | Výsledek |
|---|---|
| 02 · rozostření a sklon 8° | Před opravou 10 fragmentů, 74 úprav / 96 znaků. Po korekci −8° čtyři řádky, 4 / 96. ID přesné, záměna znaménka má zdrojový výřez a vysvětlení. |
| 03 · otočení o 90° | Původně obrácené pořadí a 40 úprav / 60 znaků. Po korekci +90° jsou tři řádky ve správném pořadí, jedna záměna Q/O na 60 znaků, ID přesné. |
| 04 · čistá angličtina | Přesné ID, jedna záměna Q/O v nadpisu na 60 znaků. |
| 05 · dva sloupce | Při prvním průchodu předběhla poznámka pod čarou pravý sloupec. Po opravě pořadí souhlasilo všech šest řádků, 0 / 108. |
| 07 · tabulka bez linek | Rozpoznané sloupce nevytvořily tabulku. Žádná z 12 buněk neprošla kontrolou adresy s obsahem. |
| 08 · prázdný list | Žádné falešné řádky. |
| 09 · překrytá oblast | Zůstal první řádek, žádná zakázaná hodnota. Zdrojová kresba překrývá také poslední řádek, který manifest stále vyžaduje. Tím vzniklo 19 úprav / 58 znaků. Případ současně ukazuje omezení kontrolní značky: důvod revize se vztahuje k diakritice prvního řádku, ne k zakryté ploše. |

Meziběh po opravě pořadí sloupců a před změnou narovnání měl 142 editací, konečný průchod 33 editací / 621 referenčních znaků pro netabulkové případy. Případ 09 je v tomto počtu ponechán. Přísná kontrola tabulek vyžaduje přesný znak v každé buňce. U této malé regresní sady oddělujeme výsledky od odhadu úspěšnosti na reálných dokumentech.

## Kontrola původním hodnotitelem

Ze stejné konečné konverze jsme vzali nezměněné předpovědi a spustili také dodaný hodnotitel po přečtení jeho kódu. SHA-256 souboru `evaluate.py` byl `a9d933b28d19589b37a144d2f8b802689bf7a6718820d35373031af34d8824cb`. Jeho `--selftest` ověřil všech 11 otisků a 8 vlastních kontrol.

```sh
python -I cesta/k/ocr-qa/evaluate.py dot-predictions.json
```

Hodnotitel vrátil kód **1**. Shodně s naším skriptem nesplnily tvrdou bránu případy **06 a 07**. U 06 vadil jediný znak v tabulce, u 07 navíc chyběla dvě kritická pole svázaná s buňkami. Mikro CER byla **5,314 %** (33/621) a makro CER **6,173 %** bez nastavení `--max-cer`. Devět případů prošlo předepsanými tvrdými branami. Typy buněk, vzorce v XML, odstranění staré vrstvy, rozdělení přepisu mezi dvě stránky a konkrétní upozornění na znaménko ověřuje náš rozšířený skript. Úspěch brány jednotlivého případu stále připouští chyby v nekritickém textu.

### Kontrola jedné ruční opravy ve verzi 0.2.0

V obou případech 06 a 07 jsme ještě přes rozhraní vybrali nabídnuté matematické mínus a ručně potvrdili přepis B2. Po znovuotevření souborů zůstal v DOCX znak U+2212, v samostatném XLSX byla zelená číselná buňka s hodnotou −0,05 a v JSON zůstalo původní U+2014 vedle schváleného textu. Tento krok je oddělený od měření surového OCR.
