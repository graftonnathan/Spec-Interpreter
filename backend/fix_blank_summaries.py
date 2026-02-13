#!/usr/bin/env python3
"""Fix the blank summary issue by updating the model in the database."""

import sqlite3
import os

DB_PATH = "/home/molten/workspace/spec-interpreter/backend/spec_interpreter.db"

def fix_model():
    if not os.path.exists(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return False
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Check current model
    cursor.execute("SELECT id, api_model FROM app_settings LIMIT 1")
    row = cursor.fetchone()
    
    if row:
        settings_id, api_model = row
        print(f"Current api_model: {api_model}")
        
        # Fix the broken model
        if api_model == "kimi-k2.5":
            print("⚠️  Found broken model 'kimi-k2.5' in database!")
            print("   Fixing to 'kimi-k2-0905-preview'...")
            
            cursor.execute(
                "UPDATE app_settings SET api_model = ? WHERE id = ?",
                ("kimi-k2-0905-preview", settings_id)
            )
            conn.commit()
            
            # Verify
            cursor.execute("SELECT api_model FROM app_settings WHERE id = ?", (settings_id,))
            new_model = cursor.fetchone()[0]
            print(f"   Updated to: {new_model}")
            print("\n✅ Database fixed!")
            conn.close()
            return True
        else:
            print(f"✅ Model is OK: {api_model}")
            conn.close()
            return False
    else:
        print("No settings found in database")
        conn.close()
        return False

if __name__ == "__main__":
    fixed = fix_model()
    if fixed:
        print("\nIMPORTANT: You must restart the backend for changes to take effect!")
        print("Run: cd ~/workspace/spec-interpreter/backend && pkill -f 'python main.py' && python main.py")
