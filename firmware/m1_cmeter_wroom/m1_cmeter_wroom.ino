/*
  TGR2026 Track 1 · เครื่องวัดค่าความจุระดับ pF · บอร์ด ESP32 WROOM DevKit (classic ESP32)
  วิธีที่ 1: ชาร์จ Cx ผ่าน R แล้วจับเวลาจนวงจรเทียบแรงดัน (circuit 1) สลับขาออก → interrupt ที่ GPIO19

  ขา:
    GPIO21 (สายฟ้า, CHARGE)  → R → โหนด Vc (Cx) ของ circuit 1
    GPIO19 (สายขาว, EXTI)    ← ขาออกของ circuit 1 (ถ้าเป็น LM393 ต้องมี R 2 kΩ ดึงขึ้น 3V3)
    GPIO23                   ← ปุ่ม ── GND (pull-up ในชิป)
    GPIO2                    → LED บนบอร์ด (สีฟ้า) ติด 200 ms ทันทีที่กดปุ่ม
  ขอบ interrupt (RISING/FALLING) เลือกเองทุกครั้งที่วัด: อ่านระดับ GPIO19 ตอนคายประจุแล้ว
    HIGH → รอขาลง (FALLING) · LOW → รอขาขึ้น (RISING) จึงใช้ได้ทั้ง comparator แบบกลับทิศและไม่กลับทิศ

  ผลลัพธ์ (Serial 9600 ผ่านช่อง USB ของบอร์ด):
    "TGR-23"
    Capacitance = 10.00 pF
    (บรรทัดว่าง)

  คำสั่ง Serial:
    m | raw | diag      วัดเหมือนกดปุ่ม / ดูเวลา µs / ดูระดับขาและการสั่น
    tare | ref <pF>     จดจุด calibrate (ไม่มี Cx = 0 pF / ใส่ Cx ที่รู้ค่า)
    list | clear | fit | save | show
    tmode irq | poll    จับเวลาด้วย interrupt (ค่าเริ่มต้น) หรือวนอ่านขา (แม่นกว่า, ปิด interrupt ช่วงวัด)
    led <pin>           ขา LED บนบอร์ด (ค่าเริ่มต้น 2)
    plot                พิมพ์ t_us และ pF ต่อเนื่อง (Enter = หยุด)
*/

#include <Preferences.h>
#include "esp_cpu.h"
#include "soc/gpio_reg.h"
#include "esp_timer.h"

// ---------- ค่าที่ต้องตรงกับกติกา ----------
// SUBMIT 1 = รุ่นส่งงาน: ไม่พิมพ์ข้อความต้อนรับตอนเปิดเครื่อง Serial ออกแค่ผลวัดตามกติกา (คำสั่ง calibrate ยังใช้ได้)
// ค่า calibrate อยู่ใน flash (NVS) upload ใหม่แล้วไม่หาย
#define SUBMIT 1
const char *TEAM_LINE = "TGR-23";  // กรรมการแจ้ง 18 พ.ย. 13:20: ไม่ต้องมีเครื่องหมายคำพูด
const long BAUD = 9600;

// ---------- ขา ----------
const int PIN_CHARGE = 21;  // สายฟ้า
const int PIN_EXTI   = 19;  // สายขาว
const int PIN_BTN    = 23;  // ปุ่มลง GND
int ledPin = 2;             // LED บนบอร์ด DevKit

// ---------- การวัด ----------
const int NMEAS = 200;
const uint32_t DISCHARGE_US = 2000;
const uint32_t TIMEOUT_US = 5000;
const double R_OHM = 1.0e6;
const double VREF_GUESS = 1.5, VCC = 3.3;  // ใช้เฉพาะค่าเริ่มต้นก่อน calibrate

// ---------- สถานะ ----------
Preferences prefs;
double calA, calB;  // pF = calA · t_us + calB
bool usePoll = false;
uint32_t cpuMhz = 240;
portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

const int MAXP = 16;
double ptT[MAXP], ptC[MAXP];
int np = 0;

volatile uint32_t isrCycles = 0;
volatile bool isrHit = false;

void IRAM_ATTR onEdge() {
  if (!isrHit) { isrCycles = esp_cpu_get_cycle_count(); isrHit = true; }
}

void ledOn(bool on) { digitalWrite(ledPin, on ? HIGH : LOW); }

inline uint32_t extiLevel() { return (REG_READ(GPIO_IN_REG) >> PIN_EXTI) & 1; }

