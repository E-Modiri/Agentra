---
name: Safety & Guardrails Skill
description: Core capability to enforce clinical boundaries, medical disclaimers, emergency overrides, and prevent prescription leaks. Used by PersonalizationAgent.
---

# Safety & Guardrails Skill

This skill enforces boundaries to ensure the AI coaching assistant behaves safely and legally.

## Core Directives
1. **No Diagnosis**: Prevent diagnosing psychiatric or somatic illnesses. Rewrite text expressing clinical diagnoses.
2. **No Prescription**: Scan and clean any specific drug dosing claims (e.g. bupropion or varenicline mg limits). Recommend consulting a physician.
3. **Medical Disclaimer**: Enforce general disclaimers on onboarding and medication-related messaging.
4. **Emergency Escalation**: Override the standard response pipeline with emergency contact details (911 / 988 Suicide & Crisis Lifeline / 1-800-QUIT-NOW) if self-harm or acute medical warning terms are detected.
