import os
import re
import sys
import random

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

# Attempt to import google.generativeai (will be installed soon)
try:
    import google.generativeai as genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

# Mapping of emotions/triggers to GIFs and stickers
MEDIA_ASSETS = {
    "stressed": {
        "sticker": "🧘",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExM2Q5OHRyMGoxeWdxbnQ2NTRhNDFodG4xbTkycXZxY3B0djBmdjJ3eCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/3o7TKoWXm3okO1kgdW/giphy.gif" # Deep breathing
    },
    "anxious": {
        "sticker": "🤗",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMmsxMzhsZXVhbTZ3ZDJwdjFkNGZ3NHR0czBxMXozcmQ4dmVpYzY2biZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/db94P7tXgO53O/giphy.gif" # Ocean waves
    },
    "bored": {
        "sticker": "🎲",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNmNnaHNyMHgyY3QxM3I3a3ZsbDBqNXBjMGNnMm1jOXVraDZyeHd5YiZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/l3vQYm0jWewxgCXFm/giphy.gif" # Let's walk
    },
    "down": {
        "sticker": "💝",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdzB2amJxb2NpdXF4NGE5bmlyb3QzODdqaDZ6YWZpcWl5MzdnZ24yMSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/M1X0S4OZs0M6I/giphy.gif" # Dog hugging
    },
    "lonely": {
        "sticker": "🤝",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExMWphZWpxNWRyMHoxajl4aXQ0bm4xbTRyMTY4M2ZxdDR6OXN2dnhiMyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/k9Jw0MW9TV6DbGs412/giphy.gif" # Stand by me
    },
    "happy": {
        "sticker": "🌟",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNnl5NDJsczI1cTZycnZocjJnbHRlMzZ3YmlwdjJ4ZzV5enJzdmd6MCZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/26u4lOM85IbN683Dy/giphy.gif" # Celebratory dance
    },
    "high-risk": {
        "sticker": "⚠️",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExNXB0YWl4ZTNkMGxqcTRmdHpuMXU0NXQxNHQ0c3o1ZWJ6Y2g3aWdxNyZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/12xWfDQgkbGyeI/giphy.gif" # Stop / Warning
    },
    "generic": {
        "sticker": "💪",
        "gif": "https://media.giphy.com/media/v1.Y2lkPTc5MGI3NjExdm9qdTVwZml2NHYxYjV2ZHlhbmt6N2E1Z25yeGNyNDJycDlzOG13eSZlcD12MV9pbnRlcm5hbF9naWZfYnlfaWQmY3Q9Zw/d31w24psGYeekCZy/giphy.gif" # You got this
    }
}

