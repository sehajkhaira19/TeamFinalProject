"""
Smart Electricity Consumption Analyzer
--------------------------------------
A console program to:
  * record meter readings and calculate units + bill
  * record appliances and calculate their consumption
  * find the appliances that use the most electricity
  * compare monthly usage
  * detect unnecessary electricity wastage
  * draw graphs and save a report with saving suggestions
  * UNIQUE FEATURES: what-if savings simulator, next-month bill
    prediction with budget alert, energy efficiency score

Data is saved in two CSV files next to this program:
  appliances.csv  -> name, watts, hours_per_day, quantity
  readings.csv    -> month, previous, current
  daily.csv       -> date, meter_reading   (for day-wise usage)

Requires: matplotlib   (pip install matplotlib)
"""

import csv
import os
from datetime import datetime

try:
    import matplotlib.pyplot as plt
    HAS_MPL = True
except ImportError:          # program still works without graphs
    HAS_MPL = False

# ----------------------------------------------------------------------------
# SETTINGS  (change these to match your electricity company)
# ----------------------------------------------------------------------------
CURRENCY = "Rs"
DAYS_IN_MONTH = 30

# Slab rates: (units up to, price per unit). Last slab uses None = no limit.
SLABS = [(100, 5.0), (300, 8.0), (None, 12.0)]

# Wastage rules
MAX_HOURS = {"ac": 10, "fan": 16, "light": 12, "bulb": 12, "tv": 8,
             "heater": 6, "geyser": 3, "iron": 2}   # hours per day
DEFAULT_MAX_HOURS = 12           # for any other appliance (not fridge)
ALWAYS_ON = ("fridge", "refrigerator", "freezer")   # allowed 24 hours
HIGH_SHARE_PERCENT = 40          # one appliance using more than this % of total
MONTH_JUMP_PERCENT = 20          # month-to-month increase considered high

# Tips shown when an appliance name contains the keyword
TIPS = {
    "ac": "Set the AC to 24-26 C and use a timer. Clean filters every month.",
    "fan": "Switch off fans when you leave the room. Consider BLDC fans (save ~50%).",
    "light": "Replace old bulbs with LED lights and switch off unused lights.",
    "bulb": "Replace old bulbs with LED bulbs - they use about 80% less power.",
    "tv": "Do not leave the TV on standby. Switch it off from the plug.",
    "fridge": "Keep the fridge away from walls, do not overfill, avoid opening often.",
    "refrigerator": "Keep it away from walls, do not overfill, avoid opening often.",
    "heater": "Use the heater only when needed and insulate the room.",
    "geyser": "Use a timer for the geyser and keep the temperature moderate.",
    "iron": "Iron clothes in one batch instead of many times.",
    "washing": "Run the washing machine with a full load and use cold water.",
    "microwave": "Avoid opening the microwave door frequently while heating food.",
    "computer": "Switch off your computer when it is not in use."
}

# All files are saved in the same folder as this program (not the terminal's folder)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
APPLIANCE_FILE = os.path.join(BASE_DIR, "appliances.csv")
READING_FILE = os.path.join(BASE_DIR, "readings.csv")
DAILY_FILE = os.path.join(BASE_DIR, "daily.csv")


# ----------------------------------------------------------------------------
# FILE HANDLING
# ----------------------------------------------------------------------------
def load_appliances():
    """Return list of appliance dictionaries from the CSV file."""
    appliances = []
    if os.path.exists(APPLIANCE_FILE):
        with open(APPLIANCE_FILE, newline="") as f:
            for row in csv.DictReader(f):
                appliances.append({
                    "name": row["name"],
                    "watts": float(row["watts"]),
                    "hours": float(row["hours_per_day"]),
                    "qty": int(row["quantity"]),
                })
    return appliances


def save_appliances(appliances):
    with open(APPLIANCE_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["name", "watts", "hours_per_day", "quantity"])
        for a in appliances:
            writer.writerow([a["name"], a["watts"], a["hours"], a["qty"]])


