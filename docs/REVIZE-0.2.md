# Kritická revize OCR Studia 0.2.0

13. prosince 2026 · srovnání s [verzí 0.1.0](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/tree/3e3dbca5e4d59f75fe56cc5e1a13c8a6a6d2cc32)

Nejzávažnější slabina byla v přechodu mezi nalezením chyby a opravou. Dva motory se mohou mýlit stejně. Dříve šlo přečíst varování, ale oprava musela proběhnout až mimo aplikaci. Nyní lze na místě porovnat zdroj, použít návrh, text přepsat, schválit a vrátit původní čtení.

## Co se změnilo

| Problém | Změna | Co ještě hlídat |
|---|---|---|
| Spuštění vyžadovalo prohlížeč a běžící terminál | Samostatný proces s vlastním oknem Qt, systémovým výběrem souborů a uložením. Windows používá grafický spouštěč. | Přenosný archiv obsahuje i Qt WebEngine, proto má stovky MB. Lokální klient komunikuje uvnitř zařízení po 127.0.0.1. |
| Při čekání nebylo vidět, co se děje | Průběh OCR ukazuje fáze, časy, pozice a obsah. Lze měnit podrobnost a přehrávat záznam. | Nativní modely vracejí dávky. Časy ukazují, kdy aplikace údaje získala. Tesseract poskytuje jednotlivé znaky, RapidOCR oblasti. Přehrávání je zpomalené. Zastavení může nechat doběhnout již volanou nativní funkci. |
| Změna náklonu na konci řádku | Zkouška narovnání samostatného čtyřúhelníku a kontrola průběhu spodní hrany slov. Původní obraz i první přepis zůstávají dostupné. | Odhad z hran slov potřebuje alespoň čtyři delší slova a vhodné rozestupy. Může reagovat i na dolní dotažnice nebo různá písma. Chybějící slovo nelze narovnat podle jeho polohy. |
| Hledání nahrazovalo i důvěru k celému řádku | Ctrl+H předem ukáže výskyt. Náhrada zůstane ke kontrole. Schválení je výslovný úkon. Zastaralá revize a chybná dávka jsou odmítnuty jako celek. | Hledání prochází zpracované strany po řádcích. Nehledá přes hranici řádku. Vrácení obnovuje celý původní řádek. |
| Zaměněná znaménka a hodnoty buněk | Červená upozorňuje na citlivou odchylku, kontextový problém nebo nízké skóre. Žlutá označuje ostatní nejistoty. Zelená odpovídá shodě či ručnímu schválení. Původní text Office může být bez barvy. | Barvy nejsou kalibrovaná pravděpodobnost. V tabulce barvu určuje nejzávažnější řádek buňky. Vedle stavu je třeba kontrolovat i vazbu hodnoty na správný sloupec. |
| PDF bylo jen vstup | Úpravy PDF umožňují vložit soubory či rozsahy, měnit pořadí miniatur, otáčet, vyřadit, vložit komentář, táhnout zkoseným zvýrazňovačem a vracet až 25 změn. | PDF se skládá z původních stránek a nových anotací. Opravy přepisu ukládejte přes Export. Sestava nepřenáší záruku platnosti podpisů, záložek ani složitých formulářů. Původní anotace nejsou součástí seznamu nových poznámek. |
| Import textu přes rasterizaci zbytečně vytváří chyby | Běžné DOCX a XLSX se načtou z textu, včetně buněk. Náhled se sestaví lokálně. Vložené obrázky je možné zkusit přečíst OCR celé strany po potvrzení. | Náhled zjednodušuje stránkování, záhlaví, grafiku, styly, sloučené buňky i některé formáty hodnot. Excelové vzorce se nepřepočítávají. Limit listu je 40 sloupců a 50 000 pozic. |
| Jednotná velikost ve Wordu a pevné šířky v Excelu | Word odvozuje z mediánu výšek a svislých rozestupů nejvýše tři velikosti na stránku. Základ je Calibri, větší nadpisy jsou tučné. Šířky sloupců vycházejí z poměrů předlohy. Každou nalezenou tabulku lze uložit zvlášť. | Word přelévá text podle použitého písma a papíru A4. Excel sdílí šířky sloupců v rámci listu, pro tabulky různých tvarů je přesnější jednotlivý export. |

