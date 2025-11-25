import uvicorn
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import time
import httpx
from typing import Dict
import google.genai as genai

# -------------------------------------------------------
# Initialize FastAPI
# -------------------------------------------------------
app = FastAPI(title="Trade Opportunity Analyzer API")

# -------------------------------------------------------
# Security
# -------------------------------------------------------
security = HTTPBearer()
API_TOKEN = "my_secret_token"

async def authenticate(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials.credentials != API_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid or missing token")
    return True


# -------------------------------------------------------
# Rate Limiter
# -------------------------------------------------------
RATE_LIMIT = 5
WINDOW = 60
user_sessions: Dict[str, list] = {}

async def rate_limiter(request: Request):
    ip = request.client.host
    now = time.time()

    if ip not in user_sessions:
        user_sessions[ip] = []

    user_sessions[ip] = [t for t in user_sessions[ip] if now - t < WINDOW]

    if len(user_sessions[ip]) >= RATE_LIMIT:
        raise HTTPException(status_code=429, detail="Rate limit exceeded.")

    user_sessions[ip].append(now)


# -------------------------------------------------------
# DuckDuckGo News Fetcher
# -------------------------------------------------------
async def fetch_sector_news(sector: str):
    url = f"https://api.duckduckgo.com/?q={sector}+india+market&format=json&no_redirect=1&no_html=1"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url)
            data = resp.json()
            return data.get("RelatedTopics", [])
    except:
        return []


# -------------------------------------------------------
# GEMINI CLIENT (NEW SDK)
# -------------------------------------------------------
client = genai.Client(api_key="AIzaSyAy27fiRPh-ltrMUwdXmzRrkJfF_DRztRQ")


# -------------------------------------------------------
# AI Analysis Using NEW SDK
# -------------------------------------------------------
async def analyze_with_llm(sector: str, news_data: list):

    news_summary = "\n".join([item.get("Text", "") for item in news_data[:10]])

    prompt = f"""
You are a senior financial analyst. Analyze the **Indian {sector} sector**.

Include:

1. Sector Overview  
2. Opportunities  
3. Risks  
4. Sentiment  
5. Investment Outlook  
6. Trading Recommendations  

Use only this news data:

{news_summary}
"""

    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt
    )

    return response.text


# -------------------------------------------------------
# Report Builder
# -------------------------------------------------------
async def generate_report(sector: str, analysis: str, news: list):
    md = f"# Market Analysis Report – {sector.title()}\n\n"
    md += "## AI Analysis Summary\n"
    md += analysis + "\n\n"

    md += "## Latest Sector News\n"
    if not news:
        md += "No recent news available.\n"
    else:
        for item in news[:5]:
            md += f"- **{item.get('Text','') }** — {item.get('FirstURL','')}\n"

    md += "\n---\nGenerated using FastAPI + Gemini 2.0"
    return md


# -------------------------------------------------------
# Endpoint
# -------------------------------------------------------
@app.get("/analyze/{sector}")
async def analyze_sector(sector: str, auth: bool = Depends(authenticate), rl=Depends(rate_limiter)):

    if not sector.replace(" ", "").isalpha():
        raise HTTPException(status_code=400, detail="Invalid sector name")

    news = await fetch_sector_news(sector)
    analysis = await analyze_with_llm(sector, news)
    report = await generate_report(sector, analysis, news)

    return {"sector": sector, "report_md": report}


# -------------------------------------------------------
# Run Server
# -------------------------------------------------------
if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
