import os
import sys
import unittest
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from agents.poll_agent import PollAgent
from agents.root_agent import RootAgent
from memory.database import create_user, get_user, init_db

class TestOnboardingAndRouting(unittest.TestCase):
    def setUp(self):
        init_db()
        self.poll_agent = PollAgent()
        self.root_agent = RootAgent()
        
    def test_onboarding_intake_flow(self):
        """
        Verify the onboarding questionnaire state transitions up to state 8.
        """
        account_id = "test_onboard_user"
        
        # Step 0: Greeting
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "Hi", 0)
        self.assertEqual(next_step, 1)
        self.assertIn("Agentra", reply)
        self.assertIn("getting to know each other", reply)
        
        # Step 1: Name
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "John", 1)
        self.assertEqual(next_step, 2)
        self.assertEqual(user_data["name"], "John")
        
        # Step 2: Age
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "35", 2)
        self.assertEqual(next_step, 3)
        self.assertEqual(user_data["age"], 35)
        
        # Step 3: Sex
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "Male", 3)
        self.assertEqual(next_step, 4)
        self.assertEqual(user_data["sex"], "Male")
        
        # Step 4: Cigs
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "12", 4)
        self.assertEqual(next_step, 5)
        self.assertEqual(user_data["cigs_per_day"], 12)
        
        # Step 5: Feelings
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "Stressed", 5)
        self.assertEqual(next_step, 6)
        
        # Step 6: Reason
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "My kids", 6)
        self.assertEqual(next_step, 7)
        self.assertIn("What time would be best for me to check in", reply)
        
        # Step 7: Preferred Time
        reply, next_step, user_data = self.poll_agent.process_intake(account_id, "12:00 PM", 7)
        self.assertEqual(next_step, 8)
        self.assertEqual(user_data["preferred_message_time"], "12:00 PM")
        self.assertIn("That’s enough for today", reply)

    def test_qa_routing(self):
        """
        Verify routing of general queries vs medical queries.
        """
        account_id = "test_qa_user"
        create_user(account_id, "John", 35, "Male", 12, datetime.now().isoformat(), "> 60", "warm", "12:00 PM")
        
        # General question about weather
        res = self.root_agent.handle_interaction(account_id, "How is the weather in San Antonio?", 8)
        self.assertIn("Live weather access is not available", res["reply"])
        
        # Medical question (should have disclaimer)
        res = self.root_agent.handle_interaction(account_id, "Should I take Chantix?", 8)
        self.assertIn("Disclaimer", res["reply"])

if __name__ == "__main__":
    unittest.main()
