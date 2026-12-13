# Paměť projektu OCR Studio

## Účel a rozsah

Ondřej potřebuje otevřít fotku nebo PDF, srovnat přepis s předlohou a bezpečně převzít čísla, český text a tabulky. Při kontrole musí vidět, které místo ve zdroji odpovídá zvolenému místu ve výstupu. Text patří k místu na stránce, buňka k řádku i sloupci. Čitelnost a možnost kontroly mají přednost před napodobováním všech písem.

OCR Studio od 0.2.0 běží v samostatném okně Qt. Pro automatické testy zůstává režim `--no-browser`. [Kritická revize a postup ověření](REVIZE-0.2.md) Jádro má rozhraní pro další Python projekty. Podle konvence PicsVieweru je první cílová distribuce složka pro Windows x64, kterou lze přenést i s připravenými modely. Data uživatele a jejich přepisy zůstávají mimo vývojový deník. Repo při převzetí nemělo první commit. Vlastní zdrojový kód nemá zvolenou otevřenou licenci.

## Co ověřit při další sešně

Před změnou otevři [výtah deníku](../.std/digest.md) a [ověřené lekce](../.std/lessons.md). README obsahuje adresářovou mapu, spuštění a příkazy k ověření. Před závěrem porovnej výsledky se stejnou sadou, verzí motoru, modelem, jazykem a nastavením. Do deníku zaznamenej chybu, důkaz a podmínku, při které má smysl pokus opakovat. Deník ukládá výsledky měření bez přepisů soukromých dokumentů.

## Rozhodnutí pro verzi 0.3.0

- [Revize, zdroje a kontrolní vstupy](REVIZE-0.3.md) obsahuje porovnání s předchozím vydáním. Každý další import a export zkoušejte i přes uložení projektu. Rozlišujte fyzickou stranu náhledu od logického listu Excelu.
- Formát `ocrstudio-1` ukládá jeden aktivní dokument, u Office jeho náhled s přesnými přepisy. Obsahuje i původní hodnoty. Uložení označíme za dokončené až po potvrzení zápisu z Qt. Rozpracované opravy zůstávají ke kontrole. Výběrové čtení je bez zápisu.
- Geometrii nového řádku ukládáme v souřadnicích zdroje i narovnaného výstupu. Doplnění buňky je vratná změna stejně jako oprava původního textu. Při posuzování shody nadále hlídat vynechané oblasti a společné chyby motorů.
- V dalších testech upřednostnit chybějící okraj řádku, dvě tabulky vedle sebe, přeházené sloupce a fotografie se zakřivením. Předlohy od Dot a vlastní projekty držet mimo git.

## Rozhodnutí pro verzi 0.2.0

- Editor pracuje s revizí dokumentu. Schválení je samostatný úkon, hromadná náhrada ponechá řádky ke kontrole. V `original` je první přepis, v `suggestion` návrh. Po úpravě se musí obnovit také vazby odstavců a buněk. Opakované OCR nahradí ruční opravy až po potvrzení.
- Na časové ose rozlišujeme hlášenou fázi a přehrávání. Rámečky znaků pocházejí z Tesseractu, RapidOCR poskytuje oblasti. Ukládají se časy zpracování v aplikaci. Při otočení převáděj souřadnice slov **i znaků** právě jednou.
- PDF skládáme z původních stránek podle seznamu s identifikátory a úhly. Poznámky se zadávají vůči zobrazenému výřezu. Při exportu respektuj původní CropBox a Rotate. Úpravy přepisu a poznámky v PDF mají odlišné výstupy.
- Vstup Office je zjednodušený, přesnou vizuální předlohu obstará PDF z původního programu. Do rozpoznaného textu se nepřenášejí aktivní vzorce. Důležité zůstává rozlišit geometrii a hodnotu každé buňky.

## Co je v projektu ověřené

