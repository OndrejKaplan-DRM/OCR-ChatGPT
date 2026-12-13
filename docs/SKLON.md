# Narovnání a orientace stránky

V syntetickém balíčku od Dot měla fotografie českého formuláře šedé klíny kolem bílé stránky. Prahování je zahrnulo do popředí, takže okraj snímku převážil nad sklonem písma. U anglického formuláře otočeného doprava uměl Tesseract přečíst svislé řádky, ale původní řazení podle souřadnic snímku zaměnilo jejich pořadí.

## Výsledek na stejných pixelech

| Vstup Dot | Přijatá korekce | Úpravy před opravou | Úpravy po opravě | Co zůstalo ke kontrole |
|---|---:|---:|---:|---|
| 01 · rovný český formulář | 0° | 6 / 96 | 6 / 96 | Diakritika, mínus a jednotka |
| 02 · český formulář ve ztrátovém JPG, sklon 8° | −8° | 74 / 96 | 4 / 96 | Dva ze čtyř řádků. ID `00123` přesně, `−0,05` přečteno jako `—0,05`. |
| 03 · anglický formulář otočený doprava | +90° | 40 / 60 | 1 / 60 | Titulek obsahuje záměnu Q/O. Pořadí tří řádků a ID jsou správné. |
| 04 · rovný anglický formulář | 0° | 1 / 60 | 1 / 60 | Stejná záměna Q/O v titulku |

Metrika Dot počítá Levenshteinovy úpravy po NFC včetně znaků nového řádku mezi oblastmi. Měření používá oba místní motory, nastavení `ces+eng` a CPU na Linuxu x86-64. Předchozí výsledek je z revize `ec49441`. Všechna čtyři měření používají soubory z archivu s ověřeným SHA-256 uvedeným v [metodice Dot](DOT_QA.md).

## Výběr orientace a geometrie

Náhled sleduje soustředění inkoustu do rovnoběžných pásem. U rozsáhlého popředí vyloučí velké souvislé plochy dotýkající se okraje. Hledá směr blízko vodorovné nebo svislé osy a ověří kandidáta OCR proti původní stránce. U svislé osy porovná oba možné směry a při slabém čtení vodorovné stránky může vyzkoušet také obrat o 180°. Na stránku připadají nejvýše dvě dodatečná čtení Tesseractu. Nezávislý RapidOCR běží na zvoleném obraze.

Drobný náklon musí zachovat počet neprázdných znaků a zlepšit průměr jistoty vážený délkou přepisu. Otočení o čtvrt otáčky může přijmout také kvalitativní remízu, pokud byla většina písmen původně ve svislých řádcích. U silně zkomoleného obráceného textu může zlepšení jistoty alespoň o 0,12 při výsledné jistotě alespoň 0,80 převážit zkrácení přepisu nejvýše o desetinu. Tato rozhodnutí používají skóre motoru. Skutečnou správnost měří až přepis reference.

Při přijaté korekci probíhá párování motorů, určení tabulek a pořadí řádků v narovnané soustavě. V JSON nesou `width`, `height` a `box` souřadnice originálu. `layout_width`, `layout_height` a `layout_box` popisují narovnaný výstup. Hranice `x_edges` a `y_edges` tabulek patří k výstupnímu rozložení, zatímco každá buňka má i vlastní obdélník ve zdroji. U úhlu mimo násobek 90° obsahuje zdrojový obdélník také malý okraj kolem šikmého textu. Při nulové korekci vystačí výsledek s jednou soustavou.

V případě 03 má zdroj 850 × 1400 px a opravená plocha 1400 × 850 px. Výstupní titulek leží v obdélníku `[87, 97, 492, 134]`. Jeho výřez v originálu leží v `[716, 87, 753, 492]`. Regresní test vytvoří jiné tři řádky, otočí je oběma směry a vedle správného textu a pořadí vyžaduje překryv IoU větší než 0,8 s referencí v obou soustavách.

```sh
python scripts/qa_dot.py OCR-ChatGPT_QA.zip --cases 01 02 03 04 --report dot-narovnani.json
python -m unittest discover -s tests -p test_recognition.py -v
```

Dřívější šestistránková syntetická sada i oddělený výřez historické knihy daly shodné měřicí JSON jako před touto opravou. [Výsledky obou sad](MERENI.md)

## Různý sklon na jedné stránce ve verzi 0.2.0

Dne 13. prosince 2026 jsme na Linuxu spustili `python scripts/check_local_skew.py` s češtinou a angličtinou, Tesserocr 2.13.0 a RapidOCR 1.4.4. Zkušební stránka má dva opačné sklony, třetí řádek se na pravé straně zakřiví a poslední zůstane rovný. Celá stránka si správně zachovala úhel 0°. RapidOCR změřil u prvních dvou oblastí −3,9° a +3,5°. U třetího řádku rozpoznal Tesseract původně „slová“, po lokálním narovnání „slova“. Návrh čeká na potvrzení.

První řádek se při pokusu rozpadl na dvě překrývající se části. Nyní se spojí jen při výrazném překryvu v obou osách, textové podobnosti, shodném čtení celé šikmé oblasti dvěma motory po narovnání a jednoznačném přiřazení. Výstup zůstává ke kontrole a ukazuje oba původní fragmenty. Sousední buňky bez překryvu zůstávají oddělené. Výsledek na tomto vstupu je 4/4 správně vymezených řádků, 3/4 přesných výchozích přepisů a 4/4 přesných návrhů.
