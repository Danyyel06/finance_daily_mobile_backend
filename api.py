from fastapi import FastAPI, HTTPException
from db import get_db_connection
from typing import List, Dict

app = FastAPI(
    title="CBN News Summarization API",
    description="Dedicated endpoint for AI-summarized CBN circulars and press releases."
)

@app.get("/api/cbn-news/latest", response_model=List[Dict])
async def get_latest_news(limit: int = 20):
    """
    Returns the latest AI-summarized circulars, ordered by most recent.
    """
    if limit > 50:
        raise HTTPException(status_code=400, detail="Limit cannot exceed 50.")
        
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        cursor.execute(f"""
            SELECT original_title, publication_date, pdf_url, 
                   ai_headline, cbn_intent_summary, public_impact_summary 
            FROM cbn_circulars 
            ORDER BY publication_date DESC, processed_at DESC
            LIMIT {limit};
        """)
        
        # Format the results into a list of dictionaries
        columns = [desc[0] for desc in cursor.description]
        results = [dict(zip(columns, row)) for row in cursor.fetchall()]
        
        return results
        
    except Exception as e:
        print(f"API Error: {e}")
        raise HTTPException(status_code=500, detail="Internal server error retrieving data.")
    finally:
        if conn:
            conn.close()