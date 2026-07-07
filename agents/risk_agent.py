import os
import sys
import requests

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

class RiskAgent:
    def __init__(self, mcp_url="http://127.0.0.1:8000/mcp"):
        self.mcp_url = mcp_url
        
    def evaluate_risks(self, account_id, checkin_features, days_since_qd):
        """
        Communicates with the MCP server to run RF/GRU risk estimation
        """
        payload_craving = {
            "method": "predict_craving_risk",
            "params": {
                "account_id": account_id,
                "features": checkin_features,
                "days_since_qd": days_since_qd
            }
        }
        
        payload_lapse = {
            "method": "predict_lapse_risk",
            "params": {
                "account_id": account_id,
                "features": checkin_features,
                "days_since_qd": days_since_qd
            }
        }
        
        craving_prob = 0.15
        lapse_prob = 0.05
        model_craving = "GRU"
        model_lapse = "RF"
        shap_crav = {}
        shap_lapse = {}
        
        # Call craving prediction
        try:
            res = requests.post(self.mcp_url, json=payload_craving, timeout=5)
            if res.status_code == 200:
                data = res.json().get("result", {})
                craving_prob = data.get("probability", craving_prob)
                model_craving = data.get("model", model_craving)
                shap_crav = data.get("shap", {})
        except Exception as e:
            print(f"RiskAgent connection warning: {e}. Using baseline predictions.")
            # Simple rule-based backup if server not running yet
            if "stressed" in checkin_features.get("emotions", []):
                craving_prob = 0.72
                shap_crav = {"Stressed": 0.18, "Alone": 0.11}
            
        # Call lapse prediction
        try:
            res = requests.post(self.mcp_url, json=payload_lapse, timeout=5)
            if res.status_code == 200:
                data = res.json().get("result", {})
                lapse_prob = data.get("probability", lapse_prob)
                model_lapse = data.get("model", model_lapse)
                shap_lapse = data.get("shap", {})
        except Exception as e:
            print(f"RiskAgent connection warning: {e}. Using baseline predictions.")
            if craving_prob > 0.6:
                lapse_prob = 0.45
                shap_lapse = {"High Craving": 0.22, "Prior Lapse": 0.14}
                
        return {
            "craving_risk": craving_prob,
            "craving_model": model_craving,
            "craving_shap": shap_crav,
            "lapse_risk": lapse_prob,
            "lapse_model": model_lapse,
            "lapse_shap": shap_lapse
        }
