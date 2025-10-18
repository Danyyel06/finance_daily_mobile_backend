import psycopg2
from dotenv import load_dotenv
import os

load_dotenv()

# --- Connection Details ---
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")


def get_db_connection():
    """Establishes and returns a connection to the PostgreSQL database."""
    conn = psycopg2.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
        host=DB_HOST,
        port=DB_PORT
    )
    return conn

def init_db():
    """Creates the necessary cbn_circulars table if it doesn't exist."""
    print("Attempting to connect to PostgreSQL and create table...")
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # SQL statement to create the table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS cbn_circulars (
                id SERIAL PRIMARY KEY,
                pdf_url TEXT UNIQUE NOT NULL,
                original_title TEXT NOT NULL,
                publication_date DATE,
                ai_headline TEXT,
                cbn_intent_summary TEXT,
                public_impact_summary TEXT,
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.commit()
        print("SUCCESS: Table 'cbn_circulars' created/verified.")
        
    except psycopg2.OperationalError as e:
        print(f"\n--- ERROR: DATABASE CONNECTION FAILED ---")
        print(f"Details: {e}")
        print("Check your DB_HOST, DB_PORT, and password in the .env file.")
    
    finally:
        if conn:
            cursor.close()
            conn.close()

if __name__ == '__main__':
    init_db()