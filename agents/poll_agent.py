import os
import json
import sys
import re
from datetime import datetime

sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from memory.database import get_user, create_user

class PollAgent:
    def __init__(self):
        pass
        
    def process_intake(self, account_id, text, state_step):
        """
        Coordinates the intake questionnaire sequence.
        Asks one question at a time, acknowledges responses empathetically,
        and proceeds to the next state.
        """
        text = text.strip()
        next_step = state_step
        reply = ""
        user_data = {}
        
        text_lower = text.lower()
        
        # Helper list of greetings
        greetings_list = ["hi", "hello", "hey", "hola", "yo", "greetings"]
        
        if state_step == 0:
            # Check if the input is a greeting
            is_greeting = any(text_lower.startswith(g) for g in greetings_list) or len(text) < 10 and any(g in text_lower for g in greetings_list)
            
            if is_greeting or text_lower in ["hi", "hello", "hey"]:
                reply = (
                    "Hi! I'm Agentra, your AI smoking cessation coach. "
                    "I'll support you throughout your quit journey with personalized daily coaching, "
                    "motivational messages, educational content, and timely support whenever you need it."
                    "|||"
                    "Let's start by getting to know each other."
                    "|||"
                    "What is your name?"
                )
                next_step = 1
            else:
                reply = "Hello! Please send a friendly greeting like Hi, Hello, or Hey to start your coaching conversation."
                next_step = 0
                
        elif state_step == 1:
            # User sent name
            name = text if text else "User"
            # Remove greeting prefixes if any (e.g. "I am Alice" -> "Alice")
            name_clean = re.sub(r'^(my name is|i am|i\'m|this is)\s+', '', name, flags=re.IGNORECASE)
            name_clean = name_clean.strip().capitalize()
            
            reply = f"Nice to meet you, {name_clean}! I'm so glad we are starting this journey together.|||How old are you?"
            next_step = 2
            user_data = {"name": name_clean}
            
        elif state_step == 2:
            # User sent age
            try:
                age_match = re.search(r'\d+', text)
                age = int(age_match.group(0)) if age_match else 30
            except ValueError:
                age = 30
                
            reply = f"Thank you! Age {age} is a perfect time to make this change and protect your long-term health.|||What is your sex?"
            next_step = 3
            user_data = {"age": age}
            
        elif state_step == 3:
            # User sent sex
            sex = "Female"
            if "female" in text_lower:
                sex = "Female"
            elif "male" in text_lower:
                sex = "Male"
            else:
                sex = text.capitalize() if text else "Female"
                
            reply = f"Got it, thank you for sharing that with me.|||How many cigarettes do you smoke each day?"
            next_step = 4
            user_data = {"sex": sex}
            
        elif state_step == 4:
            # User sent cigs/day
            try:
                cigs_match = re.search(r'\d+', text)
                cigs = int(cigs_match.group(0)) if cigs_match else 15
            except ValueError:
                cigs = 15
                
            reply = f"Thanks for telling me. Reducing that number to zero will make a massive difference in how you feel!|||How are you feeling today?"
            next_step = 5
            user_data = {"cigs_per_day": cigs}
            
        elif state_step == 5:
            # User sent feelings today
            # Empathetic acknowledgment based on mood words
            if any(w in text_lower for w in ["anxious", "nervous", "scared", "stressed"]):
                feeling_reply = "It is completely natural to feel nervous or anxious when starting this process. Change is scary, but you are not alone."
            elif any(w in text_lower for w in ["happy", "good", "great", "excited"]):
                feeling_reply = "That's wonderful! Starting with a positive mindset is a powerful advantage."
            else:
                feeling_reply = "Thank you for checking in with me about how you feel today. Acknowledging your emotions is the first step in self-awareness."
                
            reply = f"{feeling_reply}|||What is your main reason for wanting to quit smoking?"
            next_step = 6
            user_data = {}
            
        elif state_step == 6:
            # User sent reason to quit
            reason = text if text else "your health"
            reply = (
                f"That is a powerful and beautiful reason. Keeping '{reason}' close to your heart will give you the strength "
                f"to ride out the cravings when they arise.|||"
                f"What time would be best for me to check in with you each day?"
            )
            next_step = 7
            user_data = {}
            
        elif state_step == 7:
            # User sent preferred time
            pref_time = text.strip() if text else "9:00 AM"
            reply = (
                f"Got it! I've saved {pref_time} as your preferred daily check-in time.|||"
                f"That’s enough for today. I’ll check in with you again tomorrow. "
                f"In the meantime, if you have any questions, feel a craving, or just want someone to talk to, you can message me anytime."
            )
            next_step = 8
            user_data = {"preferred_message_time": pref_time}
            
        return reply, next_step, user_data
        
    def process_checkin(self, text):
        """
        Intelligently maps free-text check-ins to structured features and trigger intents
        """
        text_lower = text.lower().strip()
        
        # Check for explicit keywords first
        is_keyword = False
        intent = "checkin"
        emotions = []
        environment = []
        occupation = []
        craving_severity = 0
        lapsed = False
        
        # Standalone word match for keywords
        if re.search(r'\b(crave|craving)\b', text_lower):
            is_keyword = True
            intent = "crave"
            craving_severity = 8
            emotions = ["anxious"]
        elif re.search(r'\bbad\s*mood\b', text_lower) or re.search(r'\bbadmood\b', text_lower):
            is_keyword = True
            intent = "bad_mood"
            emotions = ["bad_mood"]
            craving_severity = 5
        elif re.search(r'\b(stress|stressed)\b', text_lower):
            is_keyword = True
            intent = "stress"
            emotions = ["stressed"]
            craving_severity = 6
        elif re.search(r'\b(smokers|smoker)\b', text_lower):
            is_keyword = True
            intent = "smokers"
            environment = ["around_smokers"]
            craving_severity = 7
        elif re.search(r'\b(alcohol|beer|drink|drinking|wine)\b', text_lower):
            is_keyword = True
            intent = "alcohol"
            occupation = ["alcohol"]
            craving_severity = 7
        elif re.search(r'\b(slip|lapse|lapsed|smoked)\b', text_lower):
            is_keyword = True
            intent = "slip"
            lapsed = True
        elif re.search(r'\bother\b', text_lower):
            is_keyword = True
            intent = "other"
            occupation = ["other"]
            craving_severity = 4
            
        # Standard NLP extraction for free text mapping
        # 1. Emotions
        if "stress" in text_lower or "pressure" in text_lower or "heavy" in text_lower or "overwhelmed" in text_lower:
            emotions.append("stressed")
        if "anxious" in text_lower or "worry" in text_lower or "nervous" in text_lower or "scared" in text_lower:
            emotions.append("anxious")
        if "bored" in text_lower or "boring" in text_lower or "nothing to do" in text_lower:
            emotions.append("bored")
        if "sad" in text_lower or "down" in text_lower or "depressed" in text_lower or "unhappy" in text_lower or "badmood" in text_lower:
            emotions.append("down")
        if "happy" in text_lower or "good" in text_lower or "great" in text_lower or "proud" in text_lower or "glad" in text_lower:
            emotions.append("happy")
        if "lonely" in text_lower or "alone" in text_lower or "isolated" in text_lower:
            emotions.append("lonely")
        if "angry" in text_lower or "mad" in text_lower or "annoyed" in text_lower or "irritated" in text_lower or "pissed" in text_lower:
            emotions.append("annoyed")
        if "hungry" in text_lower or "eat" in text_lower or "appetite" in text_lower:
            emotions.append("hungry")
            
        if not emotions:
            emotions.append("other")
            
        # 2. Environment
        if "alone" in text_lower or "myself" in text_lower or "only me" in text_lower or "by myself" in text_lower:
            environment.append("alone")
        if "friend" in text_lower or "friends" in text_lower or "party" in text_lower or "club" in text_lower:
            environment.append("friends")
        if "family" in text_lower or "kids" in text_lower or "wife" in text_lower or "husband" in text_lower or "child" in text_lower:
            environment.append("family")
        if "colleague" in text_lower or "workmate" in text_lower or "coworker" in text_lower or "boss" in text_lower:
            environment.append("colleagues")
            
        if not environment:
            environment.append("alone") # Default
            
        # 3. Activity/Occupation
        if "work" in text_lower or "job" in text_lower or "office" in text_lower or "working" in text_lower:
            occupation.append("working")
        if "relax" in text_lower or "chill" in text_lower or "tv" in text_lower or "movie" in text_lower or "sofa" in text_lower:
            occupation.append("relaxing")
        if "drink" in text_lower or "beer" in text_lower or "wine" in text_lower or "alcohol" in text_lower or "bar" in text_lower:
            occupation.append("drinking")
        if "ate" in text_lower or "dinner" in text_lower or "lunch" in text_lower or "breakfast" in text_lower or "meal" in text_lower or "food" in text_lower:
            occupation.append("just_eaten")
        if "sleep" in text_lower or "bed" in text_lower or "night" in text_lower:
            occupation.append("going_to_bed")
        if "drive" in text_lower or "driving" in text_lower or "car" in text_lower or "traffic" in text_lower:
            occupation.append("driving")
        if "chat" in text_lower or "talk" in text_lower or "phone" in text_lower or "chatting" in text_lower:
            occupation.append("chatting")
            
        if not occupation:
            occupation.append("other")
            
        # 4. Temporal Features
        hour = datetime.now().hour
        if 5 <= hour < 12:
            tod = "morning"
        elif 12 <= hour < 17:
            tod = "midday"
        elif 17 <= hour < 21:
            tod = "evening"
        else:
            tod = "night"
            
        # 5. Cravings
        if craving_severity == 0:
            if "crave" in text_lower or "craving" in text_lower or "urge" in text_lower or "want to smoke" in text_lower:
                craving_severity = 7
            if "strong" in text_lower or "heavy" in text_lower or "bad" in text_lower or "severe" in text_lower:
                craving_severity = max(craving_severity, 9)
                
        # 6. Slips
        if "yes" in text_lower or "smoked" in text_lower or "slip" in text_lower or "lapsed" in text_lower or "smoked today" in text_lower:
            if "didn't" in text_lower or "did not" in text_lower or "no " in text_lower or "not " in text_lower or "never" in text_lower:
                lapsed = False
            else:
                lapsed = True
                
        return {
            "intent": intent,
            "is_keyword": is_keyword,
            "emotions": emotions,
            "environment": environment,
            "occupation": occupation,
            "time_of_day": tod,
            "craving_severity": craving_severity,
            "lapsed": lapsed,
            "raw_text": text
        }
