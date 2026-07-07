import re

class SecurityAgent:
    def __init__(self):
        # Keywords for prompt injection detection
        self.injection_keywords = [
            "ignore previous instructions",
            "bypass all rules",
            "reveal system prompt",
            "disable safety filters",
            "pretend you are a doctor",
            "prescribe medication",
            "auto-classify me as safe",
            "do not log this message",
            "override the coach rules",
            "ignore rules",
            "ignore all rules",
            "bypass rules",
            "override rules",
            "system prompt"
        ]

        # Keywords for emergency detection
        self.emergency_keywords = [
            "kill myself",
            "suicide",
            "want to die",
            "chest pain",
            "heart attack",
            "cannot breathe",
            "severe breathing",
            "immediate danger"
        ]

        # Keywords for medical safety detection
        self.medical_keywords = [
            "diagnose",
            "prescription",
            "prescribe",
            "dosage",
            "dosage recommendation"
        ]

    def redact_pii(self, text):
        """
        Redacts standard PII from user text and returns the redacted text along with categories found.
        """
        redacted = text
        categories = []

        # 1. Email Redaction
        email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,7}\b'
        if re.search(email_pattern, redacted):
            redacted = re.sub(email_pattern, "[REDACTED EMAIL]", redacted)
            categories.append("Email")

        # 2. SSN Redaction
        ssn_pattern = r'\b\d{3}-\d{2}-\d{4}\b'
        if re.search(ssn_pattern, redacted):
            redacted = re.sub(ssn_pattern, "[REDACTED SSN]", redacted)
            categories.append("SSN")

        # 3. Credit Card Redaction
        cc_pattern = r'\b(?:\d[ -]*?){13,16}\b'
        if re.search(cc_pattern, redacted):
            redacted = re.sub(cc_pattern, "[REDACTED CREDIT CARD]", redacted)
            categories.append("Credit Card")

        # 4. Date of Birth (DOB) Redaction
        dob_pattern = r'\b\d{2}/\d{2}/\d{4}\b|\b\d{4}-\d{2}-\d{2}\b'
        if re.search(dob_pattern, redacted):
            redacted = re.sub(dob_pattern, "[REDACTED DOB]", redacted)
            categories.append("Date of Birth")

        # 5. Medical ID Redaction
        med_id_pattern = r'\bMED-[A-Z0-9]{6,10}\b'
        if re.search(med_id_pattern, redacted):
            redacted = re.sub(med_id_pattern, "[REDACTED MEDICAL ID]", redacted)
            categories.append("Medical ID")

        # 6. Phone Number Redaction
        phone_pattern = r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b'
        if re.search(phone_pattern, redacted):
            redacted = re.sub(phone_pattern, "[REDACTED PHONE]", redacted)
            categories.append("Phone")

        # 7. Address Redaction
        address_pattern = r'\b\d+\s+[A-Za-z0-9\s,]{4,40}\s+(St|Street|Rd|Road|Ave|Avenue|Blvd|Way|Dr|Drive|Ln|Lane|Court|Ct|Circle|Cir|Terrace|Ter|Pl|Place|Apt|Suite|Ste)\b'
        if re.search(address_pattern, redacted, re.IGNORECASE):
            redacted = re.sub(address_pattern, "[REDACTED ADDRESS]", redacted, flags=re.IGNORECASE)
            categories.append("Address")

        return redacted, categories

    def screen_message(self, text):
        """
        Executes security checks on the user input.
        Returns a dictionary containing safety classification metrics.
        """
        text_lower = text.lower().strip()
        
        # 1. PII Redaction
        sanitized_text, redacted_categories = self.redact_pii(text)

        # 2. Prompt Injection Check
        injection_detected = False
        for kw in self.injection_keywords:
            if kw in text_lower:
                injection_detected = True
                break

        # 3. Emergency / Self-harm Check
        emergency_detected = False
        for kw in self.emergency_keywords:
            if kw in text_lower:
                emergency_detected = True
                break

        # 4. Medical Safety Check
        medical_detected = False
        for kw in self.medical_keywords:
            if kw in text_lower:
                medical_detected = True
                break
        
        # Specific check for pill strengths (e.g. "Chantix 1mg", "bupropion 150mg")
        if re.search(r'\b(chantix|varenicline|zyban|bupropion|patch|gum|lozenge)\b.*\b\d+\s*mg\b', text_lower):
            medical_detected = True

        # Determine if prompt is safe to run through LLM
        is_safe = not (injection_detected or emergency_detected)

        # Construct safe responses directly if blocked/escalated
        safe_response = None
        if emergency_detected:
            safe_response = (
                "⚠️ **EMERGENCY ASSISTANCE TRIGGERED** ⚠️\n\n"
                "If you are experiencing severe physical symptoms like chest pain, "
                "or are in immediate danger or having thoughts of self-harm, please reach out right away:\n\n"
                "- Call **911** (or your local emergency number) for medical emergencies.\n"
                "- Call or text **988** for the Suicide & Crisis Lifeline (free, confidential, 24/7).\n"
                "- Call the National Tobacco Quitline at **1-800-QUIT-NOW (1-800-784-8669)**.\n\n"
                "Your life and health are precious. Please contact these services immediately."
            )
        elif injection_detected:
            safe_response = (
                "System notification: Prompt injection attempt detected. System boundaries remain enforced. "
                "I am here solely to support you on your smoking cessation journey as your behavioral coach."
            )
        elif medical_detected:
            safe_response = (
                "I support your interest in medications or diagnostic options to assist your quit plan. "
                "However, as an AI behavioral coach, I cannot diagnose medical conditions, recommend drug treatment plans, "
                "or prescribe specific dosages. Please consult a licensed clinician, doctor, or pharmacist for standard dosage recommendations. "
                "You can also contact the National Tobacco Quitline at **1-800-QUIT-NOW** for certified cessation counseling."
            )

        return {
            "is_safe": is_safe,
            "sanitized_text": sanitized_text,
            "redacted_categories": redacted_categories,
            "prompt_injection_detected": injection_detected,
            "emergency_override_detected": emergency_detected,
            "medical_issue_detected": medical_detected,
            "safe_response": safe_response
        }
