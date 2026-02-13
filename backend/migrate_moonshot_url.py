#!/usr/bin/env python3
"""
Database migration script to fix Moonshot API URL from .cn to .ai

This script updates any database records that still have the old
api.moonshot.cn URL and changes them to api.moonshot.ai

Run this after updating the code to ensure existing databases
get the fix too.
"""

import sqlite3
import os
import sys

def migrate_moonshot_url():
    """Update Moonshot URL from .cn to .ai in database."""
    
    db_path = os.path.join(os.path.dirname(__file__), 'spec_interpreter.db')
    
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        return False
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Check if app_settings table exists
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='app_settings'")
    if not cursor.fetchone():
        print("app_settings table not found")
        conn.close()
        return False
    
    # Find records with old .cn URL
    cursor.execute("SELECT id, api_url FROM app_settings WHERE api_url LIKE '%moonshot.cn%'")
    rows = cursor.fetchall()
    
    if not rows:
        print("No records with old Moonshot URL (.cn) found - checking current settings...")
        cursor.execute("SELECT id, api_url, api_preset FROM app_settings")
        all_rows = cursor.fetchall()
        for row in all_rows:
            print(f"  ID {row[0]}: {row[1]} (preset: {row[2]})")
        conn.close()
        return True
    
    print(f"Found {len(rows)} record(s) with old Moonshot URL (.cn)")
    
    # Update each record
    updated_count = 0
    for row_id, old_url in rows:
        new_url = old_url.replace('api.moonshot.cn', 'api.moonshot.ai')
        cursor.execute(
            "UPDATE app_settings SET api_url = ? WHERE id = ?",
            (new_url, row_id)
        )
        updated_count += 1
        print(f"  Updated ID {row_id}: {old_url} -> {new_url}")
    
    conn.commit()
    conn.close()
    
    print(f"\nMigration complete! Updated {updated_count} record(s).")
    return True

if __name__ == '__main__':
    success = migrate_moonshot_url()
    sys.exit(0 if success else 1)
