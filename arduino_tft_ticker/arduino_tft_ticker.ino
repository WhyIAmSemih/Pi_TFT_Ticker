/*
 * Arduino Uno + 3.5" TFT LCD Shield (MCUFRIEND_kbv)
 * Raspberry Pi USB Serial Stock & TEFAS Fund Ticker
 *
 * Required Libraries (Install via Arduino IDE -> Library Manager):
 *   1. MCUFRIEND_kbv
 *   2. Adafruit GFX Library
 *
 * Pin Usage Note:
 *   The 3.5" parallel TFT shield uses D2-D9 and A0-A4 (SD card uses D10-D13).
 *   Hardware Serial (D0/D1 over USB) is completely free and used to communicate
 *   with the Raspberry Pi at 9600 baud.
 */

#include <Adafruit_GFX.h>
#include <MCUFRIEND_kbv.h>

MCUFRIEND_kbv tft;

// Color palette (RGB565)
#define COL_BG         0x0000  // Black
#define COL_HEADER_BG  0x08E5  // Deep Navy
#define COL_COLHDR_BG  0x18E3  // Dark Slate
#define COL_ROW_ALT    0x0841  // Subtle dark tint for alternating rows
#define COL_DIVIDER    0x2124  // Subtle gray line
#define COL_TEXT       0xFFFF  // White
#define COL_MUTED      0xAD55  // Light gray
#define COL_CYAN       0x07FF  // Cyan accent
#define COL_GREEN      0x07E0  // Bright Green
#define COL_RED        0xF800  // Bright Red
#define COL_YELLOW     0xFFE0  // Yellow

// Uncomment the line below to switch the on-screen UI labels to English
// #define UI_LANG_EN

#ifdef UI_LANG_EN
  #define STR_TITLE        "MARKET & FUND TRACKER"
  #define STR_COL_CODE     "TICKER"
  #define STR_COL_TYPE     "TYPE"
  #define STR_COL_PRICE    "PRICE"
  #define STR_COL_CHG      "DAILY %"
  #define STR_WAITING      "Waiting for Raspberry Pi..."
  #define STR_WAIT_SUB     "Connecting over USB serial (9600 baud)"
  #define STR_WAIT_LINE1   "Waiting for Raspberry Pi data..."
  #define STR_WAIT_LINE2   "Establishing USB connection (9600 baud)"
  #define STR_STATUS_FMT   "Live (%u assets) - Last: %s"
  #define STR_DATA_ERR     "Data error"
#else
  #define STR_TITLE        "PIYASA & TEFAS TAKIP"
  #define STR_COL_CODE     "KOD"
  #define STR_COL_TYPE     "TUR"
  #define STR_COL_PRICE    "FIYAT"
  #define STR_COL_CHG      "GUNLUK %"
  #define STR_WAITING      "Raspberry Pi bekleniyor..."
  #define STR_WAIT_SUB     "USB uzerinden baglanti kuruluyor (9600 baud)"
  #define STR_WAIT_LINE1   "Raspberry Pi verisi bekleniyor..."
  #define STR_WAIT_LINE2   "USB uzerinden baglanti kuruluyor (9600 baud)"
  #define STR_STATUS_FMT   "Guncel (%u varlik) - Son: %s"
  #define STR_DATA_ERR     "Veri hatasi"
#endif

#define SCREEN_W       480
#define SCREEN_H       320
#define HEADER_H       34
#define COLHDR_Y       34
#define COLHDR_H       20
#define TABLE_TOP      56
#define ROW_H          22
#define FOOTER_Y       300
#define MAX_ROWS       11

struct TickerRow {
  char code[10];
  char tag[7];
  char price[13];
  char chg[10];
  char dir; // '+', '-', or '0'
};

TickerRow rows[MAX_ROWS];
uint8_t rowCount = 0;
uint8_t prevRowCount = 0;
char lastUpdate[18] = "--.-- --:--:--";
char statusMsg[48] = STR_WAITING;
bool hasData = false;

// Line buffer for incoming serial commands (avoids heap fragmentation)
static char lineBuf[96];
static uint8_t linePos = 0;

