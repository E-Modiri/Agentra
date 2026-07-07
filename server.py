import os
import sys
import json
from datetime import datetime, timedelta
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# Add directories to path
sys.path.append(os.path.dirname(__file__))

from config.settings import PORT, TELEGRAM_BOT_TOKEN
from mcp_server.server import app as mcp_app, mcp_router
from agents.root_agent import RootAgent, REASONING_EVENTS
from memory.database import get_user, create_user, get_user_history, get_message_history, get_connection
from telegram_bot.bot import TelegramBot

app = FastAPI(title="Smoke Cessation Multi-Agent System Backend")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize bot client
bot_client = TelegramBot()
root_agent = RootAgent()

# 1. Mount MCP Router into this app
# This merges the MCP JSON-RPC router directly so everything runs on a single port!
@app.post("/mcp")
async def mcp_endpoint(request: Request):
    return await mcp_router(request)

# 2. REST API endpoints
@app.post("/api/chat")
async def chat_endpoint(request: Request):
    """
    Simulated Web Chat Client Interface
    """
    body = await request.json()
    account_id = body.get("account_id", "web_demo_user")
    text = body.get("text", "")
    intake_state = body.get("intake_state", 0)
    
    # Process interaction
    result = root_agent.handle_interaction(account_id, text, intake_state)
    return result

@app.post("/api/predict")
async def predict_endpoint(request: Request):
    """
    Direct predict endpoint to get risks + SHAP contributions
    """
    body = await request.json()
    account_id = body.get("account_id", "web_demo_user")
    checkin = body.get("features", {})
    days_since_qd = body.get("days_since_qd", 0)
    
    user = get_user(account_id)
    if not user:
        # Create temp user if not exists
        create_user(account_id, "Demo User", 30, "Female", 15, datetime.now().isoformat(), "> 60")
        user = get_user(account_id)
        
    risks = root_agent.risk_agent.evaluate_risks(account_id, checkin, days_since_qd)
    return risks

@app.get("/api/status")
async def status_endpoint(account_id: str = "web_demo_user"):
    """
    Gets user profile and current progress status
    """
    user = get_user(account_id)
    
    # Calculate current intake state by counting onboarding messages
    conn = get_connection()
    cursor = conn.cursor()
    onboarding_count = cursor.execute(
        "SELECT COUNT(*) FROM messages WHERE account_id = ? AND message_type = 'onboarding'",
        (account_id,)
    ).fetchone()[0]
    
    # Check if they have finished onboarding
    has_complete = cursor.execute(
        "SELECT 1 FROM messages WHERE account_id = ? AND sender = 'agent' AND message_text LIKE '%Intake complete%' LIMIT 1",
        (account_id,)
    ).fetchone()
    conn.close()
    
    computed_intake_state = min(8, onboarding_count)
    
    if not user or computed_intake_state < 8:
        return {
            "enrolled": False,
            "intake_state": computed_intake_state
        }
        
    qd_dt = datetime.fromisoformat(user['quit_date'])
    days_since_qd = max(0, (datetime.now() - qd_dt).days)
    
    if days_since_qd <= 14:
        phase = "Familiarization (Weeks 1-2)"
    elif days_since_qd <= 90:
        phase = "Active Monitoring (Month 1-3)"
    else:
        phase = "Final Evaluation"
        
    return {
        "enrolled": True,
        "profile": user,
        "days_since_qd": days_since_qd,
        "phase": phase,
        "intake_state": 8
    }

@app.get("/api/history")
async def history_endpoint(account_id: str = "web_demo_user"):
    """
    Gets user check-in history
    """
    history = get_user_history(account_id, limit=30)
    unpacked = []
    for h in history:
        h_copy = dict(h)
        h_copy['emotions'] = json.loads(h_copy['emotions'])
        h_copy['environment'] = json.loads(h_copy['environment'])
        h_copy['occupation'] = json.loads(h_copy['occupation'])
        unpacked.append(h_copy)
    return unpacked

