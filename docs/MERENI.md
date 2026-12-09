# Měření přesnosti OCR Studio

Do referenční sady patří šest pevných PNG. Obsahují 44 anotovaných textových oblastí, 12 citlivých polí a jednu tabulku o 12 buňkách. Prázdná stránka slouží ke kontrole vymyšleného textu. Sada vznikla jako regrese pro vývoj, včetně ověření opravy pořadí sloupců. Pro soukromé faktury, mobilní fotografie nebo časopisy zatím chybí dostatečně rozsáhlá nezávislá zkouška.

## Výsledky 9. prosince 2026

| Vstup | Úpravy / referenční znaky | Přesné řádky | Přesná citlivá pole | Řádky ke kontrole |
|---|---:|---:|---:|---:|
| Český dopis | 0 / 161 | 5 / 5 | — | 1 |
| Formulář s identifikátory a částkami | 3 / 127 | 9 / 11 | 3 / 5 | 2 |
| Mřížka včetně prázdné buňky | 0 / 66 | 12 / 12 | 5 / 5 | 0 |
| Článek ve dvou sloupcích | 0 / 183 | 9 / 9 | — | 1 |
| Šikmý zašuměný protokol | 4 / 123 | 5 / 7 | 1 / 2 | 2 |
| Prázdný list | 0 / 0 | 0 / 0 | — | 0 |
| **Celkem** | **7 / 660** | **40 / 44** | **9 / 12** | **6** |

**Celková CER je 1,061 %, tedy 98,939 % při vyjádření jako 1 − CER.** Oba motory skutečně běžely na všech šesti obrázcích. Pro tabulku se správně určily čtyři řádky a tři sloupce a všech 12 buněk se shodovalo. Na ostatních pěti stranách nevznikla žádná falešná tabulka.

Šest ze 44 výstupních řádků žádalo kontrolu. Ve zbývajících oblastech se shodou bylo 0 úprav na 501 referenčních znacích. Tyto oblasti pokryly 501 z 621 anotovaných znaků (80,68 %). Předlohu `IO1-0O8` obě metody přečetly jako `I01-008`. Kontextová kontrola zaměnitelných znaků ji poslala člověku. Ve formuláři se dále změnilo typografické minus na spojovník, na šikmé stránce znak stupně na hvězdičku. V konečných přepisech zůstávají všechny tři hodnoty chybné.

Výpočet proběhl na Linuxu x86-64, Python 3.12.14, Tesseract 5.5.4 (tesserocr 2.13.0) a RapidOCR 1.4.4 s ONNX Runtime 1.32.0. Zapnuté byly `ces+eng`, latinkový model druhého motoru a porovnání kandidáta pro narovnání. Na šikmém listu kontrola ponechala původní snímek (výsledná korekce 0°).

[Podrobný výstup včetně jednotlivých rozdílů](../benchmarks/baseline.json) · [Přepis, pořadí a obdélníky reference](../benchmarks/corpus.json) · [Původní obrázky](../benchmarks/images/)

## Samostatná zkouška skutečného skenu

Výřez ozdobně sázené titulní strany z roku 1894 má pět ručně zkontrolovaných řádků a 36 znaků v přepisu stránky. Změřili jsme **9 / 36 úprav (CER 25,0 %)**. Tři ze čtyř vydaných řádků dostaly upozornění. Jediná oblast označená shodou obsahovala jednu chybu na šesti referenčních znacích. Pokrytí shodou bylo 6 / 32 anotovaných znaků. Jeden historický výřez ukazuje společnou chybu motorů, jeho výsledek se nevztahuje na celou knihu ani na dnešní kancelářské skeny. [Původ skenu, licence a reference](REALNY_VZOREK.md) · [Naměřený výstup](../benchmarks/external/baseline.json)

## Co znamenají jmenovatele

