"""Phone mock-ups for residents: pause notice, override and weekly summary, in English and Tamil.

    python scripts/make_mockups.py            # writes docs/design/*.html and renders *.png with Chrome

Every figure on the screens comes from outputs/ (results.json, numbers.json) or config/city.yaml,
so the mock-ups follow the model when it changes. They are design mock-ups, not a running app.
Set CHROME_PATH to choose a browser; without one the HTML is written and the PNGs are skipped.
"""
from __future__ import annotations

import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "design"


def figures() -> dict:
    res = json.loads((ROOT / "outputs" / "results.json").read_text(encoding="utf-8"))
    cfg = yaml.safe_load((ROOT / "config" / "city.yaml").read_text(encoding="utf-8"))
    fair = res["fairness_stress_week"]
    wk = res["pilot_feeder_weekly_seed1"]["stress"]["gridsetu"]
    pf = cfg["pilot_feeder"]
    start, end = pf["evening_window"]
    return {"start": start, "end": end,
            "lifeline_w": round(pf["lifeline"]["min_kw_per_home"] * 1000),
            "mean_h": f"{fair['mean_hours_if_curtailed']:.1f}",
            "max_h": f"{fair['max_household_hours']:.1f}",
            "homes_shared": f"{fair['households_ever_curtailed']:,}",
            "homes_shiftable": f"{fair['households_with_shiftable_load']:,}",
            "overrides": f"{fair['refusals']:,}",
            "crit_h": f"{wk['critical_outage_hours']:.1f}"}


T = {
    "en": {
        "lang": "en", "app": "GridSetu", "time": "17:02",
        "pause_tag": "Today, {start} to {end}",
        "pause_title": "Short supply this evening",
        "pause_body": "Your AC or water heater may be paused for a short time. Lights, fans, the fridge and the TV stay on.",
        "pause_why_h": "Why?",
        "pause_why": "The city is short of power. Pausing a few appliances in turn keeps every home on, and the clinic, "
                     "school and water pump never go dark.",
        "pause_btn": "I need it now: don't pause",
        "pause_sms": "Or reply STOP to the SMS",
        "pause_fair": "Homes paused least so far go first. You can override at any time; it is recorded, never refused.",
        "ov_time": "18:15",
        "ov_title": "Done. Your water heater is back on",
        "ov_body": "Your override is recorded, not refused. The next home in the rotation covers for you this evening.",
        "ov_life_h": "If the DISCOM needs more power later",
        "ov_life": "Your home may go to the {lifeline_w} W lifeline instead of a blackout: lights, a fan and phone "
                   "charging stay on.",
        "ov_btn": "Back to my home",
        "wk_time": "Sunday",
        "wk_title": "Your week",
        "wk_sub": "A typical paused home in the simulated stress week",
        "wk_rows": [
            ("Your appliances were paused for", "{mean_h} h", "The most any home was paused: {max_h} h"),
            ("Homes that shared the pauses", "{homes_shared}", "of {homes_shiftable} homes with an appliance that can wait"),
            ("Overrides, all honoured", "{overrides}", "on the whole feeder this week"),
            ("Clinic, school and water pump without power", "{crit_h} h", "they run from the community battery"),
        ],
        "wk_foot": "Next week the homes paused least go first. Questions: your local operator or the residents' committee.",
        "caption": "English",
    },
    "ta": {
        "lang": "ta", "app": "கிரிட்சேது", "time": "17:02",
        "pause_tag": "இன்று, {start} முதல் {end} வரை",
        "pause_title": "இன்று மாலை மின்சாரப் பற்றாக்குறை",
        "pause_body": "உங்கள் ஏசி அல்லது வாட்டர் ஹீட்டர் சிறிது நேரம் நிறுத்தப்படலாம். விளக்குகள், மின்விசிறிகள், "
                      "ஃப்ரிட்ஜ், டிவி தொடர்ந்து இயங்கும்.",
        "pause_why_h": "ஏன்?",
        "pause_why": "நகரில் மின்சாரம் குறைவாக உள்ளது. சில சாதனங்களை முறைப்படி சிறிது நேரம் நிறுத்துவதால் எல்லா "
                     "வீடுகளுக்கும் மின்சாரம் கிடைக்கும்; சுகாதார நிலையம், பள்ளி, குடிநீர் பம்ப் ஒருபோதும் இருளில் இருக்காது.",
        "pause_btn": "இப்போது தேவை: நிறுத்த வேண்டாம்",
        "pause_sms": "அல்லது SMS-க்கு STOP என்று பதில் அனுப்பவும்",
        "pause_fair": "இதுவரை குறைவாக நிறுத்தப்பட்ட வீடுகள் முதலில். நீங்கள் எப்போது வேண்டுமானாலும் மறுக்கலாம்; "
                      "அது பதிவு செய்யப்படும், ஒருபோதும் நிராகரிக்கப்படாது.",
        "ov_time": "18:15",
        "ov_title": "சரி. உங்கள் வாட்டர் ஹீட்டர் மீண்டும் இயங்குகிறது",
        "ov_body": "உங்கள் மறுப்பு பதிவு செய்யப்பட்டது; அது நிராகரிக்கப்படவில்லை. இன்று மாலை சுழற்சியில் அடுத்த வீடு "
                   "உங்களுக்குப் பதிலாக உதவும்.",
        "ov_life_h": "பின்னர் மின்வாரியத்துக்கு கூடுதல் மின்சாரம் தேவைப்பட்டால்",
        "ov_life": "மின்தடைக்குப் பதிலாக உங்கள் வீடு {lifeline_w} வாட் அடிப்படை மின்சாரத்தில் இயங்கலாம்: விளக்குகள், "
                   "ஒரு மின்விசிறி, போன் சார்ஜிங் தொடர்ந்து இயங்கும்.",
        "ov_btn": "என் வீட்டுப் பக்கத்துக்குத் திரும்பு",
        "wk_time": "ஞாயிறு",
        "wk_title": "உங்கள் வாரம்",
        "wk_sub": "உருவகப்படுத்தப்பட்ட நெருக்கடி வாரத்தில் நிறுத்தப்பட்ட ஒரு சராசரி வீடு",
        "wk_rows": [
            ("உங்கள் சாதனங்கள் நிறுத்தப்பட்ட நேரம்", "{mean_h} மணி", "எந்த வீடும் அதிகபட்சம் நிறுத்தப்பட்டது: {max_h} மணி"),
            ("நிறுத்தங்களைப் பகிர்ந்த வீடுகள்", "{homes_shared}", "காத்திருக்கக்கூடிய சாதனம் உள்ள {homes_shiftable} வீடுகளில்"),
            ("மறுப்புகள், அனைத்தும் ஏற்கப்பட்டன", "{overrides}", "இந்த வாரம் முழு ஃபீடரிலும்"),
            ("சுகாதார நிலையம், பள்ளி, குடிநீர் பம்ப் மின்சாரம் இல்லாத நேரம்", "{crit_h} மணி",
             "இவை சமூக பேட்டரியில் இயங்குகின்றன"),
        ],
        "wk_foot": "அடுத்த வாரம் குறைவாக நிறுத்தப்பட்ட வீடுகள் முதலில். கேள்விகளுக்கு: உங்கள் உள்ளூர் இயக்குநர் அல்லது "
                   "குடியிருப்போர் குழு.",
        "caption": "தமிழ்",
    },
}

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: Inter, "Segoe UI", "Nirmala UI", "Noto Sans Tamil", Arial, sans-serif; background: #EEF1F5;
       color: #111827; width: 880px; padding: 28px 36px 22px; }
