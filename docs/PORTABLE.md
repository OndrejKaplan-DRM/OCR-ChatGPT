# Přenosné OCR Studio

Vydané archivy a součty SHA-256 najdete na [stránce vydání OCR Studia](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/releases).

Ve výstupech úspěšného běhu **Portable OCR Studio** vyberte archiv pro svůj systém. Ke každému je samostatný soubor se SHA-256. GitHub uchovává tyto výstupy 30 dní a jejich stažení vyžaduje přihlášení. [Běhy sestavení](https://github.com/OndrejKaplan-DRM/OCR-ChatGPT/actions/workflows/portable.yml)

- **Windows x64** · Rozbalte celý `OCR-Studio-Windows-x64.zip` do vlastní složky. Dvakrát klikněte na `OCR-Studio.exe`. Spustí se samostatná desktopová aplikace s vlastním oknem. Složku `_internal` přenášejte vždy spolu s programem. Archiv obsahuje Python, CPU knihovny, česká a anglická jazyková data, detektor a latinkový rozpoznávací model.
- **Linux x86-64** · Použijte `tar -xzf OCR-Studio-Linux-x64.tar.gz` a potom `./OCR-Studio/OCR-Studio`. Cílem je desktop Ubuntu 24.04 s glibc. Qt vyžaduje systémové knihovny grafického prostředí včetně EGL. U minimálních instalací ověřte dostupnost [balíčků použitých při sestavení](../.github/workflows/portable.yml). Přenos na jiné distribuce závisí na kompatibilitě glibc a systémových knihoven.
- **Práce s dokumentem** · Rozhraní v Qt WebEngine komunikuje s lokálním jádrem přes 127.0.0.1. Po spuštění zvolte **Otevřít**. Pomocí **Ctrl+S** uložíte aktivní dokument, opravy, schválení a sestavu PDF do souboru `.ocrstudio`. Otevřete jej tlačítkem **Otevřít**. U Wordu a Excelu se ukládá náhled s textem. Historie a časová osa jsou dostupné v aktuální relaci. PDF sestavu uložte samostatně přes **Úpravy PDF → Uložit PDF**. Diagnostické záznamy jsou ve složce `logs` vedle programu, pokud do ní lze zapisovat.
- **Soukromí** · Projekt je nešifrovaný a obsahuje i vyřazené stránky předlohy a původní hodnoty. Uložte jej do soukromé složky. Před sdílením výstupu zkontrolujte také poznámky v XLSX a údaje v JSON.
- **Vlastní ověření** · Ve Windows použijte v PowerShellu `(Start-Process .\OCR-Studio.exe -ArgumentList --self-test -Wait -PassThru).ExitCode`, na Linuxu `./OCR-Studio --self-test`. Zkouška načte ukázku jako PDF, použije oba OCR motory, vyžaduje český nadpis i nalezenou tabulku a vytvoří čtyři formáty exportu. Na dalším dvoustránkovém PDF prověří skrytou chybnou vrstvu a po znovuotevření XLSX kontroluje pozici, typ i obsah buněk s počátečními nulami, zápornou hodnotou, prázdným polem a textem připomínajícím vzorec. Zkouška s přepínačem `--desktop-test` otevře aplikaci mimo obrazovku a ověří uložení i načtení DOCX s tabulkou a projektu včetně potvrzení, že se soubor zapsal. Nulový návratový kód znamená úspěch.
- **Původ součástí** · Adresář `licenses` obsahuje původ modelů, jejich otisky a informace o knihovnách třetích stran. Přesné verze pro dané sestavení jsou v `licenses/versions.txt`.

## Vlastní sestavení

Na cílovém systému použijte 64bitový CPython 3.12 v čistém virtuálním prostředí. Na Windows je pro přibalení běhových knihoven potřebné Visual Studio Build Tools s x64 C++ Redistributable. Přístup k síti je potřeba při instalaci knihoven a prvním získání modelů. Sestavení provede ověření otisků a spustí zkoušku z nově rozbaleného archivu v jiné složce.

```sh
python -m pip install ".[desktop]" pyinstaller==6.22.3
python scripts/build_portable.py
```

Archiv i jeho kontrolní součet vzniknou v `dist/`. Při chybě sestavení workflow artefakt nezveřejní. Pro ověření staženého souboru porovnejte výstup příkazu s obsahem souboru `.sha256`.

```powershell
Get-FileHash .\OCR-Studio-Windows-x64.zip -Algorithm SHA256
```

```sh
sha256sum -c OCR-Studio-Linux-x64.tar.gz.sha256
```
