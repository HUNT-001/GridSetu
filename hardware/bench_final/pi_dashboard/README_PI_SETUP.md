# GridSetu bench + Raspberry Pi 5 dashboard: setup steps

**How it fits together**

```
ESP32-S3 (all control + safety) ──USB cable──► Raspberry Pi 5 (dashboard) ──HDMI──► monitor
                                                        └──Wi-Fi──► laptop browser (optional, for recording)
```

The ESP32 still does everything: the profile, the GridSetu controller, the breaker, the watchdog and the E-stop latch.
The Pi only **shows** the bench and **sends the same one-letter commands** you type in the Serial Monitor.
If the Pi, the cable or the dashboard fails, the bench keeps running safely, exactly as before.

## What you need

| Item | Note |
|---|---|
| Raspberry Pi 5 | 4 GB or 8 GB |
| Official 27 W USB-C power supply (5 V, 5 A) | Weaker phone chargers make the Pi limit its USB ports |
| microSD card, 32 GB or larger | |
| Monitor + **micro-HDMI** to HDMI cable | The Pi 5 has micro-HDMI ports (use HDMI0, next to the power port) |
| USB keyboard and mouse | For setup only |
| The ESP32's USB data cable | The same one you use with the laptop |
| Internet (Wi-Fi or phone hotspot) | Only for the one-time install |

**Exact commands, step by step: see `QUICKSTART_PI.txt` in this folder.**

## Lamps as built

| Lamp | Relay | Watts | Role |
|---|---|---|---|
| L1, L2 | feeder | 100, 60 | always on (base load) |
| L5, L6, L7 | R4, R5, R6 | 24, 24, 30 | household groups G1, G2, G3 |
| **L3** | **R7** | **40** | **battery stand-in** (off = the virtual battery is supplying) |
| **L4** | **R8** | **60** | **evening load** |
| – | R3 | – | spare, nothing connected |
| L8 | lab UPS socket | 30 | clinic, school, pump (critical, meter M2) |

Safe start about 270 W (under the 291 W target), evening peak about 330 W against the 300 W limit.
Tested in the simulator with these lamps (and with every lamp 5% above or below), slow and fast meters and early or late B1 presses: 32 runs, 0 problems.
The B1 prompt comes during the big DISCOM call (call-2), when the groups are paused for the DISCOM: the resident's override wins even then.

## Step 1. Flash the SD card (on your laptop)

1. Install **Raspberry Pi Imager** from raspberrypi.com/software.
2. Choose device **Raspberry Pi 5**, OS **Raspberry Pi OS (64-bit)** (the one *with* desktop), and your SD card.
3. When it asks about OS customisation, click **Edit settings**:
   - Hostname: `gridsetu`
   - Username and password: choose your own and write them down
   - Wi-Fi: your hotspot or lab Wi-Fi name and password, country **IN**
   - Services tab: enable SSH (optional)
4. Write the card, put it in the Pi, connect monitor, keyboard, mouse, then power.
   The first boot takes a few minutes.

## Step 2. Flash the new ESP32 firmware (on your laptop, Arduino IDE)

1. Open `firmware/gridsetu_pi_bench/gridsetu_pi_bench.ino`.
2. Use the **same board settings as before** (ESP32S3 Dev Module, the same USB port and "USB CDC On Boot" setting that already works for you).
3. Upload. Open the Serial Monitor (115200, Newline) and check:
   - type `h`: the help now has the line `1 2 3 override G1 G2 G3 from the dashboard | j telemetry on | k telemetry off`
   - type `j`: a `J,{...}` line appears every second
   - type `k`: they stop
4. **Close the Serial Monitor.** Only one program can use the ESP32's port at a time.

Everything you know still works: `c b g f i x r s h`, the D/E/S lines and the three buttons are unchanged,
and the full runs give exactly the same results as before (checked line by line in the simulator).
New:
- `d`: the **80-second demo** for the video (below)
- `1`, `2`, `3`: a household override from the dashboard (the same as pressing B1, B2, B3)
- `j` / `k`: telemetry for the dashboard on / off (the Pi sends `j` itself)

## Step 3. Install the dashboard (on the Pi)

1. Copy the `gridsetu_pi` folder to the Pi (USB stick, or download the zip on the Pi), for example into `/home/<you>/gridsetu_pi`.
2. Open **Terminal** on the Pi and run:

   ```bash
   cd ~/gridsetu_pi
   bash install.sh --kiosk
   ```

   This installs two packages (Flask and pyserial), copies the dashboard to `~/gridsetu_dashboard`,
   makes it start at every boot, and makes the browser open it full-screen at login.
   It ends with `DONE. Dashboard: http://localhost:8080 ...`

## Step 4. Connect and check

1. Plug the ESP32's USB cable into any USB port on the Pi.
   The ESP32 may restart once when it is first connected: the relays click and the bench boots into its safe start (feeder closed, all homes on). That is normal. **Never plug it in or unplug it during a run.**
2. Open Chromium and go to `http://localhost:8080` (or just reboot: the kiosk opens it by itself).
3. Top right should show **ESP32: online (ttyACM0)** (or ttyUSB0). The feeder power and the lamp panel update every second.
4. Press **Calibrate lamps** once. The chip changes to **calibration MEASURED**.

## Step 5. Run the demo from the dashboard

Order: **Calibrate → Baseline run → GridSetu run → Fail-safe test → Grid-loss test**.

- Every run asks for confirmation, and the buttons lock while a run is going (only **Stop run** and the override buttons work).
- During the GridSetu run a blue banner says **PRESS BUTTON B1 NOW**: press the real button on the bench.
  The **Resident override G1/G2/G3** buttons do the same from the screen, like a resident's phone app.
