"""
Reset SQLite database script.

Reads: config.DB_PATH.
Returns: Drops processed database file after user confirmation.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config


def reset_database(force: bool = False) -> None:
    """Drop the processed database file if confirmed."""
    db_path = config.DB_PATH
    if not db_path.exists():
        print(f"Database at {db_path} does not exist.")
        return

    if not force:
        confirm = input(f"Are you sure you want to delete {db_path}? (y/N): ")
        if confirm.lower() != "y":
            print("Aborted.")
            return

    db_path.unlink()
    print(f"Deleted database at {db_path}.")


if __name__ == "__main__":
    force_flag = "--force" in sys.argv
    reset_database(force=force_flag)
