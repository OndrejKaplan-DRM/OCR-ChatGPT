# Kontrola na skutečném tisku

Pět řádků titulního listu *Pride and Prejudice* z roku 1894 prověřuje ozdobné písmo, drobnou interpunkci a různou výšku znaků. Podkladem je obraz z digitalizace knihy. Výřez i přepis jsou v repozitáři a benchmark běží bez přístupu k síti.

![Výřez titulního listu, pět řádků od PRIDE. po Jane Austen,](../benchmarks/external/austen-title.png)

| Údaj | Hodnota |
|---|---|
| Kniha | Jane Austen, *Pride and Prejudice*, George Allen, Londýn, 1894. Ilustrace Hugh Thomson. |
| Digitalizace | Project Gutenberg č. 1342, Chuck Greif a tým Online Distributed Proofreading z obrazů Internet Archive. Katalog uvádí „Public domain in the USA“. |
| Rozsah | Horní část zdroje 578 × 1200 px, výřez `(0, 0, 578, 447)` v souřadnicích Pillow. Původní měřítko, bez doostření či překreslení. |
| SHA-256 zdrojového PNG | `9bbda1886422aa2bf96ce32d3f18921e47e266e24d38053fde93e24f20d31b84` |
| SHA-256 uloženého výřezu | `adb6ec57dc2bb8464024bf96f19bbbda4ab985a0b8f90bd50769edbbc97b5b35` |

[Katalog a práva](https://www.gutenberg.org/ebooks/1342) · [Zdrojové PNG](https://www.gutenberg.org/files/1342/1342-h/images/front.png) · [Vydání s tiráží](https://www.gutenberg.org/files/1342/1342-h/1342-h.htm)

Referenční text a obdélníky byly připraveny podle obrazu před spuštěním OCR. Druhé oddělené vizuální čtení bez výstupu motorů i bez prvního přepisu potvrdilo všech pět řádků včetně tečky za PRIDE a čárky za Austen. Obě čtení provedli agenti. Tři drobné tahy pod jménem autorky nepředstavují čitelný šestý řádek. [Přepis a souřadnice](../benchmarks/external/corpus.json)

```sh
python -m ocrstudio.benchmark --require-dual --corpus benchmarks/external/corpus.json --output benchmarks/external/baseline.json
```

Běh s Tesseractem a RapidOCR dal **9 editačních operací na 36 referenčních znacích (CER 25,0 %)**. Metrika spojuje řádky jednou mezerou. Výsledek obsahoval čtyři řádky, samostatné „by“ vypadlo. Oba motory se shodly na „PRIDE“ a oba vynechaly tečku. Porovnání délek s ručním přepisem tuto společnou chybu odhalí až v testu. V běžném provozu zůstává význam sporné tečky na člověku kontrolujícím originál. [Výstup a verze knihoven](../benchmarks/external/baseline.json)

Vzorek má jeden dokument, jediný styl písma a žádný český text ani tabulky. Zveřejňujeme jej jako oddělený regresní případ pro ozdobný tisk. Ke stanovení přesnosti na Ondřejových fakturách, formulářích a fotografiích je potřeba reprezentativní ověřovací sada.