void drawStaticFrame() {
  tft.fillScreen(COL_BG);

  // Top Header Bar
  tft.fillRect(0, 0, SCREEN_W, HEADER_H, COL_HEADER_BG);
  tft.setTextColor(COL_TEXT, COL_HEADER_BG);
  tft.setTextSize(2);
  tft.setCursor(10, 9);
  tft.print(STR_TITLE);

  // Column Header Bar
  tft.fillRect(0, COLHDR_Y, SCREEN_W, COLHDR_H, COL_COLHDR_BG);
  tft.setTextColor(COL_MUTED, COL_COLHDR_BG);
  tft.setTextSize(1);
  tft.setCursor(10, COLHDR_Y + 6);
  tft.print(STR_COL_CODE);
  tft.setCursor(112, COLHDR_Y + 6);
  tft.print(STR_COL_TYPE);
  tft.setCursor(205, COLHDR_Y + 6);
  tft.print(STR_COL_PRICE);
  tft.setCursor(352, COLHDR_Y + 6);
  tft.print(STR_COL_CHG);

  // Footer divider
  tft.drawFastHLine(0, FOOTER_Y - 1, SCREEN_W, COL_DIVIDER);
  drawHeaderTime();
  drawFooter();
}

void drawHeaderTime() {
  tft.setTextSize(2);
  tft.setTextColor(COL_CYAN, COL_HEADER_BG);
  char padded[18];
  snprintf(padded, sizeof(padded), "%14s", lastUpdate);
  tft.setCursor(SCREEN_W - 178, 9);
  tft.print(padded);
}

void drawFooter() {
  tft.fillRect(0, FOOTER_Y, SCREEN_W, SCREEN_H - FOOTER_Y, COL_BG);
  tft.setTextSize(1);
  tft.setTextColor(hasData ? COL_MUTED : COL_YELLOW, COL_BG);
  tft.setCursor(10, FOOTER_Y + 6);
  tft.print(statusMsg);

  tft.setTextColor(COL_MUTED, COL_BG);
  tft.setCursor(SCREEN_W - 96, FOOTER_Y + 6);
  tft.print("USB: 9600bps");
}

void drawArrow(int16_t x, int16_t y, char dir, uint16_t bgCol) {
  tft.fillRect(x, y, 12, 12, bgCol);
  if (dir == '+') {
    tft.fillTriangle(x + 6, y + 1, x + 1, y + 10, x + 11, y + 10, COL_GREEN);
  } else if (dir == '-') {
    tft.fillTriangle(x + 1, y + 2, x + 11, y + 2, x + 6, y + 11, COL_RED);
  } else {
    tft.fillRect(x + 2, y + 5, 8, 2, COL_MUTED);
  }
}

void drawRow(uint8_t idx) {
  if (idx >= MAX_ROWS) return;

  int16_t y = TABLE_TOP + (int16_t)idx * ROW_H;
  uint16_t bg = (idx % 2 == 1) ? COL_ROW_ALT : COL_BG;

  // Clear row background cleanly
  tft.fillRect(0, y, SCREEN_W, ROW_H - 1, bg);
  tft.drawFastHLine(8, y + ROW_H - 1, SCREEN_W - 16, COL_DIVIDER);

  uint16_t chgColor = COL_MUTED;
  if (rows[idx].dir == '+') chgColor = COL_GREEN;
  else if (rows[idx].dir == '-') chgColor = COL_RED;

  int16_t textY = y + 3;
  tft.setTextSize(2);

  // Code (e.g. TI2, THYAO)
  tft.setTextColor(COL_TEXT, bg);
  tft.setCursor(10, textY);
  tft.print(rows[idx].code);

  // Type tag (e.g. TEFAS, BIST)
  tft.setTextColor(COL_CYAN, bg);
  tft.setCursor(112, textY);
  tft.print(rows[idx].tag);

  // Price (e.g. 14.8250 TL)
  tft.setTextColor(COL_TEXT, bg);
  tft.setCursor(205, textY);
  tft.print(rows[idx].price);

  // Daily change (e.g. +1.24%)
  tft.setTextColor(chgColor, bg);
  tft.setCursor(352, textY);
  tft.print(rows[idx].chg);

  // Direction indicator
  drawArrow(458, y + 5, rows[idx].dir, bg);
}

void renderAllRows() {
  for (uint8_t i = 0; i < rowCount; i++) {
    drawRow(i);
  }
  // Clear leftover rows if new count is smaller
  if (prevRowCount > rowCount) {
    int16_t clearY = TABLE_TOP + (int16_t)rowCount * ROW_H;
    int16_t clearH = (int16_t)(prevRowCount - rowCount) * ROW_H;
    tft.fillRect(0, clearY, SCREEN_W, clearH, COL_BG);
  }
  prevRowCount = rowCount;
}