def load_readings():
    """Return list of reading dictionaries sorted by month."""
    readings = []
    if os.path.exists(READING_FILE):
        with open(READING_FILE, newline="") as f:
            for row in csv.DictReader(f):
                prev, curr = float(row["previous"]), float(row["current"])
                units = curr - prev
                readings.append({"month": row["month"], "previous": prev,
                                 "current": curr, "units": units,
                                 "bill": calculate_bill(units)})
    readings.sort(key=lambda r: r["month"])
    return readings


def save_readings(readings):
    with open(READING_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["month", "previous", "current"])
        for r in readings:
            writer.writerow([r["month"], r["previous"], r["current"]])


def load_daily():
    """Return list of daily meter readings sorted by date, with units used per day."""
    rows = []
    if os.path.exists(DAILY_FILE):
        with open(DAILY_FILE, newline="") as f:
            for row in csv.DictReader(f):
                rows.append({"date": row["date"], "reading": float(row["meter_reading"])})
    rows.sort(key=lambda r: r["date"])
    return compute_daily_units(rows)


def compute_daily_units(rows):
    """Units for a day = that day's reading - previous day's reading."""
    for i, r in enumerate(rows):
        r["units"] = None if i == 0 else r["reading"] - rows[i - 1]["reading"]
    return rows


def save_daily(rows):
    with open(DAILY_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "meter_reading"])
        for r in rows:
            writer.writerow([r["date"], r["reading"]])


# ----------------------------------------------------------------------------
# INPUT HELPERS (with validation)
# ----------------------------------------------------------------------------
def ask_number(prompt, minimum=0, maximum=None, integer=False):
    while True:
        text = input(prompt).strip()
        try:
            value = int(text) if integer else float(text)
        except ValueError:
            print("  Please enter a valid number.")
            continue
        if value < minimum or (maximum is not None and value > maximum):
            limit = f"{minimum} to {maximum}" if maximum is not None else f"at least {minimum}"
            print(f"  Value must be {limit}.")
            continue
        return value


def ask_month(prompt):
    while True:
        text = input(prompt).strip()
        try:
            datetime.strptime(text, "%Y-%m")
            return text
        except ValueError:
            print("  Use the format YYYY-MM, for example 2026-11.")


def ask_date(prompt):
    while True:
        text = input(prompt).strip()
        try:
            datetime.strptime(text, "%Y-%m-%d")
            return text
        except ValueError:
            print("  Use the format YYYY-MM-DD, for example 2026-11-15.")


# ----------------------------------------------------------------------------
# CALCULATIONS
# ----------------------------------------------------------------------------
def calculate_bill(units):
    """Bill using slab rates. Example: 250 units = 100*5 + 150*8."""
    bill, lower = 0.0, 0
    for limit, rate in SLABS:
        if limit is None or units <= limit:
            bill += (units - lower) * rate
            break
        bill += (limit - lower) * rate
        lower = limit
    return max(bill, 0.0)


def appliance_units(a):
    """Monthly kWh = watts x hours/day x days x quantity / 1000."""
    return a["watts"] * a["hours"] * DAYS_IN_MONTH * a["qty"] / 1000


def total_appliance_units(appliances):
    return sum(appliance_units(a) for a in appliances)


def find_tip(name):
    lower = name.lower()
    for keyword, tip in TIPS.items():
        if keyword in lower:
            return tip
    return "Switch it off when not in use and look for a 5-star energy rating."


def is_always_on(name):
    return any(k in name.lower() for k in ALWAYS_ON)


def max_hours_for(name):
    lower = name.lower()
    for keyword, hours in MAX_HOURS.items():
        if keyword in lower:
            return hours
    return DEFAULT_MAX_HOURS