- After Baseline and GridSetu, the **Result on this bench** table fills in: trips, seconds above 300 W, highest reading, fairness, overrides.
  Only runs that finish count. A stopped or aborted run never replaces a result.
- E-stop / MCB / RCCB opened: a red banner, all relays latched off, run buttons locked. Fix the cause, then press **Re-arm**.

**Test results panel.** The dashboard checks each test case from the ESP32's own log lines and marks it PASS or FAIL with the measured numbers:

| # | Test | PASS when |
|---|---|---|
| 1 | Calibration | every switched lamp adds 5 W or more, L3 (battery stand-in) adds 15 W or more, and L1 + L2 read under 190 W |
| 2 | Baseline evening | the feeder trips at least once (the problem is reproduced) |
| 3 | GridSetu evening | 0 trips and 0 fairness violations |
| 4 | DISCOM calls (MOCK) | it never accepts more than the feeder can offer, and declines the rest |
| 5 | Fail-safe | every home is restored within 6 s of the controller stopping |
| 6 | Grid loss | the critical load L8 stays above 5 W for the whole outage |
| 7 | Emergency stop | no relay closes between the latch and the deliberate Re-arm |

To check the E-stop, press it during any run, release it, wait a few seconds, then press **Re-arm**.
Before recording the final video, press **Clear results** so that only the runs you film are shown. The log files are kept.

## Step 5b. The 80-second demo for the video

Press **🎬 80-second demo** (or type `d`). It runs every case back to back, about 68 s, then asks for the E-stop:

| Bench time | Step | What happens (watch the lamps and the screen) | Say |
|---|---|---|---|
| 0-18 s | 1/4 Baseline | L3 + L4 come on at 4 s, M1 goes over 300 W, the breaker opens about 11 s, the feeder goes dark (L8 stays lit), recloses about 17 s | "Today: the evening peak trips the whole feeder." |
| 20-42 s | 2/4 GridSetu | Call-1 (MOCK, 30 W) accepted at 1 s. Same peak at 4 s: L3 goes off (battery), one group pauses, M1 stays under 300 W. **Press B1 at the blue prompt (during call-2, about 20 s into this step)**: G1 comes straight back on. Call-2 (200 W) at 19 s: accepts what it can, declines the rest | "Same evening with GridSetu: no trip, fair pauses, the resident's override always wins, and it never promises the DISCOM more than it has." |
| 44-54 s | 3/4 Fail-safe | The controller stops itself at 3 s; 2 s later every home is back on | "If our controller dies, the homes come back on by themselves." |
| 56-66 s | 4/4 Grid loss | The feeder goes dead from 2 s to 7 s; L8 (clinic, school, pump) stays lit | "The critical load never goes dark." |
| about 68 s | E-stop | A blue prompt asks for the E-stop: press it, everything latches off, release it, nothing restarts; press **Re-arm** | "Safety: nothing restarts by itself." |

A purple **DEMO MODE** banner stays on screen the whole time: the clock is compressed (1 s = 4 simulated minutes,
breaker after 6 s over the limit). The meters, relays, controller and protections are the real ones.
The demo has been tested in the simulator with meter lags of 0.5-1.3 s, B1 pressed 0.3-4 s after the prompt, and 20-25 W lamps:
the baseline trips and GridSetu has 0 trips and 0 fairness violations every time.

**Measured numbers for the deck and the form come from the full runs** (Baseline, GridSetu, Fail-safe, Grid-loss buttons), not from the demo.
The test panel and the result table say "DEMO timing" when a result came from the demo.

**Recording:** Calibrate once, press **Clear results**, then start the phone camera and the screen recording, clap, and press the demo button.
Do a full practice demo first.

## Step 6. Logs for the deck and the form

Every run is saved on the Pi in `~/gridsetu_logs/` as `<date>_<time>_<mode>.log` (the D, E and S lines, exactly as the ESP32 printed them).
Download them from **Saved run logs** at the bottom of the dashboard, or copy the folder to a USB stick.
Send the baseline and GridSetu logs to fill slide 9 and the form with measured numbers.

## Watching or recording from a laptop

With the laptop on the same Wi-Fi or hotspot as the Pi, open `http://gridsetu.local:8080`.
If that name does not work, run `hostname -I` on the Pi and use that address, e.g. `http://192.168.43.57:8080`.
Lab or college Wi-Fi often blocks one device from reaching another; a phone hotspot avoids that.
For the video, screen-record this browser window (OBS) next to your phone footage of the bench.

## Troubleshooting

| What you see | What to do |
|---|---|
| `ESP32: offline` | Run `ls /dev/ttyACM* /dev/ttyUSB*` in Terminal. Nothing listed: try another cable (some are charge-only) or port. |
| Online but no numbers | Close the Arduino IDE Serial Monitor if it is open on the Pi. Then `sudo systemctl restart gridsetu-dashboard`. |
| Dashboard page does not open | `systemctl status gridsetu-dashboard` and `journalctl -u gridsetu-dashboard -n 50` |
| Wrong port picked (two USB serial devices) | `sudo systemctl edit gridsetu-dashboard`, add `[Service]` and `Environment=GRIDSETU_PORT=/dev/ttyACM0`, save, restart |
| Kiosk does not open at login | Open Chromium yourself and press F11 for full screen. Check `~/.config/labwc/autostart` has the localhost:8080 line. |
| Leave the kiosk | Alt+F4 |
| A low-voltage warning on the Pi screen | Use the official 27 W supply |

**Safety:** the Pi sits on the low-voltage side only. Keep it away from the mains terminals, and connect nothing to its GPIO pins. It talks to the bench only through the ESP32's USB cable.