## Kontrola výsledků

![Záznam kroků OCR na dodacím listu](prubeh.png)

![Pracovní sestava PDF se zvýrazněním a komentářem](sestava-pdf.png)

Pro automatickou kontrolu jsme použili Linux x64, CPython 3.12.14, Tesserocr 2.13.0, RapidOCR 1.4.4, ONNX Runtime 1.32.0 a PDFium přes pypdfium2 5.15.2. Výchozí měření kombinuje češtinu a angličtinu, zapnuté narovnání, oba motory a modely ze [skriptu s kontrolními součty](../scripts/fetch_models.py).

| Kontrola | Výsledek |
|---|---|
| [Automatické testy](../tests/) | 57 prošlo. Zahrnují polohy znaků po otočení, dvě lokální strmosti, změnu sklonu konce řádku, neplatné revize a výřez otočeného PDF ve čtyřech polohách. |
| [Ovládání v Chromiu](../scripts/check_ui.py) | Oprava a návrat, kontextové menu, dvojklik, změna tří výskytů na dvou stranách, načtení DOCX/XLSX, sestavení pěti stran PDF a kontrola vydaných souborů přes nezávislé načtení. Dále skutečné OCR s časovou osou a ověřením rámečků. |
| [Přenosné sestavení](PORTABLE.md) | Po rozbalení do nové složky se ověřují oba motory, import a export Office, složené PDF a uložení DOCX z Qt WebEngine. Test běží mimo obrazovku. Ruční zkouška na cílovém počítači, vysoké DPI, ovládání dotykem a kontrola v instalovaném MS Office zbývají. |
| [Protichůdné sklony a zakřivený okraj](../scripts/check_local_skew.py) | Při prvním pokusu se 4 řádky rozpadly na 5. Po opravě odpovídají 4 řádky ve správném pořadí, 3/4 přesné výchozí texty a 4/4 přesné návrhy. Jde o jediný syntetický pokus, reálné fotografie mohou dopadnout jinak. |
| [Šest vývojových scénářů](MERENI.md) | Stejně jako dříve 7 změn na 660 znaků, chybovost 1,06 %. Shoduje se 40/44 řádků, 9/12 důležitých polí a 12/12 buněk. |
| [Nezávislá sada od Dot](DOT_QA.md) | 9/11 případů splnilo pevné podmínky. Obě tabulky nyní mají 4 × 3 buňky, 11/12 přesných surových hodnot v každé a správnou číselnou interpretaci v XLSX. Záměna mínusu zůstává viditelná a vyžaduje kontrolu. |
| [Historický tisk](REALNY_VZOREK.md) | 9 změn na 36 znaků, chybovost 25 %. Oba motory vynechaly stejnou tečku. |

Na vývojovém vzorku se celková chybovost nezlepšila. Přínosem je nalezení struktury tabulky bez linek a možnost chyby bezpečně zkontrolovat a opravit. Důkaz o přesnosti 99,9 % chybí. Další měření potřebuje sadu fotografií a skutečných dokumentů s odděleným ručním přepisem, včetně předem vybraných částek, interpunkce, prázdných polí a okrajů stránek. Užitečným měřítkem bude také počet chyb, které po všech automatických kontrolách zůstaly bez upozornění.

## Opakování

Závislosti a modely připravte podle [README](../README.md). Příkaz pro soukromou sadu je v [Dot QA](DOT_QA.md).

```sh
python -m unittest discover -s tests -v
python -m ocrstudio --self-test
python -m ocrstudio --desktop-test
python scripts/check_local_skew.py
python -m ocrstudio.benchmark --require-dual --output vyvoj.json
python -m ocrstudio.benchmark --require-dual --corpus benchmarks/external/corpus.json --output tisk.json
```

Pro test rozhraní spusťte v samostatném procesu `python -m ocrstudio --no-browser --port 3987`. Použijte novou testovací instanci. Test mění ukázku a otevírá dočasné soubory. Testovací prostředí pro tento krok potřebuje navíc Playwright a Chromium.

```sh
python -m pip install playwright
python -m playwright install chromium
python scripts/check_ui.py --port 3987
```

Při použití systémového prohlížeče lze předat `--chromium /usr/bin/chromium`. Vydání nevyžaduje Playwright ani samostatně instalovaný prohlížeč.
