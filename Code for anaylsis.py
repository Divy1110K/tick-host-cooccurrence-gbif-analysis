import pandas as pd
import os
from math import radians, sin, cos, sqrt, atan2

TICK_FILE = "occurrence tick.txt"
MAX_DAYS = 10
MAX_MILES = 10
EARTH_RADIUS_MILES = 3958.7613

def haversine_miles(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return EARTH_RADIUS_MILES * c

def clean_event_date(date_value, year_value=None, month_value=None, day_value=None):
    if pd.notna(date_value):
        text = str(date_value).strip()
        if "/" in text:
            text = text.split("/")[0].strip()

        dt = pd.to_datetime(text, errors="coerce", utc=True)
        if pd.notna(dt):
            return dt.tz_localize(None)

    # fallback using year/month/day columns
    try:
        if pd.notna(year_value):
            y = int(float(year_value))
            m = int(float(month_value)) if pd.notna(month_value) else 1
            d = int(float(day_value)) if pd.notna(day_value) else 1
            dt = pd.Timestamp(year=y, month=m, day=d)
            return dt
    except:
        pass

    return pd.NaT

def load_occurrence_file(file_path, label="file"):
    try:
        df = pd.read_csv(file_path, sep="\t", low_memory=False, on_bad_lines="skip")
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return pd.DataFrame()

    total_rows = len(df)

    needed_cols = [
        "gbifID", "scientificName", "eventDate",
        "year", "month", "day",
        "decimalLatitude", "decimalLongitude"
    ]
    for col in needed_cols:
        if col not in df.columns:
            df[col] = None

    df = df[needed_cols].copy()

    df["eventDateParsed"] = df.apply(
        lambda row: clean_event_date(
            row["eventDate"], row["year"], row["month"], row["day"]
        ),
        axis=1
    )

    df["decimalLatitude"] = pd.to_numeric(df["decimalLatitude"], errors="coerce")
    df["decimalLongitude"] = pd.to_numeric(df["decimalLongitude"], errors="coerce")

    missing_date = df["eventDateParsed"].isna().sum()
    missing_lat = df["decimalLatitude"].isna().sum()
    missing_lon = df["decimalLongitude"].isna().sum()
    missing_any_needed = (
        df["eventDateParsed"].isna() |
        df["decimalLatitude"].isna() |
        df["decimalLongitude"].isna()
    ).sum()

    print(f"\n--- {label} ---")
    print(f"Total rows: {total_rows}")
    print(f"Rows missing usable date: {missing_date}")
    print(f"Rows missing latitude: {missing_lat}")
    print(f"Rows missing longitude: {missing_lon}")
    print(f"Rows removed because date/lat/lon missing: {missing_any_needed}")

    df = df.dropna(subset=["eventDateParsed", "decimalLatitude", "decimalLongitude"]).copy()
    print(f"Usable rows kept: {len(df)}")

    return df

def main():
    current_folder = os.path.dirname(os.path.abspath(__file__))
    tick_path = os.path.join(current_folder, TICK_FILE)

    if not os.path.exists(tick_path):
        print(f"Tick file not found: {tick_path}")
        return

    tick_df = load_occurrence_file(tick_path, label=TICK_FILE)

    if tick_df.empty:
        print("\nNo usable tick rows found.")
        print("This usually means most rows do not have coordinates.")
        return

    txt_files = [
        f for f in os.listdir(current_folder)
        if f.endswith(".txt") and f != TICK_FILE
    ]

    all_matches = []

    for animal_file in txt_files:
        animal_path = os.path.join(current_folder, animal_file)
        animal_df = load_occurrence_file(animal_path, label=animal_file)

        if animal_df.empty:
            continue

        for _, animal_row in animal_df.iterrows():
            animal_date = animal_row["eventDateParsed"]
            animal_lat = animal_row["decimalLatitude"]
            animal_lon = animal_row["decimalLongitude"]

            tick_candidates = tick_df[
                (tick_df["eventDateParsed"] >= animal_date - pd.Timedelta(days=MAX_DAYS)) &
                (tick_df["eventDateParsed"] <= animal_date + pd.Timedelta(days=MAX_DAYS))
            ]

            if tick_candidates.empty:
                continue

            for _, tick_row in tick_candidates.iterrows():
                distance = haversine_miles(
                    animal_lat, animal_lon,
                    tick_row["decimalLatitude"], tick_row["decimalLongitude"]
                )
                days_diff = abs((animal_date - tick_row["eventDateParsed"]).days)

                if distance <= MAX_MILES and days_diff <= MAX_DAYS:
                    all_matches.append({
                        "animal_file": animal_file,
                        "animal_gbifID": animal_row["gbifID"],
                        "animal_scientificName": animal_row["scientificName"],
                        "animal_eventDate": animal_row["eventDate"],
                        "animal_lat": animal_lat,
                        "animal_lon": animal_lon,
                        "tick_gbifID": tick_row["gbifID"],
                        "tick_scientificName": tick_row["scientificName"],
                        "tick_eventDate": tick_row["eventDate"],
                        "tick_lat": tick_row["decimalLatitude"],
                        "tick_lon": tick_row["decimalLongitude"],
                        "days_diff": days_diff,
                        "distance_miles": round(distance, 3)
                    })

    if all_matches:
        result_df = pd.DataFrame(all_matches)
        result_df.to_csv(
            os.path.join(current_folder, "tick_host_matches_10days_10miles.csv"),
            index=False
        )

        summary_df = result_df.groupby("animal_file").size().reset_index(name="match_count")
        summary_df.to_csv(
            os.path.join(current_folder, "tick_host_match_summary.csv"),
            index=False
        )

        print(f"\nDone. Total matches: {len(result_df)}")
    else:
        print("\nNo matches found.")

if __name__ == "__main__":
    main()