@app.get("/api/messages")
async def messages_endpoint(account_id: str = "web_demo_user"):
    """
    Gets message transcripts
    """
    messages = get_message_history(account_id, limit=50)
    return messages

@app.post("/api/clear")
async def clear_endpoint(request: Request):
    """
    Clears the conversation and profile history to start a new session.
    """
    body = await request.json()
    account_id = body.get("account_id", "web_demo_user")
    
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM messages WHERE account_id = ?", (account_id,))
        cursor.execute("DELETE FROM checkins WHERE account_id = ?", (account_id,))
        cursor.execute("DELETE FROM predictions WHERE account_id = ?", (account_id,))
        cursor.execute("DELETE FROM schedules WHERE account_id = ?", (account_id,))
        cursor.execute("DELETE FROM users WHERE account_id = ?", (account_id,))
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Database clear failed: {str(e)}")
    finally:
        conn.close()
        
    return {"status": "cleared"}

@app.get("/api/reasoning")
async def reasoning_endpoint():
    """
    Retrieves the agent reasoning events for the dashboard logs
    """
    return REASONING_EVENTS

@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    """
    Incoming webhook for Telegram Bot updates
    """
    try:
        body = await request.json()
        result = bot_client.handle_webhook_update(body)
        return result
    except Exception as e:
        print("Telegram webhook routing error:", e)
        return {"status": "error", "message": str(e)}