:lang(ta) { font-family: "Nirmala UI", "Noto Sans Tamil", "Latha", sans-serif; }
.row { display: flex; gap: 40px; justify-content: center; }
figure { display: flex; flex-direction: column; align-items: center; gap: 10px; }
figcaption { font-size: 14px; color: #4B5563; font-weight: 600; }
.phone { width: 360px; height: 800px; border-radius: 44px; background: #0F172A; padding: 12px;
         box-shadow: 0 18px 40px rgba(15, 23, 42, .25); }
.screen { width: 100%; height: 100%; border-radius: 34px; background: #F8FAFC; overflow: hidden;
          display: flex; flex-direction: column; }
.status { display: flex; justify-content: space-between; padding: 14px 24px 6px; font-size: 13px; font-weight: 600; }
.bar { display: flex; align-items: center; gap: 10px; padding: 8px 20px 14px; border-bottom: 1px solid #E5E7EB; }
.logo { width: 30px; height: 30px; border-radius: 9px; background: #0F766E; color: white; display: grid;
        place-items: center; font-weight: 700; font-size: 15px; }
.app { font-weight: 700; font-size: 16px; }
.body { padding: 18px 20px; display: flex; flex-direction: column; gap: 14px; flex: 1; }
.tag { align-self: flex-start; background: #FEF3C7; color: #92400E; font-size: 12.5px; font-weight: 600;
       padding: 5px 10px; border-radius: 999px; }
h1 { font-size: 22px; line-height: 1.25; letter-spacing: -.01em; }
:lang(ta) h1 { font-size: 18px; line-height: 1.4; letter-spacing: 0; }
p { font-size: 14.5px; line-height: 1.5; color: #374151; }
:lang(ta) p { font-size: 12.5px; line-height: 1.55; }
:lang(ta) .body { gap: 11px; }
:lang(ta) .foot, :lang(ta) .small, :lang(ta) .sub { font-size: 11.5px; line-height: 1.45; }
.card { background: white; border: 1px solid #E5E7EB; border-radius: 16px; padding: 13px 15px; }
.card h2 { font-size: 13.5px; margin-bottom: 4px; }
.btn { background: #0F766E; color: white; text-align: center; font-weight: 600; font-size: 15px; padding: 13px;
       border-radius: 14px; }
:lang(ta) .btn { font-size: 13.5px; }
.ghost { background: white; color: #0F766E; border: 1.5px solid #0F766E; }
.small { font-size: 12.5px; color: #6B7280; text-align: center; }
.foot { margin-top: auto; font-size: 12.5px; color: #6B7280; line-height: 1.5; }
.ok { width: 54px; height: 54px; border-radius: 50%; background: #CCFBF1; color: #0F766E; display: grid;
      place-items: center; font-size: 30px; font-weight: 700; }
.stat { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.stat .k { font-size: 13.5px; font-weight: 600; }
:lang(ta) .stat .k { font-size: 12px; line-height: 1.4; }
:lang(ta) .stat .v { font-size: 19px; }
.stat .v { font-size: 22px; font-weight: 700; color: #0F766E; white-space: nowrap; }
.sub { font-size: 12px; color: #6B7280; margin-top: 3px; }
.note { text-align: center; font-size: 12.5px; color: #6B7280; margin-top: 16px; }
"""


def e(s: str) -> str:
    return html.escape(s)


def frame(t: dict, time: str, inner: str) -> str:
    return (f'<figure lang="{t["lang"]}"><div class="phone"><div class="screen">'
            f'<div class="status"><span>{e(time)}</span><span>4G ▮▮▮</span></div>'
            f'<div class="bar"><div class="logo">G</div><div class="app">{e(t["app"])}</div></div>'
            f'<div class="body">{inner}</div></div></div><figcaption>{e(t["caption"])}</figcaption></figure>')


def pause(t: dict, f: dict) -> str:
    return frame(t, t["time"], f"""
      <div class="tag">{e(t["pause_tag"].format(**f))}</div>
      <h1>{e(t["pause_title"])}</h1>
      <p>{e(t["pause_body"])}</p>
      <div class="card"><h2>{e(t["pause_why_h"])}</h2><p>{e(t["pause_why"])}</p></div>
      <div class="btn">{e(t["pause_btn"])}</div>
      <div class="small">{e(t["pause_sms"])}</div>
      <div class="foot">{e(t["pause_fair"])}</div>""")


def override(t: dict, f: dict) -> str:
    return frame(t, t["ov_time"], f"""
      <div class="ok">✓</div>
      <h1>{e(t["ov_title"])}</h1>
      <p>{e(t["ov_body"])}</p>
      <div class="card"><h2>{e(t["ov_life_h"])}</h2><p>{e(t["ov_life"].format(**f))}</p></div>
      <div class="btn ghost" style="margin-top:auto">{e(t["ov_btn"])}</div>""")


def weekly(t: dict, f: dict) -> str:
    rows = "".join(f'<div class="card"><div class="stat"><span class="k">{e(k)}</span>'
                   f'<span class="v">{e(v.format(**f))}</span></div><div class="sub">{e(s.format(**f))}</div></div>'
                   for k, v, s in t["wk_rows"])
    return frame(t, t["wk_time"], f"""
      <h1>{e(t["wk_title"])}</h1>
      <div class="sub" style="margin-top:-8px">{e(t["wk_sub"])}</div>
      {rows}
      <div class="foot">{e(t["wk_foot"])}</div>""")


SCREENS = {"pause_notice": ("Pause notice", pause), "override": ("Override", override),
           "weekly_summary": ("Weekly summary", weekly)}


def page(name: str, f: dict) -> str:
    title, fn = SCREENS[name]
    note = ("Design mock-up, not a running app. Figures are from the simulated stress week "
            "(outputs/results.json) and config/city.yaml.")
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>GridSetu: {e(title)}</title>'
            f'<style>{CSS}</style></head><body><div class="row">{fn(T["en"], f)}{fn(T["ta"], f)}</div>'
            f'<div class="note">{e(note)}</div></body></html>')


def chrome() -> str | None:
    c = os.environ.get("CHROME_PATH")
    if c:
        return c
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if Path(p).exists():
            return p
    return shutil.which("chromium") or shutil.which("google-chrome")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    f = figures()
    exe = chrome()
    for name in SCREENS:
        h = OUT / f"{name}.html"
        h.write_text(page(name, f), encoding="utf-8")
        if exe:
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                            "--window-size=880,920", f"--screenshot={OUT / (name + '.png')}", h.resolve().as_uri()],
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"wrote {len(SCREENS)} mock-ups to {OUT}" + ("" if exe else " (HTML only: no Chrome found)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
