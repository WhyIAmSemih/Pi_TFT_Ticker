# Pi TFT Ticker — Raspberry Pi + Arduino Uno 3.5" TFT Market & TEFAS Display

[English](#english) | [Türkçe](#türkçe)

![Live TFT Display](docs/closeup.jpg)

| Desktop Setup (Raspberry Pi + Arduino) | Boot / Waiting Screen | Hardware (Uno + 3.5" TFT Shield) |
| :---: | :---: | :---: |
| ![Desktop Setup](docs/setup.jpg) | ![Waiting Screen](docs/waiting.jpg) | ![Hardware Back View](docs/hardware_back.jpg) |

---

## English

A standalone desktop market display powered by a **Raspberry Pi** and an **Arduino Uno + 3.5" TFT LCD Shield**. The Raspberry Pi fetches **TEFAS** (Turkish Electronic Fund Trading Platform / mutual funds), **BIST** (Borsa Istanbul — Turkish stock exchange), and **US market indices** (S&P 500, NASDAQ) in the background and streams them over USB serial (`9600 baud`) to the Arduino Uno—no PC required.

### Features

- **Single-Screen Compact Table (480×320):** Displays up to **11 assets** simultaneously in landscape mode with color-coded daily changes and trend arrows. *(In the default build, on-screen labels are in Turkish: `KOD` = Ticker, `TUR` = Type, `FIYAT` = Price, `GUNLUK %` = Daily %; uncomment `#define UI_LANG_EN` in the sketch for English UI labels.)*
- **Multi-Market Support:**
  - **TEFAS (Turkish Mutual Funds):** Fetches daily unit prices and daily `%` change via `tefas-crawler` (`ALE`, `AKU`, `YIT`, etc.).
  - **BIST (Borsa Istanbul — Turkish Stock Exchange), Global Stocks, FX, Gold & Crypto:** Fetches any ticker supported by `yfinance` (`THYAO.IS`, `ASELS.IS`, `XU100.IS`, `^GSPC`, `^IXIC`, `AAPL`, `USDTRY=X`, `GC=F`, `BTC-USD`, etc.).
- **Flicker-Free Updates & Live Clock:**
  - Background worker thread (`threading`) fetches market data without blocking the serial loop.
  - Top-right clock (`DD.MM HH:MM:SS`) ticks smoothly every second, while table rows only redraw when prices or changes actually update.
- **Auto-Reconnect & Boot Recovery:**
  - `READY` / `ACK` serial handshake automatically resends the latest market data if the Arduino resets.
  - Runs 24/7 as a `systemd` service on Raspberry Pi OS and recovers automatically after power cycles.

### Hardware & Architecture

- **Arduino Uno** (CH340 or ATmega16U2)
- **3.5" TFT LCD Shield for Arduino Uno** (`MCUFRIEND_kbv`-compatible 8-bit parallel shield with microSD slot)
  - Uses pins `D2–D9` and `A0–A4` (leaving `D0/D1` USB Hardware Serial completely free).
- **Raspberry Pi** (supplies 5V power and sends serial data over a single USB cable)

```text
[TEFAS / Yahoo Finance] ---> [Raspberry Pi (pi_ticker.py)] ===USB (9600bps)===> [Arduino Uno + 3.5" TFT]
```

### 1. Arduino Uno Setup (One-Time Flash)

1. In Arduino IDE, open **Library Manager** and install:
   - `MCUFRIEND_kbv`
   - `Adafruit GFX Library`
2. Open [`arduino_tft_ticker/arduino_tft_ticker.ino`](arduino_tft_ticker/arduino_tft_ticker.ino) directly.
   - *(Optional)* Uncomment `// #define UI_LANG_EN` near the top if you want English headers on the TFT screen.
3. Upload it to your **Arduino Uno**.
4. If your clone Arduino uses a **CH340** USB-to-serial chip on Windows, install the [WCH CH341SER driver](https://www.wch-ic.com/downloads/CH341SER_EXE.html). On Raspberry Pi (Linux), the driver is built in (`/dev/ttyUSB0`).
5. Stack the 3.5" TFT shield onto the Arduino Uno and connect it to the Raspberry Pi via USB.

> **Note:** If your shield uses a different LCD controller ID and shows inverted/blank output, adjust the `0x9486` fallback in `arduino_tft_ticker.ino` (e.g. `0x9488`, `0x9481`).

### 2. Raspberry Pi Setup

Copy the `raspberry_pi` folder to your Raspberry Pi (e.g. `~/Pi_TFT_Ticker/raspberry_pi`).

To avoid slow source compilation of `pandas` on Raspberry Pi, install the core system packages via `apt` and create a virtual environment with `--system-site-packages`:

```bash
sudo apt update
sudo apt install -y python3-venv python3-pandas python3-requests python3-serial

cd ~/Pi_TFT_Ticker/raspberry_pi
python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install tefas-crawler yfinance
```

If needed, grant serial port permission:

```bash
sudo usermod -aG dialout $USER
```

#### Configuring Watchlist (`config.json`)

Edit [`raspberry_pi/config.json`](raspberry_pi/config.json) (up to **11 assets**):

- **TEFAS Fund (Turkey):** `{ "code": "ALE", "type": "tefas", "label": "ALE", "tag": "TEFAS", "currency": "TL" }`
- **BIST Stock / Index (Turkey):** `{ "code": "THYAO.IS", "type": "stock", "label": "THYAO", "tag": "BIST", "currency": "TL" }` / `"XU100.IS"`
- **US / Global Indices & Stocks:** `{ "code": "^GSPC", "type": "stock", "label": "SP500", "tag": "US", "currency": "" }` / `"^IXIC"` / `"AAPL"`
- **FX / Commodities / Crypto:** `{ "code": "USDTRY=X", "type": "stock", "label": "USD/TRY", "tag": "FX", "currency": "TL" }`, `"GC=F"` (Gold), `"BTC-USD"`

> **Rate-Limit Tip:** Setting `"refresh_seconds": 30` or `60` is recommended for long-term 24/7 operation to avoid upstream API throttling; `"clock_seconds": 1` still keeps the seconds ticking every second.

Run a single test fetch:

```bash
.venv/bin/python pi_ticker.py --once
```

Want to use US stocks, crypto, and gold right away without Turkish markets? Use the included [`config.global.json`](raspberry_pi/config.global.json) preset (`S&P 500`, `NASDAQ`, `AAPL`, `NVDA`, `MSFT`, `BTC`, `ETH`, `GOLD`):

```bash
.venv/bin/python pi_ticker.py -c config.global.json
```

### 3. Auto-Start on Boot (`systemd`)

If your user is `pi` and the directory is `/home/pi/Pi_TFT_Ticker/raspberry_pi`, install the service directly (otherwise update paths in [`tefas-ticker.service`](raspberry_pi/tefas-ticker.service)):

```bash
sudo cp tefas-ticker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tefas-ticker.service
```

Check status and live logs:

```bash
sudo systemctl status tefas-ticker.service
journalctl -u tefas-ticker.service -f
```

### USB Serial Protocol (`9600 baud`, `\n`-terminated ASCII)

If you want to build your own host script or customize the display, the Arduino firmware speaks a simple line-based protocol:

| Direction | Format | Description |
| :--- | :--- | :--- |
| Arduino → Pi | `READY` | Sent once after `setup()` finishes booting |
| Pi → Arduino | `HDR\|<timestamp>\|<count>` | Sets header timestamp and row count (`0..11`) |
| Pi → Arduino | `ROW\|<idx>\|<code>\|<tag>\|<price>\|<chg>\|<dir>` | Populates row `idx` (`dir`: `+`, `-`, or `0`) |
| Pi → Arduino | `COMMIT` | Renders updated rows and replies with `ACK` |
| Pi → Arduino | `TIME\|<timestamp>` | Updates only the top-right clock (flicker-free) |
| Pi → Arduino | `ERR\|<message>` | Displays a status message in the bottom footer |
| Pi ↔ Arduino | `PING` / `PONG` | Optional connection health check |

### Contributing & Extending

Contributions, forks, and customizations are welcome! Here are a few easy ways to extend the project:

- **Add a new data source:** Implement a `fetch_<source>_asset(asset) -> AssetRow` function in [`pi_ticker.py`](raspberry_pi/pi_ticker.py) and route your new `"type"` inside `fetch_all_assets()`.
- **Customize TFT colors or layout:** Edit the RGB565 `COL_*` color constants or `ROW_H` / `MAX_ROWS` constants in [`arduino_tft_ticker.ino`](arduino_tft_ticker/arduino_tft_ticker.ino) (note: Arduino Uno has 2 KB SRAM, so keep fixed-size `char` buffers instead of `String`).
- **Add touch pagination (v2):** Most 3.5" shields include a resistive touchscreen (`TouchScreen.h`), allowing you to switch between multiple watchlist pages or portfolio views.
- **Workflow:** Fork the repository → create a feature branch → test on hardware → open a Pull Request.

### License & Contact

- **License:** Released under the [MIT License](LICENSE).
- **Fork Support & Questions:** If you fork this repository and need help setting it up or extending it, feel free to reach out at **semihbicer2007@gmail.com**.

---

## Türkçe

Raspberry Pi'nin internetten çektiği **TEFAS yatırım fonları**, **BIST (Borsa İstanbul) hisseleri/endeksleri** ve **ABD borsa endekslerini** USB seri port üzerinden Arduino Uno'ya aktararak 3.5" TFT LCD Shield üzerinde tek sayfada canlı gösteren masaüstü takip ekranı.

### Özellikler

- **Tek Ekranda Kompakt Tablo (480×320):** Yatay modda en fazla **11 varlık** aynı anda gösterilir. *(İsterseniz `.ino` dosyasında `// #define UI_LANG_EN` satırını açarak ekran başlıklarını İngilizceye çevirebilirsiniz.)*
- **Çoklu Piyasa Desteği:**
  - **TEFAS Fonları:** `tefas-crawler` ile güncel fon birim fiyatı ve günlük `%` değişim (`ALE`, `AKU`, `YIT` vb.).
  - **BIST (Borsa İstanbul) & Global Hisseler / Endeksler / Döviz:** `yfinance` ile desteklenen tüm varlıklar (`THYAO.IS`, `ASELS.IS`, `XU100.IS`, `^GSPC`, `^IXIC`, `USDTRY=X`, `GC=F`, `BTC-USD` vb.).
- **Titreşimsiz Güncelleme & Canlı Saat:**
  - Veri çekme işlemi ayrı bir arka plan iş parçacığında (`threading`) çalışır; fiyat/değişim farklılaşmadıkça tablo gereksiz yere baştan çizilmez.
  - Sağ üst köşedeki saat ve saniye bilgisi (`GG.AA SS:DD:sn`) veri çekilirken bile kesintisiz akar.
- **Otomatik Bağlantı & Kurtarma:**
  - Arduino resetlendiğinde `READY` / `ACK` el sıkışması ile son veriyi anında tekrar alır.
  - Raspberry Pi açılışında `systemd` servisi olarak otomatik başlar; bilgisayara bağlı kalmaya gerek yoktur.

### Donanım ve Pin Yapısı

- **Arduino Uno** (CH340 veya orijinal ATmega16U2)
- **3.5" TFT LCD Shield for Arduino Uno** (`MCUFRIEND_kbv` uyumlu 8-bit paralel shield, microSD yuvalı)
  - Shield `D2–D9` ve `A0–A4` pinlerini kullanır (`D0/D1` USB Seri Port boşta kalır).
- **Raspberry Pi** (USB kablo üzerinden hem güç verir hem `9600 baud` seri veri gönderir).

### 1. Arduino Uno Kurulumu (Tek Seferlik)

1. Arduino IDE'de **Kütüphaneleri Yönet** bölümünden şu iki kütüphaneyi kurun:
   - `MCUFRIEND_kbv`
   - `Adafruit GFX Library`
2. [`arduino_tft_ticker/arduino_tft_ticker.ino`](arduino_tft_ticker/arduino_tft_ticker.ino) dosyasını doğrudan açıp **Arduino Uno** kartına yükleyin.
3. Klon Arduino (CH340) kullanıyorsanız Windows'ta [WCH CH341SER sürücüsünü](https://www.wch-ic.com/downloads/CH341SER_EXE.html) kurun; Raspberry Pi (Linux) üzerinde sürücü dahili olarak gelir (`/dev/ttyUSB0`).
4. Yükleme bittikten sonra 3.5" TFT shield'ı Arduino Uno üzerine takıp Raspberry Pi'nin USB portuna bağlayın.

> **Not:** Farklı bir ekran çipi kullanan shield'larda `tft.readID()` farklı değer dönerse `arduino_tft_ticker.ino` içindeki `0x9486` fallback değerini ekran çipinize göre (`0x9488`, `0x9481` vb.) güncelleyebilirsiniz.

### 2. Raspberry Pi Kurulumu

`raspberry_pi` klasörünü Raspberry Pi'ye (ör. `~/Pi_TFT_Ticker/raspberry_pi`) kopyalayın.

Raspberry Pi üzerinde `pandas` derlemesiyle vakit kaybetmemek için sistem paketlerini `apt` ile kurup `--system-site-packages` ile sanal ortam oluşturun:

```bash
sudo apt update
sudo apt install -y python3-venv python3-pandas python3-requests python3-serial

cd ~/Pi_TFT_Ticker/raspberry_pi
python3 -m venv --system-site-packages .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install tefas-crawler yfinance
```

Seri port erişim izni için (gerekirse):

```bash
sudo usermod -aG dialout $USER
```

#### Takip Listesi (`config.json`)

[`raspberry_pi/config.json`](raspberry_pi/config.json) içinden en fazla **11 varlık** tanımlayabilirsiniz:

- **TEFAS Fonu:** `{ "code": "ALE", "type": "tefas", "label": "ALE", "tag": "TEFAS", "currency": "TL" }`
- **BIST Hisse / Endeks:** `{ "code": "THYAO.IS", "type": "stock", "label": "THYAO", "tag": "BIST", "currency": "TL" }` / `"XU100.IS"`
- **ABD / Global Endeks & Hisse:** `{ "code": "^GSPC", "type": "stock", "label": "SP500", "tag": "US", "currency": "" }` / `"^IXIC"` / `"AAPL"`
- **Döviz / Altın / Kripto:** `"USDTRY=X"`, `"EURTRY=X"`, `"GC=F"`, `"BTC-USD"`

> **İpucu:** 7/24 kesintisiz kullanımda API hız sınırına takılmamak için `"refresh_seconds": 30` veya `60` önerilir; `"clock_seconds": 1` ayarı sayesinde saniye yine her saniye akıcı şekilde güncellenir.

Test için:

```bash
.venv/bin/python pi_ticker.py --once
```

Yalnızca ABD hisseleri, kripto ve altın izlemek isteyenler için hazır [`config.global.json`](raspberry_pi/config.global.json) şablonu da dahildir:

```bash
.venv/bin/python pi_ticker.py -c config.global.json
```

### 3. Açılışta Otomatik Başlatma (`systemd`)

Kullanıcı adınız `pi` ve klasörünüz `/home/pi/Pi_TFT_Ticker/raspberry_pi` ise servisi doğrudan kurabilirsiniz (farklıysa [`tefas-ticker.service`](raspberry_pi/tefas-ticker.service) içindeki yolları güncelleyin):

```bash
sudo cp tefas-ticker.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now tefas-ticker.service
```

Durum ve canlı log takibi:

```bash
sudo systemctl status tefas-ticker.service
journalctl -u tefas-ticker.service -f
```

### USB Seri Haberleşme Protokolü (`9600 baud`, `\n` ile biten ASCII)

| Yön | Format | Açıklama |
| :--- | :--- | :--- |
| Arduino → Pi | `READY` | `setup()` tamamlandığında açılışta gönderilir |
| Pi → Arduino | `HDR\|<zaman>\|<adet>` | Üst saat bilgisini ve satır sayısını (`0..11`) ayarlar |
| Pi → Arduino | `ROW\|<idx>\|<kod>\|<tur>\|<fiyat>\|<degisim>\|<yon>` | `idx` satırını doldurur (`yon`: `+`, `-` veya `0`) |
| Pi → Arduino | `COMMIT` | Güncel satırları ekrana basar ve `ACK` döner |
| Pi → Arduino | `TIME\|<zaman>` | Yalnızca sağ üst saati titreşimsiz günceller |
| Pi → Arduino | `ERR\|<mesaj>` | Alt durum çubuğunda uyarı mesajı gösterir |
| Pi ↔ Arduino | `PING` / `PONG` | İsteğe bağlı bağlantı kontrolü |

### Nasıl Geliştirebilirsiniz & Katkı Sağlama

Projeyi forklayıp kendi ihtiyaçlarınıza göre kolayca geliştirebilirsiniz:

- **Yeni veri kaynağı ekleme:** [`pi_ticker.py`](raspberry_pi/pi_ticker.py) içinde `AssetRow` döndüren yeni bir `fetch_*_asset()` fonksiyonu yazıp `fetch_all_assets()` içine bağlayabilirsiniz (ör. CoinGecko, TCMB EVDS vb.).
- **Ekran görünümünü özelleştirme:** [`arduino_tft_ticker.ino`](arduino_tft_ticker/arduino_tft_ticker.ino) içindeki RGB565 `COL_*` renklerini veya `ROW_H` / `MAX_ROWS` değerlerini değiştirebilirsiniz *(Arduino Uno'da 2 KB SRAM olduğu için `String` yerine sabit boyutlu `char` dizileri kullanmaya devam edin)*.
- **Dokunmatik sayfa geçişi (v2 fikri):** 3.5" shield'larda dokunmatik panel de bulunduğu için ekrana dokunarak birden fazla sayfa arasında geçiş eklenebilir.
- **Katkı süreci:** Repoyu forklayın → yeni bir branch açın → donanımda test edin → Pull Request gönderin.

### Lisans ve İletişim

- **Lisans:** [MIT License](LICENSE) ile lisanslanmıştır.
- **Destek & İletişim:** Repoyu forklarken veya kurulum/geliştirme aşamasında yardıma ihtiyacınız olursa **semihbicer2007@gmail.com** adresinden bana ulaşabilirsiniz.
