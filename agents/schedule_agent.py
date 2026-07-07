import os
import sys
from datetime import datetime, timedelta
import requests

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

class ScheduleAgent:
    def __init__(self, mcp_url="http://127.0.0.1:8000/mcp"):
        self.mcp_url = mcp_url
        
    def calculate_next_delivery(self, account_id, risks, craving_severity):
        """
        Computes the next check-in interval based on risks:
        - High risk: Send follow-up in 4-6 hours.
        - Medium risk: Send follow-up in 12 hours.
        - Low risk: Regular 24-hour cadence.
        """
        lapse_risk = risks.get("lapse_risk", 0.0)
        
        now = datetime.now()
        
        if lapse_risk > 0.6 or craving_severity >= 8:
            # High Risk trigger
            interval_hours = 4
            msg_type = "high_risk_intervention"
        elif lapse_risk > 0.35:
            # Medium Risk trigger
            interval_hours = 12
            msg_type = "motivational"
        else:
            # Low Risk trigger
            interval_hours = 24
            msg_type = "educational"
            
        scheduled_time = now + timedelta(hours=interval_hours)
        scheduled_time_str = scheduled_time.isoformat()
        
        # Call MCP server tool to register schedule
        payload = {
            "method": "schedule_message",
            "params": {
                "account_id": account_id,
                "scheduled_time": scheduled_time_str,
                "message_type": msg_type
            }
        }
        
        success = False
        try:
            res = requests.post(self.mcp_url, json=payload, timeout=5)
            if res.status_code == 200:
                success = True
        except Exception as e:
            print(f"ScheduleAgent connection warning: {e}. Registering locally.")
            # Fallback direct SQL insert if server not running
            try:
                from memory.database import schedule_message
                schedule_message(account_id, scheduled_time_str, msg_type)
                success = True
            except Exception as e2:
                print("ScheduleAgent direct SQL fallback failed:", e2)
                
        return {
            "scheduled_time": scheduled_time_str,
            "message_type": msg_type,
            "interval_hours": interval_hours,
            "registered": success
        }