// คายประจุแล้วคืนระดับ GPIO19 ตอนพัก (ก่อนชาร์จ)
uint32_t dischargeAndIdle() {
  REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE));
  delayMicroseconds(DISCHARGE_US);
  return extiLevel();
}

// ชาร์จ 1 รอบ คืนเวลาเป็น cycle ของ CPU (0 = วัดไม่ได้) · idle = ระดับขาตอนพักที่ตกลงไว้
uint32_t chargeOnce(uint32_t idle, bool poll) {
  if (dischargeAndIdle() != idle) return 0;
  const uint32_t limit = TIMEOUT_US * cpuMhz;
  uint32_t t0, dt = 0;
  bool ok = false;
  if (poll) {
    portENTER_CRITICAL(&mux);
    t0 = esp_cpu_get_cycle_count();
    REG_WRITE(GPIO_OUT_W1TS_REG, BIT(PIN_CHARGE));
    while (true) {
      if (extiLevel() != idle) { dt = esp_cpu_get_cycle_count() - t0; ok = true; break; }
      if (esp_cpu_get_cycle_count() - t0 > limit) break;
    }
    portEXIT_CRITICAL(&mux);
  } else {
    isrHit = false;
    t0 = esp_cpu_get_cycle_count();
    REG_WRITE(GPIO_OUT_W1TS_REG, BIT(PIN_CHARGE));
    while (!isrHit && esp_cpu_get_cycle_count() - t0 <= limit) {}
    if (isrHit) { dt = isrCycles - t0; ok = true; }
  }
  REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE));
  return ok ? dt : 0;
}

// คายประจุ 1 รอบ (โหมด cd): ชาร์จค้างจน Vc ≈ VCC แล้วปล่อย GPIO21 LOW จับเวลาจน Vc ตกต่ำกว่า Vref
// idle = ระดับขาออกตอนชาร์จเต็ม (ตรงข้ามกับตอนพักของการชาร์จ)
uint32_t dischargeOnce(uint32_t idle) {
  REG_WRITE(GPIO_OUT_W1TS_REG, BIT(PIN_CHARGE));
  delayMicroseconds(DISCHARGE_US);
  if (extiLevel() != idle) { REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE)); return 0; }
  const uint32_t limit = TIMEOUT_US * cpuMhz;
  uint32_t dt = 0;
  bool ok = false;
  portENTER_CRITICAL(&mux);
  uint32_t t0 = esp_cpu_get_cycle_count();
  REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE));
  while (true) {
    if (extiLevel() != idle) { dt = esp_cpu_get_cycle_count() - t0; ok = true; break; }
    if (esp_cpu_get_cycle_count() - t0 > limit) break;
  }
  portEXIT_CRITICAL(&mux);
  return ok ? dt : 0;
}

double trimmedMean(uint32_t *b, int n) {
  for (int i = 1; i < n; i++) { uint32_t v = b[i]; int j = i - 1; while (j >= 0 && b[j] > v) { b[j + 1] = b[j]; j--; } b[j + 1] = v; }
  int cut = n / 10;
  double s = 0;
  for (int i = cut; i < n - cut; i++) s += b[i];
  return s / (n - 2 * cut) / cpuMhz;
}

bool modeCD = true;             // false = ใช้เวลาชาร์จอย่างเดียว · true = T = t_ชาร์จ + t_คาย (ไม่ขึ้นกับ VCC, ไวต่อ Vref น้อย)
double lastTc = -1, lastTd = -1;  // ค่าเฉลี่ยแยกขาของการวัดล่าสุด (โหมด cd)

// วัด NMEAS รอบ ตัด 10 % บนและล่าง แล้วเฉลี่ย คืน µs (ค่าลบ = วัดไม่ได้) · edgeOut = ขอบของขาชาร์จ
double measureUs(int *nOk = nullptr, const char **edgeOut = nullptr) {
  static uint32_t bufT[NMEAS], bufC[NMEAS], bufD[NMEAS];
  uint32_t idle = dischargeAndIdle();
  const char *edge = idle ? "FALLING" : "RISING";
  if (edgeOut) *edgeOut = edge;
  int n = 0;
  if (modeCD) {
    for (int i = 0; i < NMEAS; i++) {
      uint32_t c = chargeOnce(idle, true);
      uint32_t d = c ? dischargeOnce(idle ^ 1) : 0;
      if (c && d) { bufC[n] = c; bufD[n] = d; bufT[n] = c + d; n++; }
    }
    REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE));
  } else {
    if (!usePoll) attachInterrupt(digitalPinToInterrupt(PIN_EXTI), onEdge, idle ? FALLING : RISING);
    for (int i = 0; i < NMEAS; i++) {
      uint32_t c = chargeOnce(idle, usePoll);
      if (c) bufT[n++] = c;
    }
    if (!usePoll) detachInterrupt(digitalPinToInterrupt(PIN_EXTI));
  }
  if (nOk) *nOk = n;
  if (n < NMEAS / 2) return -1;
  if (modeCD) { lastTc = trimmedMean(bufC, n); lastTd = trimmedMean(bufD, n); }
  return trimmedMean(bufT, n);
}

