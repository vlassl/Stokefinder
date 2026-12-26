#!/usr/bin/env python3
"""Historikfångaren för The Endless Stokefinder.

Hämtar utfallet per timme (vågor från ECMWF och ICON samt vind) för appens
sju punkter från Open-Meteo och sparar det i historik/<punkt>/<ÅÅÅÅ-MM>.csv.
Körs av .github/workflows/historik.yml. Bara Pythons standardbibliotek.

Varje körning hämtar de senaste dygnen och skriver över de timmarna, så en
missad körning lagas av nästa. Äldre rader rörs aldrig. Tider är UTC.
"""
import csv, json, os, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone

# Samma punkter som SPOTS i index.html – ändras de där ska de ändras här.
PUNKTER = {
    "toro":      ("Torö",              58.387,     17.858),
    "norr":      ("North of the Wall", 60.8760293, 17.9537456),
    "roro":      ("Rörö",              57.9042090, 11.0144129),
    "asa":       ("Åsa",               57.1492974, 11.8591082),
    "kullaberg": ("Kullaberg",         56.3926432, 12.1498865),
    "kaseberga": ("Kåseberga",         55.3479941, 14.0486766),
    "vik":       ("Vik",               55.6499695, 14.3892303),
}
DAGAR_BAKAT = int(os.environ.get("DAGAR_BAKAT", "3"))   # 10 första gången ger tio dagars start
KOLUMNER = ["tid_utc", "ec_hs", "ec_dir", "ec_per", "ic_hs", "ic_dir", "ic_per", "vind_ms", "vind_dir"]
ROT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "historik")


def hamta(url, forsok=4):
    for n in range(forsok):
        try:
            with urllib.request.urlopen(url, timeout=40) as r:
                return json.load(r)["hourly"]
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
            if n == forsok - 1:
                print(f"  misslyckades: {e}", file=sys.stderr)
                return None
            time.sleep(5 * (n + 1))


def fmt(v, dec):
    return "" if v is None else f"{v:.{dec}f}"


def punkt(lat, lon, nu):
    q = (f"latitude={lat}&longitude={lon}&past_days={DAGAR_BAKAT}&forecast_days=1"
         "&timezone=GMT&timeformat=unixtime")
    mar = "https://marine-api.open-meteo.com/v1/marine?" + q + "&hourly=wave_height,wave_direction,wave_period&models="
    ec = hamta(mar + "ecmwf_wam025"); time.sleep(1)
    ic = hamta(mar + "ewam"); time.sleep(1)
    vi = hamta("https://api.open-meteo.com/v1/forecast?" + q + "&hourly=wind_speed_10m,wind_direction_10m&wind_speed_unit=ms")
    rader = {}

    def lagg(h, falt):
        if not h:
            return
        for i, t in enumerate(h["time"]):
            if t > nu:                      # bara timmar som har varit
                break
            r = rader.setdefault(t, {})
            for kol, nyckel, dec in falt:
                r[kol] = fmt(h[nyckel][i], dec)

    lagg(ec, [("ec_hs", "wave_height", 2), ("ec_dir", "wave_direction", 0), ("ec_per", "wave_period", 1)])
    lagg(ic, [("ic_hs", "wave_height", 2), ("ic_dir", "wave_direction", 0), ("ic_per", "wave_period", 1)])
    lagg(vi, [("vind_ms", "wind_speed_10m", 1), ("vind_dir", "wind_direction_10m", 0)])
    return rader


def spara(nyckel, rader):
    """Slår ihop nya rader med månadsfilerna. Returnerar antal ändrade rader."""
    per_manad = {}
    for t, r in rader.items():
        if not any(r.values()):
            continue
        d = datetime.fromtimestamp(t, timezone.utc)
        per_manad.setdefault(d.strftime("%Y-%m"), {})[d.strftime("%Y-%m-%dT%H:%MZ")] = r
    andrade = 0
    mapp = os.path.join(ROT, nyckel)
    os.makedirs(mapp, exist_ok=True)
    for manad, nya in per_manad.items():
        fil = os.path.join(mapp, manad + ".csv")
        gamla = {}
        if os.path.exists(fil):
            with open(fil, newline="", encoding="utf-8") as f:
                for rad in csv.DictReader(f):
                    gamla[rad["tid_utc"]] = rad
        for tid, r in nya.items():
            ny = {"tid_utc": tid, **{k: "" for k in KOLUMNER[1:]}}
            if tid in gamla:                # behåll värden som den här körningen saknar
                ny.update({k: v for k, v in gamla[tid].items() if k in ny})
            ny.update({k: v for k, v in r.items() if v != ""})
            if gamla.get(tid) != ny:
                andrade += 1
            gamla[tid] = ny
        with open(fil, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=KOLUMNER, lineterminator="\n")
            w.writeheader()
            for tid in sorted(gamla):
                w.writerow(gamla[tid])
    return andrade


def main():
    nu = int(time.time())
    os.makedirs(ROT, exist_ok=True)
    with open(os.path.join(ROT, "punkter.json"), "w", encoding="utf-8") as f:
        json.dump({k: {"namn": n, "lat": la, "lon": lo} for k, (n, la, lo) in PUNKTER.items()},
                  f, ensure_ascii=False, indent=1)
        f.write("\n")
    totalt = tomma = 0
    for nyckel, (namn, lat, lon) in PUNKTER.items():
        rader = punkt(lat, lon, nu)
        if not rader:
            tomma += 1
        n = spara(nyckel, rader)
        totalt += n
        print(f"{namn}: {len(rader)} timmar hämtade, {n} rader nya eller ändrade")
        time.sleep(1)
    print(f"Klart: {totalt} rader nya eller ändrade")
    if tomma == len(PUNKTER):               # ingenting gick att hämta: låt körningen bli röd
        sys.exit(1)


if __name__ == "__main__":
    main()
