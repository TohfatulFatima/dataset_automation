#!/usr/bin/env python3
"""
Create Metabase cards and dashboard for BC LCFS Credits Deficit by Fuel Type.

Usage:
    pip install requests
    python scripts/create_metabase_bc_lcfs_dashboard.py
"""

import sys
import requests

METABASE_URL = "https://metabase.energydatainsights.com"
USERNAME = "tohfatulxfatima@gmail.com"
PASSWORD = "QByk96RJvi2FoW"
DATABASE_ID = 2

CARDS = [
    {
        "name": "KPI 1: Total Credits/Deficit by Fuel Class for 2022",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            '"2022" AS "Total Credits/Deficit"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'ORDER BY "Total Credits/Deficit" DESC;'
        ),
    },
    {
        "name": "KPI 2: Average Credits/Deficit by Fuel Class (2015-2024)",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            'ROUND(AVG("2015" + "2016" + "2017" + "2018" + "2019" + "2020" + "2021" + "2022" + "2023" + "2024"), 2) AS "Average Credits/Deficit"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'GROUP BY fuel_class\n'
            'ORDER BY "Average Credits/Deficit" DESC;'
        ),
    },
    {
        "name": "KPI 3: Year-over-Year Change in Credits/Deficit (2021 vs 2022)",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            '"2021" AS "2021 Credits/Deficit",\n'
            '"2022" AS "2022 Credits/Deficit",\n'
            'ROUND("2022" - "2021", 2) AS "YoY Change"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'ORDER BY "YoY Change" DESC;'
        ),
    },
    {
        "name": "KPI 4: Top 5 Fuel Classes by Total Credits (2015-2024)",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            'SUM("2015" + "2016" + "2017" + "2018" + "2019" + "2020" + "2021" + "2022" + "2023" + "2024") AS "Total Credits"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'GROUP BY fuel_class\n'
            'ORDER BY "Total Credits" DESC\n'
            'LIMIT 5;'
        ),
    },
    {
        "name": "View 1: Credits/Deficit by Fuel Class and Year",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            '"2015" AS "2015",\n'
            '"2016" AS "2016",\n'
            '"2017" AS "2017",\n'
            '"2018" AS "2018",\n'
            '"2019" AS "2019",\n'
            '"2020" AS "2020",\n'
            '"2021" AS "2021",\n'
            '"2022" AS "2022",\n'
            '"2023" AS "2023",\n'
            '"2024" AS "2024"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type;'
        ),
    },
    {
        "name": "View 2: Total Credits/Deficit by Fuel Class (2015-2024)",
        "display": "bar",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            'SUM("2015" + "2016" + "2017" + "2018" + "2019" + "2020" + "2021" + "2022" + "2023" + "2024") AS "Total Credits/Deficit"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'GROUP BY fuel_class\n'
            'ORDER BY "Total Credits/Deficit" DESC;'
        ),
    },
    {
        "name": "View 3: Average Annual Credits/Deficit by Fuel Class",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            'ROUND(AVG("2015"), 2) AS "2015 Avg",\n'
            'ROUND(AVG("2016"), 2) AS "2016 Avg",\n'
            'ROUND(AVG("2017"), 2) AS "2017 Avg",\n'
            'ROUND(AVG("2018"), 2) AS "2018 Avg",\n'
            'ROUND(AVG("2019"), 2) AS "2019 Avg",\n'
            'ROUND(AVG("2020"), 2) AS "2020 Avg",\n'
            'ROUND(AVG("2021"), 2) AS "2021 Avg",\n'
            'ROUND(AVG("2022"), 2) AS "2022 Avg",\n'
            'ROUND(AVG("2023"), 2) AS "2023 Avg",\n'
            'ROUND(AVG("2024"), 2) AS "2024 Avg"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'GROUP BY fuel_class;'
        ),
    },
    {
        "name": "View 4: Fuel Class Performance Comparison (2022 vs 2023)",
        "display": "table",
        "sql": (
            'SELECT\n'
            'fuel_class AS "Fuel Class",\n'
            '"2022" AS "2022 Credits/Deficit",\n'
            '"2023" AS "2023 Credits/Deficit",\n'
            'CASE\n'
            "WHEN \"2023\" > \"2022\" THEN 'Improvement'\n"
            "WHEN \"2023\" < \"2022\" THEN 'Decline'\n"
            "ELSE 'No Change'\n"
            'END AS "Performance"\n'
            'FROM public.bc_lcfs_credits_deficit_by_fuel_type\n'
            'ORDER BY fuel_class;'
        ),
    },
]