@app.post("/api/simulate_time")
async def simulate_time(request: Request):
    """
    Special tool endpoint for the demo to fast-forward the quit date
    and test Phase transitions (e.g. fast-forwarding to day 15 or 90)
    """
    body = await request.json()
    account_id = body.get("account_id", "web_demo_user")
    days_to_add = body.get("days", 0)
    
    user = get_user(account_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    # Adjust quit date backward to make days_since_qd larger
    current_qd = datetime.fromisoformat(user['quit_date'])
    new_qd = current_qd - timedelta(days=days_to_add)
    
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET quit_date = ? WHERE account_id = ?", (new_qd.isoformat(), account_id))
    conn.commit()
    conn.close()
    
    return {"status": "success", "new_quit_date": new_qd.isoformat()}

from pydantic import BaseModel

class SimulateScheduledRequest(BaseModel):
    account_id: str

@app.post("/api/simulate_scheduled_message")
async def simulate_scheduled_message(req: SimulateScheduledRequest):
    """
    Simulates time moving forward by 1 day and triggers the daily routine message
    """
    user = get_user(req.account_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    qd_dt = datetime.fromisoformat(user['quit_date'])
    new_qd = qd_dt - timedelta(days=1)
    
    # Update quit_date in DB
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET quit_date = ? WHERE account_id = ?", (new_qd.isoformat(), req.account_id))
    conn.commit()
    conn.close()
    
    # Recalculate days since quit
    days_since_qd = max(0, (datetime.now() - new_qd).days)
    
    # Fetch checkin history
    conn = get_connection()
    cursor = conn.cursor()
    checkin_rows = cursor.execute("SELECT emotions FROM checkins WHERE account_id = ? LIMIT 20", (req.account_id,)).fetchall()
    conn.close()
    checkin_history = []
    for row in checkin_rows:
        try:
            checkin_history.append({"emotions": json.loads(row['emotions'])})
        except Exception:
            pass
            
    # Generate the personalized daily routine message
    from memory.database import save_message
    reply = root_agent.personalization_agent.generate_daily_routine_message(user, days_since_qd, checkin_history)
    
    # Save the agent message to the database
    save_message(req.account_id, "agent", reply, "motivational")
    
    return {
        "reply": reply,
        "days_since_qd": days_since_qd,
        "intake_state": 8
    }

@app.get("/api/evaluate")
async def evaluate_program(account_id: str = "web_demo_user"):
    """
    Month 3 final evaluation calculations and personalized plan recommendation
    """
    user = get_user(account_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    history = get_user_history(account_id, limit=90)
    
    total = len(history)
    slips = sum(1 for h in history if h['lapsed'])
    smoke_free = total - slips
    
    success_rate = (smoke_free / max(1, total)) * 100
    
    # Structured recommendations based on success rate
    if success_rate >= 85:
        recommendation = "Exceptional progress! You are fully on track to a smoke-free life. We recommend stopping structured daily messages and transitioning to 'on-demand' support. Use keywords 'CRAVE' or reach out if you feel unstable."
        plan = "Graduation & On-Demand Support"
    elif success_rate >= 50:
        recommendation = "You have made major steps forward, but some cravings still trigger lapses. We recommend extending the Active Monitoring phase for another 4 weeks with focus on stress grounding exercises."
        plan = "Extension of Active Monitoring (4 Weeks)"
    else:
        recommendation = "Quitting is a process of learning, and slips are teaching moments. We recommend resetting your quit date, starting a fresh 2-week familiarization period, and discussing NRT adjustments with your doctor."
        plan = "Reset & Restart Program"
        
    return {
        "success_rate": round(success_rate, 1),
        "total_days": total,
        "slips": slips,
        "recommendation": recommendation,
        "suggested_plan": plan
    }

# Pub/Sub Payload Pydantic definitions
import base64
from datetime import timedelta

class PubSubMessage(BaseModel):
    data: str
    subscription: str

class PubSubEnvelope(BaseModel):
    message: PubSubMessage

@app.post("/apps/smoke_agent/trigger/pubsub")
async def pubsub_trigger(envelope: PubSubEnvelope):
    """
    Pub/Sub trigger endpoint to run event-driven checks.
    Decodes the data string (base64) and normalizes the subscription path into a session ID.
    """
    try:
        # 1. Decode data from base64
        decoded_bytes = base64.b64decode(envelope.message.data)
        decoded_text = decoded_bytes.decode("utf-8")
        
        # Parse text as JSON or keep as raw text
        try:
            payload_data = json.loads(decoded_text)
            text_input = payload_data.get("text", "")
            account_id = payload_data.get("account_id", "web_demo_user")
        except Exception:
            text_input = decoded_text
            account_id = "pubsub_session_user"

        # 2. Normalize subscription path into a session/account ID
        # e.g. "projects/smoke-cessation/subscriptions/daily-checkin-sub" -> "daily-checkin-sub"
        sub_name = envelope.message.subscription.split("/")[-1]
        session_id = f"pubsub_{sub_name}"
        
        if account_id == "web_demo_user":
            account_id = session_id
            
        # Ensure user exists in database for this session
        user = get_user(account_id)
        if not user:
            create_user(
                account_id=account_id,
                name="PubSub Event User",
                age=35,
                sex="Male",
                cigs_per_day=10,
                quit_date=(datetime.now() - timedelta(days=15)).isoformat(), # Active monitoring phase
                time_to_first_cig="31-60"
            )
            
        # Get user's onboarding state
        conn = get_connection()
        cursor = conn.cursor()
        onboarding_count = cursor.execute(
            "SELECT COUNT(*) FROM messages WHERE account_id = ? AND message_type = 'onboarding'",
            (account_id,)
        ).fetchone()[0]
        conn.close()
        
        intake_state = min(8, onboarding_count)
        if onboarding_count == 0:
            intake_state = 8
            
        # 3. Execute agent pipeline
        result = root_agent.handle_interaction(account_id, text_input, intake_state)
        return {
            "status": "success",
            "subscription_normalized": sub_name,
            "session_id": account_id,
            "agent_response": result
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

# 3. Serve Frontend Dashboard statically
# Check if web_dashboard folder exists before mounting
web_dash_path = os.path.join(os.path.dirname(__file__), 'web_dashboard')
if os.path.exists(web_dash_path):
    app.mount("/", StaticFiles(directory=web_dash_path, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    # Pre-load models before starting server
    from mcp_server.server import load_models
    load_models()
    # Run FastAPI app
    uvicorn.run(app, host="0.0.0.0", port=PORT)
