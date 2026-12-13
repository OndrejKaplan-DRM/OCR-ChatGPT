# Změny OCR Studia

## 0.3.0 · 13. prosince 2026

- Ctrl+S uloží nešifrovaný projekt se zdrojem, přepisem a upravenou sestavou PDF. Rozpracované opravy zůstanou ke kontrole. Přepis má historii Ctrl+Z a Ctrl+Y.
- Nová karta Tabulky s výřezem předlohy, procházením nejistot, doplněním prázdných polí a exportem do Excelu.
- Opakované čtení vybrané oblasti bez přepsání originálu. Do pořadí textu lze vložit vynechaný řádek.
- Oprava opakovaných částek ve sloučených buňkách Wordu, zachování rozsahů a dlouhých listů Excelu, zalomených kódů a tabulátorů. Rozpoznání více oddělených tabulek bez linek.
- Tisk XLSX drží sloupce jednoho řádku na stejné straně. Dlouhé tabulky se dělí na výšku.
- [Kritická revize, zdroje a výsledky testů](docs/REVIZE-0.3.md)

## 0.2.0 · 13. prosince 2026

- Samostatná aplikace Qt, vlastní dialogy souborů a kontrola uloženého dokumentu po přenosu.
- Průběh OCR s přehráváním oblastí, slov a znaků. Lokální narovnání, návrhy oprav, schvalování, vrácení a Ctrl+H.
- Sestavení PDF, změna pořadí a rotace, vkládání, vyřazení, komentáře a zvýrazňovač.
- Náhled DOCX/XLSX, barevné exporty, odhad rozestupů a samostatné tabulky. Odhad pravidelné tabulky bez linek.
- [Kritická revize a výsledky testů](docs/REVIZE-0.2.md)

## 0.1.0 · 10. prosince 2026

První přenosné vydání s dvojím čtením přes Tesseract a RapidOCR, porovnáním předlohy, kontrolou znamének a exportem.