def main():
    session = requests.Session()

    # Authenticate
    print("Authenticating with Metabase...")
    resp = session.post(f"{METABASE_URL}/api/session", json={
        "username": USERNAME,
        "password": PASSWORD,
    })
    resp.raise_for_status()
    token = resp.json()["id"]
    session.headers.update({"X-Metabase-Session": token})
    print("Authenticated successfully.")

    # Create collection
    print("Creating collection...")
    resp = session.post(f"{METABASE_URL}/api/collection", json={
        "name": "BC LCFS Credits Deficit by Fuel Type",
        "description": "Cards and dashboard for BC LCFS Credits Deficit by Fuel Type analysis",
    })
    collection_id = resp.json().get("id") if resp.status_code in (200, 201) else None
    if collection_id:
        print(f"  Collection created: ID {collection_id}")
    else:
        print(f"  Using root collection (collection response: {resp.status_code})")

    # Create cards
    created_cards = []
    for card_def in CARDS:
        print(f"Creating card: {card_def['name']}...")
        payload = {
            "name": card_def["name"],
            "dataset_query": {
                "type": "native",
                "native": {"query": card_def["sql"]},
                "database": DATABASE_ID,
            },
            "display": card_def["display"],
            "visualization_settings": {},
        }
        if collection_id:
            payload["collection_id"] = collection_id

        resp = session.post(f"{METABASE_URL}/api/card", json=payload)
        if resp.status_code in (200, 201, 202):
            card_data = resp.json()
            created_cards.append(card_data)
            print(f"  Created card ID: {card_data['id']}")
        else:
            print(f"  ERROR: {resp.status_code} {resp.text}")
            created_cards.append(None)

    # Create dashboard
    print("\nCreating dashboard...")
    dashboard_payload = {
        "name": "BC LCFS Credits Deficit by Fuel Type",
        "description": "Dashboard for BC LCFS Credits/Deficit analysis by Fuel Type (2015-2024)",
    }
    if collection_id:
        dashboard_payload["collection_id"] = collection_id

    resp = session.post(f"{METABASE_URL}/api/dashboard", json=dashboard_payload)
    resp.raise_for_status()
    dashboard_id = resp.json()["id"]
    print(f"Dashboard created: ID {dashboard_id}")

    # Layout: 2 columns x 4 rows
    COL_WIDTH = 9
    ROW_HEIGHT = 8
    COLS = 2
    dashcards = []
    for i, card_data in enumerate(created_cards):
        if card_data is None:
            continue
        row = i // COLS
        col = i % COLS
        dashcards.append({
            "id": -(i + 1),
            "card_id": card_data["id"],
            "row": row * ROW_HEIGHT,
            "col": col * COL_WIDTH,
            "size_x": COL_WIDTH,
            "size_y": ROW_HEIGHT,
        })

    print("Adding cards to dashboard...")
    resp = session.put(f"{METABASE_URL}/api/dashboard/{dashboard_id}", json={
        "dashcards": dashcards,
    })
    if resp.status_code in (200, 201, 202):
        print("Cards added to dashboard successfully.")
    else:
        print(f"ERROR adding cards: {resp.status_code} {resp.text}")

    dashboard_url = f"{METABASE_URL}/dashboard/{dashboard_id}"
    print(f"\n{'=' * 60}")
    print(f"DASHBOARD URL: {dashboard_url}")
    print(f"{'=' * 60}")
    print(f"\nSummary: {len([c for c in created_cards if c])} cards created, dashboard ID {dashboard_id}")


if __name__ == "__main__":
    main()
