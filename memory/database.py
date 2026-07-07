import os
import sqlite3
import json
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), 'storage.db')

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    # Enable Foreign Keys
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    # 1. Users Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        account_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        age INTEGER NOT NULL,
        sex TEXT NOT NULL,
        cigs_per_day INTEGER NOT NULL,
        quit_date TIMESTAMP NOT NULL,
        time_to_first_cig TEXT NOT NULL,
        preferred_communication_style TEXT DEFAULT 'warm',
        preferred_message_time TEXT DEFAULT '09:00',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)
    
    # 2. Daily Check-ins Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS checkins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL,
        days_since_qd INTEGER NOT NULL,
        emotions TEXT NOT NULL,       -- JSON list
        environment TEXT NOT NULL,    -- JSON list
        occupation TEXT NOT NULL,     -- JSON list
        time_of_day TEXT NOT NULL,    -- 'morning', 'midday', 'evening', 'night'
        craving_severity INTEGER DEFAULT 0,
        lapsed BOOLEAN DEFAULT FALSE,
        raw_user_text TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(account_id) REFERENCES users(account_id)
    );
    """)
    
    # 3. Predictions Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS predictions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL,
        checkin_id INTEGER,
        craving_prob REAL NOT NULL,
        lapse_prob REAL NOT NULL,
        selected_model_craving TEXT NOT NULL,
        selected_model_lapse TEXT NOT NULL,
        shap_contributions TEXT NOT NULL,      -- JSON object
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(account_id) REFERENCES users(account_id),
        FOREIGN KEY(checkin_id) REFERENCES checkins(id)
    );
    """)
    
    # 4. System Messages / Interventions Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL,
        sender TEXT NOT NULL,          -- 'user' or 'agent'
        message_text TEXT NOT NULL,
        message_type TEXT NOT NULL,    -- 'onboarding', 'motivational', 'educational', 'intervention', 'safety'
        retrieved_chunks TEXT,         -- JSON list
        rationale TEXT,                -- Why this message was generated
        prompt_used TEXT,              -- Generation prompt
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(account_id) REFERENCES users(account_id)
    );
    """)
    
    # 5. Scheduling Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS schedules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL,
        scheduled_for TIMESTAMP NOT NULL,
        message_type TEXT NOT NULL,
        status TEXT DEFAULT 'queued',  -- 'queued', 'sent', 'failed'
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(account_id) REFERENCES users(account_id)
    );
    """)
    
    conn.commit()
    conn.close()
    print("Database initialized successfully.")

# Helper CRUD functions
def create_user(account_id, name, age, sex, cigs_per_day, quit_date, time_to_first_cig, pref_style='warm', pref_time='09:00'):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT OR REPLACE INTO users 
        (account_id, name, age, sex, cigs_per_day, quit_date, time_to_first_cig, preferred_communication_style, preferred_message_time)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (account_id, name, age, sex, cigs_per_day, quit_date, time_to_first_cig, pref_style, pref_time))
        conn.commit()
    finally:
        conn.close()

def get_user(account_id):
    conn = get_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT * FROM users WHERE account_id = ?", (account_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def save_checkin(account_id, days_since_qd, emotions, environment, occupation, time_of_day, craving_severity, lapsed, raw_text=""):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO checkins 
        (account_id, days_since_qd, emotions, environment, occupation, time_of_day, craving_severity, lapsed, raw_user_text)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            account_id, 
            days_since_qd, 
            json.dumps(emotions), 
            json.dumps(environment), 
            json.dumps(occupation), 
            time_of_day, 
            craving_severity, 
            int(lapsed), 
            raw_text
        ))
        checkin_id = cursor.lastrowid
        conn.commit()
        return checkin_id
    finally:
        conn.close()

def get_user_history(account_id, limit=14):
    conn = get_connection()
    cursor = conn.cursor()
    rows = cursor.execute("""
    SELECT * FROM checkins 
    WHERE account_id = ? 
    ORDER BY days_since_qd DESC 
    LIMIT ?
    """, (account_id, limit)).fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)] # order oldest to newest

def save_prediction(account_id, checkin_id, craving_prob, lapse_prob, model_craving, model_lapse, shap_contribs):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO predictions 
        (account_id, checkin_id, craving_prob, lapse_prob, selected_model_craving, selected_model_lapse, shap_contributions)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            account_id,
            checkin_id,
            craving_prob,
            lapse_prob,
            model_craving,
            model_lapse,
            json.dumps(shap_contribs)
        ))
        conn.commit()
    finally:
        conn.close()

def save_message(account_id, sender, message_text, message_type, chunks=None, rationale="", prompt=""):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO messages 
        (account_id, sender, message_text, message_type, retrieved_chunks, rationale, prompt_used)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            account_id,
            sender,
            message_text,
            message_type,
            json.dumps(chunks) if chunks else None,
            rationale,
            prompt
        ))
        conn.commit()
    finally:
        conn.close()

def get_message_history(account_id, limit=20):
    conn = get_connection()
    cursor = conn.cursor()
    rows = cursor.execute("""
    SELECT * FROM messages 
    WHERE account_id = ? 
    ORDER BY created_at ASC 
    LIMIT ?
    """, (account_id, limit)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def schedule_message(account_id, scheduled_for, message_type):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        INSERT INTO schedules 
        (account_id, scheduled_for, message_type, status)
        VALUES (?, ?, ?, 'queued')
        """, (account_id, scheduled_for, message_type))
        conn.commit()
    finally:
        conn.close()

def get_pending_schedules():
    conn = get_connection()
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()
    rows = cursor.execute("""
    SELECT * FROM schedules 
    WHERE status = 'queued' AND scheduled_for <= ?
    """, (now_str,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def update_schedule_status(schedule_id, status):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("UPDATE schedules SET status = ? WHERE id = ?", (status, schedule_id))
        conn.commit()
    finally:
        conn.close()

# Initialize on import
if not os.path.exists(DB_PATH):
    init_db()
else:
    # Always make sure tables exist
    init_db()