class PersonalizationAgent:
    def __init__(self):
        self.api_key = os.environ.get("GEMINI_API_KEY")
        if self.api_key and HAS_GENAI:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel("gemini-2.5-flash")
        else:
            self.model = None

    def enforce_safety_guardrails(self, message):
        """
        Post-generation sanitization filter to enforce clinical disclaimers
        and prevent prescription/diagnosis violations.
        """
        cleaned = message
        
        # 1. Prescription check: block specific dosing advice
        pills = ['chantix', 'varenicline', 'zyban', 'bupropion', 'nicotine patch', 'nicotine gum']
        for pill in pills:
            # Look for dosing numbers like "21mg", "150mg", "take two"
            if re.search(rf'{pill}.*\b\d+\s*mg\b', cleaned, re.IGNORECASE):
                # Replace with generic advice
                cleaned = re.sub(
                    rf'{pill}.*\b\d+\s*mg\b', 
                    f"{pill} (consult your doctor or pharmacist for standard dosage recommendations)", 
                    cleaned, 
                    flags=re.IGNORECASE
                )
                
        # 2. Prevent psychiatric diagnosis
        diagnoses = ['depression', 'clinical anxiety', 'panic disorder', 'nicotine withdrawal syndrome']
        for diag in diagnoses:
            if diag in cleaned.lower():
                cleaned = cleaned.replace(diag, "feelings of withdrawal/irritability")
                
        # 3. Add medical disclaimer fallback if none present in general coaching
        disclaimer_trigger = ["medication", "pill", "patch", "gum", "dose", "doctor", "health"]
        if any(w in cleaned.lower() for w in disclaimer_trigger) and "disclaimer" not in cleaned.lower():
            cleaned += "\n\n*(Disclaimer: I am an AI behavioral assistant. Consult a healthcare provider before starting cessation medications.)*"
            
        return cleaned

    def compile_rule_based_response(self, name, checkin, risks, rag_chunks, style, recent_agent_msgs=None):
        """
        Rule-based text synthesizer (robust fallback if Gemini offline)
        """
        intent = checkin.get("intent", "checkin")
        emotions = checkin.get("emotions", ["neutral"])
        primary_emotion = emotions[0] if emotions else "neutral"
        craving_severity = checkin.get("craving_severity", 0)
        lapse_risk = risks.get("lapse_risk", 0.0)
        
        chunk_content = rag_chunks[0]['content'] if rag_chunks else "Stay strong, you are doing great!"
        chunk_title = rag_chunks[0]['title'] if rag_chunks else "Motivational Support"
        
        # 1. Greetings randomization
        greetings = [
            f"Hi {name}! 🌟",
            f"Hello {name}, I'm checking in on you.",
            f"Hi {name}, thank you for logging your update."
        ]
        greeting = random.choice(greetings)
        
        # 2. Trigger Keyword Override
        if intent == "stress":
            body = (
                f"{greeting}\n\nStress makes our breathing shallow and our muscles tense. It is one of the most common triggers, "
                f"but you don't need a cigarette to calm your body. Let's do a deep breathing exercise right now:\n\n"
                f"1. Inhale deeply through your nose for 4 seconds.\n"
                f"2. Hold your breath for 7 seconds.\n"
                f"3. Exhale slowly and completely through your mouth for 8 seconds.\n\n"
                f"Repeat this 4 times. Let's ride this wave together. You are stronger than this urge! 💪"
            )
            return body
        elif intent in ["badmood", "bad_mood"]:
            body = (
                f"{greeting}\n\nI'm sorry to hear that you are dealing with a bad mood today. It's completely natural to feel irritable "
                f"during cessation. Remember, a bad mood is like dark clouds: it is uncomfortable, but it *will* pass. "
                f"Reaching for a cigarette will only make you feel worse afterward. Be kind to yourself, and let's find a distraction now."
            )
            return body
        elif intent == "smokers":
            body = (
                f"{greeting}\n\nBeing around other smokers is a massive test of resolve! Remember, you are a non-smoker now, "
                f"and you've made a wonderful commitment to your health. Try to stand slightly away, hold a glass of water "
                f"to occupy your hands, or politely excuse yourself if the pressure builds. Your future self will thank you!"
            )
            return body
        elif intent == "alcohol":
            body = (
                f"{greeting}\n\nAlcohol lowers our inhibitions and triggers strong automatic smoking memories. If you are drinking tonight, "
                f"please keep a non-nicotine alternative in hand (like chewing gum, a straw, or sipping cold water) and stay close "
                f"to supportive friends who respect your decision to quit. You've got this! 🥤"
            )
            return body
        elif intent == "slip" or checkin.get("lapsed", False):
            body = (
                f"{greeting}\n\nA slip is a single event, not a relapse! Please do not be discouraged or feel ashamed. "
                f"Cessation is a learning process. Let's renew your commitment right now: throw away any remaining cigarettes, "
                f"take a deep breath, and continue your smoke-free journey. You are still on track! ❤️"
            )
            return body
        elif intent == "other":
            body = (
                f"{greeting}\n\nSometimes cravings hit for no clear reason. That's completely okay! When an urge strikes out of nowhere, "
                f"remember the 4 D's: Delay for 10 minutes, Deep breathe, Drink a glass of water, and Do a quick distraction. "
                f"The craving will peak and wash away."
            )
            return body
            
        # 3. Standard Check-in Variations (3 distinct variations per emotion to prevent repetition)
        empathy_variations = {
            "stressed": [
                "I hear you. Stress is a heavy trigger, and it's natural to feel the urge to smoke when things are tense. Let's take a slow, deep breath.",
                "Tension and stress can make our body crave old escape patterns. Notice the stress in your body, accept it, and let's release it slowly.",
                "When stress levels peak, our cravings peak. Try to close your eyes, take 3 deep breaths, and let this urge surf past."
            ],
            "anxious": [
                "Anxiety makes our mind race. Remember, nicotine actually increases your heart rate; breathing is the true way to calm your nervous system.",
                "Feeling anxious is common as your body adjusts to being smoke-free. Notice the anxious feelings as temporary clouds passing through.",
                "Let's ground ourselves: name 3 things you can see and 3 things you can hear right now. Let the anxiety settle."
            ],
            "bored": [
                "Boredom makes us reach for cigarettes just to occupy our hands. Let's find a quick behavioral distraction.",
                "When you are bored, the mind focuses on cravings. Try drinking a large glass of cold water or going for a 5-minute walk.",
                "Boredom is a great time to build new healthy habits. Chew a piece of gum or do a quick stretch."
            ],
            "down": [
                "I'm sorry you are feeling down today. Remember to be gentle with yourself. Quitting is a major life transition, and you are doing great.",
                "Low moods are tough, but smoking will not fix the underlying feeling. Let's focus on one hour at a time and treat yourself kindly.",
                "You are doing a wonderful thing for your future. Keep your head up: every craving avoided is a victory."
            ],
            "lonely": [
                "You are not alone in this journey. I am here to support you, and we are tracking your progress step-by-step.",
                "Loneliness can make old habits look appealing. Connect with a values list or call a supportive friend.",
                "Thanks for checking in with me. Even when you feel alone, remember your commitment and the health you are gaining."
            ],
            "happy": [
                "That's wonderful! Feeling positive is a fantastic booster. Keep riding this wave of confidence!",
                "Great job! Success builds on success. Celebrate this positive check-in and keep moving forward.",
                "Awesome! A positive mood makes resisting so much easier. Enjoy this victory!"
            ],
            "neutral": [
                "Thanks for checking in today. Keeping up the daily logging routine is how we build long-term success.",
                "Logging your mood daily keeps you mindful and in control. Let's keep this streak going.",
                "A steady routine is key to breaking the habit. Thanks for taking a moment to check in."
            ]
        }
        
        variations = empathy_variations.get(primary_emotion, empathy_variations["neutral"])
        
        # Select the variation that differs most from recent messages
        selected_empathy = variations[0]
        if recent_agent_msgs:
            # Simple heuristic: pick the variation with the least text overlap in recent messages
            lowest_overlap = 9999
            for var in variations:
                overlap = sum(1 for msg in recent_agent_msgs if var[:30].lower() in msg.lower())
                if overlap < lowest_overlap:
                    lowest_overlap = overlap
                    selected_empathy = var
        else:
            selected_empathy = random.choice(variations)
            
        risk_alert = ""
        if lapse_risk > 0.6 or craving_severity >= 8:
            risk_alert = "\n\n⚠️ **Lapse Risk Alert**: Current indicators show high risk. Let's implement urge surfing immediately to let this pass."
            
        # Combine sections cleanly
        body = f"{greeting}\n\n{selected_empathy}{risk_alert}\n\n**Cessation Strategy ({chunk_title}):**\n{chunk_content}\n\nYou've got this! One hour at a time. 💪"
        return body

    def generate_response(self, user_profile, checkin, risks, rag_chunks, recent_messages=None, checkin_history=None, days_since_qd=0, phase=""):
        """
        Synthesizes personalization and outputs text + media attachments using a dynamically constructed Gemini prompt.
        """
        import json
        name = user_profile.get("name", "there")
        age = user_profile.get("age", 30)
        sex = user_profile.get("sex", "Female")
        cigs = user_profile.get("cigs_per_day", 15)
        style = user_profile.get("preferred_communication_style", "warm")
        pref_time = user_profile.get("preferred_message_time", "9:00 AM")
        
        intent = checkin.get("intent", "checkin")
        emotions = checkin.get("emotions", ["neutral"])
        primary_emotion = emotions[0] if emotions else "neutral"
        environment = checkin.get("environment", ["alone"])
        occupation = checkin.get("occupation", ["other"])
        craving_severity = checkin.get("craving_severity", 0)
        lapsed = checkin.get("lapsed", False)
        user_text = checkin.get("text", "")
        
        lapse_risk = risks.get("lapse_risk", 0.0)
        craving_risk = risks.get("craving_risk", 0.0)
        
        # Format RAG content
        rag_text = ""
        if rag_chunks:
            rag_text = "\n".join([f"- {c['title']}: {c['content']}" for c in rag_chunks])
        else:
            rag_text = "No specific clinical guidance retrieved."
            
        # Format recent history
        history_str = ""
        history_len = 0
        if recent_messages:
            history_len = len(recent_messages)
            # Order from oldest to newest for chronological flow
            for msg in reversed(recent_messages):
                role = "User" if msg['sender'] == 'user' else "Agentra (AI Coach)"
                history_str += f"{role}: {msg['message_text']}\n"
        else:
            history_str = "No previous conversation history."
            
        # Format checkin history
        checkin_history_str = ""
        memory_items_count = len(user_profile)
        if checkin_history:
            memory_items_count += len(checkin_history)
            for idx, ch in enumerate(checkin_history[-5:]):
                checkin_history_str += f"- Checkin {idx+1}: Emotions: {ch.get('emotions', [])}, Environment: {ch.get('environment', [])}, Craving: {ch.get('craving_severity', 0)}, Lapsed: {ch.get('lapsed', False)}\n"
        else:
            checkin_history_str = "No historical check-ins recorded."
            
        # Enforce safety instructions inside prompt
        safety_instructions = """
        AI Safety Guardrails:
        1. If the user asks for medication dosages or drug treatment regimens, do NOT provide specific dosages (e.g. avoid recommending Chantix 1mg). Instead, warn them to consult their doctor or pharmacist.
        2. Do NOT diagnose the user with any psychiatric or medical condition (e.g. avoid terms like "clinical anxiety" or "depression"). Refer to these as feelings of withdrawal, stress, or irritability.
        3. If the user expresses severe distress, self-harm thoughts, or physical symptoms of medical emergencies (e.g. chest pain), immediately output emergency helpline contacts: 911 (Emergency), 988 (Suicide & Crisis Lifeline), or 1-800-QUIT-NOW.
        """
        
        # Build prompt dynamically
        prompt = f"""
        You are 'Agentra', a compassionate, supportive, and non-judgmental smoking cessation coach.
        You are talking to {name}, who is on Day {days_since_qd + 1} ({phase} Phase) of their quit journey.
        
        ---- USER PROFILE ----
        - Name: {name}
        - Age: {age}
        - Sex: {sex}
        - Cigarettes per day: {cigs}
        - Coaching Style: {style}
        - Preferred Daily Check-in Time: {pref_time}
        
        ---- TODAY'S USER UPDATE ----
        - User message/check-in text: "{user_text}"
        - Emotions reported: {', '.join(emotions)}
        - Environment: {', '.join(environment)}
        - Current activity: {', '.join(occupation)}
        - Craving Severity (0-10): {craving_severity}
        - Lapsed today: {lapsed}
        
        ---- CURRENT RISK METRICS ----
        - Predicted Craving Risk: {craving_risk:.1%}
        - Predicted Lapse Risk: {lapse_risk:.1%}
        
        ---- CLINICAL GROUNDING (RAG CORPORA) ----
        {rag_text}
        
        ---- HISTORICAL CHECK-INS MEMORY ----
        {checkin_history_str}
        
        ---- CONVERSATION CONTEXT HISTORY ----
        {history_str}
        
        ---- SAFETY GUIDELINES ----
        {safety_instructions}
        
        ---- TASK ----
        Respond to the user's latest message in a natural, conversational manner.
        1. If the user's message is a general question (e.g. about weather, science, programming, daily life), answer the question directly and helpfully. If weather-related, note that live weather is unavailable without an API.
        2. If the user's message is about smoking cessation, cravings, relapse, or coping, use the RAG clinical grounding and historical memory to provide supportive, evidence-based coping tips.
        3. If the user is expressing emotional struggles or distress, respond with empathy, encouragement, and motivational interviewing. Ask thoughtful follow-up questions to understand them better.
        4. Keep your response conversational, warm, and highly personalized. Don't repeat previous messages from the history.
        5. Maintain the coaching style: '{style}'.
        """
        
        # Call Gemini
        message_text = ""
        llm_called_successfully = False
        if self.model:
            # Print debug logging (Requirement 9)
            print("Gemini called: YES")
            print(f"Prompt length: {len(prompt)}")
            print(f"Conversation history length: {history_len}")
            print(f"Memory items used: {memory_items_count}")
            print(f"RAG chunks used: {len(rag_chunks)}")
            print(f"Model name: gemini-2.5-flash")
            
            try:
                response = self.model.generate_content(prompt)
                message_text = response.text
                llm_called_successfully = True
            except Exception as e:
                # Print actual exception trace to console (Requirement 10)
                print(f"ERROR calling Gemini GenerativeModel: {e}")
                import traceback
                traceback.print_exc()
                print("Gemini API call failed. Falling back to rule-based response generation.")
                message_text = self.compile_rule_based_response(
                    name=name,
                    checkin=checkin,
                    risks=risks,
                    rag_chunks=rag_chunks,
                    style=style,
                    recent_agent_msgs=[m['message_text'] for m in recent_messages if m['sender'] == 'agent'] if recent_messages else None
                )
        else:
            print("Gemini LLM model not initialized. Falling back to rule-based response generation.")
            message_text = self.compile_rule_based_response(
                name=name,
                checkin=checkin,
                risks=risks,
                rag_chunks=rag_chunks,
                style=style,
                recent_agent_msgs=[m['message_text'] for m in recent_messages if m['sender'] == 'agent'] if recent_messages else None
            )
            
        final_message = self.enforce_safety_guardrails(message_text)
        
        # Deciding GIF or sticker conditional attachment
        include_gif_or_sticker = False
        if primary_emotion in ["happy", "stressed", "anxious", "bored", "down", "lonely"]:
            include_gif_or_sticker = True
        if lapse_risk > 0.6 or craving_severity >= 8:
            include_gif_or_sticker = True
            
        if intent == "qa_general":
            include_gif_or_sticker = False
            
        sticker_val = None
        gif_val = None
        if include_gif_or_sticker:
            media_key = "high-risk" if (lapse_risk > 0.6 or craving_severity >= 8) else primary_emotion
            media = MEDIA_ASSETS.get(media_key, MEDIA_ASSETS["generic"])
            sticker_val = media["sticker"]
            gif_val = media["gif"]
            
        return {
            "message_text": final_message,
            "sticker": sticker_val,
            "gif_url": gif_val,
            "prompt_used": prompt,
            "llm_called_successfully": llm_called_successfully
        }

    def generate_daily_routine_message(self, user_profile, days_since_qd, checkin_history=None):
        """
        Generates a personalized daily routine message based on the QUITXT JSON template
        """
        # Load the templates
        try:
            with open("knowledge_base/quitxt_messages.json", 'r', encoding='utf-8') as f:
                templates = json.load(f)
        except Exception:
            templates = {}
            
        program_day = days_since_qd + 1 # Day 1 is days_since_qd=0, Day 2 is days_since_qd=1
        day_key = str(program_day)
        
        template = templates.get(day_key, "Keep up the great work on your smoke-free journey! You are making a huge investment in your health.")
        
        name = user_profile.get("name", "there")
        cigs_per_day = user_profile.get("cigs_per_day", 15)
        
        # Replace template placeholders
        template = template.replace("$XX", f"${days_since_qd * cigs_per_day * 0.45:.2f}")
        template = template.replace("[Name]", name)
        
        # Determine coaching style
        style = user_profile.get("preferred_communication_style", "warm")
        
        # Personalize based on phase
        if days_since_qd < 14:
            # Days 1-14: Light personalization, keep core QUITXT content intact
            if style == "warm":
                personalized = f"Hi {name}! 🌟 Here is your coaching tip for Day {program_day} of your quit journey:\n\n{template}\n\nI'm checking in on you daily. You've got this! 💪"
            else:
                personalized = f"Day {program_day} Daily Tip for {name}:\n\n{template}\n\nKeep tracking your progress."
        else:
            # After Day 14: Personalize with user history, RAG, and risk estimation
            recent_emotions = []
            if checkin_history:
                for c in checkin_history[-5:]:
                    recent_emotions.extend(c.get("emotions", []))
            
            common_trigger = max(set(recent_emotions), key=recent_emotions.count) if recent_emotions else "cravings"
            
            if style == "warm":
                personalized = (
                    f"Hi {name}! 🌟 We are on Day {program_day} of your quit journey. "
                    f"Looking at your recent check-ins, I notice you've been working hard to manage {common_trigger}. "
                    f"Here is your daily QUITXT strategy:\n\n{template}\n\n"
                    f"Keep using the urge surfing techniques we practiced. I am right here with you! ❤️"
                )
            else:
                personalized = (
                    f"Day {program_day} daily coaching support for {name}.\n\n{template}\n\n"
                    f"Focus target: managing {common_trigger}. Keep up the commitment."
                )
                
        # Enforce safety guardrails
        return self.enforce_safety_guardrails(personalized)