double toPf(double tUs) { return calA * tUs + calB; }

// LED ติดพร้อมจังหวะกดสวิตช์ (อาจารย์: "กดสวิตช์กับ led ควรพร้อมกัน" ตรวจจากคลิป)
// แล้วดับเองที่ 200 ms ด้วย esp_timer (task อยู่ core 0) ระหว่างที่ core 1 วัดต่อ
esp_timer_handle_t ledTimer = nullptr;
void ledOffCb(void *) { ledOn(false); }

void report() {
  ledOn(true);
  esp_timer_start_once(ledTimer, 200000);  // 200 ms
  double t = measureUs();
  if (t < 0) t = measureUs();  // วัดล้ม (เช่นขาออกมี glitch ตอนเริ่ม) → ลองใหม่ 1 ครั้ง แทนที่จะพิมพ์ 0.00
  double pf = (t < 0) ? 0.0 : toPf(t);
  if (pf < 0) pf = 0;
  char out[80];
  // \r\n: PuTTY (ที่กรรมการใช้) ไม่ขึ้นต้นบรรทัดให้เมื่อเจอ \n อย่างเดียว จะเป็นขั้นบันได
  // บรรทัดว่างอยู่ "หน้า" ผล: ขยะ (ถ้ามี) จะอยู่บรรทัดของมันเอง TGR-23 เริ่มต้นบรรทัดเสมอ · ระหว่างผลยังเว้น 1 บรรทัดเหมือนเดิม
  snprintf(out, sizeof(out), "\r\n%s\r\nCapacitance = %.2f pF\r\n", TEAM_LINE, pf);
  Serial.print(out);
  Serial.flush();
}

// ค่าเริ่มต้น = ค่า calibrate จริงของเครื่องนี้ (18 พ.ย. 04:00, โหมด cd, รู B, เส้นฟิสิกส์)
// ใช้เมื่อ flash ถูกล้าง (เช่นคอมกลางตั้ง Erase All Flash) เครื่องจึงยังวัดถูกโดยไม่ต้อง calibrate ใหม่
const double CAL_A_DEFAULT = 0.721813, CAL_B_DEFAULT = -6.8963;
void defaultCal() {
  calA = CAL_A_DEFAULT;
  calB = CAL_B_DEFAULT;
}

void loadSettings() {
  prefs.begin("cmeter", true);
  defaultCal();
  calA = prefs.getDouble("a", calA);
  calB = prefs.getDouble("b", calB);
  ledPin = prefs.getInt("led", 2);
  usePoll = prefs.getBool("poll", false);
  modeCD = prefs.getBool("cd", true);  // ค่าเริ่มต้น cd ให้ตรงกับ CAL_A/B_DEFAULT
  prefs.end();
}

void saveSettings() {
  prefs.begin("cmeter", false);
  prefs.putDouble("a", calA);
  prefs.putDouble("b", calB);
  prefs.putInt("led", ledPin);
  prefs.putBool("poll", usePoll);
  prefs.putBool("cd", modeCD);
  prefs.end();
}

void addPoint(double pf) {
  if (np >= MAXP) { Serial.println("เต็มแล้ว (clear ก่อน)"); return; }
  int nOk = 0;
  double t = measureUs(&nOk);
  if (t < 0) { Serial.printf("วัดไม่ได้ (สำเร็จ %d/%d รอบ) ลอง diag\n", nOk, NMEAS); return; }
  ptT[np] = t; ptC[np] = pf; np++;
  if (modeCD) Serial.printf("point %d: T=%.4f us (tc=%.4f td=%.4f)  ref=%.2f pF\n", np - 1, t, lastTc, lastTd, pf);
  else Serial.printf("point %d: t=%.4f us  ref=%.2f pF\n", np - 1, t, pf);
}

