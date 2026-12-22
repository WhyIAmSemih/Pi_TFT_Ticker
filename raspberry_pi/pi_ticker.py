#!/usr/bin/env python3
"""
Raspberry Pi -> Arduino Uno 3.5" TFT USB Serial Ticker
Fetches TEFAS investment funds (tefas-crawler) and stocks (yfinance)
and streams formatted rows over USB serial to Arduino Uno.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import serial
import serial.tools.list_ports

try:
    from tefas import Crawler as TefasCrawler
except ImportError:
    TefasCrawler = None

try:
    import yfinance as yf
except ImportError:
    yf = None


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("pi_ticker")

MAX_ROWS = 11


@dataclass
class AssetRow:
    code: str
    tag: str
    price_str: str
    chg_str: str
    direction: str  # '+', '-', or '0'


def sanitize_ascii(text: str, max_len: int) -> str:
    """Ensure ASCII-only text without delimiter characters for Adafruit_GFX."""
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = text.translate(tr_map).replace("|", " ").strip()
    return cleaned[:max_len]


def format_change(pct: Optional[float]) -> tuple[str, str]:
    if pct is None:
        return "---", "0"
    if pct > 0.005:
        return f"+{pct:.2f}%", "+"
    if pct < -0.005:
        return f"{pct:.2f}%", "-"
    return "0.00%", "0"


def format_price(val: float, currency: str, is_fund: bool) -> str:
    if is_fund:
        num = f"{val:.4f}" if val < 1000 else f"{val:.2f}"
    else:
        num = f"{val:.4f}" if val < 1 else f"{val:.2f}"
    cur = sanitize_ascii(currency, 3)
    return f"{num} {cur}".strip()


def fetch_tefas_asset(crawler: "TefasCrawler", asset: dict) -> AssetRow:
    code = asset["code"].upper().strip()
    label = sanitize_ascii(asset.get("label") or code, 9)
    tag = sanitize_ascii(asset.get("tag") or "TEFAS", 6)
    currency = asset.get("currency", "TL")

    today = dt.date.today()
    start = today - dt.timedelta(days=14)

    df = crawler.fetch(
        start=start.strftime("%Y-%m-%d"),
        end=today.strftime("%Y-%m-%d"),
        name=code,
        columns=["code", "date", "price"],
    )

    if df is None or df.empty:
        raise ValueError(f"TEFAS verisi bos: {code}")

    df = df.dropna(subset=["price"]).sort_values("date")
    prices = [float(p) for p in df["price"].tolist()]
    if not prices:
        raise ValueError(f"TEFAS fiyat bulunamadi: {code}")

    latest = prices[-1]
    pct = None
    if len(prices) >= 2 and prices[-2] != 0:
        pct = ((latest - prices[-2]) / prices[-2]) * 100.0

    chg_str, direction = format_change(pct)
    price_str = format_price(latest, currency, is_fund=True)
    return AssetRow(code=label, tag=tag, price_str=price_str, chg_str=chg_str, direction=direction)


def fetch_stock_asset(asset: dict) -> AssetRow:
    if yf is None:
        raise RuntimeError("yfinance yuklu degil (pip install yfinance)")

    code = asset["code"].strip()
    default_label = code.split(".")[0]
    label = sanitize_ascii(asset.get("label") or default_label, 9)
    default_tag = "BIST" if code.upper().endswith(".IS") else "HISSE"
    tag = sanitize_ascii(asset.get("tag") or default_tag, 6)
    currency = asset.get("currency", "TL" if code.upper().endswith(".IS") else "$")

    hist = yf.Ticker(code).history(period="7d")
    if hist is None or hist.empty:
        raise ValueError(f"Hisse verisi bos: {code}")

    closes = [float(c) for c in hist["Close"].dropna().tolist()]
    if not closes:
        raise ValueError(f"Hisse kapanis verisi yok: {code}")

    latest = closes[-1]
    pct = None
    if len(closes) >= 2 and closes[-2] != 0:
        pct = ((latest - closes[-2]) / closes[-2]) * 100.0

    chg_str, direction = format_change(pct)
    price_str = format_price(latest, currency, is_fund=False)
    return AssetRow(code=label, tag=tag, price_str=price_str, chg_str=chg_str, direction=direction)


def fetch_all_assets(config: dict) -> tuple[list[AssetRow], int]:
    assets = config.get("assets", [])[:MAX_ROWS]
    need_tefas = any(a.get("type", "").lower() == "tefas" for a in assets)

    crawler = None
    if need_tefas:
        if TefasCrawler is None:
            raise RuntimeError("tefas-crawler yuklu degil (pip install tefas-crawler)")
        crawler = TefasCrawler()

    rows: list[AssetRow] = []
    error_count = 0

    for asset in assets:
        atype = asset.get("type", "tefas").lower()
        code = asset.get("code", "?")
        try:
            if atype == "tefas":
                row = fetch_tefas_asset(crawler, asset)
            elif atype in ("stock", "hisse", "bist", "etf"):
                row = fetch_stock_asset(asset)
            else:
                raise ValueError(f"Bilinmeyen varlik turu: {atype}")
            rows.append(row)
        except Exception as exc:
            error_count += 1
            log.warning("Veri cekilemedi (%s): %s", code, exc)
            label = sanitize_ascii(asset.get("label") or code.split(".")[0], 9)
            tag = sanitize_ascii(asset.get("tag") or atype.upper(), 6)
            rows.append(AssetRow(code=label, tag=tag, price_str="HATA", chg_str="---", direction="0"))

    return rows, error_count


def find_arduino_port(configured_port: str) -> Optional[str]:
    if configured_port and configured_port.lower() != "auto":
        return configured_port

    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return None

    # Prefer explicit Arduino / ACM / USB serial adapters
    for p in ports:
        desc = f"{p.device} {p.description} {p.manufacturer or ''}".lower()
        if any(k in desc for k in ("arduino", "ttyacm", "ch340", "cp210", "ftdi", "usb serial")):
            return p.device

    # Fallback to first ttyACM or ttyUSB on Linux
    for p in ports:
        if "ttyacm" in p.device.lower() or "ttyusb" in p.device.lower():
            return p.device

    return ports[0].device


def open_serial_and_wait_ready(port: str, baud: int) -> serial.Serial:
    log.info("Seri porta baglaniliyor: %s @ %d baud", port, baud)
    ser = serial.Serial(port, baudrate=baud, timeout=0.5)

    # Opening USB serial resets Arduino Uno via DTR; wait for READY or timeout
    deadline = time.monotonic() + 6.0
    while time.monotonic() < deadline:
        line = ser.readline().decode("ascii", errors="ignore").strip()
        if line == "READY":
            log.info("Arduino READY sinyali alindi.")
            return ser
    log.info("Arduino boot beklemesi tamamlandi.")
    return ser


def send_frame(ser: serial.Serial, timestamp: str, rows: list[AssetRow], error_count: int) -> None:
    lines = [f"HDR|{timestamp}|{len(rows)}"]
    for idx, r in enumerate(rows):
        lines.append(f"ROW|{idx}|{r.code}|{r.tag}|{r.price_str}|{r.chg_str}|{r.direction}")
    lines.append("COMMIT")

    for line in lines:
        ser.write((line + "\n").encode("ascii", errors="replace"))
        ser.flush()
        # Small delay prevents overflowing Uno's 64-byte RX ring buffer during TFT draw
        time.sleep(0.02)

    if error_count > 0:
        ser.write(f"ERR|Kismi hata ({error_count} varlik) - {timestamp}\n".encode("ascii"))
        ser.flush()

    # Wait briefly for ACK
    deadline = time.monotonic() + 4.0
    while time.monotonic() < deadline:
        resp = ser.readline().decode("ascii", errors="ignore").strip()
        if resp == "ACK":
            log.info("Arduino ACK alindi (%d satir guncellendi).", len(rows))
            return
    log.debug("ACK beklenmeden devam edildi.")


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def fetch_worker(
    config: dict,
    refresh_sec: int,
    state_lock: threading.Lock,
    state: dict,
    stop_event: threading.Event,
) -> None:
    """Background worker that fetches market data without blocking serial clock ticks."""
    while not stop_event.is_set():
        log.info("Piyasa verileri cekiliyor...")
        try:
            rows, errs = fetch_all_assets(config)
            ts = dt.datetime.now().strftime("%d.%m %H:%M:%S")
            with state_lock:
                state["rows"] = rows
                state["errs"] = errs
                state["ts"] = ts
                state["version"] += 1
                state["err_msg"] = None
            log.info("%d varlik hazir (hata: %d).", len(rows), errs)
        except Exception as exc:
            log.error("Genel veri cekme hatasi: %s", exc)
            with state_lock:
                state["err_msg"] = "Internet/API hatasi, tekrar denenecek"
                state["version"] += 1

        stop_event.wait(refresh_sec)


def main() -> int:
    parser = argparse.ArgumentParser(description="Raspberry Pi -> Arduino TFT Stock/TEFAS Ticker")
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=Path(__file__).with_name("config.json"),
        help="Yapilandirma JSON dosyasi yolu",
    )
    parser.add_argument("--once", action="store_true", help="Tek sefer veri cekip gonder ve cik")
    args = parser.parse_args()

    config = load_config(args.config)
    baud = int(config.get("baud_rate", 9600))
    refresh_sec = max(5, int(config.get("refresh_seconds", 60)))
    clock_sec = max(1, int(config.get("clock_seconds", 1)))
    port_cfg = str(config.get("serial_port", "auto"))

    ser: Optional[serial.Serial] = None

    if args.once:
        rows, errs = fetch_all_assets(config)
        ts = dt.datetime.now().strftime("%d.%m %H:%M:%S")
        port = find_arduino_port(port_cfg)
        if not port:
            log.error("Arduino seri portu bulunamadi.")
            return 1
        ser = open_serial_and_wait_ready(port, baud)
        try:
            send_frame(ser, ts, rows, errs)
        finally:
            ser.close()
        return 0

    state_lock = threading.Lock()
    state: dict = {
        "rows": [],
        "errs": 0,
        "ts": "--.-- --:--:--",
        "version": 0,
        "err_msg": None,
    }
    stop_event = threading.Event()
    worker = threading.Thread(
        target=fetch_worker,
        args=(config, refresh_sec, state_lock, state, stop_event),
        daemon=True,
    )
    worker.start()

    last_seen_version = 0
    last_sent_rows: list[AssetRow] = []
    last_sent_errs = 0
    force_resend = False
    next_clock_wall = 0
    last_port_retry = -5.0

    try:
        while True:
            # 1. Ensure serial connection to Arduino Uno
            if ser is None or not ser.is_open:
                if time.monotonic() - last_port_retry >= 5.0:
                    last_port_retry = time.monotonic()
                    port = find_arduino_port(port_cfg)
                    if port:
                        try:
                            ser = open_serial_and_wait_ready(port, baud)
                            force_resend = True
                            next_clock_wall = 0
                        except serial.SerialException as exc:
                            log.warning("Seri port acilamadi (%s): %s", port, exc)
                            ser = None
                    else:
                        log.warning("Arduino seri portu bulunamadi, 5 sn sonra tekrar aranacak.")
                time.sleep(0.2)
                continue

            # 2. Listen for incoming READY (e.g. Arduino manual reset)
            try:
                if ser.in_waiting > 0:
                    incoming = ser.readline().decode("ascii", errors="ignore").strip()
                    if incoming == "READY":
                        log.info("Arduino resetlendi (READY), son veri tekrar gonderiliyor.")
                        force_resend = True
            except serial.SerialException as exc:
                log.warning("Seri baglanti koptu: %s", exc)
                ser.close()
                ser = None
                continue

            # 3. Check if background fetcher produced new data (only redraw on change or reset)
            with state_lock:
                cur_version = state["version"]
                rows = list(state["rows"])
                errs = state["errs"]
                ts = state["ts"]
                err_msg = state["err_msg"]

            if cur_version != last_seen_version or force_resend:
                last_seen_version = cur_version
                if err_msg and not rows:
                    try:
                        ser.write(f"ERR|{err_msg}\n".encode("ascii"))
                        ser.flush()
                    except serial.SerialException as exc:
                        log.warning("Seri port yazma hatasi: %s", exc)
                        ser.close()
                        ser = None
                        continue
                elif rows and (force_resend or rows != last_sent_rows or errs != last_sent_errs):
                    try:
                        send_frame(ser, ts, rows, errs)
                        last_sent_rows = rows
                        last_sent_errs = errs
                        force_resend = False
                        next_clock_wall = int(time.time()) + clock_sec
                    except serial.SerialException as exc:
                        log.warning("Seri port yazma hatasi: %s", exc)
                        ser.close()
                        ser = None
                        continue
                elif rows:
                    force_resend = False

            # 4. Smooth wall-clock seconds tick (non-blocking)
            now_wall = int(time.time())
            if now_wall >= next_clock_wall:
                live_ts = dt.datetime.fromtimestamp(now_wall).strftime("%d.%m %H:%M:%S")
                try:
                    ser.write(f"TIME|{live_ts}\n".encode("ascii"))
                    ser.flush()
                    next_clock_wall = now_wall + clock_sec
                except serial.SerialException as exc:
                    log.warning("Seri baglanti koptu: %s", exc)
                    ser.close()
                    ser = None
                    continue

            time.sleep(0.05)
    except KeyboardInterrupt:
        log.info("Kullanici tarafindan durduruldu.")
    finally:
        stop_event.set()
        if ser is not None and ser.is_open:
            ser.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