def detect_wastage(appliances, readings):
    """Return a list of warning messages."""
    warnings = []
    total = total_appliance_units(appliances)

    for a in appliances:
        if not is_always_on(a["name"]) and a["hours"] > max_hours_for(a["name"]):
            warnings.append(
                f"{a['name']} runs {a['hours']:g} h/day (more than {max_hours_for(a['name'])} h). "
                f"{find_tip(a['name'])}")
        if total > 0 and len(appliances) > 1:
            share = appliance_units(a) / total * 100
            if share > HIGH_SHARE_PERCENT:
                warnings.append(f"{a['name']} uses {share:.0f}% of your appliance electricity.")

    for i in range(1, len(readings)):
        before, now = readings[i - 1], readings[i]
        if before["units"] > 0:
            change = (now["units"] - before["units"]) / before["units"] * 100
            if change > MONTH_JUMP_PERCENT:
                warnings.append(
                    f"Usage rose {change:.0f}% in {now['month']} "
                    f"({before['units']:.0f} -> {now['units']:.0f} units).")

    if readings and appliances:
        meter, estimate = readings[-1]["units"], total
        if meter > 0 and estimate > 0 and (meter - estimate) / meter * 100 > 25:
            warnings.append(
                f"Meter shows {meter:.0f} units but appliances explain only {estimate:.0f}. "
                "Some appliances may be missing from your list or are left on unnecessarily.")
    return warnings


# ----------------------------------------------------------------------------
# MENU FUNCTIONS
# ----------------------------------------------------------------------------
def add_reading(readings):
    print("\n--- Add Meter Reading ---")
    month = ask_month("Month (YYYY-MM): ")
    if any(r["month"] == month for r in readings):
        print("  A reading for this month already exists. Delete readings.csv entry to change it.")
        return
    previous = ask_number("Previous meter reading: ")
    current = ask_number("Current meter reading: ", minimum=previous)
    readings.append({"month": month, "previous": previous, "current": current,
                     "units": current - previous, "bill": calculate_bill(current - previous)})
    readings.sort(key=lambda r: r["month"])
    save_readings(readings)
    r = next(x for x in readings if x["month"] == month)
    print(f"  Units used: {r['units']:.1f}   Estimated bill: {CURRENCY} {r['bill']:.2f}")


def add_appliance(appliances):
    print("\n--- Add Appliance ---")
    name = input("Appliance name (e.g. AC, Fan, TV): ").strip()
    if not name:
        print("  Name cannot be empty.")
        return
    if any(a["name"].lower() == name.lower() for a in appliances):
            print("This appliance is already added.")
            return
    watts = ask_number("Power in watts (e.g. AC 1500, Fan 75): ", minimum=1)
    hours = ask_number("Hours used per day (0-24): ", minimum=0, maximum=24)
    qty = ask_number("Quantity: ", minimum=1, integer=True)
    appliances.append({"name": name, "watts": watts, "hours": hours, "qty": qty})
    save_appliances(appliances)
    units = appliance_units(appliances[-1])
    print(f"  Added. {name} uses about {units:.1f} units/month "
          f"({CURRENCY} {calculate_bill(units):.2f} if billed alone).")


def remove_appliance(appliances):
    if not appliances:
        print("\nNo appliances to remove.")
        return
    show_appliances(appliances)
    number = ask_number("Number to remove (0 to cancel): ", minimum=0,
                        maximum=len(appliances), integer=True)
    if number:
        removed = appliances.pop(number - 1)
        save_appliances(appliances)
        print(f"  Removed {removed['name']}.")


def show_appliances(appliances):
    print("\n--- Appliances ---")
    if not appliances:
        print("No appliances added yet.")
        return
    total = total_appliance_units(appliances)
    print(f"{'#':<3}{'Name':<16}{'Watts':>7}{'Hrs/day':>9}{'Qty':>5}{'kWh/month':>11}{'Share':>8}")
    for i, a in enumerate(appliances, 1):
        units = appliance_units(a)
        share = units / total * 100 if total else 0
        print(f"{i:<3}{a['name'][:15]:<16}{a['watts']:>7g}{a['hours']:>9g}{a['qty']:>5}"
              f"{units:>11.1f}{share:>7.0f}%")
    print(f"\nTotal: {total:.1f} units/month")