// Helper to extract next '|' delimited token safely
char* nextToken(char** strPtr) {
  if (*strPtr == NULL) return NULL;
  char* start = *strPtr;
  char* delim = strchr(start, '|');
  if (delim != NULL) {
    *delim = '\0';
    *strPtr = delim + 1;
  } else {
    *strPtr = NULL;
  }
  return start;
}

void copySafe(char* dst, const char* src, size_t maxLen) {
  if (!src) {
    dst[0] = '\0';
    return;
  }
  strncpy(dst, src, maxLen - 1);
  dst[maxLen - 1] = '\0';
}

void processLine(char* line) {
  // Trim trailing CR/LF
  size_t len = strlen(line);
  while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == '\n')) {
    line[--len] = '\0';
  }
  if (len == 0) return;

  char* cursor = line;
  char* cmd = nextToken(&cursor);
  if (!cmd) return;

  if (strcmp(cmd, "HDR") == 0) {
    char* ts = nextToken(&cursor);
    char* cntStr = nextToken(&cursor);
    if (ts) copySafe(lastUpdate, ts, sizeof(lastUpdate));
    if (cntStr) {
      int cnt = atoi(cntStr);
      if (cnt < 0) cnt = 0;
      if (cnt > MAX_ROWS) cnt = MAX_ROWS;
      rowCount = (uint8_t)cnt;
    }
  } else if (strcmp(cmd, "ROW") == 0) {
    char* idxStr = nextToken(&cursor);
    char* code = nextToken(&cursor);
    char* tag = nextToken(&cursor);
    char* price = nextToken(&cursor);
    char* chg = nextToken(&cursor);
    char* dir = nextToken(&cursor);

    if (!idxStr) return;
    int idx = atoi(idxStr);
    if (idx < 0 || idx >= MAX_ROWS) return;

    copySafe(rows[idx].code, code, sizeof(rows[idx].code));
    copySafe(rows[idx].tag, tag, sizeof(rows[idx].tag));
    copySafe(rows[idx].price, price, sizeof(rows[idx].price));
    copySafe(rows[idx].chg, chg, sizeof(rows[idx].chg));
    rows[idx].dir = (dir && dir[0] != '\0') ? dir[0] : '0';
  } else if (strcmp(cmd, "COMMIT") == 0) {
    if (!hasData) {
      // Clear initial splash text area once when first data arrives
      tft.fillRect(0, TABLE_TOP, SCREEN_W, FOOTER_Y - TABLE_TOP - 1, COL_BG);
    }
    hasData = true;
    snprintf(statusMsg, sizeof(statusMsg), STR_STATUS_FMT, rowCount, lastUpdate);
    drawHeaderTime();
    renderAllRows();
    drawFooter();
    Serial.println("ACK");
  } else if (strcmp(cmd, "TIME") == 0) {
    char* ts = nextToken(&cursor);
    if (ts) {
      copySafe(lastUpdate, ts, sizeof(lastUpdate));
      drawHeaderTime();
    }
  } else if (strcmp(cmd, "ERR") == 0) {
    char* msg = nextToken(&cursor);
    copySafe(statusMsg, msg ? msg : STR_DATA_ERR, sizeof(statusMsg));
    drawFooter();
  } else if (strcmp(cmd, "PING") == 0) {
    Serial.println("PONG");
  }
}

void setup() {
  Serial.begin(9600);

  uint16_t ID = tft.readID();
  if (ID == 0xD3D3) ID = 0x9486; // Common write-only shield fallback
  tft.begin(ID);
  tft.setRotation(1); // Landscape: 480 x 320

  drawStaticFrame();

  // Initial splash notice inside table area
  tft.setTextSize(2);
  tft.setTextColor(COL_MUTED, COL_BG);
  tft.setCursor(45, 140);
  tft.print(STR_WAIT_LINE1);
  tft.setTextSize(1);
  tft.setCursor(135, 175);
  tft.print(STR_WAIT_LINE2);

  // Notify Raspberry Pi that Arduino finished booting
  Serial.println("READY");
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n') {
      lineBuf[linePos] = '\0';
      processLine(lineBuf);
      linePos = 0;
    } else if (c != '\r') {
      if (linePos < sizeof(lineBuf) - 1) {
        lineBuf[linePos++] = c;
      } else {
        // Overflow protection: reset buffer
        linePos = 0;
      }
    }
  }
}
