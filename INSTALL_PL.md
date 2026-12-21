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
1. Najpierw zainstaluj bazowy system **fpvOS** do Bank 2 za pomocą oficjalnego narzędzia **[fpvOS Recovery](https://github.com/gehee/fpvOS/releases)** (gogle przechodzą w tryb USB recovery, a fabryczny system BetaFPV zostaje bezpiecznie w Bank 1).
2. Po pierwszym uruchomieniu `fpvOS` przejdź do **kroku 3** poniżej, aby wgrać **fpvOS · BlakMod Edition**.

---

## 3. Wgrywanie fpvOS · BlakMod Edition (na gogle z fpvOS)
1. Pobierz z zakładki **[Releases](https://github.com/BlakMod/VR04-HD-BlakMod/releases/latest)**:
   - gotową paczkę **`BlakMod-VR04-HD-v1.0.0-beta1-Windows-Pack.zip`** (zawiera firmware `.fwu`, flasher, skrypty PC Stream oraz instrukcje), **ALBO**
   - sam obraz **`fpvos-vr04-hd-2026.11.beta1-blakmod.fwu`** + katalog `tools/` z tego repozytorium.
2. *(Opcjonalnie, zalecane)* Zweryfikuj sumę SHA256 pliku `.fwu` w PowerShell:
   ```powershell
   Get-FileHash fpvos-vr04-hd-2026.11.beta1-blakmod.fwu -Algorithm SHA256
   ```
   Prawidłowa suma z `SHA256SUMS.txt`:
   ```text
   FC5963AFB50E42AF44243B1A2F1A8742B9B205DC1BBAC4CA3E67DD5BC551371B
   ```
3. **Włącz gogle** i poczekaj aż pojawi się ekran `fpvOS` (tryb HD).
4. **Podłącz gogle kablem USB-C** do komputera (system wykryje port COM USB CDC oraz kartę sieciową RNDIS `192.168.3.1`).
5. **Uruchom wgrywanie:**
   - **Najprościej (Windows):** kliknij dwukrotnie **`flash_vr04_blakmod.bat`** (sam doinstaluje `pyserial` jeśli brakuje) i naciśnij dowolny klawisz.
   - **Ręcznie w terminalu (Windows / Linux / macOS):**
     ```bash
     pip install pyserial
     python client_win.py --board p1-gnd install fpvos-vr04-hd-2026.11.beta1-blakmod.fwu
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
   - `noise_reduction: 0`
   - `field_display: 0`
   - `reception_log: 0`
   - *(Możesz dowolnie regulować w menu `Picture`: `Gamma`, `Brightness`, `Contrast`, `Saturation` pod swoją kamerę.)*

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

### Obraz z komputera na gogle — PC Screen Stream (`1920×1080 @ 60 fps HEVC`)
1. Zostaw gogle w trybie **HD (`fpvOS`)** i podepnij je kablem USB-C do PC.
2. Jednorazowo zainstaluj pakiet `imageio-ffmpeg`:
   ```bash
   pip install imageio-ffmpeg
   ```
3. Kliknij dwukrotnie **`ekran_na_gogle.bat`** (lub uruchom `python pc_to_vr04.py`).
   - Automatycznie wybiera sprzętowy enkoder HEVC: **AMD AMF**, **NVIDIA NVENC**, **Intel QSV** (lub fallback `libx265`).
   - Aby zakończyć stream, naciśnij `Ctrl+C` w oknie konsoli — gogle natychmiast wrócą do ekranu `fpvOS`.
   - Opcjonalne nagrywanie streamu do pliku MP4:
     ```bash
     python pc_to_vr04.py --record moj_stream.mp4 --duration 30
     ```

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