def show_top_consumers(appliances):
    print("\n--- Top Electricity Consumers ---")
    if not appliances:
        print("No appliances added yet.")
        return
    ranked = sorted(appliances, key=appliance_units, reverse=True)
    total = total_appliance_units(appliances)
    for i, a in enumerate(ranked[:5], 1):
        units = appliance_units(a)
        print(f"{i}. {a['name']:<15} {units:>7.1f} units  ({units / total * 100:.0f}% of total)")


def estimate_bill(appliances):
    print("\n--- Estimated Monthly Bill (from appliances) ---")
    if not appliances:
        print("No appliances added yet.")
        return
    units = total_appliance_units(appliances)
    print(f"Estimated units: {units:.1f}")
    print(f"Estimated bill:  {CURRENCY} {calculate_bill(units):.2f}")


def compare_months(readings):
    print("\n--- Monthly Comparison ---")
    if not readings:
        print("No meter readings added yet.")
        return
    print(f"{'Month':<10}{'Units':>8}{'Bill':>12}{'Change':>10}")
    for i, r in enumerate(readings):
        if i == 0:
            change = "-"
        elif readings[i - 1]["units"] > 0:
            change = f"{(r['units'] - readings[i - 1]['units']) / readings[i - 1]['units'] * 100:+.0f}%"
        else:
            change = "-"
        print(f"{r['month']:<10}{r['units']:>8.1f}{CURRENCY + ' ' + format(r['bill'], '.2f'):>12}{change:>10}")
    highest = max(readings, key=lambda r: r["units"])
    lowest = min(readings, key=lambda r: r["units"])
    print(f"\nHighest: {highest['month']} ({highest['units']:.0f} units)   "
          f"Lowest: {lowest['month']} ({lowest['units']:.0f} units)")


def show_wastage(appliances, readings):
    print("\n--- Wastage Detection ---")
    warnings = detect_wastage(appliances, readings)
    if not warnings:
        print("Good news! No unnecessary usage detected.")
    for w in warnings:
        print(" ! " + w)


def open_file(path):
    """Open a saved chart in the computer's default image viewer."""
    try:
        os.startfile(path)                      # Windows
    except AttributeError:
        import webbrowser
        webbrowser.open("file://" + path)       # Mac / Linux
    except OSError:
        pass


def show_graphs(appliances, readings):
    print("\n--- Graphs ---")
    if not HAS_MPL:
        print("matplotlib is not installed. Run:  pip install matplotlib")
        return
    if not appliances and not readings:
        print("Add some appliances or readings first.")
        return

    saved = []
    if appliances:
        ranked = sorted(appliances, key=appliance_units, reverse=True)
        names = [a["name"] for a in ranked]
        units = [appliance_units(a) for a in ranked]
        plt.figure(figsize=(8, 5))
        bars = plt.bar(names, units, color="#FFB400")
        plt.bar_label(bars, fmt="%.0f", padding=3)
        plt.title("Monthly Consumption by Appliance")
        plt.ylabel("Units (kWh)")
        plt.xticks(rotation=30, ha="right")
        plt.tight_layout()
        path1 = os.path.join(BASE_DIR, "appliance_chart.png")
        plt.savefig(path1)
        plt.close()
        saved.append(path1)

    if readings:
        plt.figure(figsize=(8, 5))
        months = [r["month"] for r in readings]
        plt.plot(months, [r["units"] for r in readings], marker="o", color="#0B1F3A")
        for m, r in zip(months, readings):
            plt.annotate(f"{r['units']:.0f}", (m, r["units"]), textcoords="offset points",
                         xytext=(0, 8), ha="center")
        plt.title("Monthly Electricity Usage")
        plt.ylabel("Units (kWh)")
        plt.xlabel("Month")
        plt.grid(alpha=0.3)
        plt.tight_layout()
        path2 = os.path.join(BASE_DIR, "monthly_chart.png")
        plt.savefig(path2)
        plt.close()
        saved.append(path2)

    for path in saved:
        print("  Saved and opening: " + path)
        open_file(path)


