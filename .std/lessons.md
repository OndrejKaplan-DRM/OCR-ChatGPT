# Ověřené lekce

- Samotné znovunačtení dat nepotvrdí tisk. V Calc 26.8 i jednoduchá třísloupcová tabulka bez nastavení tisku rozdělila poslední sloupec na druhou stranu. Při exportu XLSX držet sloupce pohromadě a výšku tisku neomezovat. Ověřit krátký i dlouhý list přes PDF.
- Sloučenou buňku Wordu poznat podle totožnosti XML prvku. Stejná částka ve dvou samostatných buňkách musí zůstat dvakrát. Další kontrola vkládá sloučení přes obvyklý konec strany a porovnává adresy po otevření exportu. [Kontroly verze 0.3](../tests/test_workspace.py)
- Uložení projektu ověřit až po dokončení zápisu Qt, včetně načtení uloženého souboru. Vyřazené stránky v předloze zůstávají. Projekt uložený bez šifrování patří do soukromé složky.
- Text, který všechny motory vynechaly, nelze zkontrolovat ze seznamu neshod. Ověřit i výběr výřezu v předloze, ruční doplnění a vrácení změny. Vždy po změně ovládacích prvků testovat také výšku obou záhlaví. [Test rozhraní](../scripts/check_ui.py)

- [Falešná čísla u mobilních PDF] Kontrolovat celá pole i chybějící čísla. Na šesti dokumentech v PDF-boy označila druhá segmentace téhož motoru 26 z 27 falešných čísel. [Záznam a podmínky](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/.std/lessons.md)
- [Struktura tabulek] Měřit správnost adresy a obsahu buňky. V PDF-boy 47 z 48 tabulek mělo správný tvar, obsah seděl v 1 828 z 1 956 buněk. [Výsledky](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/docs/PREVOD_MERENI.md)
- [Dostupnost akcí] Ověřovat úkolem najít Export a otevřít předlohu. V PDF-boy uživatel po schválení snímku nedokázal najít funkce schované za ikonami. [Záznam z použití](https://github.com/OndrejKaplan-DRM/PDF-boy/blob/0f4f1153a736aa22cbd0bd9e910cc3610764b174/TODO.md)

- Dvě OCR čtení dokážou ve stejné částce zaměnit matematické mínus za typografickou pomlčku. Samotné porovnání délek změnu neodhalí. Chybný znak proto zůstane v přepisu, výřez umožní jeho ověření a poznámka v číselné buňce XLSX zachová původní čtení. [Dot QA](../docs/DOT_QA.md)
- Komprese při rasterizaci PDF dokáže kolem čáry přidat kratší souběžné fragmenty. Slučujeme jen ty, které už kompletní čára pokrývá. Tento rozdíl mezi PNG a JPEG v PDF ověřuje přenosný test po rozbalení.
- Přesun rámečků mezi zdrojem a narovnaným obrazem je rekurzivní až ke znakům. Ověřit i otočení o 90° na obě strany, jinak může celé slovo sedět a jednotlivé znaky ukazovat jinam.
- Nahrazení výskytu nedokládá schválení celého řádku. Při hromadné opravě zachovat původní čtení a možnost ruční kontroly dalších znaků. V PDF testovat skutečné vykreslení anotace na již otočené a oříznuté stránce.
- Při lokálním náklonu může Tesseract rozdělit jediný řádek na překrývající se zlomky. Při shodném druhém a narovnaném čtení zkontrolovat také počet výsledných řádků a zachovat původní důkazy. [Reprodukce](../scripts/check_local_skew.py)