- **CER stránky** je Levenshteinova vzdálenost výstupu v pořadí čtení od reference. Měří záměny, vložení a výpadky po normalizaci Unicode NFC. Počítáme kódové body. Velikost písmen, čísla a interpunkce zůstávají významné. Po sobě jdoucí bílé znaky a zlomy řádků zastupuje jedna mezera. Součet úprav všech stran se dělí součtem délek neprázdných referencí. Případná písmena na prázdné stránce zvyšují čitatel. Míru prázdné stránky samotné nelze určit.
- **Přesný řádek** vyžaduje současně správnou oblast i celý přepis, včetně vnitřních mezer. Každý referenční obdélník se spáruje nejvýše s jedním výstupem sestupně podle průniku děleného sjednocením (IoU ≥ 0,30). Kotvy ve dvou samostatných sloupcích a buňky mají vlastní obdélníky. Spojené sloupce se projeví v počtu přesných řádků, špatné pořadí i v CER stránky.
- **Přesné pole** vyžaduje správný obsah na správném místě. Skórování používá slova, pokud svým spojením vytvoří skutečný výstup OCR, jinak bere celý příslušný výstupní řádek. Střed každého takového úseku se přiřadí do vyznačené oblasti a její obsah se porovná s referencí. Chybějící pole je chybné. Tabulku párujeme podle IoU a obsah testujeme na správném indexu řádku i sloupce včetně prázdných buněk.
- **CER v oblastech se shodou** používá pouze referenční oblasti, pro které existuje výstup a všechny jejich přiřazené úseky nesou stav `agree`. Úpravy uvnitř těchto oblastí plus délky nadbytečných úseků se stavem `agree` mimo reference dělíme počtem referenčních znaků v těchto oblastech. **Pokrytí shodou** tyto znaky dělí počtem znaků ve všech anotovaných oblastech. Tento jmenovatel neobsahuje pomocné mezery mezi oblastmi, které používá přepis celé stránky. Vynechaná oblast snižuje pokrytí i skóre celé stránky.

## Opakování

Z kořene repozitáře po instalaci podle README ověř dostupnost modelů a spusť obě OCR metody na referenčních pixelech.

```sh
python scripts/fetch_models.py --check
python -m ocrstudio.benchmark --require-dual --output benchmarks/baseline.json
python -m ocrstudio.benchmark --require-dual --corpus benchmarks/external/corpus.json --output benchmarks/external/baseline.json
python -m unittest discover -s tests -p test_benchmark.py -v
```

Volba `--max-cer 0.001` vrátí nenulový kód, když součet úprav přesáhne 0,1 % referenčních znaků. `--primary-only` umožní vypnout RapidOCR, `--no-deskew` pokus o narovnání. Pro jiný korpus slouží `--corpus cesta/k/corpus.json`. Výstupní JSON obsahuje přepisy i nalezené hodnoty, měření soukromých dokumentů proto ukládej lokálně mimo veřejný repozitář.

Referenční PNG i štítky jsou verzované. Pro opakování stačí obrázky z repozitáře. Původní generátor používá Pillow, písma DejaVu a u šikmé stránky pevné semínko šumu. Hash manifestu spolu s obrázky, nastavení, knihovny a motory skutečně použité na každé stránce zaznamenává výstup. [Generátor](../benchmarks/generate.py) · [Vyhodnocení](../ocrstudio/benchmark.py)

## Ověření cíle 99,9 %

Samostatná stránka s přesným přepisem dává vývojový signál. Pro stanovení provozní přesnosti je nutné předem zamknout větší ručně zkontrolovanou sadu se skutečnými vstupy, počátečními nulami, částkami, různými písmy, sloupci a fotografickými vadami. Celý dokument a jeho opakované skeny patří do stejné části dat. Po ladění se vyhodnotí dosud nepoužité dokumenty a uvedou se jmenovatele a intervaly nejistoty po dokumentech, odděleně podle typu vstupu. Vedle CER sledujeme správně umístěné hodnoty, chyby s označením shody i počet řádků, které člověk musí přečíst.