def add_daily_reading(daily):
    print("\n--- Add Daily Meter Reading ---")
    print("Note the meter reading once every day (same time each day).")
    date = ask_date("Date (YYYY-MM-DD): ")
    if any(r["date"] == date for r in daily):
        print("  A reading for this date already exists.")
        return
    lowest = daily[-1]["reading"] if daily and daily[-1]["date"] < date else 0
    reading = ask_number("Meter reading on this day: ", minimum=lowest)
    daily.append({"date": date, "reading": reading})
    daily.sort(key=lambda r: r["date"])
    compute_daily_units(daily)
    save_daily(daily)
    entry = next(r for r in daily if r["date"] == date)
    if entry["units"] is None:
        print("  Saved. Add the next day's reading to see usage for that day.")
    else:
        print(f"  Saved. Units used on {date}: {entry['units']:.1f}")


def show_daily_usage(daily):
    print("\n--- Daily Usage Analysis ---")
    days = [r for r in daily if r["units"] is not None]
    if not days:
        print("Add at least 2 daily readings (option 11) to see daily usage.")
        return
    print(f"{'Date':<12}{'Units':>8}{'Cost':>12}")
    for r in days:
        print(f"{r['date']:<12}{r['units']:>8.1f}{CURRENCY + ' ' + format(calculate_bill(r['units'] * DAYS_IN_MONTH) / DAYS_IN_MONTH, '.2f'):>12}")
    highest = max(days, key=lambda r: r["units"])
    lowest = min(days, key=lambda r: r["units"])
    average = sum(r["units"] for r in days) / len(days)
    print(f"\nHighest usage day: {highest['date']} ({highest['units']:.1f} units)")
    print(f"Lowest usage day:  {lowest['date']} ({lowest['units']:.1f} units)")
    print(f"Average per day:   {average:.1f} units")
    high_days = [r["date"] for r in days if average > 0 and r["units"] > average * 1.5]
    if high_days:
        print(" ! Unusually high days (50% above average): " + ", ".join(high_days))
    if HAS_MPL:
        choice = input("Show daily graph? (y/n): ").strip().lower()
        if choice == "y":
            dates = [r["date"][5:] for r in days]
            colors = ["#E63946" if r is highest else "#2A9D8F" if r is lowest else "#FFB400" for r in days]
            plt.figure(figsize=(9, 5))
            plt.bar(dates, [r["units"] for r in days], color=colors)
            plt.axhline(average, color="#0B1F3A", linestyle="--", label=f"Average {average:.1f}")
            plt.title("Daily Electricity Usage (red = highest, green = lowest)")
            plt.xlabel("Date (MM-DD)")
            plt.ylabel("Units (kWh)")
            plt.xticks(rotation=60)
            plt.legend()
            plt.tight_layout()
            path = os.path.join(BASE_DIR, "daily_chart.png")
            plt.savefig(path)
            plt.close()
            print("  Saved and opening: " + path)
            open_file(path)


# ----------------------------------------------------------------------------
# UNIQUE FEATURES
# ----------------------------------------------------------------------------
def what_if(appliances):
    print("\n--- What-If Savings Simulator ---")
    if not appliances:
        print("Add appliances first.")
        return
    show_appliances(appliances)
    number = ask_number("Which appliance number do you want to change (0 to cancel): ",
                        minimum=0, maximum=len(appliances), integer=True)
    if number == 0:
        return
    a = appliances[number - 1]
    print(f"{a['name']} currently runs {a['hours']:g} hours/day.")
    new_hours = ask_number("What if you ran it only this many hours/day: ", minimum=0, maximum=24)

    old_units = appliance_units(a)
    new_units = a["watts"] * new_hours * DAYS_IN_MONTH * a["qty"] / 1000
    saved = old_units - new_units
    if saved <= 0:
        print("  That would not save any electricity. Try fewer hours.")
        return
    total = total_appliance_units(appliances)
    money = calculate_bill(total) - calculate_bill(total - saved)
    print(f"\nIf you use {a['name']} for {new_hours:g} h/day instead of {a['hours']:g} h/day:")
    print(f"  Units saved per month: {saved:.1f}")
    print(f"  Money saved per month: {CURRENCY} {money:.2f}")
    print(f"  Money saved per year:  {CURRENCY} {money * 12:.2f}")
    print("(Your saved appliance data is not changed.)")


