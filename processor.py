import requests
from bs4 import BeautifulSoup 
from urllib.parse import urljoin
import fitz
from google import genai
import json
import os
from dotenv import load_dotenv
from datetime import datetime
from db import get_db_connection, init_db
import psycopg2 
import re 

# Load environment variables
load_dotenv()

BASE_URL = "https://www.cbn.gov.ng"

CIRCULARS_API_URL = f"{BASE_URL}/api/GetAllCirculars?format=json"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env file. Cannot run pipeline.")

try:
    client = genai.Client(api_key=GEMINI_API_KEY)
except Exception as e:
    raise RuntimeError(f"Gemini Client initialization failed: {e}")



# --- A. Fetching Document Links --- 
def get_cbn_pdf_links():
    """Fetches document data directly from the internal CBN JSON API."""
    
    items = []
    
    try:
        
        response = requests.get(CIRCULARS_API_URL, timeout=30)
        response.raise_for_status() 
        
        
        json_data = response.json()
        
    except Exception as e:
        print(f"FATAL JSON/NETWORK ERROR: Failed to fetch or parse JSON: {e}")
        return items

    
    for doc in json_data:
    
        raw_date = doc.get('documentDate', '')
        relative_url = doc.get('link', '')

    
        publication_date = None
        try:
            publication_date = datetime.strptime(raw_date, '%d/%m/%Y').date().isoformat()
        except (ValueError, TypeError):
    
            publication_date = None

        items.append({
            "title": doc.get('title', 'No Title Provided'),
            "date": publication_date,
            "pdf_url": urljoin(BASE_URL, relative_url)
        })
    
    print(f"DEBUG: Successfully fetched {len(items)} documents from JSON API.")
    return items


# --- B. Text Extraction ---
def extract_text_from_pdf(pdf_url):
    
    try:
        pdf_response = requests.get(pdf_url, stream=True, timeout=30)
        pdf_response.raise_for_status()

        with fitz.open(stream=pdf_response.content, filetype="pdf") as doc:
            full_text = ""
            for page in doc:
                full_text += page.get_text("text", sort=True)
            
            clean_text = ' '.join(full_text.split()).strip()
            return clean_text
            
    except Exception as e:
        print(f"Failed to extract text from {pdf_url}: {e}")
        return None

# --- C. AI Summarization---
def summarize_and_structure(extracted_text, original_data):
    """Uses Gemini API to generate structured summaries, with robust error checks."""

    if len(extracted_text) > 15000:
        clean_input = extracted_text[:15000] + " ... (Content Truncated)"
    else:
        clean_input = extracted_text
    
    prompt = f"""
    Analyze the following official CBN Circular/Press Release.
    Assume the persona of a senior financial reporter for a reputable Nigerian news outlet.
    Your goal is to explain this document clearly to the general public and investors.

    Provide your analysis in the exact JSON format specified below.

    1. ai_headline: A **compelling, actionable news headline** (max 12 words).
    2. cbn_intent_summary: A **detailed, three-paragraph explanation** that covers the background, the Central Bank's official goal, and the mechanism of the new policy.
    3. public_impact_summary: A **four-sentence analysis** focusing entirely on the immediate and future effects on the general public, consumers, and local businesses.

    Extracted Text:
    ---
    {clean_input}
    ---
    """
    
    system_instruction = "You are an expert financial news editor. Your task is to summarize official circulars into a clear, structured JSON format for a general audience."

    try:
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[prompt],
            
            config=genai.types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                
                response_schema={
                    "type": "object",
                    "properties": {
                        "ai_headline": {"type": "string"},
                        "cbn_intent_summary": {"type": "string"},
                        "public_impact_summary": {"type": "string"}
                    },
                    "required": ["ai_headline", "cbn_intent_summary", "public_impact_summary"]
                }
            )
        )
        
        # Parse the clean JSON response
        summary_data = json.loads(response.text)
        return {**original_data, **summary_data}
        
    except Exception as e:
        
        print(f"FATAL AI ERROR for {original_data['pdf_url']}: {e}")
        return {
            **original_data,
            "ai_headline": "AI Summary Failed",
            "cbn_intent_summary": "The AI model could not process the document text.",
            "public_impact_summary": "Check API key validity or PDF content complexity/size."
        }


# --- D. Database Saving ---
def save_processed_data(data):
    
    conn = None 
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO cbn_circulars (
                pdf_url, original_title, publication_date, 
                ai_headline, cbn_intent_summary, public_impact_summary
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (pdf_url) DO NOTHING
            RETURNING id;
        """, (
            
            data.get('pdf_url'), 
            data.get('title'), 
            data.get('date'),
            data.get('ai_headline', 'AI Summary Failed'), 
            data.get('cbn_intent_summary', 'AI Summary Failed'),
            data.get('public_impact_summary', 'AI Summary Failed')
            
        ))        
      
        if cursor.rowcount > 0:
             conn.commit()
             print(f" > WRITE SUCCESS: Inserted 1 row ({data['title']})")
        else:
            print(f" > INFO: Skipped duplicate item.")
        
    except psycopg2.Error as e:
        # ... (Error handling remains) ...
        print("\n--- CRITICAL DATABASE WRITE ERROR EXPOSED ---")
        print(f"PostgreSQL Code: {e.pgcode}")
        print(f"Message: {e.pgerror.strip()}")
        print("---------------------------------------------")
        if conn: conn.rollback() 
        raise 
    except Exception as e:
        # ... (General error handling remains) ...
        print(f"\n--- GENERAL ERROR CAUGHT: {e} ---")
        if conn: conn.rollback()
        raise
    finally:
        if conn:
            cursor.close()
            conn.close()



def run_cbn_pipeline():
    """Runs the full data pipeline from fetching links to saving data."""
    print("Starting LIVE CBN Data Pipeline (JSON API)...")
    
    
    all_news = get_cbn_pdf_links() 
    all_news = all_news[:5]
    print(f"DEBUG: Found {len(all_news)} news items.")
    
    if len(all_news) == 0:
        print("FATAL: Skipping loop because no links were fetched from CBN API.")
        return
        
    for item in all_news:
    
    
        if not item.get('title') or item.get('title').strip() == "":
            print(f" > FATAL VALIDATION: Skipping item with empty title for URL: {item.get('pdf_url')}")
            continue 
    
        print(f"Processing: {item['title']}")
        
       
       
        extracted_text = "The Central Bank of Nigeria has issued new guidelines regarding the operation of Automated Teller Machines (ATMs) to enhance consumer protection and regulate transaction fees."
    
       
        summarized_data = summarize_and_structure(extracted_text, item)
       
        
        if summarized_data:
       
            save_processed_data(summarized_data)
            
    print("CBN Data Pipeline finished. Data inserted via Gemini API.")

if __name__ == '__main__':
    run_cbn_pipeline()