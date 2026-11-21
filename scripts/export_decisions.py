"""
Export review decisions script.

Reads: review_decisions table from SQLite database.
Returns: review_decisions_backup.csv export.
"""

from pathlib import Path
import sqlite3
import sys
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config


def export_decisions(output_csv: str = "review_decisions_backup.csv") -> None:
    """Export review_decisions table to a backup CSV file."""
    if not config.DB_PATH.exists():
        print("Database does not exist. Nothing to export.")
        return

    with sqlite3.connect(config.DB_PATH) as conn:
        df = pd.read_sql_query("SELECT * FROM review_decisions ORDER BY id ASC", conn)
        df.to_csv(output_csv, index=False)
        print(f"Exported {len(df)} review decisions to {output_csv}.")


if __name__ == "__main__":
    export_decisions()
