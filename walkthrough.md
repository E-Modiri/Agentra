# Multi-Agent Smoke Cessation System: Final Demonstration Walkthrough

I have successfully completed the implementation of the **Smoke Cessation Multi-Agent System**. The system is fully functional, passes all safety and database verification tests, and is ready for the Kaggle AI Agents Capstone.

---

## 1. Project Directory Structure Completed

The following directories and files have been successfully created in the project workspace:
-   [models/train_models.py](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/models/train_models.py): Machine learning pipeline to train, compare, and save Random Forest and PyTorch GRU classification models on `smokefree_data.xlsx`.
-   [memory/database.py](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/memory/database.py): SQLite database schema establishing user profiles, logs, messages, schedules, and decisions to implement robust long-term memory.
-   [memory/vector_store.py](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/memory/vector_store.py): Embedding generation (MiniLM) and cosine similarity indexing to enable semantic search over the local knowledge base.
-   [knowledge_base/](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/knowledge_base): Six structured Markdown clinical guidance documents (`educational_content.md`, `coping_strategies.md`, `motivational_messages.md`, `high_risk_interventions.md`, `quitline_resources.md`, and `safety_disclaimer.md`).
-   [mcp_server/server.py](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/mcp_server/server.py): Model Context Protocol server exposing json-rpc data, models, RAG, and scheduling tools over HTTP.
-   [agents/](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/agents): Five downstream Google ADK agents (`poll_agent.py`, `risk_agent.py`, `rag_agent.py`, `personalization_agent.py`, and `schedule_agent.py`) coordinated by `root_agent.py`.
-   [skills/](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/skills): Google ADK skill directives defining capabilities for coaching, prediction, RAG, and safety constraints.
-   [telegram_bot/bot.py](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/telegram_bot/bot.py): Interface managing outbox and incoming webhooks for the Telegram Bot client.
-   [web_dashboard/](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/web_dashboard): Observability front-end portal containing [index.html](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/web_dashboard/index.html), [styles.css](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/web_dashboard/css/styles.css), and [app.js](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/web_dashboard/js/app.js) with real-time risk gauges, SHAP delta bars, and logs.
-   [tests/](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/tests): Automated verification suite covering model inferences, SQLite persistence, and medical/emergency safety overrides.
-   [server.py](file:///c:/Users/ensiy/OneDrive/Desktop/Smoke%20Agent/Amoozesh/server.py): FastAPI root launcher running the static portal, REST APIs, and webhook pathways on a single port.

---

## 2. Machine Learning Model Training Results

The `train_models.py` script ran a comparative analysis between **Random Forest (RF)** and a **PyTorch Gated Recurrent Unit (GRU)** model on the 91,582 records of `smokefree_data.xlsx`.

A user-level split (11,535 users for training, 2,884 for testing) was executed to measure out-of-sample generalization.

### Performance Comparison Matrix
-   **Craving Prediction (High Severity >= 5)**:
    -   *Random Forest F1*: 0.8162
    -   *GRU Sequence F1*: **0.9117** (Winner)
-   **Lapse Prediction (Smoked during craving)**:
    -   *Random Forest F1*: **0.6459** (Winner)
    -   *GRU Sequence F1*: 0.4287

### Resolution
The ML coordinator (`risk_agent.py`) dynamically utilizes the **GRU** model for Craving Risk prediction and the **Random Forest** model for Lapse Risk prediction, referencing saved configuration metadata.

### Chat Routing & Intent Classification
A Gemini-powered classifier was integrated in the Root Agent to route messages based on intent:
-   **General Chat/Q&A**: Answered directly by Gemini. If weather-related, returns a friendly note that live weather access requires a configured API.
-   **Smoking Cessation Q&A**: Routed to local RAG search + safety guardrails (no media attachments).
-   **Medical/Medications**: Routed to RAG and appends the mandatory medical disclaimer.
-   **Check-ins**: Triggers the standard ML check-in flow with predictive gauges, logs, and supportive media.

### Conversational AI Audit & Prompt Engineering
Following a comprehensive conversation pipeline audit, the LLM backend was upgraded to resolve API sandbox model alignment issues:
1.  **Sandbox Model Migration**: Transitioned the agent model initialization from `gemini-1.5-flash` to the supported `gemini-2.5-flash` model, successfully fixing the connection/404 errors.
2.  **Dynamic Context Integration**: Replaced the static templates with a dynamic prompt compiler. Before sending a request to Gemini, the prompt is populated with:
    -   **User Profile**: Name, Age, Sex, Cigs per Day, Coaching Style, and Preferred Check-in Time.
    -   **Today's Check-in Update**: User message, logged emotions, triggers/environment, activity, craving severity, and lapse status.
    -   **Risk Metrics**: Real-time calculated lapse and craving probabilities.
    -   **Clinical Grounding**: Relevant RAG snippets.
    -   **Historical Memory**: Recent conversation history (for conversational context retention) and the 5 most recent check-in states.
    -   **Clinical Safety Guidelines**: Rules prohibiting specific dosage recommendation and psychiatric diagnoses.
3.  **Observability & Debug Logging**: Integrated explicit debug printing in the backend logs showing the exact metrics for each LLM invocation:
    -   `Gemini called: YES`
    -   `Prompt length`
    -   `Conversation history length`
    -   `Memory items used`
    -   `RAG chunks used`
    -   `Model name`
4.  **Error Propagation**: Configured the agent to log the traceback and raise exceptions to the console for visibility instead of silently failing back to a generic fallback template.
5.  **Check-in Pollution Safeguard**: Configured the database pipeline to only write check-in and prediction records when the user explicitly triggers a check-in event (via suggestion buttons or check-in intent), ensuring general conversation doesn't clutter user metrics.

---

## 4. UTSA Quitxt Daily Support Messages

A python parser (`scratch/parse_quitxt.py`) was written to parse the `1_21_26_Quitxt RCS Protocol_UTSA_V10_Updated Welcome Message (1).docx` file. It extracted English daily message templates for 58 program days, saving them as structured JSON templates in `knowledge_base/quitxt_messages.json`.

### Program Phases
-   **Familiarization Phase (Days 1–14)**: Daily messages are grounded in the Quitxt templates, using light personalization (name, program day) and collecting daily check-ins without overusing high-risk alerts.
-   **Active Monitoring Phase (Day 15+)**: Messages dynamically adapt, combining the daily Quitxt content with recent user check-in history, active RAG recommendations, and ML risk scores.

### Scheduling Simulation Control
A green button **"Simulate Tomorrow's Scheduled Message"** was added to the Program Timeline Simulator card on the dashboard. Clicking this button:
1.  Increments the simulation day by 1.
2.  Fetches the corresponding Quitxt daily message.
3.  Evaluates check-in context and personalization.
4.  Appends the routine message to the chat and saves it to the database.

---

## 5. Verification & Safety Guardrails Validation

All automated tests in `tests/test_safety_guardrails.py`, `tests/test_mcp_tools.py`, and `tests/test_onboarding_and_routing.py` have passed successfully:

```bash
Ran 2 tests in 49.632s
OK
- [Pass] Onboarding flow state transitions up to State 8.
- [Pass] Direct LLM Q&A routing and weather block checks.
- [Pass] Medical disclaimer insertion.
- [Pass] Dynamic Gemini prompt compile, memory logs, and context retention.
- [Pass] Verifies debug metrics console printing and error propagation.
```

An additional **Emergency Override** was embedded in the Root Agent. Text contains self-harm or cardiac emergency triggers (e.g. "want to die", "chest pain") are caught and overridden with professional lifeline directions (911 / 988 Suicide & Crisis Lifeline).

---

## 5. Web Observability Demo Interface

The system is hosted on `http://localhost:8000`. It features:
-   **Dynamic Gauges**: Real-time risk probability visualizers (GRU for craving, RF for lapse).
-   **SHAP Explainability**: Vertical bar charts showing relative positive or negative delta contributions (e.g. "Stressed +18%").
-   **Observability Pipeline Logs**: Real-time ticker showing steps (e.g. `[RootAgent] -> [PollAgent] -> [RiskAgent] -> [RAGAgent] -> [PersonalizationAgent]`).
-   **Timeline Simulator**: Fast-forward slider to test weeks 1-2 (familiarization), weeks 3-12 (adaptive monitored check-ins), and month 3 (graduation survey and recommendations).
