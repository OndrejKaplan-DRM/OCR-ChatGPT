# OCR Studio

Lokální čtečka českých a anglických dokumentů pro kontrolu přepisu podle předlohy. Vlevo vidíte stránku, vpravo text a buňky v odpovídajících pozicích. Kliknutím na řádek zobrazíte obě nezávislá čtení, jejich délku a důvod případné kontroly.

![Porovnání českého dodacího listu s výsledkem OCR](docs/pracoviste.png)

## Spuštění

Stáhněte [Windows x64](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/releases/download/v0.3.0/OCR-Studio-Windows-x64.zip) nebo [Linux x64](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/releases/download/v0.3.0/OCR-Studio-Linux-x64.tar.gz). Celý archiv rozbalte. Ve Windows spusťte **OCR-Studio.exe**, na Linuxu **OCR-Studio**. Aplikace má vlastní okno a obsahuje potřebné modely. Rozpracovaný dokument uložte pomocí **Ctrl+S** do soukromé složky. Projekt obsahuje předlohu a původní přepisy včetně opravených údajů. Je nešifrovaný. [Spuštění a kontrola součtu](docs/PORTABLE.md) · [Kritická revize, snímky a naměřené výsledky](docs/REVIZE-0.3.md)

1. **Otevřít** přijímá PDF, JPG, PNG, TIFF, BMP, WebP, DOCX, XLSX a uložený projekt `.ocrstudio`. Ikona složky otevře průzkumník. Text Wordu a Excelu se načte přímo ve zjednodušeném náhledu.
2. **Rozpoznat** spustí Tesseract a RapidOCR. Karta **Průběh OCR** ukazuje aktuální fázi a záznam přijatých oblastí, slov a znaků. Podrobnost lze změnit i při přehrávání. Nastavení umožňuje změnit jazyk Tesseractu, vypnout nezávislé čtení nebo narovnávání.
3. **Kontrola** nabízí výřez zdroje, počty znaků, návrhy, ruční schválení a návrat k originálu. Dvojklik otevře úpravu řádku, pravé tlačítko nabídne akce podle místa. Ctrl+H vyhledává a nahrazuje výskyty na všech zpracovaných stranách. Červeně jsou zvýrazněné zvlášť rizikové údaje, žlutě ostatní nejistoty a zeleně shoda nebo schválení.
4. **Tabulky** zobrazí buňku vedle její předlohy. Šipky procházejí mřížku, dvojklik nebo F2 zpřístupní přepis. Lze doplnit i prázdné místo, porovnat nová čtení výřezu a uložit tabulku do XLSX. Dlouhé listy z Excelu se při exportu opět spojí.
5. **Úpravy PDF** spojí více dokumentů. Přes **Vložit** lze vybrat soubory i rozsahy stran. Přetažením miniatury změníte pořadí. Strany lze otočit, vyřadit, opatřit komentářem dvojklikem a zvýraznit tahem. **Uložit PDF** zachová původní stránky s úpravami sestavy. K přepisu sestaveného dokumentu slouží **Otevřít sestavu v OCR**.
6. **Export** doporučí Word nebo Excel podle délky textu a tabulek. Nabízí DOCX, XLSX, TXT, JSON i vlastní XLSX pro každou tabulku. Opravený text se ukládá právě tady. Samostatnou tabulku lze uložit ještě před dokončením celého dokumentu.

Pokud obě čtení celý řádek vynechala, zvolte **Porovnání → Doplnit řádek**, vyberte výřez tažením a určete místo pro vložení. U existujícího řádku stačí **Znovu přečíst**. Návrh můžete před schválením změnit. Ctrl+Z vrací poslední změnu přepisu, Ctrl+Y ji obnoví.

![Kontrola tabulky s výřezem předlohy](docs/tabulky.png)

## Rozpoznání a jeho meze

PDF se vykresluje přes PDFium a oba motory čtou shodné pixely. Tím lze ověřovat i soubory se zastaralou skrytou textovou vrstvou. Aplikace respektuje orientaci fotografie v EXIF. Při sklonu nebo natočení na bok porovná rozpoznání původní a narovnané stránky. Rozhodnutí využívá množství přečteného textu, skóre OCR a orientaci řádků. Souřadnice vrací do zobrazené předlohy. Jde o rozhodovací heuristiku, přesnost změny se ověřuje proti referenci.

Jednoduché uzavřené mřížky mají skutečné řádky, sloupce a prázdné buňky. Členění sloupců a spojení řádků do odstavců je geometrické. U některých tabulek bez linek lze odhadnout buňky z opakujících se sloupců a číselných řádků. Při proměnlivém sklonu se zkouší nové čtení jednotlivých výřezů, původní přepis zůstává k porovnání. Odhadnuté tabulky, sloučené buňky, perspektiva fotky, ozdobné písmo, razítka a podpisy vyžadují vizuální kontrolu. Zachované obrazové oblasti a jejich souřadnice pomáhají najít části bez přepisu. Vstup může mít až 64 MiB a 200 stran. Velké obrazy se zmenší pro zpracování. U složitějšího rozložení slouží dvojice zdroj/výstup ke kontrole ještě před exportem.

Při kontrole znaménka se zobrazí výřez zdroje, i když obě čtení vrátí stejnou pomlčku. V XLSX mohou jednoznačně číselné buňky obsahovat čísla. Identifikátory s počátečními nulami a text začínající rovnítkem zůstanou textem. U sporného zápisu obsahuje buňka poznámku s přepisem.

**99,9 % je cíl pro měření na vymezeném korpusu.** Počet shod mezi čtečkami lze ověřit okamžitě. Skutečnou chybovost odhalí až porovnání s nezávislou referencí. Zvlášť měříme znaky v pořadí čtení, celá citlivá pole, správné buňky, pokrytí a chyby v řádcích označených jako shodné. [Vývojová sada a metriky](docs/MERENI.md) · [Skutečný historický tisk](docs/REALNY_VZOREK.md) · [Nezávislá sada od Dot](docs/DOT_QA.md)

## Jádro pro jiný projekt

Pro vývoj použijte 64bitový CPython 3.12 a virtuální prostředí. První příprava závislostí a modelů potřebuje síť. Následující příkazy spusťte z kořene repozitáře.

```sh
python -m pip install -e ".[desktop]"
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

Samotné jádro lze nainstalovat příkazem `python -m pip install -e .`. U vstupů DOCX a XLSX zpřístupňuje `source.native` přímo seznam stránek s textem a geometrií.

Modely se hledají v `ocrstudio/models/`. Pro sdílenou instalaci nastavte `OCRSTUDIO_MODELS` na adresář připravený příkazem `python scripts/fetch_models.py --dest CESTA`. Hash každého modelu je připnutý ve skriptu.

## Ověření a vývojová paměť

```sh
python -m unittest discover -s tests -v
python -m ocrstudio --self-test
python -m ocrstudio --desktop-test
python -m ocrstudio.benchmark --require-dual --output vlastni-mereni.json
python -m ocrstudio.benchmark --require-dual --corpus benchmarks/external/corpus.json
python scripts/check_table_rotations.py
```

`ocrstudio/` obsahuje zpracování vstupu, OCR, analýzu rozložení, kontextové kontroly, exporty a spouštěč. Rozhraní je v `ocrstudio/static/`. Paměť obsahuje plán dalších etap, ověřené slepé uličky a poznatky z PDF-boy a PicsVieweru. [Paměť projektu](docs/PAMET.md) · [Rešerše](docs/RESERSE.md) · [Vývojový deník](.std/digest.md)