- Jádro, porovnání kandidátů, exporty, obsluha PDF a lokální aplikace mají automatické testy v `tests/`. Postup spuštění z připravené složky a podmínky sestavení uvádí [přenosná distribuce](PORTABLE.md).
- V šesti syntetických scénářích daly dva motory 7 změn na 660 znaků (CER 1,06 %). Přesně odpovídalo 40 ze 44 řádků, 9 ze 12 celých údajů a 12 ze 12 buněk jediné tabulky. Po změně motoru nebo rozvržení znovu spusť měření a porovnej souhrn i jednotlivé rozdíly. [Metoda, výsledky a limity](MERENI.md) [Korpus](../benchmarks/corpus.json) · [Výsledky syntetických scénářů](../benchmarks/baseline.json)
- Na výřezu skutečného ozdobného tisku z roku 1894 odpovídalo devět editačních operací 36 referenčním znakům (CER 25,0 %). Jediný řádek, na němž se oba motory shodly, přišel o tečku. Toto je konkrétní důvod ponechat přístup k originálu i u shodných výsledků. [Výřez, původ a výsledky](REALNY_VZOREK.md)
- Dot ověřila nezávislou sadu pro skeny a tabulky. Případy 01 a 06 reprodukují záměnu znaménka i v čistém tisku. Při kontrole se vybírá přesná hodnota s výřezem předlohy. Excel dostává samostatnou číselnou interpretaci s poznámkou, v JSON zůstává původní čtení. PDFium v případu 10 přečetlo viditelné pixely shodně i po odstranění starého skrytého textu. [Postup a výsledky](DOT_QA.md)
- Pro skutečné uživatelovy dokumenty zatím chybí nezávislá ručně označená sada. Z dosažených výsledků nelze potvrdit cíl 99,9 %.

## Případy a přejímka

| Případ | Jak se pozná chyba | Co měřit |
|---|---|---|
| Český dopis se zalomenými řádky | Vypadla čárka, háček nebo se dva odstavce slepily | Znaková chybovost, odstavce a počet znaků po řádcích při stejné normalizaci |
| Faktura s číslem účtu, datem a částkou | Tichá záměna 0/O, 1/l, mezery, čárky nebo počáteční nuly | Přesná shoda celých polí, počet chyb bez upozornění a zátěž kontroly |
| Tabulka s prázdnou buňkou nebo hlavičkou přes dva sloupce | Text je přečten správně, ale částka patří jiné položce | Tvar tabulky, souřadnice a obsah každé buňky, pravé a falešné nálezy |
| Článek se dvěma sloupci nebo text rozdělený linkou | Druhý sloupec vpadl do prvního nebo linka vytvořila falešnou tabulku | Pořadí bloků, falešné tabulky a úplnost každého sloupce |
| Fotka listu zešikma, s okrajem mimo záběr | Narovnání ořízlo text nebo zhoršilo přepis | Původní a upravená varianta na stejném přepisu, přesnost polohy zpět na snímku |
| Sken zabudovaný do mobilního PDF | Podkladový text vypadá plynule, ale čísla nesouhlasí s pixely | Zvlášť původ textu, nezávislé čtení obrázku a reference skutečných čísel |
| Razítko, podpis nebo prázdná stránka | Vznikl vymyšlený text nebo zmizel viditelný prvek | Oblast na obrázku, prázdný přepis, hlášení nejistoty |
| Rozbitý soubor, chybějící jazyk nebo vypnutý motor | Stránka vypadá jako ověřená přes neúplné zpracování | Viditelná příčina, seznam motorů skutečně použitých pro danou stránku |

U počtu znaků je důležitý způsob zarovnání řádků a zacházení s mezerami, dělicími znaménky na koncích řádků a kombinující diakritikou Unicode. Dvě stejně dlouhá slova mohou obsahovat různá čísla. Pro test přesnosti nejdřív uzamknout podobu ručního přepisu, pravidla normalizace a členění podle dokumentů. Proti ruční referenci vykazovat součet Levenshteinových vzdáleností dělený počtem referenčních znaků (CER), přesnou shodu důležitých polí, podíl stran vyžadujících kontrolu a chyby, které prošly bez upozornění.

## Plán podle výsledků

