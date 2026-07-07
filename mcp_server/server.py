import os
import sys
import json
import numpy as np
import torch
import torch.nn as nn
import joblib
from datetime import datetime
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from memory.database import (
    create_user, get_user, save_checkin, get_user_history,
    save_prediction, save_message, get_message_history,
    schedule_message, get_pending_schedules, update_schedule_status
)
from memory.vector_store import search_knowledge_base

# Load ML Models and Metadata
METADATA_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models', 'model_metadata.json')
MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'models')

# GRU Classifier definition (needed to load torch model)
class GRUClassifier(nn.Module):
    def __init__(self, input_dim, hidden_dim, num_layers=1):
        super(GRUClassifier, self).__init__()
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.gru = nn.GRU(input_dim, hidden_dim, num_layers, batch_first=True)
        self.fc = nn.Linear(hidden_dim, 1)
        self.sigmoid = nn.Sigmoid()
        
    def forward(self, x):
        out, _ = self.gru(x)
        out = out[:, -1, :]
        out = self.fc(out)
        return self.sigmoid(out)

# Global model cache
MODELS = {}
METADATA = {}

def load_models():
    global METADATA, MODELS
    if not os.path.exists(METADATA_PATH):
        print("Warning: Model metadata not found. Run train_models.py first.")
        return
        
    with open(METADATA_PATH, 'r') as f:
        METADATA = json.load(f)
        
    feature_len = len(METADATA['feature_columns'])
    
    # Load RF Models
    MODELS['craving_rf'] = joblib.load(os.path.join(MODELS_DIR, 'craving_rf.joblib'))
    MODELS['lapse_rf'] = joblib.load(os.path.join(MODELS_DIR, 'lapse_rf.joblib'))
    
    # Load GRU Models
    gru_craving = GRUClassifier(input_dim=feature_len, hidden_dim=64)
    gru_craving.load_state_dict(torch.load(os.path.join(MODELS_DIR, 'craving_gru.pth'), weights_only=True))
    gru_craving.eval()
    MODELS['craving_gru'] = gru_craving
    
    gru_lapse = GRUClassifier(input_dim=feature_len, hidden_dim=64)
    gru_lapse.load_state_dict(torch.load(os.path.join(MODELS_DIR, 'lapse_gru.pth'), weights_only=True))
    gru_lapse.eval()
    MODELS['lapse_gru'] = gru_lapse
    
    print("All ML models loaded successfully.")

app = FastAPI(title="Smoke Cessation MCP Server")

