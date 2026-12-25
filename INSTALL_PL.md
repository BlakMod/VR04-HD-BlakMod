# Instrukcja instalacji — fpvOS · BlakMod Edition (BetaFPV VR04 HD)

> ⚠️ **Tylko dla BetaFPV VR04 HD (wersja zwykła, NIE Pro)!**
> Instalacja zapisuje system wyłącznie w **Bank 2** — oryginalny system BetaFPV w **Bank 1**, partycja `factory` oraz fabryczne bootloadery pozostają **w 100% nietknięte**.

📺 **Film prezentacyjny:** https://youtu.be/gDYycnnQeLA  
💬 **Opinie, testy i zgłoszenia błędów:** [GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues) lub komentarze pod filmem na YouTube!

---

## 1. Wymagania
- Gogle **BetaFPV VR04 HD** (zwykła wersja, AR9311 + AR8030 SDIO) z naładowaną baterią (min. 50%)
- Dobry kabel **USB-C z transmisją danych**
- Komputer z **Windows 10/11** (lub Linux/macOS) i zainstalowanym **Python 3** (`https://www.python.org/downloads/` — podczas instalacji zaznacz *"Add Python to PATH"*)
- Karta **microSD** w goglach (zalecana FAT32/exFAT do konfiguracji Analoga i zapisu DVR)

---

## 2. Jeśli gogle mają jeszcze fabryczny system BetaFPV (pierwsza instalacja)
Jeśli nigdy wcześniej nie wgrywałeś `fpvOS` na swoje VR04 HD:
1. Najpierw zainstaluj bazowy system **fpvOS** do Bank 2 za pomocą oficjalnego narzędzia **[fpvOS Flasher](https://gehee.github.io/fpvOS_flasher/)** w Chrome/Edge (fabryczny system BetaFPV zostaje bezpiecznie w Bank 1 — zawsze możesz wrócić przez `Tools → Switch to stock`).
2. **Ważne dla Digital HD:** `fpvOS` na VR04 HD korzysta z otwartego radia **Open8030**, więc dla czystego linku HD (szczególnie jeśli dron miał aktualizację BetaFPV `2.0.x`) wgraj również `fpvOS` na **P1 Air Unit w dronie** z tej samej strony `fpvOS Flasher` (tam też zostaje bezpieczny fabryczny Bank 1!).
3. Po pierwszym uruchomieniu `fpvOS` przejdź do **kroku 3** poniżej, aby wgrać **fpvOS · BlakMod Edition**.

---

## 3. Wgrywanie fpvOS · BlakMod Edition (`v1.0.0-beta2`)
### Najprościej — graficzny instalator Windows 1-klik (bez Pythona!)
1. Pobierz **`BlakMod_VR04_Installer.exe`** z zakładki **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)** (zawiera zweryfikowany obraz `beta2 .fwu`, poprawkę USB `32 KB` pod Windows `usbser.sys`, wykrywanie modelu VR04 HD vs Pro oraz konfigurację SD).
2. Włącz gogle w trybie `fpvOS`, podepnij kabel USB-C i kliknij **`ZAINSTALUJ fpvOS · BLAKMOD (Bank 2)`** (~50 s).
3. Kliknij **`Przygotuj kartę microSD (Config Analog)`** w tym samym oknie, aby automatycznie zapisać niskoopóźnieniowy config Analoga (`LOWEST DELAY`).

### Instalacja ręczna / CLI (Windows / Linux / macOS)
1. Pobierz z zakładki **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)**:
   - gotową paczkę **`BlakMod-VR04-HD-v1.0.0-beta2-Windows-Pack.zip`**, **ALBO**
   - sam obraz **`fpvos-vr04-hd-2026.11.beta2-blakmod.fwu`** + katalog `tools/`.
2. *(Opcjonalnie, zalecane)* Zweryfikuj sumę SHA256 pliku `.fwu` w PowerShell:
   ```powershell
   Get-FileHash fpvos-vr04-hd-2026.11.beta2-blakmod.fwu -Algorithm SHA256
   ```
   Prawidłowa suma z `SHA256SUMS.txt`:
   ```text
   220DD0BF6703D11C0071E16744E6DCD86E8EE3AD4AD09BC07B7D03436068E921
   ```
3. **Włącz gogle** i poczekaj aż pojawi się ekran `fpvOS` (tryb HD).
4. **Podłącz gogle kablem USB-C** do komputera (system wykryje port COM USB CDC oraz kartę sieciową `192.168.3.1`).
5. **Uruchom wgrywanie:**
   - **Ręcznie w terminalu (Windows / Linux / macOS):**
     ```bash
     pip install pyserial
     python client_win.py --board p1-gnd install fpvos-vr04-hd-2026.11.beta2-blakmod.fwu
     ```
6. **Nie odłączaj kabla podczas zapisu (~50 sekund).** Gogle same przejdą w tryb RAM, zweryfikują sumę kontrolną, zapiszą obraz do NAND Bank 2 i uruchomią się ponownie.
7. Gdy zobaczysz komunikat:
   ```json
   "installed": true,
   "boot_verified": true
   ```
   odczekaj 5 sekund i możesz bezpiecznie odpiąć kabel USB.