1. **S1, první kontrolní pracoviště.** Otevření souboru → rozpoznání → výběr nejistého řádku → ověření na zdroji → export. Zvlášť ověřit použitelnost balíčku na Windows bez vývojářského prostředí.
2. **S2, reprodukovatelná přesnost.** Získat reprezentativní sadu nenarušenou laděním, ručně ji přepsat včetně dvojí kontroly čísel. Držet strany stejného dokumentu pohromadě při dělení na ladicí a ověřovací sady. Měřit každý typ podkladu, včetně selhání a časů. O publikačním cíli 99,9 % rozhodnout až podle této sady a intervalu nejistoty se vzorkováním po dokumentech.
3. **Další rozšíření.** Na základě konkrétních selhání vybrat ruční opravu geometrie, dvě tabulky vedle sebe, složitější členění odstavců či obrázkové oblasti. Před převzetím dalšího motoru změřit přírůstek v zachycených chybách a čas na běžném CPU. Pro Word/Excel sledovat i výsledek po znovuotevření souboru a zachování obsahu a polohy buněk.

## Poznatky z dalších repozitářů

Při průzkumu měl účet 15 repozitářů. Přímé předchůdce tvoří PicsViewer, PicsViewer-GPT, PDF-boy, Screenshoter a STANDARDS. Při původním průzkumu bylo souběžné repo OCR prázdné. Později Dot dodala samostatné srovnání s [OCR-boy 0.2.1](https://github.com/OndrejKaplan-DRM/OCR/tree/1ca7e79). U zbývajících šlo podle popisu a struktury o hry, experimenty a knihovny pro 3D. V tomto repu jsou shrnuté pouze postupy související s OCR a nástroji pro Windows.

- PicsViewer používá přenositelnou složku pro Windows, vedlejší zobrazení, strom souborů, rychlý náhled a ovládání klávesnicí. PDF-boy po zkoušce s Ondřejem vrátil viditelný Export a zvýraznění aktivní záložky. Kontrolní úkol pro rozhraní zní „otevři sken, najdi sporné číslo, exportuj výsledek“. [PicsViewer](https://github.com/OndrejKaplan-DRM/PicsViewer/blob/d449d11285e4b6154d7ded4773456036a63a2bff/README.md) · [PDF-boy a zpětná vazba](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/TODO.md)
- PDF-boy na 120 umělých případech uvádí průměr jeho znakové metriky 97,6 %, nejhorší výsledek 67,5 %, 12 tiše chybných čísel a dalších 14 vynechaných čísel. V 60 převodech seděl tvar 47 ze 48 tabulek, obsah 1 828 z 1 956 buněk. To jsou výsledky PDF-boy. Poskytují výchozí seznam testů pro nový nástroj. [Měření OCR](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/docs/OCR_MERENI.md) · [Měření převodu](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/docs/PREVOD_MERENI.md)
- V deníku PDF-boy kontrolní čtení s jiným rozvržením označilo 26 ze 27 falešných čísel na šesti reálných dokumentech. Změna nastavení jednoho motoru je užitečná k hledání neshod. Technicky nezávislý druhý motor vyžaduje jinou implementaci a model. Starý mobilní PDF přepis má dostat stejné kontroly jako ostatní kandidáti. PDF-boy vydává zdrojový kód pod AGPL v3. [Lekce projektu](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/.std/lessons.md) · [Licence](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/LICENSE)

## Audit a deník

Používáme STANDARDS 1.3.0, revizi `bda8b06cc5fed66594607cf243067b285778dcf8`. V `project.json` je zvolená etapa S1 pro prototyp určený k soukromému vyzkoušení. Repozitář STANDARDS se pro audit umístí vedle tohoto projektu. [Katalog a význam etap](https://github.com/OndrejKaplan-DRM/STANDARDS/blob/bda8b06cc5fed66594607cf243067b285778dcf8/SKILL.md)

```sh
python ../STANDARDS/scripts/std.py session start "Předmět práce" --repo .
python ../STANDARDS/scripts/std.py check .
python ../STANDARDS/scripts/std.py session end "Ověřený výsledek a zbývající práce" --repo .
```

Detailní report vznikne v `.std/out/report.html`. Základní kontrola standardů a měření OCR mají různé účely. Výsledek etapy S1 sám neurčuje přesnost rozpoznávání.
