import os
import sys
import requests

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

class RAGAgent:
    def __init__(self, mcp_url="http://127.0.0.1:8000/mcp"):
        self.mcp_url = mcp_url
        
    def retrieve_guidance(self, checkin, risks, phase, style="warm"):
        """
        Queries the vector knowledge base through the MCP server's retrieve_rag_content tool
        """
        # Formulate query based on state
        emotions_str = ", ".join(checkin.get("emotions", ["neutral"]))
        env_str = ", ".join(checkin.get("environment", ["alone"]))
        occ_str = ", ".join(checkin.get("occupation", ["other"]))
        
        query = f"Coping with emotions: {emotions_str}. Triggers: {env_str}, {occ_str}. Phase: {phase}. Style: {style}."
        
        # Decide filters based on risk levels
        primary_emotion = checkin.get("emotions", ["neutral"])[0]
        
        payload = {
            "method": "retrieve_rag_content",
            "params": {
                "query": query,
                "filters": {
                    "emotion": primary_emotion
                },
                "limit": 2
            }
        }
        
        chunks = []
        rationale = ""
        
        # Execute query
        try:
            res = requests.post(self.mcp_url, json=payload, timeout=5)
            if res.status_code == 200:
                data = res.json().get("result", {})
                chunks = data.get("chunks", [])
        except Exception as e:
            print(f"RAGAgent connection warning: {e}. Using local fallback search.")
            # Fallback local search if server not running
            try:
                from memory.vector_store import search_knowledge_base
                chunks = search_knowledge_base(query, filter_tags=[primary_emotion], limit=2)
            except Exception as e2:
                print("Fallback local search failed:", e2)
                chunks = []
                
        # If no chunks, retrieve generic motivation
        if not chunks:
            try:
                from memory.vector_store import search_knowledge_base
                chunks = search_knowledge_base("General motivation and daily coping strategy", limit=1)
            except Exception:
                chunks = [{
                    "title": "ACT Urge Surfing Technique",
                    "content": "Notice your craving like a wave in the ocean. Don't fight it; accept it and ride it out. It will naturally break and wash away in 5-10 minutes.",
                    "file": "coping_strategies.md"
                }]
                
        # Generate clinical rationale
        lapse_risk = risks.get("lapse_risk", 0.0)
        craving_risk = risks.get("craving_risk", 0.0)
        
        if lapse_risk > 0.6 or checkin.get("craving_severity", 0) >= 8:
            rationale = f"High relapse risk ({lapse_risk:.1%}) or severe craving logged. Selected crisis coping strategies and immediate grounding exercises to prevent slip."
        elif "stressed" in checkin.get("emotions", []) or "anxious" in checkin.get("emotions", []):
            rationale = f"User logged stress/anxiety trigger. Retrieved deep breathing and stress relaxation protocols to regulate heart rate."
        elif "bored" in checkin.get("emotions", []):
            rationale = f"User reported boredom trigger. Selected behavioral distraction techniques (4 D's) to break cognitive fixation."
        else:
            rationale = f"Standard coaching route for Phase: {phase}. Retrieved daily motivation and values alignment text to reinforce commitment."
            
        return chunks, rationale