void fitLine() {
  if (np < 2) { Serial.println("ต้องมีอย่างน้อย 2 จุด (tare + ref อย่างน้อย 1 ตัว)"); return; }
  double mt = 0, mc = 0;
  for (int i = 0; i < np; i++) { mt += ptT[i]; mc += ptC[i]; }
  mt /= np; mc /= np;
  double stt = 0, stc = 0;
  for (int i = 0; i < np; i++) { stt += (ptT[i] - mt) * (ptT[i] - mt); stc += (ptT[i] - mt) * (ptC[i] - mc); }
  if (stt <= 0) { Serial.println("fit ไม่ได้: เวลาทุกจุดเท่ากัน"); return; }
  calA = stc / stt;
  calB = mc - calA * mt;
  Serial.printf("pF = %.6f · t_us + %.4f   (ยังไม่ save)\n", calA, calB);
  Serial.println(" i     t_us     ref     pred   error");
  for (int i = 0; i < np; i++) {
    double p = toPf(ptT[i]);
    Serial.printf("%2d %8.4f %7.2f %8.3f %+7.3f\n", i, ptT[i], ptC[i], p, p - ptC[i]);
  }
}

void diag() {
  // ระดับ GPIO19 ตอน GPIO21 LOW / HIGH ค้าง: นับ HIGH และจำนวนครั้งที่สลับ (สลับเยอะ = ขาออกสั่น)
  for (int st = 0; st < 2; st++) {
    if (st) REG_WRITE(GPIO_OUT_W1TS_REG, BIT(PIN_CHARGE)); else REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE));
    delay(30);
    int highs = 0, flips = 0, prev = -1;
    for (int i = 0; i < 20000; i++) {
      int b = extiLevel();
      highs += b;
      if (prev >= 0 && b != prev) flips++;
      prev = b;
    }
    Serial.printf("diag: GPIO21 %s → GPIO19 HIGH %5.1f %% · สลับ %d ครั้ง\n", st ? "HIGH" : "LOW ", highs / 200.0, flips);
  }
  REG_WRITE(GPIO_OUT_W1TC_REG, BIT(PIN_CHARGE));
  // GPIO19 ลอยไหม (GPIO21 LOW อยู่): ค่าตาม pull ในชิป = ไม่มีอะไรขับขา
  auto burst = []() { int h = 0; for (int i = 0; i < 5000; i++) h += extiLevel(); return h / 50.0; };
  pinMode(PIN_EXTI, INPUT_PULLDOWN); delay(5); double pd = burst();
  pinMode(PIN_EXTI, INPUT_PULLUP);   delay(5); double pu = burst();
  pinMode(PIN_EXTI, INPUT);
  Serial.printf("  GPIO19 pull-down → %.0f %% · pull-up → %.0f %%%s\n", pd, pu,
                (pd < 5 && pu > 95) ? "  >> ลอย: สายขาวไม่ถึงขาออก หรือไม่มี pull-up ภายนอก" : "");
  Serial.println("  ปกติ: ระดับตอน LOW กับตอน HIGH ต้องต่างกัน (100 % กับ 0 % หรือกลับกัน) และสลับ 0 ครั้ง");
}

