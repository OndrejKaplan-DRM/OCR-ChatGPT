# OCR Studio

Lokální čtečka českých a anglických dokumentů pro kontrolu přepisu podle předlohy. Vlevo vidíte stránku, vpravo text a buňky v odpovídajících pozicích. Kliknutím na řádek zobrazíte obě nezávislá čtení, jejich délku a důvod případné kontroly.

![Porovnání českého dodacího listu s výsledkem OCR](docs/pracoviste.png)

## Spuštění

Stáhněte [OCR Studio pro Windows x64](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/releases/download/v0.1.0/OCR-Studio-Windows-x64.zip), rozbalte celý archiv, spusťte `Spustit.cmd` a v otevřeném prohlížeči zvolte **Otevřít**. Python i OCR modely jsou součástí přenosného balíčku. Dokumenty se zpracovávají v místním procesu. Po jeho ukončení pracovní seznam i přepisy z paměti zmizí. Export si uložte před zavřením programu. [Přenosné sestavení a ověření](docs/PORTABLE.md)

1. Otevřete PDF, JPG, PNG, TIFF, BMP nebo WebP. Ikona složky otevře průzkumník s náhledy, importem složky a filtrem PDF. Při prvním spuštění lze ovládání vyzkoušet na přiloženém českém dodacím listu.
2. Stiskněte **Rozpoznat**. Tesseract přečte stránku s českými a anglickými jazykovými daty. RapidOCR provede druhé čtení s latinkovým modelem PaddleOCR přes ONNX Runtime. V nastavení lze změnit jazyk Tesseractu, vypnout druhý motor nebo automatické narovnání.
3. V záložce **Kontrola** projděte odlišné přepisy, osamocené nálezy a upozornění na citlivé údaje. Zkontrolujte také předlohu v místech, kde kterýkoli motor mohl něco vynechat. Šipky procházejí řádky, Alt+1 až Alt+3 přepíná pracovní režimy.
4. V záložce **Export** uložte odstavce a tabulky jako DOCX, buňky jako XLSX, prostý text jako TXT nebo souřadnice, alternativy a kontrolní důvody jako JSON. Export celého dokumentu vyžaduje rozpoznání všech stran.

## Rozpoznání a jeho meze

PDF se vykresluje přes PDFium a oba motory čtou shodné pixely. Tím lze ověřovat i soubory se zastaralou skrytou textovou vrstvou. Aplikace respektuje orientaci fotografie v EXIF. Při sklonu nebo natočení na bok porovná rozpoznání původní a narovnané stránky. Rozhodnutí využívá množství přečteného textu, skóre OCR a orientaci řádků. Souřadnice vrací do zobrazené předlohy. Jde o rozhodovací heuristiku, přesnost změny se ověřuje proti referenci.

Jednoduché uzavřené mřížky mají skutečné řádky, sloupce a prázdné buňky. Členění sloupců a spojení řádků do odstavců je geometrické. Tabulky bez linek, sloučené buňky, perspektiva fotky, ozdobné písmo, razítka a podpisy vyžadují vizuální kontrolu. Zachované obrazové oblasti a jejich souřadnice pomáhají najít části bez přepisu. Vstup může mít až 64 MiB a 200 stran. Velké obrazy se zmenší pro zpracování. U složitějšího rozložení slouží dvojice zdroj/výstup ke kontrole ještě před exportem.

Při kontrole znaménka se zobrazí výřez zdroje, i když obě čtení vrátí stejnou pomlčku. V XLSX mohou jednoznačně číselné buňky obsahovat čísla. Identifikátory s počátečními nulami a text začínající rovnítkem zůstanou textem. U sporného zápisu obsahuje buňka poznámku s přepisem.

**99,9 % je cíl pro měření na vymezeném korpusu.** Počet shod mezi čtečkami lze ověřit okamžitě. Skutečnou chybovost odhalí až porovnání s nezávislou referencí. Zvlášť měříme znaky v pořadí čtení, celá citlivá pole, správné buňky, pokrytí a chyby v řádcích označených jako shodné. [Vývojová sada a metriky](docs/MERENI.md) · [Skutečný historický tisk](docs/REALNY_VZOREK.md) · [Nezávislá sada od Dot](docs/DOT_QA.md)

## Jádro pro jiný projekt

Pro vývoj použijte 64bitový CPython 3.12 a virtuální prostředí. První příprava závislostí a modelů potřebuje síť. Následující příkazy spusťte z kořene repozitáře.

```sh
python -m pip install -e .
python scripts/fetch_models.py
python -m ocrstudio
python -m ocrstudio --convert vstup.pdf -o vystup.docx
```

```python
from pathlib import Path
from ocrstudio.documents import Source
from ocrstudio.recognition import recognize_image
from ocrstudio.layout import analyze_page
from ocrstudio.exports import export_document

source = Source(Path("vstup.pdf").read_bytes())
pages = []
for i in range(len(source.pages)):
    image = source.render(i)
    pages.append(analyze_page(image, recognize_image(image, languages="ces+eng")))
Path("kontrola.json").write_bytes(export_document(pages, "json"))
```

Modely se hledají v `ocrstudio/models/`. Pro sdílenou instalaci nastavte `OCRSTUDIO_MODELS` na adresář připravený příkazem `python scripts/fetch_models.py --dest CESTA`. Hash každého modelu je připnutý ve skriptu.

## Ověření a vývojová paměť

```sh
python -m unittest discover -s tests -v
python -m ocrstudio --self-test
python -m ocrstudio.benchmark --require-dual --output vlastni-mereni.json
python -m ocrstudio.benchmark --require-dual --corpus benchmarks/external/corpus.json
```

`ocrstudio/` obsahuje zpracování vstupu, OCR, analýzu rozložení, kontextové kontroly, exporty a spouštěč. Rozhraní je v `ocrstudio/static/`. Paměť obsahuje plán dalších etap, ověřené slepé uličky a poznatky z PDF-boy a PicsVieweru. [Paměť projektu](docs/PAMET.md) · [Rešerše](docs/RESERSE.md) · [Vývojový deník](.std/digest.md)