def predict_next_units(readings):
    """Straight-line trend (least squares) through the monthly units."""
    n = len(readings)
    ys = [r["units"] for r in readings]
    mean_x, mean_y = (n - 1) / 2, sum(ys) / n
    denominator = sum((x - mean_x) ** 2 for x in range(n))
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(range(n), ys)) / denominator
    return max(mean_y + slope * (n - mean_x), 0), slope


def next_month_name(month):
    year, mon = map(int, month.split("-"))
    year, mon = (year + 1, 1) if mon == 12 else (year, mon + 1)
    return f"{year}-{mon:02d}"


def units_for_budget(budget):
    units = 0
    while calculate_bill(units + 1) <= budget and units < 20000:
        units += 1
    return units


def predict_and_budget(readings):
    print("\n--- Next Month Prediction & Budget Alert ---")
    if len(readings) < 2:
        print("Add at least 2 monthly readings (option 1) so the trend can be found.")
        return
    predicted, slope = predict_next_units(readings)
    bill = calculate_bill(predicted)
    trend = "increasing" if slope > 0.5 else "decreasing" if slope < -0.5 else "steady"
    print(f"Your usage trend is {trend} ({slope:+.1f} units per month).")
    print(f"Predicted usage for {next_month_name(readings[-1]['month'])}: {predicted:.0f} units")
    print(f"Predicted bill: {CURRENCY} {bill:.2f}")

    budget = ask_number(f"Your monthly budget ({CURRENCY}): ", minimum=1)
    if bill <= budget:
        print(f"  Good! You are likely to stay within budget (about {CURRENCY} {budget - bill:.0f} spare).")
    else:
        allowed = units_for_budget(budget)
        print(f"  ALERT: predicted bill is {CURRENCY} {bill - budget:.0f} over your budget!")
        print(f"  To stay within budget, keep usage under {allowed} units "
              f"(cut about {predicted - allowed:.0f} units).")


def compute_score(appliances, readings):
    """Energy efficiency score out of 100, with the reasons for lost marks."""
    score, reasons = 100, []
    warnings = detect_wastage(appliances, readings)
    penalty = min(len(warnings) * 10, 50)
    if penalty:
        score -= penalty
        reasons.append(f"-{penalty}: {len(warnings)} wastage warning(s)")
    if len(readings) >= 2 and readings[-2]["units"] > 0:
        change = (readings[-1]["units"] - readings[-2]["units"]) / readings[-2]["units"] * 100
        if change > MONTH_JUMP_PERCENT:
            score -= 15
            reasons.append(f"-15: usage rose {change:.0f}% last month")
    if readings and readings[-1]["units"] > SLABS[1][0]:
        score -= 10
        reasons.append(f"-10: usage is above {SLABS[1][0]} units (highest price slab)")
    score = max(score, 0)
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 55 else "D" if score >= 40 else "E"
    return score, grade, reasons


