# Raspberry Pi + Arduino Uno 3.5" TFT Piyasa & TEFAS Ekranı

Raspberry Pi'nin internetten çektiği **TEFAS yatırım fonları**, **BIST hisseleri/endeksleri** ve **ABD borsa endekslerini** USB seri port üzerinden Arduino Uno'ya aktararak 3.5" TFT LCD Shield üzerinde tek sayfada canlı gösteren masaüstü takip ekranı.

<!-- Çalışan sistem fotoğrafları -->
![Canlı TFT Ekran](docs/closeup.jpg)

| Masaüstü Kurulum (Raspberry Pi + Arduino) | Açılış / Bekleme Ekranı | Donanım (Uno + 3.5" TFT Shield) |
| :---: | :---: | :---: |
| ![Masaüstü Kurulum](docs/setup.jpg) | ![Bekleme Ekranı](docs/waiting.jpg) | ![Donanım Arka Görünüm](docs/hardware_back.jpg) |

## Özellikler

- **Tek Ekranda Kompakt Tablo (480×320):** Yatay modda en fazla **11 varlık** aynı anda gösterilir.
- **Çoklu Piyasa Desteği:**
  - **TEFAS Fonları:** `tefas-crawler` ile güncel fon birim fiyatı ve günlük `%` değişim (`ALE`, `AKU`, `YIT` vb.).
  - **BIST & Global Hisseler / Endeksler:** `yfinance` ile hisse ve endeks takibi (`THYAO.IS`, `ASELS.IS`, `XU100.IS`, `^GSPC`, `^IXIC` vb.).
- **Titreşimsiz Güncelleme & Canlı Saat:**
  - Sağ üst köşedeki saat ve saniye bilgisi (`GG.AA SS:DD:sn`) arka planda veri çekilirken bile kesintisiz akar.
  - Veri çekme işlemi ayrı bir arka plan iş parçacığında (`threading`) çalışır; fiyat/değişim farklılaşmadıkça tablo gereksiz yere baştan çizilmez.
- **Otomatik Bağlantı & Kurtarma:**
  - Arduino resetlendiğinde `READY` el sıkışması ile son veriyi anında tekrar alır.
  - Raspberry Pi açılışında `systemd` servisi olarak otomatik başlar; bilgisayara bağlı kalmaya gerek yoktur.

## Donanım ve Pin Yapısı

- **Arduino Uno** (CH340 veya orijinal ATmega16U2)
- **3.5" TFT LCD Shield for Arduino Uno** (`MCUFRIEND_kbv` uyumlu 8-bit paralel shield, microSD yuvalı)
  - Shield `D2–D9` ve `A0–A4` pinlerini kullanır (`D0/D1` USB Seri Port boşta kalır).
- **Raspberry Pi** (USB kablo üzerinden hem güç verir hem `9600 baud` seri veri gönderir).

```text
[TEFAS / Yahoo Finance] ---> [Raspberry Pi (pi_ticker.py)] ===USB (9600bps)===> [Arduino Uno + 3.5" TFT]
```

---

## 1. Arduino Uno Kurulumu (Tek Seferlik)

1. Arduino IDE'de **Kütüphaneleri Yönet** bölümünden şu iki kütüphaneyi kurun:
   - `MCUFRIEND_kbv`
   - `Adafruit GFX Library`
2. [`arduino_tft_ticker/arduino_tft_ticker.ino`](arduino_tft_ticker/arduino_tft_ticker.ino) dosyasını doğrudan açıp **Arduino Uno** kartına yükleyin.
3. Klon Arduino (CH340) kullanıyorsanız Windows'ta [WCH CH341SER sürücüsünü](https://www.wch-ic.com/downloads/CH341SER_EXE.html) kurun; Raspberry Pi (Linux) üzerinde sürücü dahili olarak gelir (`/dev/ttyUSB0`).
4. Yükleme bittikten sonra 3.5" TFT shield'ı Arduino Uno üzerine takıp Raspberry Pi'nin USB portuna bağlayın.

> **Not:** Farklı bir ekran çipi kullanan shield'larda `tft.readID()` farklı değer dönerse `arduino_tft_ticker.ino` içindeki `0x9486` fallback değerini ekran çipinize göre (`0x9488`, `0x9481` vb.) güncelleyebilirsiniz.

---

## 2. Raspberry Pi Kurulumu

`raspberry_pi` klasörünü Raspberry Pi'ye (ör. `~/Pi_TFT_Ticker/raspberry_pi`) kopyalayın.

### Paket Kurulumu (Hızlı Yöntem)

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

### Takip Listesi (`config.json`)

[`raspberry_pi/config.json`](raspberry_pi/config.json) içinden en fazla **11 varlık** tanımlayabilirsiniz:

- **TEFAS Fonu:** `"type": "tefas"`, `"code": "ALE"`
- **BIST Hisse / Endeks:** `"type": "stock"`, `"code": "THYAO.IS"` / `"XU100.IS"`
- **ABD / Global Endeks & Hisse:** `"type": "stock"`, `"code": "^GSPC"` / `"^IXIC"` / `"AAPL"`

Test için:

```bash
.venv/bin/python pi_ticker.py --once
```

---

## 3. Açılışta Otomatik Başlatma (`systemd`)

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
