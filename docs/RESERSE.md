# Rešerše OCR pro české a anglické dokumenty

Cílem je odhalit i chybu, která na pohled vypadá věrohodně. Například záměna `0` za `O` zachová počet znaků, ale změní číslo dokladu. Kontrola proto potřebuje vedle přepisu ukázat odpovídající výřez originálu, čtení jednotlivých motorů a důvod, proč řádek vyžaduje pozornost.

## Co převzít z existujících nástrojů

- **Apple Live Text** umožňuje vybrat přímo slovo ve fotografii, upravit rozsah a výběr kopírovat. Vision vystavuje kandidáty rozpoznání, jejich skóre a polohu rozsahu textu. Strukturu dokumentu včetně tabulek řeší samostatný požadavek. Pro kontrolu faktury má takové propojení zdroje a textu konkrétní použití. Kliknutí na spornou částku může zobrazit její originál. [Apple Support](https://support.apple.com/en-us/120004) · [VNRecognizedText](https://developer.apple.com/documentation/vision/vnrecognizedtext) · [RecognizeDocumentsRequest](https://developer.apple.com/documentation/vision/recognizedocumentsrequest)
- **Rozšíření Copyfish pro Chrome, Firefox a Edge** dovoluje opakovat výběr stejné oblasti a podle dokumentace používá službu OCR.space. V recenzích stejného rozšíření pro Firefox uživatel oceňuje rychlost převodu obrázků na text. Jiný popisuje dva obrázky, ze kterých se nepodařilo získat vůbec nic. Odtud plynou dva návrhy pro soukromé použití. Opakování výřezu má být rychlé a prázdný výsledek má být zřetelně označený. [Projekt a odkaz na Chrome Web Store](https://github.com/A9T9/Copyfish/blob/master/README.md) · [Zkušenost s rychlostí](https://addons.mozilla.org/en-US/firefox/addon/copyfish-ocr-software/reviews/2712668/) · [Zkušenost s prázdným výstupem](https://addons.mozilla.org/en-US/firefox/addon/copyfish-ocr-software/reviews/2133135/)
- **Microsoft PowerToys Text Extractor** má opakované požadavky na spojení vizuálně zalomených řádků. Další uživatel popsal ztrátu rozložení v tabulkovém režimu, jiný žádal přenos rovnou do Excelu. Pro návrh z toho vyplývá zachovat fyzické řádky pro kontrolu a samostatně vyhodnocovat odstavce a buňky při exportu. Jednotlivá hlášení dokládají scénáře, jejich četnost v celé populaci uživatelů z nich nelze určit. [Zalomené odstavce](https://github.com/microsoft/PowerToys/issues/32946) · [Opakovaný požadavek](https://github.com/microsoft/PowerToys/issues/35505) · [Ztráta tabulky](https://github.com/microsoft/PowerToys/issues/28792) · [Kopírování do Excelu](https://github.com/microsoft/PowerToys/issues/20596)

## Rozpoznání a struktura

| Kandidát | Co ověřit nebo použít |
| --- | --- |
| Tesseract | Umí text i souřadnicové výstupy TSV a hOCR. Dokumentace popisuje zhoršení segmentace u nakloněné stránky a obtíže s tabulkami bez zvláštní analýzy rozvržení. Při porovnání původní a narovnané varianty sledovat i zmizelé krátké řádky, nikoli jen průměrné skóre nalezených slov. [Tesseract](https://github.com/tesseract-ocr/tesseract) · [ImproveQuality](https://github.com/tesseract-ocr/tessdoc/blob/main/ImproveQuality.md) |
| PaddleOCR a RapidOCR | RapidOCR umožňuje lokálně spustit modely rodiny Paddle přes ONNX Runtime. Výchozí profil je čínsko-anglický. Seznam modelů obsahuje latinkové varianty, jejich konkrétní abecedu a výsledek na češtině je potřeba ověřit. Tytéž váhy pod dvěma runtime představují jediný hlas. Totéž platí pro nativní Tesseract a jeho port Tesseract.js. [RapidOCR](https://github.com/RapidAI/RapidOCR) · [Modely](https://rapidai.github.io/RapidOCRDocs/main/model_list/) · [Tesseract.js](https://github.com/naptha/tesseract.js) |
| EasyOCR | Konfigurace výslovně zahrnuje češtinu pod kódem `cs`. Jde o kandidáta pro nezávislé srovnání s Tesseractem. Posoudit přínos pro české slabiky a číselné údaje i cenu ve velikosti balíčku a době běhu na CPU. [Konfigurace EasyOCR](https://github.com/JaidedAI/EasyOCR/blob/master/easyocr/config.py) |
| Table Transformer | Zvlášť rozpoznává polohy a strukturu tabulek. Text do buněk musí dodat OCR nebo textová vrstva PDF. Metrika GriTS hodnotí topologii, obsah a polohu. Pro vlastní malý korpus lze začít přesným souhlasem adresy i obsahu každé buňky, včetně prázdných. [Table Transformer / GriTS](https://github.com/microsoft/table-transformer) |

## Scénáře v pořadí pro ověření

Tabulka je návrh akceptačního korpusu. Ke každé skutečné stránce patří původní soubor, ručně přečtený text, pořadí oblastí a případně souřadnice buněk.

| Priorita a vstup | Chyba, kterou hledáme | Kontrola |
| --- | --- | --- |
| 1 · Česká faktura, výpis, účtenka | Desetinná čárka, číslo dokladu, `O/0`, `1/l/I`, ztráta háčku | Přesná shoda celých částek a identifikátorů vedle CER. U českých znaků porovnat obě reprezentace Unicode po převodu do NFC. |
| 1 · Tabulka s prázdnou buňkou nebo sloučeným záhlavím | Přesun hodnoty o sloupec, rozpad záhlaví | Porovnat rozměry mřížky, adresy a obsahy včetně prázdných buněk. U exportu znovu načíst soubor a zkontrolovat je. |
| 1 · Šikmé foto, stín a odlesk u okraje | Vyrovnání ořízne řádek nebo zhorší čitelnost | Ponechat originál, porovnat obě varianty s ruční předlohou, ověřit polohu označení v původním snímku. |
| 1 · Bez textu, podpis nebo razítko | Prázdný přepis se tváří jako úspěch, grafika dostane vymyšlený text | Odlišit prázdnou stránku, nerozpoznanou oblast a chybu motoru. Podpis může zůstat obrazovou oblastí k ruční kontrole. |
| 2 · Dvousloupcový článek, nadpis přes šířku, poznámka pod čarou | Čtení vodorovně přes sloupce nebo zatoulaná poznámka | Ručně určit sekvenci bloků, porovnat exportované pořadí a členění odstavců. |
| 2 · Krátké odstavce, osamocená vodorovná čára, tabulka bez linek | Čára spustí falešnou tabulku, mezery rozdělí větu | Testovat správnou detekci i falešné nálezy. Řešit řádek podle opakovaného uspořádání hodnot a okolního textu. |
| 2 · Vícestránkové PDF se skenem a textovou vrstvou | Zduplikování textu nebo ztráta obrazové části | Na každé stránce porovnat počet oblastí a pořadí s předlohou, ověřit i stránku obsahující oba typy obsahu. |
| 3 · Snímek monitoru, drobné písmo, opakovaný výřez | Chybná interpunkce, nečitelný krátký popisek | Počet znaků v řádku, přesná shoda krátkých popisků a dostupnost originálu při revizi. |

## Co vyjadřuje cíl 99,9 %

Pro přesnost znaků 99,9 % vychází CER nejvýše 0,001. Čitatel je minimální počet vložení, vynechání a záměn. Jmenovatel je počet znaků v ruční referenci. Pro český korpus předem stanovit pravidla pro mezery, konce řádků a diakritiku. OCR-D doporučuje NFC a rozšířené grafémové shluky. Chybný řádek stejné délky, vynechaná oblast i nové znaky se musí projevit ve výsledku. Pro prázdné předlohy vykazovat falešné výstupy samostatně. [OCR-D, metody hodnocení](https://ocr-d.de/en/spec/ocrd_eval.html)

Vykazovat součet chyb a počet referenčních znaků pro celý korpus i podle druhů vstupů. Zvlášť uvést chyby automaticky přijaté části, podíl textu předaného člověku a podíl nalezených referenčních oblastí. Dva motory mohou shodně přehlédnout řádek. Spolehlivost jejich souhlasu lze zjistit až proti referenci. Prahy se mají ladit na vývojových dokumentech a vyhodnotit na oddělených předlohách. Celá faktura i všechny její uměle pootočené kopie patří do stejné skupiny. Syntetické testy zachytí regresi konkrétního pravidla. Teprve samostatná sada skutečných fotografií a skenů dovolí vyčíslit přesnost pro tento způsob použití.

## Poznámka k přenosnému balíčku pro Windows

PyPI publikuje 64bitová kola `tesserocr` pro Windows, například 2.13.0 pro CPython 3.11 a 3.12. Podle dokumentace obsahují knihovny Tesseract a Leptonica s běhovými závislostmi. Jazykové soubory `.traineddata` se přidávají samostatně a lze je otevřít explicitní cestou v balíčku. ONNX Runtime dokumentuje pro Windows požadavek na Visual C++ 2019 runtime nebo novější. PyInstaller sestavuje pro platformu, na níž běží. Důkaz přenosnosti konkrétní distribuce je až spuštění z rozbaleného archivu na čistých Windows s vypnutou sítí a českým OCR vstupem. [tesserocr](https://github.com/sirfz/tesserocr/blob/master/README.rst) · [Kola na PyPI](https://pypi.org/project/tesserocr/2.13.0/#files) · [ONNX Runtime](https://onnxruntime.ai/docs/install/) · [PyInstaller](https://github.com/pyinstaller/pyinstaller)
