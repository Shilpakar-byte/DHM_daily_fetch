import requests
import pandas as pd
from datetime import date
from io import StringIO
import gspread
from gspread_dataframe import set_with_dataframe
import json
from rainfall_stations import RAINFALL_STATIONS


# ---------------------------
# Fetch daily rainfall data
# ---------------------------
def fetch_rainfall_daily(seriesid):
    url = "https://dhm.gov.np/hydrology/getRainfallWatchBySeriesId_single"
    payload = {
        "date": str(date.today()),
        "period": "3",  # daily
        "seriesid": seriesid,
    }
    headers = {"User-Agent": "Mozilla/5.0"}

    resp = requests.post(url, data=payload, headers=headers, timeout=30)
    resp.raise_for_status()

    data = resp.json()
    table_html = data["data"]["table"]
    df = pd.read_html(StringIO(table_html))[0]

    df["Date"] = pd.to_datetime(df["Date"])
    return df


# ---------------------------
# Connect to Google Drive
# ---------------------------
with open("service_account.json") as f:
    creds = json.load(f)

gc = gspread.service_account_from_dict(creds)

# ---------------------------
# Open an existing spreadsheet
# ---------------------------
spreadsheet_name = "DHM_rainfall"
try:
    sh = gc.open(spreadsheet_name)
except gspread.SpreadsheetNotFound:
    raise Exception(f"Spreadsheet '{spreadsheet_name}' not found. Make sure it exists in your Google Drive and is shared with the service account.")


# ---------------------------
# Update worksheet with new data
# ---------------------------
def update_worksheet(sh, worksheet_name, new_df):
    try:
        ws = sh.worksheet(worksheet_name)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=worksheet_name, rows="2000", cols="10")

    existing_df = pd.DataFrame(ws.get_all_records())

    if not existing_df.empty:
        existing_df["Date"] = pd.to_datetime(existing_df["Date"])
        min_new, max_new = new_df["Date"].min(), new_df["Date"].max()
        existing_df = existing_df[
            ~existing_df["Date"].between(min_new, max_new)
        ]
        combined = pd.concat([existing_df, new_df], ignore_index=True)
    else:
        combined = new_df

    combined = combined.sort_values("Date").reset_index(drop=True)

    ws.clear()
    set_with_dataframe(ws, combined)


# ---------------------------
# Loop over stations
# ---------------------------
for station_name, cfg in RAINFALL_STATIONS.items():
    print(f"📥 Fetching {station_name}")

    try:
        df = fetch_rainfall_daily(cfg["seriesid"])
        update_worksheet(sh, cfg["worksheet"], df)
        print(f"✅ Updated {station_name}")
    except Exception as e:
        print(f"❌ Failed for {station_name}: {e}")
