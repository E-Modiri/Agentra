import os
import sys
import requests
import json

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from config.settings import TELEGRAM_BOT_TOKEN
from agents.root_agent import RootAgent, log_reasoning_event
from memory.database import get_user, save_message

class TelegramBot:
    def __init__(self):
        self.token = TELEGRAM_BOT_TOKEN
        self.api_url = f"https://api.telegram.org/bot{self.token}"
        self.root_agent = RootAgent()
        
    def send_text(self, chat_id, text):
        if "MOCK_TELEGRAM_TOKEN" in self.token:
            print(f"[Mock Telegram Outbox] Chat {chat_id}: {text}")
            return True
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "Markdown"
        }
        try:
            res = requests.post(f"{self.api_url}/sendMessage", json=payload, timeout=5)
            return res.status_code == 200
        except Exception as e:
            print("Telegram sendText error:", e)
            return False
            
    def send_sticker(self, chat_id, sticker):
        if "MOCK_TELEGRAM_TOKEN" in self.token:
            print(f"[Mock Telegram Outbox] Chat {chat_id} Sticker: {sticker}")
            return True
            
        # If emoji is passed as sticker, send it as text or try sticker API
        # Simple text representation is safest if we don't have custom Telegram sticker file IDs
        payload = {
            "chat_id": chat_id,
            "text": f"Sticker: {sticker}"
        }
        try:
            requests.post(f"{self.api_url}/sendMessage", json=payload, timeout=5)
            return True
        except Exception as e:
            print("Telegram sendSticker error:", e)
            return False
            
    def send_gif(self, chat_id, gif_url):
        if "MOCK_TELEGRAM_TOKEN" in self.token:
            print(f"[Mock Telegram Outbox] Chat {chat_id} GIF: {gif_url}")
            return True
        payload = {
            "chat_id": chat_id,
            "animation": gif_url
        }
        try:
            res = requests.post(f"{self.api_url}/sendAnimation", json=payload, timeout=5)
            return res.status_code == 200
        except Exception as e:
            print("Telegram sendAnimation error:", e)
            return False

    def handle_webhook_update(self, update):
        """
        Processes update payload sent by Telegram servers
        """
        message = update.get("message", {})
        chat = message.get("chat", {})
        chat_id = str(chat.get("id"))
        text = message.get("text")
        
        if not chat_id or not text:
            return {"status": "ignored"}
            
        print(f"[Telegram Inbox] Chat {chat_id}: {text}")
        
        # Check onboarding state from database
        user = get_user(chat_id)
        
        # Determine intake state
        # We check the message history to see where we left off
        # If user doesn't exist, start step 0
        intake_state = 0
        if user:
            intake_state = 6 # enrolled
        else:
            # Let's count how many questions user has answered by looking at the messages log
            from memory.database import get_message_history
            history = get_message_history(chat_id, limit=20)
            agent_msgs = [h for h in history if h['sender'] == 'agent']
            intake_state = len(agent_msgs)
            
        # Pass to Root Agent Orchestration
        result = self.root_agent.handle_interaction(chat_id, text, intake_state)
        
        # Send replies back to user
        self.send_text(chat_id, result["reply"])
        
        if "sticker" in result and result["sticker"]:
            self.send_sticker(chat_id, result["sticker"])
        if "gif_url" in result and result["gif_url"]:
            self.send_gif(chat_id, result["gif_url"])
            
        return {"status": "success", "response": result["reply"]}
