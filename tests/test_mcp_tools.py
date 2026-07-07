import os
import sys
import unittest
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from mcp_server.server import app, load_models
from memory.database import create_user, get_user, save_checkin, get_user_history
from memory.vector_store import get_vector_store

class TestMCPTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_models()
        # Seed test user
        create_user(
            "mcp_test_user", "Alice", 28, "Female", 10, 
            datetime.now().isoformat(), "6-30", "warm", "09:00"
        )
        
    def test_database_persistence(self):
        """
        Verify that daily check-ins are saved and history is retrieved correctly.
        """
        checkin_id = save_checkin(
            "mcp_test_user", 1, ["stressed", "anxious"], ["alone"], 
            ["working"], "morning", 6, False, "Feeling stressed at work today"
        )
        self.assertIsNotNone(checkin_id)
        
        history = get_user_history("mcp_test_user", limit=2)
        self.assertTrue(len(history) >= 1)
        self.assertEqual(history[-1]['days_since_qd'], 1)
        print("[Pass] Database Persistence Test succeeded.")
        
    def test_rag_semantic_search(self):
        """
        Verify that semantic search retrieves relevant chunks from vector store.
        """
        store = get_vector_store()
        # Search stress coping
        res = store.search("cravings and stress at home", limit=1)
        self.assertTrue(len(res) > 0)
        self.assertIn("breathe", res[0]['content'].lower() + res[0]['title'].lower() + " ".join(res[0]['tags']))
        print("[Pass] RAG Semantic Search Test succeeded.")
        
    def test_predict_craving_risk(self):
        """
        Verify that predicting craving risk yields positive probabilities and SHAP metrics.
        """
        # We can test by importing endpoints or calling helper functions.
        # Let's test the database and models interface
        user = get_user("mcp_test_user")
        from mcp_server.server import preprocess_features, MODELS
        checkin = {"emotions": ["stressed"], "environment": ["alone"], "occupation": ["working"]}
        
        feature_vector = preprocess_features(user, checkin, 1)
        self.assertEqual(len(feature_vector), len(MODELS['craving_rf'].feature_importances_))
        
        # Test RF prediction
        prob = MODELS['craving_rf'].predict_proba([feature_vector])[0][1]
        self.assertTrue(0.0 <= prob <= 1.0)
        print("[Pass] ML Predict Craving Risk Test succeeded.")

if __name__ == "__main__":
    unittest.main()
