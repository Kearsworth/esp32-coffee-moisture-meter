# ESP32 Capacitance & Coffee-Bean Moisture Meter

**TESA Top Gun Rally #20 · Track 1 "Precision Sensing" · Team TGR-23** (KMITL Chumphon, Thailand, 15–21 Nov 2026)
[ภาษาไทย](README.th.md)

A picofarad capacitance meter and a green-coffee moisture meter, built in four days from an ESP32 and a small kit of parts handed out by the organizers (one LM393 comparator, a 1 MΩ resistor, a pot, two PCB plates in a plastic box). Both were judged on site against reference instruments: an Agilent LCR meter for capacitance and a commercial grain-moisture meter for the coffee.

![The moisture meter: PCB-plate sensor box (left), ESP32 + LM393 on a breadboard (right), fixed on one base](images/device-overview.jpg)

## Highlights
- **Capacitance from timing, not voltage.** The ESP32 times both the charge and the discharge of the sensor through 1 MΩ against a comparator threshold. Summing the two cancels the supply voltage and cuts sensitivity to threshold drift about 8×. Result: **0.003 pF resolution, ±0.009 pF repeatability, linear to 50 pF (leave-one-out MAE 0.16 pF), ~0.9 s per reading.**
- **Measured the error budget before choosing a method.** Every source of drift was quantified on the real hardware: laptop charger (+0.3 pF offset, 5–20× noise), nearby objects and people (0.1 pF), a loose sensor plate (up to 1 pF), heaped vs. levelled beans (0.9 %MC), air-conditioned room vs. outdoors (0.5–0.9 %MC).
- **Calibrated where it would be tested.** When the test site turned out to be outdoors, the calibration was redone there, after the beans had reached air temperature.
- **Auto-tare without extra button presses.** While idle, the firmware keeps measuring the empty box and tracks its baseline (median of the last 9 stable readings), freezes it when beans arrive, and starts a fresh baseline when the box is emptied for the second sample. A button press aborts the background measurement so the required 200 ms LED flash stays in sync with the press.

## Results on test day
![Measuring at the judges' table: PuTTY on the organizers' PC](images/test-table.jpg)

| Sample | Reference meter (mean of 5) | This meter, 5 presses | Error | %Error · %RMSE |
|---|---|---|---|---|
| 1 | 7.30 % | 7.03, 7.03, 7.04, 7.05, 7.04 | −0.26 %MC | 3.6 % |
| 2 | 10.52 % | 12.41, 12.45, 12.43, 12.45, 12.44 | +1.92 %MC | 18.2 % |

Repeatability on the day was 0.02–0.04 %MC across five presses, with a ~1 s response. Sample 2 is the miss. It produced a *larger* capacitance change than the 11.3 % calibration bag even though the reference meter rated it drier. A monotonic calibration curve cannot map that, so the error comes from how the test sample differed from the calibration beans, not from the instrument. The likeliest causes are a freshly re-dried sample that was still warm, or moisture not yet even between bean surface and core. Capacitive sensing reacts strongly to both, and wetter beans react more, which matches sample 1 landing close and sample 2 reading high.

## How it works
```
3V3 ──[pot]── GND
         │ Vref ≈ 1.56 V
         └──────────────────► LM393 IN+  (pin 3)

GPIO21 ──[1 MΩ]──┬──────────► LM393 IN−  (pin 2)   node Vc
                 │
                 Cx ── GND     (round 1: capacitor · round 2: two PCB plates, 1.1 cm apart)

LM393 OUT (open collector) ──┬── 2 kΩ ── 3V3
                             └──► GPIO19
Button GPIO23 → GND · on-board LED GPIO2 · ESP32 WROOM DevKit
```

```
T = t_charge + t_discharge = R·C·ln(1 / (α(1 − α))),   α = Vref / Vcc
```
Each reading is 200 charge/discharge cycles timed by polling the GPIO register with interrupts off (240 MHz cycle counter), followed by a 10 % trimmed mean.

**Moisture.** Wetter beans have a higher permittivity, so ΔC = C(beans) − C(empty box) rises with moisture. Three reference bags (6.9 %, 11.3 %, 14.4 %) were each poured several times. The final curve averages a piecewise-linear fit and a series-mixing (beans plus air gaps) model, both passing through the three bag means. Two shapes were rejected with reasons: a straight line, which was off by 4 %MC when one bag was left out, and a quadratic in ΔC, which goes flat at the dry end and is not physical. The curve ships in firmware as a 37-point lookup table.

![Calibration table vs. every pour](images/calibration.jpg)

## How the work was done
I built and debugged the hardware, ran every experiment, and made the design calls. The firmware and analysis scripts were written in pair-programming with an AI assistant (Claude Code). I reviewed the changes, and every upload to the board needed my approval.
- One tmux workspace held commands, a timestamped serial logger, and a live results table.
- Experiment loop: I poured and levelled the beans, then typed `ok`. The assistant took the readings, summarized them and proposed the next step.
- Raw data and scripts are in [`data/`](data/). The tools used on site are in [`tools/`](tools/).

## Repository
| Path | Contents |
|---|---|
| [`firmware/m1_cmeter_wroom`](firmware/m1_cmeter_wroom) | Capacitance meter as submitted (18 Nov) |
| [`firmware/m1_moisture_wroom`](firmware/m1_moisture_wroom) | Moisture meter as submitted (20 Nov) |
| [`tools/`](tools) | arduino-cli compile/upload scripts, serial logger, live calibration table, tmux workspace |
| [`data/`](data) | Raw measurements from 19 Nov and the scripts that build the table and the chart |
| [`images/lcr/`](images/lcr) | Organizer LCR-meter readings of the kit capacitors |
| [`docs/rules-track1.pdf`](docs/rules-track1.pdf) | Competition rules for Track 1 (Thai) |

Arduino-ESP32 core 3.x · board "ESP32 Dev Module" · serial at 9600 baud.

## What I would do differently
1. Get more than three reference moisture levels. With three points, the curve between them is a guess.
2. Find out how the test samples are prepared and how warm they are when measured, and calibrate under those conditions.
3. Keep the habit that worked: measure the size of each error source before choosing a method.