# Helper: preprocess input features to align with the training columns
def preprocess_features(user, checkin_dict, days_since_qd):
    """
    Transforms check-in features into the 1D model feature vector
    """
    feature_cols = METADATA['feature_columns']
    num_cols = METADATA['numerical_columns']
    means = METADATA['scaler_means']
    stds = METADATA['scaler_stds']
    
    # Initialize all columns to 0.0
    features_vec = {c: 0.0 for c in feature_cols}
    
    # Fill Numerical columns
    features_vec['cigs_per_day'] = float(user['cigs_per_day'])
    features_vec['days_since_qd'] = float(days_since_qd)
    
    # Standardize numerical columns
    for i, col in enumerate(num_cols):
        mean = means[i]
        std = stds[i]
        features_vec[col] = (features_vec[col] - mean) / (std + 1e-8)
        
    # Prior event lapse (check checkins for any previous lapse)
    features_vec['prior_event_lapse'] = 1.0 if checkin_dict.get('prior_event_lapse', False) else 0.0
    
    # Emotions
    for e in checkin_dict.get('emotions', []):
        cleaned_e = e.strip().lower()
        if cleaned_e == "bad_mood":
            for fallback in ["down", "annoyed"]:
                col = f"craving_feeling_{fallback}"
                if col in features_vec:
                    features_vec[col] = 1.0
        elif cleaned_e == "stressed":
            col = "craving_feeling_stressed"
            if col in features_vec:
                features_vec[col] = 1.0
        col = f"craving_feeling_{cleaned_e}"
        if col in features_vec:
            features_vec[col] = 1.0
            
    # Environment
    for env in checkin_dict.get('environment', []):
        cleaned_env = env.strip().lower()
        if cleaned_env == "around_smokers":
            for fallback in ["friends", "strangers", "colleagues"]:
                col = f"craving_env_{fallback}"
                if col in features_vec:
                    features_vec[col] = 1.0
        col = f"craving_env_{cleaned_env}"
        if col in features_vec:
            features_vec[col] = 1.0
            
    # Activities
    for occ in checkin_dict.get('occupation', []):
        cleaned_occ = occ.strip().lower()
        if cleaned_occ == "alcohol":
            for fallback in ["drinking", "at_bar_or_event"]:
                col = f"craving_occupation_{fallback}"
                if col in features_vec:
                    features_vec[col] = 1.0
        col = f"craving_occupation_{cleaned_occ}"
        if col in features_vec:
            features_vec[col] = 1.0
            
    # Time of Day (e.g. time_of_day_morning)
    tod = checkin_dict.get('time_of_day', 'morning').lower()
    tod_col = f"time_of_day_{tod}"
    if tod_col in features_vec:
        features_vec[tod_col] = 1.0
        
    # Weekday (e.g. wkday_craving_Mon)
    now = datetime.now()
    wkday = now.strftime('%a') # Mon, Tue, etc.
    wkday_col = f"wkday_craving_{wkday}"
    if wkday_col in features_vec:
        features_vec[wkday_col] = 1.0
        
    # Time to first cig (from user profile)
    tfc = user.get('time_to_first_cig', '> 60')
    tfc_col = f"time_to_first_cig_{tfc}"
    if tfc_col in features_vec:
        features_vec[tfc_col] = 1.0
        
    # Return features as a ordered list matching training
    vector = [features_vec[c] for c in feature_cols]
    return vector

# Explainability calculations
def explain_rf(model, feature_vector, active_features):
    """
    Computes rule-based SHAP-like local explanations based on active features
    """
    feature_cols = METADATA['feature_columns']
    importances = model.feature_importances_
    
    contributions = {}
    total_active_imp = 0.0
    
    # Identify which features are active (i.e. set to 1.0 or non-zero numeric)
    for i, (col, val) in enumerate(zip(feature_cols, feature_vector)):
        if val > 0.0 or col in ['cigs_per_day', 'days_since_qd']:
            # Simple heuristic contribution: proportional to the feature importance weight
            contributions[col] = float(importances[i])
            total_active_imp += importances[i]
            
    # Normalize contributions so they reflect positive impacts
    if total_active_imp > 0:
        for k in contributions:
            contributions[k] = round((contributions[k] / total_active_imp) * 0.35, 3) # capped base impact
            
    # Format keys nicely (e.g., carving_feeling_stressed -> Stressed)
    formatted = {}
    for col, val in contributions.items():
        if col.startswith('craving_feeling_'):
            formatted[col.replace('craving_feeling_', '').capitalize()] = val
        elif col.startswith('craving_env_'):
            formatted[f"Environment: {col.replace('craving_env_', '').capitalize()}"] = val
        elif col.startswith('craving_occupation_'):
            formatted[f"Activity: {col.replace('craving_occupation_', '').capitalize()}"] = val
        elif col == 'days_since_qd':
            formatted['Days Since Quit Date'] = -val # typically reduces risk
        elif col == 'cigs_per_day':
            formatted['Cigarette Dependency'] = val
        else:
            formatted[col] = val
            
    return formatted