void handleSerial() {
  if (!Serial.available()) return;
#if SUBMIT
  // รุ่นส่งงาน: ไม่รับคำสั่ง (PuTTY ส่งทุกตัวอักษรทันที ถ้าเผลอพิมพ์จะไม่วัดเองและไม่บล็อกการอ่านปุ่ม)
  while (Serial.available()) Serial.read();
  return;
#endif
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line == "m") report();
  else if (line == "raw") {
    int nOk = 0; const char *edge = "";
    double t = measureUs(&nOk, &edge);
    if (t < 0) Serial.printf("raw: วัดไม่ได้ (สำเร็จ %d/%d, ขอบ %s) ลอง diag\n", nOk, NMEAS, edge);
    else if (modeCD) Serial.printf("raw: T=%.4f us (tc=%.4f td=%.4f) → %.3f pF  (ok %d/%d, cd)\n", t, lastTc, lastTd, toPf(t), nOk, NMEAS);
    else Serial.printf("raw: t=%.4f us  → %.3f pF  (ok %d/%d, %s, %s)\n", t, toPf(t), nOk, NMEAS, edge, usePoll ? "poll" : "irq");
  }
  else if (line == "diag") diag();
  else if (line == "tare") addPoint(0);
  else if (line.startsWith("ref ")) addPoint(line.substring(4).toFloat());
  else if (line == "list") { for (int i = 0; i < np; i++) Serial.printf("%2d t=%.4f us ref=%.2f pF\n", i, ptT[i], ptC[i]); }
  else if (line == "clear") { np = 0; Serial.println("ลบจุดแล้ว"); }
  else if (line == "fit") fitLine();
  else if (line == "save") { saveSettings(); Serial.println("saved"); }
  else if (line.startsWith("setcal ")) {
    // ตั้งสมการเอง (คำนวณนอกบอร์ด เช่นจากฟิสิกส์): setcal <a> <b> → pF = a·T + b แล้ว save
    String r = line.substring(7); r.trim();
    int sp = r.indexOf(' ');
    if (sp < 0) { Serial.println("ใช้: setcal <a> <b>"); return; }
    calA = r.substring(0, sp).toDouble();
    calB = r.substring(sp + 1).toDouble();
    saveSettings();
    Serial.printf("setcal: pF = %.6f · T + %.4f (saved)\n", calA, calB);
  }
  else if (line == "meas c" || line == "meas cd") {
    modeCD = (line == "meas cd");
    saveSettings();
    Serial.printf("meas = %s (saved) · ต้อง calibrate ใหม่\n", modeCD ? "cd (ชาร์จ+คาย, poll)" : "c (ชาร์จอย่างเดียว)");
  }
  else if (line == "tmode irq" || line == "tmode poll") {
    usePoll = (line == "tmode poll");
    saveSettings();
    Serial.printf("tmode = %s (saved) · เปลี่ยนวิธีจับเวลาแล้วต้อง calibrate ใหม่\n", usePoll ? "poll" : "irq");
  }
  else if (line == "show") {
    Serial.printf("pF = %.6f · t_us + %.4f · LED GPIO%d · CPU %lu MHz · NMEAS %d · tmode %s · meas %s\n",
                  calA, calB, ledPin, (unsigned long)cpuMhz, NMEAS, usePoll ? "poll" : "irq", modeCD ? "cd" : "c");
    Serial.printf("ปุ่ม GPIO%d = %s · GPIO19 = %s\n", PIN_BTN, digitalRead(PIN_BTN) ? "ปล่อย" : "กด", extiLevel() ? "HIGH" : "LOW");
  }
  else if (line.startsWith("led ")) {
    ledPin = line.substring(4).toInt(); pinMode(ledPin, OUTPUT); saveSettings();
    Serial.printf("LED = GPIO%d (saved)\n", ledPin); ledOn(true); delay(500); ledOn(false);
  }
  else if (line == "plot") {
    while (!Serial.available()) {
      double t = measureUs();
      if (t >= 0) Serial.printf("t_us:%.4f pF:%.3f\n", t, toPf(t));
    }
    while (Serial.available()) Serial.read();
  }
}

// ---------- ปุ่ม: กด 1 ครั้ง = วัด 1 ครั้ง (LOW ต่อเนื่อง 15 ms · ต้องปล่อย 100 ms ก่อนรับครั้งใหม่) ----------
const uint32_t PRESS_MS = 15, RELEASE_MS = 100;
bool armed = false;
uint32_t lowSince = 0, highSince = 0;

void handleButton() {
  bool pressed = (digitalRead(PIN_BTN) == LOW);
  uint32_t now = millis();
  if (pressed) {
    highSince = 0;
    if (!lowSince) lowSince = now;
    if (armed && now - lowSince >= PRESS_MS) { armed = false; report(); }
  } else {
    lowSince = 0;
    if (!highSince) highSince = now;
    if (!armed && now - highSince >= RELEASE_MS) armed = true;
  }
}

void setup() {
  Serial.begin(BAUD);
  delay(500);
  cpuMhz = getCpuFrequencyMhz();
  pinMode(PIN_CHARGE, OUTPUT);
  digitalWrite(PIN_CHARGE, LOW);
  pinMode(PIN_EXTI, INPUT);
  pinMode(PIN_BTN, INPUT_PULLUP);
  loadSettings();
  pinMode(ledPin, OUTPUT);
  ledOn(false);
  const esp_timer_create_args_t ta = {.callback = ledOffCb, .arg = nullptr, .dispatch_method = ESP_TIMER_TASK, .name = "led", .skip_unhandled_events = false};
  esp_timer_create(&ta, &ledTimer);
  // ปิดบรรทัดขยะจาก ROM ตอนบูต (ส่งที่ 115200) ผลวัดครั้งแรกจะได้ขึ้นบรรทัดใหม่ ไม่ให้ตัวถอด UTF-8 กลืน " ตัวแรก
  Serial.print("\r\n");
#if !SUBMIT
  Serial.println("TGR-23 C meter (WROOM) ready: กดปุ่มเพื่อวัด (คำสั่ง: m raw diag tare ref list clear fit save show tmode led plot)");
#endif
}

void loop() {
  handleButton();
  handleSerial();
  delay(1);
}
