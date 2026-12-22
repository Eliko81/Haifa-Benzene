import os
import json
import sys
import datetime
from zoneinfo import ZoneInfo
import requests
from urllib.parse import quote

# הגדרות התחנות
STATIONS = [
    "ניידת 9",
    "ניידת 4",
    "קישון",
    "צ'ק פוסט",
    "קריית בנימין",
    "משרד הרישוי",
    "קריית חיים מערבית",
]

DAILY_THRESHOLD = 10.0     # סף חריגה לממוצע חצי-שעתי בדו"ח היומי
REALTIME_THRESHOLD = 7.0   # סף להתראה מיידית על ריכוז רגעי (כל 5 דקות)
COOLDOWN_MINUTES = 30      # השהיה בין התראות חוזרות לאותה תחנה
STATE_FILE = "alert_state.json"

TZ = ZoneInfo("Asia/Jerusalem")
CALLMEBOT_PHONE = os.environ.get("CALLMEBOT_PHONE")
CALLMEBOT_APIKEY = os.environ.get("CALLMEBOT_APIKEY")


def fetch_station_data(station_name: str, target_date: datetime.date):
    """
    מושך נתוני ממוצעים חצי-שעתיים עבור תחנה ותאריך מסוימים (לדו"ח היומי).
    מחזיר רשימה של tuples: (שעה, ערך).
    """
    # TODO: לחבר ל-API של envihaifa.net
    return []


def fetch_realtime_benzene(station_name: str):
    """
    מושך את הריכוז הרגעי העדכני ביותר (5 דקות) עבור תחנה.
    מחזיר tuple: (timestamp_str, float_value) או None אם אין נתון.
    """
    # TODO: לחבר ל-API של envihaifa.net
    return None


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def send_whatsapp(message: str):
    if not CALLMEBOT_PHONE or not CALLMEBOT_APIKEY:
        print("שגיאה: חסרים CALLMEBOT_PHONE או CALLMEBOT_APIKEY")
        return

    encoded_msg = quote(message)
    url = (
        f"https://api.callmebot.com/whatsapp.php"
        f"?phone={CALLMEBOT_PHONE}&text={encoded_msg}&apikey={CALLMEBOT_APIKEY}"
    )
    resp = requests.get(url, timeout=30)
    print("WhatsApp status:", resp.status_code, resp.text)


def check_realtime_alerts():
    """בדיקה כל 5 דקות של הריכוז הרגעי והתרעה מעל 7 מק"ג/מ"ק."""
    now = datetime.datetime.now(TZ)
    state = load_state()
    alerts = []

    for station in STATIONS:
        result = fetch_realtime_benzene(station)
        if not result:
            continue

        reading_time, value = result
        last_alert_str = state.get(station)

        if value > REALTIME_THRESHOLD:
            should_alert = True
            if last_alert_str:
                last_alert_time = datetime.datetime.fromisoformat(last_alert_str)
                if (now - last_alert_time).total_seconds() < COOLDOWN_MINUTES * 60:
                    should_alert = False

            if should_alert:
                alerts.append(f"• *{station}:* {value:.1f} מק\"ג/מ\"ק (נמדד ב-{reading_time})")
                state[station] = now.isoformat()
        else:
            # אם הערך ירד מתחת לסף, מאפסים את המצב כדי שנוכל להתריע בעלייה הבאה
            if station in state:
                del state[station]

    save_state(state)

    if alerts:
        msg = (
            f"🚨 *התראת בנזן בזמן אמת (מעל {REALTIME_THRESHOLD} מק\"ג/מ\"ק)*\n\n"
            + "\n".join(alerts)
        )
        print(msg)
        send_whatsapp(msg)
    else:
        print("אין חריגות מעל הסף ברגע זה.")


def analyze_day(target_date: datetime.date):
    day_report = [f"📅 *תאריך: {target_date.strftime('%d/%m/%Y')}*"]
    for station in STATIONS:
        readings = fetch_station_data(station, target_date)
        if not readings:
            day_report.append(f"• *{station}:* אין נתונים זמינים")
            continue

        values = [val for _, val in readings]
        daily_avg = sum(values) / len(values)
        exceedances = [(t, v) for t, v in readings if v > DAILY_THRESHOLD]

        line = f"• *{station}:* ממוצע יומי {daily_avg:.2f} מק\"ג/מ\"ק"
        if exceedances:
            exc_str = ", ".join([f"{t} ({v:.1f})" for t, v in exceedances])
            line += f"\n   ⚠️ *חריגות (מעל {DAILY_THRESHOLD}):* {exc_str}"
        day_report.append(line)

    return "\n".join(day_report)


def send_daily_report():
    now = datetime.datetime.now(TZ)
    weekday = now.weekday()  # שני=0 ... ראשון=6

    if weekday == 6:  # יום א': חמישי עד שבת
        dates = [now.date() - datetime.timedelta(days=i) for i in (3, 2, 1)]
        header = "📊 *דו\"ח בנזן חיפה (סופ\"ש: חמישי–שבת)*\n"
    elif weekday in (0, 1, 2, 3):  # ימים ב'-ה': אתמול
        dates = [now.date() - datetime.timedelta(days=1)]
        header = "📊 *דו\"ח בנזן יומי - חיפה*\n"
    else:
        print("היום (שישי/שבת) לא נשלח דו\"ח יומי.")
        return

    msg = header + "\n\n".join(analyze_day(d) for d in dates)
    print(msg)
    send_whatsapp(msg)


if __name__ == "__main__":
    # מקבל מצב הרצה מהטרמינל / GitHub Actions: daily או realtime
    mode = sys.argv[1] if len(sys.argv) > 1 else "daily"
    if mode == "realtime":
        check_realtime_alerts()
    else:
        send_daily_report()