---

## 4. Zalecana konfiguracja karty SD (stabilny Analog 50 fps bez pasów)
Aby odbiornik 5.8 GHz Analog (PAL 50 fps) działał z **zerem zgubionych ramek**:
1. Na karcie microSD utwórz folder `fpvos` (jeśli jeszcze nie istnieje).
2. Skopiuj plik [`patches/analogascention.conf`](patches/analogascention.conf) na kartę jako:
   ```text
   <KARTA_SD>\fpvos\analogascention.conf
   ```
3. Kluczowe ustawienia dla 2-rdzeniowego AR9311 (już wpisane w tym pliku):
   - `display: 1` (**`LOWEST DELAY`** — rysowanie w locie, ~25–35 ms niższa latencja niż `TEAR-FREE`)
   - `noise_reduction: 0`
   - `field_display: 0`
   - `reception_log: 0`
   - *(Możesz dowolnie regulować w menu `Picture`: `Gamma`, `Brightness`, `Contrast`, `Saturation` pod swoją kamerę. Jeśli masz kamerę z obsługą **NTSC 60 Hz**, sprawdź ją — najlepiej zgrywa się z ekranem 60 Hz w VR04 HD.)*

---

## 5. Jak korzystać z nowych funkcji

### Przełączanie trybu HD ↔ Analog (bez komputera!)
- **Skrót fizyczny (działa zawsze):** przytrzymaj przycisk **`BACK` przez ~2,5 sekundy** — gogle przełączą się między Digital HD (`fpvOS`) a Analogiem (`AnalogAscention`).
- **Z menu HD:** `AIR UNIT → RADIO → Receiver: HD → ANALOG`
- **Z menu Analog:** `SYSTEM → Back to HD`

### Sprzętowy DVR w trybie Analog (Wave5 H.264)
1. Przełącz gogle na **Analog**.
2. Naciśnij **`REC`** — start/stop nagrywania (`640×480 @ 50 fps`, H.264 `6 Mbit/s`, `0` zgubionych ramek podczas lotu).
3. Pliki zapisują się w osobnym folderze **`/fpvos/analog-dvr/`** na karcie SD (nie gryzą się z nagraniami HEVC z trybu HD!).
4. **Odtwarzanie w goglach:** pozostań w trybie **Analog** i wejdź w **`DVR → Recordings` → `OK`** — obraz odtwarza się sprzętowo przez Wave5 w dokładnie takim samym wyśrodkowanym formacie 4:3 jak podgląd z kamery na żywo.

### Podgląd ekranu gogli na żywo na PC + nagrywanie MP4 (`BlakMod_Viewer.exe`)
1. Podłącz włączone gogle kablem USB-C do PC (działa zarówno w trybie **HD**, jak i **Analog**).
2. Uruchom **`BlakMod_Viewer.exe`** (nie wymaga Pythona ani ffmpeg!).
   - Wyświetla obraz z gogli na żywo w skalowalnym oknie 16:9 (**`F11`** włącza czysty tryb pod **OBS Window Capture**).
   - Jednym kliknięciem nagrywa ciągłe MP4 `1080p` (`● Nagraj MP4`) albo zapisuje zrzut ekranu PNG.

### Obraz z komputera na gogle — PC Screen Stream (`BlakMod_PC_Stream.exe`)
1. Zostaw gogle w trybie **HD (`fpvOS`)** i podepnij je kablem USB-C do PC.
2. Uruchom **`BlakMod_PC_Stream.exe`** (nie wymaga Pythona ani ffmpeg!) — wybierz monitor, FPS (`60`/`30`), jakość i kliknij **`URUCHOM STREAM PC → GOGLE`**.
   - Automatycznie wykrywa sprzętowy enkoder HEVC: **AMD AMF**, **NVIDIA NVENC**, **Intel QSV** (lub fallback `libx265`). Idealne do symulatorów **Liftoff / Velocidrone / Uncrashed**!
   - Po kliknięciu **ZATRZYMAJ** gogle natychmiast wracają do ekranu `fpvOS`.

---

## 6. Bezpieczeństwo i powrót do fabrycznego systemu
- Fabryczny system BetaFPV pozostaje bezpiecznie w **Bank 1**.
- W razie potrzeby możesz w każdej chwili wrócić do fabrycznego systemu lub innego obrazu `fpvOS` używając przełącznika banków / narzędzia `fpvOS recovery`.
- **Nigdy nie odłączaj zasilania podczas wgrywania `.fwu`.**

---

## 7. Masz uwagi po testach?
Daj znać, jak mod sprawuje się na Twoich goglach VR04 HD (jaki nadajnik VTX, jaka kamera PAL/NTSC, jak działa DVR i PC Stream):
- **[GitHub Issues](https://github.com/BlakMod/VR04-HD-BlakMod/issues)**
- **Komentarze pod filmem na YouTube:** https://youtu.be/gDYycnnQeLA