def show_score(appliances, readings):
    print("\n--- Energy Efficiency Score ---")
    if not appliances and not readings:
        print("Add appliances or meter readings first.")
        return
    score, grade, reasons = compute_score(appliances, readings)
    print(f"Your score: {score}/100   Grade: {grade}")
    print("Bar: [" + "#" * (score // 5) + "-" * (20 - score // 5) + "]")
    for r in reasons:
        print("  " + r)
    if not reasons:
        print("  Excellent! No problems found.")
    else:
        print("Fix the warnings in option 8 to improve your score.")


def save_report(appliances, readings):
    lines = []
    lines.append("SMART ELECTRICITY CONSUMPTION REPORT")
    lines.append("Generated: " + datetime.now().strftime("%Y-%m-%d %H:%M"))
    lines.append("=" * 50)

    lines.append("\nAPPLIANCES")
    if appliances:
        for a in sorted(appliances, key=appliance_units, reverse=True):
            lines.append(f"  {a['name']:<16} {appliance_units(a):>8.1f} units/month")
        total = total_appliance_units(appliances)
        lines.append(f"  Total: {total:.1f} units, estimated bill {CURRENCY} {calculate_bill(total):.2f}")
    else:
        lines.append("  None added.")

    lines.append("\nMONTHLY READINGS")
    if readings:
        for r in readings:
            lines.append(f"  {r['month']}  {r['units']:>8.1f} units  {CURRENCY} {r['bill']:.2f}")
    else:
        lines.append("  None added.")

    lines.append("\nWASTAGE WARNINGS")
    warnings = detect_wastage(appliances, readings)
    lines.extend(["  - " + w for w in warnings] or ["  None detected."])

    if appliances or readings:
        score, grade, _ = compute_score(appliances, readings)
        lines.append(f"\nENERGY EFFICIENCY SCORE: {score}/100 (Grade {grade})")

    lines.append("\nSUGGESTIONS TO SAVE ELECTRICITY")
    if appliances:
        for a in sorted(appliances, key=appliance_units, reverse=True)[:3]:
            lines.append(f"  - {a['name']}: {find_tip(a['name'])}")
    lines.append("  - Unplug chargers and devices when not in use.")
    lines.append("  - Use energy-efficient (5-star / inverter) appliances.")

    report_path = os.path.join(BASE_DIR, "electricity_report.txt")
    with open(report_path, "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print("\nReport saved to: " + report_path)


# ----------------------------------------------------------------------------
# MAIN MENU
# ----------------------------------------------------------------------------
MENU = """
==========================================
   SMART ELECTRICITY CONSUMPTION ANALYZER
==========================================
 1. Add meter reading
 2. Add appliance
 3. View appliances
 4. Remove appliance
 5. Top electricity consumers
 6. Estimate monthly bill
 7. Compare monthly usage
 8. Detect wastage
 9. Show graphs
10. Save report with suggestions
11. Add daily meter reading
12. Daily usage (highest / lowest day)
13. What-if savings simulator
14. Predict next month + budget alert
15. Energy efficiency score
 0. Exit
"""


def main():
    appliances = load_appliances()
    readings = load_readings()
    daily = load_daily()

    while True:
        print(MENU)
        choice = input("Choose an option: ").strip()
        if choice == "1":
            add_reading(readings)
        elif choice == "2":
            add_appliance(appliances)
        elif choice == "3":
            show_appliances(appliances)
        elif choice == "4":
            remove_appliance(appliances)
        elif choice == "5":
            show_top_consumers(appliances)
        elif choice == "6":
            estimate_bill(appliances)
        elif choice == "7":
            compare_months(readings)
        elif choice == "8":
            show_wastage(appliances, readings)
        elif choice == "9":
            show_graphs(appliances, readings)
        elif choice == "10":
            save_report(appliances, readings)
        elif choice == "11":
            add_daily_reading(daily)
        elif choice == "12":
            show_daily_usage(daily)
        elif choice == "13":
            what_if(appliances)
        elif choice == "14":
            predict_and_budget(readings)
        elif choice == "15":
            show_score(appliances, readings)
        elif choice == "0":
            print("Thank you for using WattWise AI! Save electricity, save money.")
            break
        else:
            print("Invalid choice. Enter a number from the menu.")


if __name__ == "__main__":
    main()