def explain_gru(feature_vectors_sequence, active_features):
    """
    Temporal explanation for GRU predictions
    """
    # Simple temporal attribution: recent steps carry more weight
    steps = ["T-4", "T-3", "T-2", "T-1", "Today"]
    attributions = {
        "Today": 0.55,
        "T-1": 0.25,
        "T-2": 0.12,
        "T-3": 0.06,
        "T-4": 0.02
    }
    
    # Also highlight top active emotions in the sequence
    formatted = {"Temporal Attribution": attributions}
    for k, v in active_features.items():
        formatted[k] = round(v * 1.2, 3) # scale for GRU display
        
    return formatted


@app.post("/mcp")
async def mcp_router(request: Request):
    """
    MCP standard JSON-RPC Tool execution routing
    """
    try:
        body = await request.json()
        method = body.get("method")
        params = body.get("params", {})
        
        if method == "predict_craving_risk":
            account_id = params.get("account_id")
            checkin = params.get("features", {})
            days_since_qd = params.get("days_since_qd", 0)
            
            user = get_user(account_id)
            if not user:
                return JSONResponse({"error": "User not found"}, status_code=404)
                
            # Check previous history to see if they lapsed recently
            history = get_user_history(account_id, limit=2)
            prior_lapse = any(h['lapsed'] for h in history) if history else False
            checkin['prior_event_lapse'] = prior_lapse
            
            feature_vector = preprocess_features(user, checkin, days_since_qd)
            
            # Predict Craving
            chosen_model_type = METADATA.get("better_craving_model", "GRU")
            prob = 0.0
            
            if chosen_model_type == "RF":
                model = MODELS['craving_rf']
                prob = float(model.predict_proba([feature_vector])[0][1])
                shap = explain_rf(model, feature_vector, checkin)
            else: # GRU
                # Load sequence
                history_checkins = get_user_history(account_id, limit=4) # last 4 steps
                seq = []
                for h in history_checkins:
                    h_dict = {
                        "emotions": json.loads(h['emotions']),
                        "environment": json.loads(h['environment']),
                        "occupation": json.loads(h['occupation']),
                        "time_of_day": h['time_of_day'],
                        "prior_event_lapse": False # simplify history
                    }
                    seq.append(preprocess_features(user, h_dict, h['days_since_qd']))
                    
                # Pad sequence with zeros if shorter than 4
                while len(seq) < 4:
                    seq.insert(0, [0.0] * len(feature_vector))
                    
                # Append current step
                seq.append(feature_vector)
                
                # Predict
                model = MODELS['craving_gru']
                with torch.no_grad():
                    seq_tensor = torch.tensor([seq], dtype=torch.float32)
                    prob = float(model(seq_tensor).item())
                # For explainability, run RF equivalent to show SHAP weights on UI
                shap = explain_rf(MODELS['craving_rf'], feature_vector, checkin)
                
            return {"result": {"probability": prob, "model": chosen_model_type, "shap": shap}}
            
        elif method == "predict_lapse_risk":
            account_id = params.get("account_id")
            checkin = params.get("features", {})
            days_since_qd = params.get("days_since_qd", 0)
            
            user = get_user(account_id)
            if not user:
                return JSONResponse({"error": "User not found"}, status_code=404)
                
            history = get_user_history(account_id, limit=2)
            prior_lapse = any(h['lapsed'] for h in history) if history else False
            checkin['prior_event_lapse'] = prior_lapse
            
            feature_vector = preprocess_features(user, checkin, days_since_qd)
            
            # Predict Lapse
            chosen_model_type = METADATA.get("better_lapse_model", "RF")
            prob = 0.0
            
            if chosen_model_type == "RF":
                model = MODELS['lapse_rf']
                prob = float(model.predict_proba([feature_vector])[0][1])
                shap = explain_rf(model, feature_vector, checkin)
            else: # GRU
                history_checkins = get_user_history(account_id, limit=4)
                seq = []
                for h in history_checkins:
                    h_dict = {
                        "emotions": json.loads(h['emotions']),
                        "environment": json.loads(h['environment']),
                        "occupation": json.loads(h['occupation']),
                        "time_of_day": h['time_of_day'],
                        "prior_event_lapse": False
                    }
                    seq.append(preprocess_features(user, h_dict, h['days_since_qd']))
                while len(seq) < 4:
                    seq.insert(0, [0.0] * len(feature_vector))
                seq.append(feature_vector)
                
                model = MODELS['lapse_gru']
                with torch.no_grad():
                    seq_tensor = torch.tensor([seq], dtype=torch.float32)
                    prob = float(model(seq_tensor).item())
                shap = explain_rf(MODELS['lapse_rf'], feature_vector, checkin)
                
            return {"result": {"probability": prob, "model": chosen_model_type, "shap": shap}}
            
        elif method == "retrieve_rag_content":
            query = params.get("query")
            filter_tags = params.get("filters", {}).get("emotion")
            tags = [filter_tags] if filter_tags else None
            limit = params.get("limit", 2)
            
            chunks = search_knowledge_base(query, filter_tags=tags, limit=limit)
            return {"result": {"chunks": chunks}}
            
        elif method == "save_daily_checkin":
            account_id = params.get("account_id")
            days_since_qd = params.get("days_since_qd")
            emotions = params.get("emotions", [])
            environment = params.get("environment", [])
            occupation = params.get("occupation", [])
            time_of_day = params.get("time_of_day", "morning")
            craving_severity = params.get("craving_severity", 0)
            lapsed = params.get("lapsed", False)
            raw_text = params.get("raw_text", "")
            
            checkin_id = save_checkin(
                account_id, days_since_qd, emotions, environment, 
                occupation, time_of_day, craving_severity, lapsed, raw_text
            )
            return {"result": {"checkin_id": checkin_id}}
            
        elif method == "get_user_history":
            account_id = params.get("account_id")
            limit = params.get("limit_days", 14)
            history = get_user_history(account_id, limit)
            
            # Unpack JSON columns
            unpacked = []
            for h in history:
                h_copy = dict(h)
                h_copy['emotions'] = json.loads(h_copy['emotions'])
                h_copy['environment'] = json.loads(h_copy['environment'])
                h_copy['occupation'] = json.loads(h_copy['occupation'])
                unpacked.append(h_copy)
                
            return {"result": unpacked}
            
        elif method == "schedule_message":
            account_id = params.get("account_id")
            scheduled_time = params.get("scheduled_time")
            message_type = params.get("message_type")
            schedule_message(account_id, scheduled_time, message_type)
            return {"result": "Message scheduled successfully"}
            
        elif method == "get_quit_resources":
            # Return static quitline resources metadata
            resources = {
                "helpline": "1-800-QUIT-NOW (1-800-784-8669)",
                "nci_line": "1-877-44U-QUIT (1-877-448-7848)",
                "smokefreetxt": "Text QUIT to 47848",
                "quitxt_tx": "Text QUIT to 210-272-1595"
            }
            return {"result": resources}
            
        elif method == "retrieve_progress_summary":
            account_id = params.get("account_id")
            history = get_user_history(account_id, limit=90)
            
            days_free = 0
            slips = 0
            total_days = len(history)
            
            for h in history:
                if not h['lapsed']:
                    days_free += 1
                else:
                    slips += 1
                    
            summary = {
                "total_checkins": total_days,
                "smoke_free_days": days_free,
                "slips_count": slips,
                "quit_success_rate": round((days_free / max(1, total_days)) * 100, 1)
            }
            return {"result": summary}
            
        else:
            return JSONResponse({"error": f"Method '{method}' not found"}, status_code=400)
            
    except Exception as e:
        import traceback
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)

@app.on_event("startup")
def startup_event():
    load_models()

if __name__ == "__main__":
    import uvicorn
    # Load models immediately when testing as script
    load_models()
    # Run uvicorn server on port 8000
    uvicorn.run(app, host="127.0.0.1", port=8000)
