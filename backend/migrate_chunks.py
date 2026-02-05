#!/usr/bin/env python3
"""
Migration script to update DocumentChunk table with new columns for the corrected architecture.

Changes:
1. Add 'status' column (default: 'ready')
2. Add 'extraction' column (text)
3. Add 'extraction_completed_at' column (datetime)
4. Add 'extraction_profile_id' column (integer, nullable)
"""

import sqlite3
import os

def migrate():
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "spec_interpreter.db")
    
    if not os.path.exists(db_path):
        print(f"Database not found at {db_path}")
        print("New database will be created with correct schema on next startup.")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Check current columns
    cursor.execute("PRAGMA table_info(document_chunks)")
    existing_columns = [row[1] for row in cursor.fetchall()]
    
    print(f"Existing columns: {existing_columns}")
    
    # Add new columns if they don't exist
    new_columns = [
        ("status", "TEXT DEFAULT 'ready'"),
        ("extraction", "TEXT"),
        ("extraction_completed_at", "DATETIME"),
        ("extraction_profile_id", "INTEGER")
    ]
    
    for col_name, col_type in new_columns:
        if col_name not in existing_columns:
            print(f"Adding column: {col_name}")
            cursor.execute(f"ALTER TABLE document_chunks ADD COLUMN {col_name} {col_type}")
        else:
            print(f"Column already exists: {col_name}")
    
    # Update existing chunks to have status='ready' if null
    cursor.execute("UPDATE document_chunks SET status = 'ready' WHERE status IS NULL")
    
    # Migrate old is_skipped chunks: clear the skip flag but keep as processed if it had content
    cursor.execute("""
        UPDATE document_chunks 
        SET status = 'processed', 
            extraction = summary,
            extraction_completed_at = summary_generated_at
        WHERE is_skipped = 0 AND summary IS NOT NULL AND status = 'ready'
    """)
    
    print("Migration completed successfully!")
    
    conn.commit()
    conn.close()

if __name__ == "__main__":
    migrate()
