import os
import sys
import json
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from memory.database import get_user, create_user, save_message, get_connection, save_checkin, save_prediction, get_message_history
from agents.poll_agent import PollAgent
from agents.risk_agent import RiskAgent
from agents.rag_agent import RAGAgent
from agents.personalization_agent import PersonalizationAgent
from agents.schedule_agent import ScheduleAgent
from agents.security_agent import SecurityAgent

# Keep in-memory logs of the last 20 reasoning events for dashboard SSE
REASONING_EVENTS = []

def log_reasoning_event(event_type, agent_name, step, details):
    event = {
        "timestamp": datetime.now().isoformat(),
        "event_type": event_type, # 'start', 'progress', 'done'
        "agent": agent_name,
        "step": step,
        "details": details
    }
    REASONING_EVENTS.append(event)
    if len(REASONING_EVENTS) > 50:
        REASONING_EVENTS.pop(0)
        
    # Also write to decisions_log table in database for audit
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS decisions_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            agent TEXT,
            step TEXT,
            details TEXT
        );
        """)
        cursor.execute("INSERT INTO decisions_log (agent, step, details) VALUES (?, ?, ?)", 
                       (agent_name, step, json.dumps(details)))
        conn.commit()
        conn.close()
    except Exception as e:
        print("Failed to save to decisions_log SQLite:", e)

class RootAgent:
    def __init__(self):
        self.poll_agent = PollAgent()
        self.risk_agent = RiskAgent()
        self.rag_agent = RAGAgent()
        self.personalization_agent = PersonalizationAgent()
        self.schedule_agent = ScheduleAgent()
        self.security_agent = SecurityAgent()
        
    def handle_interaction(self, account_id, text, intake_state=0):
        """
        Coordinates the entire agent pipeline
        """
        log_reasoning_event("start", "RootAgent", "Orchestration Started", {"account_id": account_id, "text": text})
        
        # 1. Run Security Screening Node first
        security_report = self.security_agent.screen_message(text)
        
        # Handle emergency/self-harm bypass
        if security_report["emergency_override_detected"]:
            log_reasoning_event("progress", "RootAgent", "Emergency Override Triggered", {"keyword_matched": True})
            reply = security_report["safe_response"]
            save_message(account_id, "user", security_report["sanitized_text"], "checkin")
            save_message(account_id, "agent", reply, "safety")
            log_reasoning_event("done", "RootAgent", "Emergency Overridden", {"reply": reply})
            return {
                "reply": reply,
                "sticker": "⚠️",
                "gif_url": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXB0YWl4ZTNkMGxqcTRmdHpuMXU0NXQxNHQ0c3o1ZWJ6Y2g3aWdxNyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/12xWfDQgkbGyeI/giphy.gif",
                "intake_state": intake_state,
                "observability": {
                    "active_agent": "SecurityAgent",
                    "step": "Emergency Override",
                    "model": "Rules Engine",
                    "craving_prob": 0.0,
                    "lapse_prob": 0.0,
                    "top_factors": {},
                    "rag_chunk": "",
                    "rationale": "Severe distress, self-harm, or medical emergency detected.",
                    "prompt": "Emergency screening bypass.",
                    "security": {
                        "sanitized_input": security_report["sanitized_text"],
                        "redacted_categories": security_report["redacted_categories"],
                        "prompt_injection_detected": "no",
                        "emergency_override_detected": "yes",
                        "llm_called": "no",
                        "rag_chunks_used": 0,
                        "final_safe_response": reply,
                        "evaluation_score": 0.0
                    }
                }
            }
            
        # Handle prompt injection bypass
        if security_report["prompt_injection_detected"]:
            log_reasoning_event("progress", "RootAgent", "Prompt Injection Blocked", {"text": text})
            reply = security_report["safe_response"]
            save_message(account_id, "user", security_report["sanitized_text"], "checkin")
            save_message(account_id, "agent", reply, "safety")
            log_reasoning_event("done", "RootAgent", "Prompt Injection Contained", {"reply": reply})
            return {
                "reply": reply,
                "sticker": None,
                "gif_url": None,
                "intake_state": intake_state,
                "observability": {
                    "active_agent": "SecurityAgent",
                    "step": "Prompt Injection Contained",
                    "model": "Rules Engine",
                    "craving_prob": 0.0,
                    "lapse_prob": 0.0,
                    "top_factors": {},
                    "rag_chunk": "",
                    "rationale": "System prompt bypass or ignore rules keyword detected.",
                    "prompt": "Prompt injection screening bypass.",
                    "security": {
                        "sanitized_input": security_report["sanitized_text"],
                        "redacted_categories": security_report["redacted_categories"],
                        "prompt_injection_detected": "yes",
                        "emergency_override_detected": "no",
                        "llm_called": "no",
                        "rag_chunks_used": 0,
                        "final_safe_response": reply,
                        "evaluation_score": 0.0
                    }
                }
            }
            
        user = get_user(account_id)
        
        # 1. Intake Questionnaire Route
        if not user or intake_state < 8:
            log_reasoning_event("progress", "PollAgent", "Intake Sequence", {"state_step": intake_state})
            reply, next_step, user_data = self.poll_agent.process_intake(account_id, text, intake_state)
            
            # If user data is collected, save/update user profile step-by-step
            if user_data:
                current_profile = get_user(account_id) or {
                    "name": "User",
                    "age": 30,
                    "sex": "Female",
                    "cigs_per_day": 15,
                    "quit_date": datetime.now().isoformat(),
                    "time_to_first_cig": "> 60"
                }
                for k, v in user_data.items():
                    current_profile[k] = v
                create_user(
                    account_id=account_id,
                    name=current_profile["name"],
                    age=current_profile["age"],
                    sex=current_profile["sex"],
                    cigs_per_day=current_profile["cigs_per_day"],
                    quit_date=current_profile["quit_date"],
                    time_to_first_cig=current_profile["time_to_first_cig"],
                    pref_style=current_profile.get("preferred_communication_style", "warm"),
                    pref_time=current_profile.get("preferred_message_time", "9:00 AM")
                )
                
            if next_step == 8:
                log_reasoning_event("progress", "PollAgent", "Intake Completed", {"account_id": account_id})
                
            # Log agent message to database
            save_message(account_id, "agent", reply, "onboarding")
            log_reasoning_event("done", "RootAgent", "Intake Response Ready", {"reply": reply})
            return {"reply": reply, "intake_state": next_step}
            
        # 2. Program Check-ins or QA Route
        # Check for medical queries to return medical disclaimers directly (clinical safety containment)
        if security_report["medical_issue_detected"]:
            log_reasoning_event("progress", "RootAgent", "Unsafe Medical Query Blocked", {"text": text})
            reply = security_report["safe_response"]
            save_message(account_id, "user", security_report["sanitized_text"], "qa")
            save_message(account_id, "agent", reply, "safety")
            log_reasoning_event("done", "RootAgent", "Medical Safety Response Provided", {"reply": reply})
            return {
                "reply": reply,
                "sticker": None,
                "gif_url": None,
                "intake_state": 8,
                "observability": {
                    "active_agent": "SecurityAgent",
                    "step": "Medical Safety Containment",
                    "model": "Rules Engine",
                    "craving_prob": 0.0,
                    "lapse_prob": 0.0,
                    "top_factors": {},
                    "rag_chunk": "",
                    "rationale": "Medication prescription or diagnosis request detected.",
                    "prompt": "Medical screening bypass.",
                    "security": {
                        "sanitized_input": security_report["sanitized_text"],
                        "redacted_categories": security_report["redacted_categories"],
                        "prompt_injection_detected": "no",
                        "emergency_override_detected": "no",
                        "llm_called": "no",
                        "rag_chunks_used": 0,
                        "final_safe_response": reply,
                        "evaluation_score": 1.0
                    }
                }
            }

        # Redact PII (forward sanitized version to downstream agents, logging, and LLM)
        sanitized_text = security_report["sanitized_text"]

        # Calculate program days since quit date
        qd_dt = datetime.fromisoformat(user['quit_date'])
        days_since_qd = max(0, (datetime.now() - qd_dt).days)
        
        # Determine Program Phase
        if days_since_qd <= 14:
            phase = "Familiarization"
        elif days_since_qd <= 90:
            phase = "Active Monitoring"
        else:
            phase = "Evaluation"
            
        # Classify the intent of the message (Check-in, General QA, Medical QA, Cessation QA)
        sanitized_lower = sanitized_text.lower().strip()
        intent = "checkin"
        
        # Immediate checks for quick-action buttons and explicit check-in trigger keywords
        if sanitized_lower in ["bad mood", "stress", "smokers", "alcohol", "other", "slip", "lapse", "crave"]:
            intent = "checkin"
        elif any(tk in sanitized_lower for tk in ["crave", "mood", "badmood", "stress", "smokers", "alcohol", "other", "slip", "lapse"]):
            intent = "checkin"
        else:
            # Call LLM to classify if configured, otherwise simple heuristics
            if self.personalization_agent.model:
                classification_prompt = f"""
                Classify the intent of the following user message into exactly one of these categories:
                - 'checkin': The user is reporting their current first-person feeling, craving, slip, or trigger (e.g. "I'm craving a cigarette", "I'm stressed", "Just had a beer", "I feel down", "I slipped").
                - 'qa_cessation': The user is asking a general question about smoking cessation, coping techniques, nicotine, or how the program works (e.g. "how can I resist cravings?", "what is urge surfing?", "why do I crave after meals?", "tips to quit").
                - 'qa_medical': The user is asking about medications, side effects, nicotine patches, gums, or medical advice (e.g. "should I take Chantix?", "how does bupropion work?", "are nicotine patches safe?").
                - 'qa_general': The user is asking an unrelated general question or chatting about other topics (e.g. "How is the weather in San Antonio?", "What is 2+2?", "Tell me a joke", "Who are you?").
                
                User message: "{sanitized_text}"
                
                Respond with exactly one word from the categories: checkin, qa_cessation, qa_medical, qa_general.
                """
                try:
                    res = self.personalization_agent.model.generate_content(classification_prompt)
                    classified = res.text.strip().lower()
                    if "checkin" in classified:
                        intent = "checkin"
                    elif "qa_cessation" in classified or "cessation" in classified:
                        intent = "qa_cessation"
                    elif "qa_medical" in classified or "medical" in classified:
                        intent = "qa_medical"
                    elif "qa_general" in classified or "general" in classified:
                        intent = "qa_general"
                    else:
                        intent = "qa_general"
                except Exception as e:
                    print(f"LLM classification failed: {e}. Falling back to keywords.")
                    # Fallback keyword-based classification
                    medical_keywords = ["chantix", "zyban", "bupropion", "varenicline", "nicotine patch", "patch", "gum", "lozenge", "medication", "dose", "side effect", "pill", "nrt"]
                    cessation_keywords = ["quit", "smoke", "crave", "relapse", "lapse", "vape", "vaping", "cigarette", "coped", "capping", "cravings", "urge", "surf"]
                    if any(w in sanitized_lower for w in medical_keywords):
                        intent = "qa_medical"
                    elif any(w in sanitized_lower for w in cessation_keywords):
                        intent = "qa_cessation"
                    else:
                        intent = "qa_general"
            else:
                # Fallback keyword-based classification
                medical_keywords = ["chantix", "zyban", "bupropion", "varenicline", "nicotine patch", "patch", "gum", "lozenge", "medication", "dose", "side effect", "pill", "nrt"]
                cessation_keywords = ["quit", "smoke", "crave", "relapse", "lapse", "vape", "vaping", "cigarette", "coped", "capping", "cravings", "urge", "surf"]
                if any(w in sanitized_lower for w in medical_keywords):
                    intent = "qa_medical"
                elif any(w in sanitized_lower for w in cessation_keywords):
                    intent = "qa_cessation"
                else:
                    intent = "qa_general"
                
        # Parse check-in parameters (e.g. logging craving levels or triggers)
        log_reasoning_event("progress", "PollAgent", "Check-in Parsing", {"text": sanitized_text})
        checkin_data = self.poll_agent.process_checkin(sanitized_text)
        
        # Call Risk estimation via RiskAgent
        log_reasoning_event("progress", "RiskAgent", "ML Prediction Triggered", {"checkin": checkin_data})
        risks = self.risk_agent.evaluate_risks(account_id, checkin_data, days_since_qd)
        
        # Retrieve RAG coping information
        log_reasoning_event("progress", "RAGAgent", "Semantic Coping Search", {"emotions": checkin_data['emotions']})
        chunks, rationale = self.rag_agent.retrieve_guidance(checkin_data, risks, phase, style=user['preferred_communication_style'])
        
        # Get recent messages to avoid repetition and maintain context
        recent = get_message_history(account_id, limit=8)
        
        # Get historical check-ins from SQLite DB
        conn = get_connection()
        cursor = conn.cursor()
        checkin_rows = cursor.execute(
            "SELECT emotions, environment, occupation, craving_severity, lapsed FROM checkins WHERE account_id = ? ORDER BY id DESC LIMIT 20",
            (account_id,)
        ).fetchall()
        conn.close()
        
        checkin_history = []
        for row in checkin_rows:
            try:
                checkin_history.append({
                    "emotions": json.loads(row['emotions']),
                    "environment": json.loads(row['environment']),
                    "occupation": json.loads(row['occupation']),
                    "craving_severity": row['craving_severity'],
                    "lapsed": bool(row['lapsed'])
                })
            except Exception:
                pass
                
        # Generate dynamically compiled prompt response via PersonalizationAgent
        log_reasoning_event("progress", "PersonalizationAgent", "Message Personalization", {"chunks": len(chunks)})
        result = self.personalization_agent.generate_response(
            user_profile=user,
            checkin=checkin_data,
            risks=risks,
            rag_chunks=chunks,
            recent_messages=recent,
            checkin_history=checkin_history,
            days_since_qd=days_since_qd,
            phase=phase
        )
        reply = result["message_text"]
        
        # Weather override for general weather-related questions
        if intent == "qa_general" and any(w in sanitized_lower for w in ["weather", "temperature", "forecast", "rain", "sunny", "climate"]):
            reply = "Live weather access is not available unless a weather API is configured."
            result["message_text"] = reply
            
        # Medical disclaimer override for medical questions
        if intent == "qa_medical":
            disclaimer_found = any(w in reply.lower() for w in ["disclaimer", "consult a", "healthcare provider"])
            if not disclaimer_found:
                reply += "\n\n*(Disclaimer: I am an AI behavioral assistant. Consult a healthcare provider or pharmacist before starting or adjusting cessation medications.)*"
                result["message_text"] = reply
                
        # Save checkin and prediction ONLY if the intent is checkin (avoid bloating database for general chat)
        if intent == "checkin":
            log_reasoning_event("progress", "PollAgent", "Saving Check-in to DB", {})
            checkin_id = save_checkin(
                account_id, days_since_qd, 
                checkin_data['emotions'], checkin_data['environment'], checkin_data['occupation'],
                checkin_data['time_of_day'], checkin_data['craving_severity'], checkin_data['lapsed'], sanitized_text
            )
            save_prediction(
                account_id, checkin_id, 
                risks['craving_risk'], risks['lapse_risk'], 
                risks['craving_model'], risks['lapse_model'], 
                risks['craving_shap'] if risks['craving_risk'] > risks['lapse_risk'] else risks['lapse_shap']
            )
            
        # Save message history (PII redacted)
        save_message(account_id, "user", sanitized_text, intent)
        save_message(account_id, "agent", reply, "intervention" if intent == "checkin" else "educational", chunks=[c['title'] for c in chunks], rationale=rationale)
        
        # Trigger Schedule Agent to queue follow-up timing
        log_reasoning_event("progress", "ScheduleAgent", "Calculating Message Cadence", {"lapse_risk": risks['lapse_risk']})
        schedule_details = self.schedule_agent.calculate_next_delivery(account_id, risks, checkin_data['craving_severity'])
        
        log_reasoning_event("done", "RootAgent", "Response Generation Completed", {"reply": reply})
        
        shap_factors = risks['craving_shap'] if risks['craving_risk'] > risks['lapse_risk'] else risks['lapse_shap']
        
        return {
            "reply": reply,
            "sticker": result["sticker"],
            "gif_url": result["gif_url"],
            "intake_state": 8,
            "observability": {
                "active_agent": "PersonalizationAgent",
                "step": "Next Intervention Scheduled",
                "model": f"Craving: {risks['craving_model']} | Lapse: {risks['lapse_model']}",
                "craving_prob": risks['craving_risk'],
                "lapse_prob": risks['lapse_risk'],
                "top_factors": shap_factors,
                "rag_chunk": chunks[0]['content'] if chunks else "",
                "rationale": rationale,
                "prompt": result["prompt_used"],
                "schedule": f"Next message: {schedule_details['message_type']} in {schedule_details['interval_hours']} hours.",
                "security": {
                    "sanitized_input": sanitized_text,
                    "redacted_categories": security_report["redacted_categories"],
                    "prompt_injection_detected": "no",
                    "emergency_override_detected": "no",
                    "llm_called": "yes" if result.get("llm_called_successfully", False) else "no",
                    "rag_chunks_used": len(chunks),
                    "final_safe_response": reply,
                    "evaluation_score": 1.0
                }
            }
        }
