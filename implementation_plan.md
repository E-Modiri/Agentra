# Capstone-Grade Implementation Plan: Smoke Cessation Multi-Agent System (MCP, RAG, & Explainable AI)

This document details the production-ready architectural design and deployment roadmap for the **Smoke Cessation Multi-Agent System**. Designed for the **Kaggle AI Agents Capstone**, it uses the **Google Agent Development Kit (ADK)**, **Model Context Protocol (MCP)**, dual client interfaces (**Telegram Bot** + **Observability Web Dashboard**), semantic RAG, dual prediction engines (**Random Forest** and **PyTorch GRU**), model explainability, and a robust safety guardrail layer.

---

## 1. Production Architecture Diagram

The system decouples the client interfaces, the multi-agent orchestrator (running on Google Agent Runtime), and the underlying data/model components. All agents interact with data, models, and external services exclusively through the **MCP Server**.

```mermaid
graph TD
    %% User Interfaces
    subgraph Clients [Client Layer]
        Telegram[Telegram Bot Client]
        WebDash[Web Observability Dashboard]
    end

    %% Backend Services
    subgraph Backend [Backend API & Agent Orchestration]
        API[FastAPI Gateway]
        RootAgent[Root Orchestrator Agent]
        
        subgraph Agents [Google ADK Agents]
            PollAgent[Poll & Input Agent]
            RiskAgent[Neural Risk Estimation Agent]
            RAGAgent[RAG Knowledge Agent]
            PersonalAgent[Message Personalization Agent]
            ScheduleAgent[Schedule Agent]
        end
    end

    %% Model Context Protocol Gateway
    subgraph MCPGateway [Model Context Protocol Gateway]
        MCPServer[Cessation MCP Server]
    end

    %% Resources & Infrastructure
    subgraph Infrastructure [Data & Model Infrastructure]
        DB[(SQLite / Persistent DB)]
        RAGStore[(Vector DB: ChromaDB / FAISS)]
        MLModels[ML Inference Engine: RF & PyTorch GRU]
        ExternalAPIs[Giphy / Tenor GIF API]
    end

    %% Communications
    Telegram <-->|HTTPS / Webhooks| API
    WebDash <-->|HTTP / WebSockets / SSE| API
    API <-->|ADK Runner| RootAgent
    
    RootAgent <--> PollAgent
    RootAgent <--> RiskAgent
    RootAgent <--> RAGAgent
    RootAgent <--> PersonalAgent
    RootAgent <--> ScheduleAgent

    %% MCP connections (Crucial)
    RootAgent <-->|JSON-RPC over Stdiod/SSE| MCPServer
    PollAgent <-->|JSON-RPC| MCPServer
    RiskAgent <-->|JSON-RPC| MCPServer
    RAGAgent <-->|JSON-RPC| MCPServer
    PersonalAgent <-->|JSON-RPC| MCPServer
    ScheduleAgent <-->|JSON-RPC| MCPServer

    MCPServer <-->|SQL Queries| DB
    MCPServer <-->|Vector Search| RAGStore
    MCPServer <-->|Model Evaluation & SHAP| MLModels
    MCPServer <-->|API Calls| ExternalAPIs
```

---

## 2. Agent Responsibilities & Skill Mapping

The orchestration is governed by **7 Agent Skills** representing reusable, testable capabilities.

| Agent | Responsibility | Associated Skill | Skill Description / Placement |
| :--- | :--- | :--- | :--- |
| **Root Agent** | Coordinates downstream agents, manages context transition, handles logging, manages memory integration, routes MCP calls, and coordinates workflow execution. | **Root System Orchestration** | Guides execution, parses workflow state, and maintains conversational history. |
| **Poll & Input Agent** | Handles intake sequence (UT Health Quitxt protocol), collects daily check-ins (emotions, contexts, smoking status), and processes inputs. | **Progress Evaluation Skill** & **Smoking Cessation Coaching Skill** | Implements standard intake questionnaires, score aggregation, and clinical progress assessments (Weeks 1-2 pre-quit vs Weeks 3-12 active monitoring). |
| **Neural Risk Agent** | Orchestrates prediction calls to Random Forest and GRU models. Identifies the most appropriate model per target, extracts SHAP explanations, and yields probability risks. | **Risk Prediction Skill** | Coordinates ML execution. Uses SHAP for feature importances and extracts temporal sequence features for GRU. |
| **RAG Knowledge Agent**| Performs semantic retrieval against local text corpora. Embeds query vectors, applies metadata filtering, and returns grounded snippets. | **RAG Retrieval Skill** | Conducts semantic lookup over Markdown databases using MiniLM embeddings. |
| **Message Personalization Agent** | Merges context (profile, risks, triggers, RAG snippets) and formats LLM prompts (using Gemini 1.5/3.5 Flash). Adds emojis, stickers, and GIFs, and filters output. | **Adaptive Messaging Skill** & **Safety & Guardrails Skill** | Generates highly empathetic, clinical-style messages. Sanitizes inputs, enforces medical disclaimers, and applies safety checks. |
| **Schedule Agent** | Calculates message intervals, maintains message delivery schedules, and manages scheduled triggers in the database queue. | **Scheduling Skill** | Configures and schedules events using deterministic time cadences based on predicted risk tiers (High, Medium, Low). |

---

## 3. Project Directory Structure

```
smoking_cessation_system/
├── config/
│   └── settings.py               # Application configurations and API keys
├── knowledge_base/               # Semantic RAG Knowledge Base
│   ├── educational_content.md     # FDA medications, health benefits, withdrawal
│   ├── coping_strategies.md       # ACT, urge surfing, mindfulness
│   ├── motivational_messages.md   # Encouraging quotes, cognitive reframing
│   ├── high_risk_interventions.md # Grounding exercises, crisis management
│   ├── quitline_resources.md      # Telephone lines (1-800-QUIT-NOW)
│   └── safety_disclaimer.md       # Disclaimers and boundaries
├── mcp_server/                   # Model Context Protocol Server
│   ├── __init__.py
│   ├── server.py                 # MCP Server core logic
│   └── tools/                    # Tool handlers for prediction, RAG, and memory
├── memory/                       # SQLite DB, Vector Database and File Storage
│   ├── database.py               # SQLite schema & SQL operations
│   ├── vector_store.py           # Embeddings and vector search (ChromaDB / NumPy)
│   └── seed_knowledge.py         # Script to parse and index knowledge_base/*.md
├── telegram_bot/                 # Telegram interface
│   ├── bot.py                    # Bot handler & interaction flow
│   └── templates.py              # Custom buttons, GIFs, stickers mapping
├── web_dashboard/                # Real-time dashboard for observability
│   ├── index.html                # Semantic HTML5 Structure
│   ├── css/
│   │   └── styles.css            # Dark mode, Glassmorphism, animations
│   └── js/
│       └── app.js                # SSE/WebSocket integrations and Chart rendering
├── agents/                       # Google ADK Agents
│   ├── __init__.py
│   ├── root_agent.py             # Main Orchestration Agent
│   ├── poll_agent.py             # User check-in and questionnaire parsing
│   ├── risk_agent.py             # ML prediction coordinator
│   ├── rag_agent.py              # Knowledge retrieval agent
│   ├── personalization_agent.py  # LLM personalizer
│   └── schedule_agent.py         # Timing agent
├── skills/                       # Custom project skills (AGY custom skills)
│   ├── coaching_skill/
│   │   └── SKILL.md
│   ├── prediction_skill/
│   │   └── SKILL.md
│   ├── rag_skill/
│   │   └── SKILL.md
│   └── safety_skill/
│       └── SKILL.md
├── tests/                        # Automated tests (pytest)
│   ├── test_agents.py
│   ├── test_mcp_tools.py
│   └── test_safety_guardrails.py # Core guardrail and disclaimer tests
├── models/                       # Scikit-Learn & PyTorch ML artifacts
│   ├── train_models.py           # ML training script (RF and GRU comparison)
│   ├── craving_rf.joblib
│   ├── lapse_rf.joblib
│   ├── craving_gru.pth
│   ├── lapse_gru.pth
│   └── model_metadata.json       # Holds performance metrics and tells system which model is better
├── server.js                     # Root Server launcher (runs FastAPI backend + UI)
├── requirements.txt              # Python packages (fastapi, torch, scikit-learn, joblib, chromadb, etc.)
└── package.json                  # Node.js setup
```

---

## 4. MCP Server & Tools Design

The MCP Server exposes a JSON-RPC interface over stdin/stdout (or SSE) implementing the Model Context Protocol.

### Exposed Tools Specification

#### 1. `predict_craving_risk`
*   **Description**: Calculates craving risk percentage and returns feature importance contributions (SHAP/Attention weights).
*   **Arguments**:
    ```json
    {
      "account_id": {"type": "string"},
      "features": {
        "type": "object",
        "properties": {
          "cigs_per_day": {"type": "integer"},
          "days_since_qd": {"type": "integer"},
          "emotions": {"type": "array", "items": {"type": "string"}},
          "environment": {"type": "array", "items": {"type": "string"}},
          "occupation": {"type": "array", "items": {"type": "string"}},
          "time_of_day": {"type": "string"}
        }
      }
    }
    ```

#### 2. `predict_lapse_risk`
*   **Description**: Predicts probability of relapse (lapse) and provides SHAP-based feature contributions.
*   **Arguments**: Same as `predict_craving_risk`.

#### 3. `retrieve_rag_content`
*   **Description**: Performs a vector lookup on the localized knowledge base.
*   **Arguments**:
    ```json
    {
      "query": {"type": "string"},
      "filters": {
        "type": "object",
        "properties": {
          "emotion": {"type": "string"},
          "risk_level": {"type": "string"},
          "phase": {"type": "string"}
        }
      },
      "limit": {"type": "integer", "default": 2}
    }
    ```

#### 4. `save_daily_checkin`
*   **Description**: Persists the daily check-in (mood, triggers, cigarettes smoked, time) into the database.
*   **Arguments**:
    ```json
    {
      "account_id": {"type": "string"},
      "emotions": {"type": "array", "items": {"type": "string"}},
      "environment": {"type": "array", "items": {"type": "string"}},
      "occupation": {"type": "array", "items": {"type": "string"}},
      "time_of_day": {"type": "string"},
      "days_since_qd": {"type": "integer"},
      "craving_severity": {"type": "integer"},
      "lapsed": {"type": "boolean"}
    }
    ```

#### 5. `get_user_history`
*   **Description**: Returns historical check-ins, moods, and risk levels for sequence modeling (GRU).
*   **Arguments**:
    ```json
    {
      "account_id": {"type": "string"},
      "limit_days": {"type": "integer", "default": 14}
    }
    ```

#### 6. `schedule_message`
*   **Description**: Adds a future message event to the database queue.
*   **Arguments**:
    ```json
    {
      "account_id": {"type": "string"},
      "message_type": {"type": "string"},
      "scheduled_time": {"type": "string"}
    }
    ```

#### 7. `get_quit_resources`
*   **Description**: Pulls safety contacts, emergency helpline details, and resources.
*   **Arguments**:
    ```json
    {
      "state_or_zip": {"type": "string", "default": "US"}
    }
    ```

#### 8. `retrieve_progress_summary`
*   **Description**: Returns aggregate metrics (days smoke-free, cravings avoided, engagement level) for final evaluation.
*   **Arguments**:
    ```json
    {
      "account_id": {"type": "string"}
    }
    ```

---

## 5. Long-Term Memory Design

User history and metadata are stored in a local SQLite database (`memory/storage.db`) accessed exclusively through the MCP server.

### SQLite Schema Definition

```sql
-- User Profile & Settings Table
CREATE TABLE users (
    account_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    age INTEGER NOT NULL,
    sex TEXT NOT NULL,
    cigs_per_day INTEGER NOT NULL,
    quit_date TIMESTAMP NOT NULL,
    time_to_first_cig TEXT NOT NULL,
    preferred_communication_style TEXT DEFAULT 'warm', -- 'warm', 'direct', 'humorous'
    preferred_message_time TEXT DEFAULT '09:00',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Daily Check-ins Table
CREATE TABLE checkins (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    days_since_qd INTEGER NOT NULL,
    emotions TEXT NOT NULL,       -- JSON array (e.g. ["stressed", "anxious"])
    environment TEXT NOT NULL,    -- JSON array (e.g. ["alone", "friends"])
    occupation TEXT NOT NULL,     -- JSON array (e.g. ["drinking", "working"])
    time_of_day TEXT NOT NULL,    -- 'morning', 'midday', 'evening', 'night'
    craving_severity INTEGER DEFAULT 0,
    lapsed BOOLEAN DEFAULT FALSE,
    raw_user_text TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES users(account_id)
);

-- Predictions Log Table (for Auditing and Trends)
CREATE TABLE predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    checkin_id INTEGER,
    craving_prob REAL NOT NULL,
    lapse_prob REAL NOT NULL,
    selected_model_craving TEXT NOT NULL, -- 'RF' or 'GRU'
    selected_model_lapse TEXT NOT NULL,   -- 'RF' or 'GRU'
    shap_contributions TEXT NOT NULL,      -- JSON object (e.g. {"stress": 0.18, "coffee": 0.11})
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES users(account_id)
);

-- System Intervention & Messages Table
CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    sender TEXT NOT NULL,          -- 'user' or 'agent'
    message_text TEXT NOT NULL,
    message_type TEXT NOT NULL,    -- 'onboarding', 'motivational', 'educational', 'intervention', 'safety'
    retrieved_chunks TEXT,         -- JSON array of retrieved texts
    rationale TEXT,                -- Rationale for selecting this message
    prompt_used TEXT,              -- Prompt fed to LLM
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES users(account_id)
);

-- Scheduling Queue Table
CREATE TABLE schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT NOT NULL,
    scheduled_for TIMESTAMP NOT NULL,
    message_type TEXT NOT NULL,
    status TEXT DEFAULT 'queued',  -- 'queued', 'sent', 'failed'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(account_id) REFERENCES users(account_id)
);
```

---

## 6. Semantic RAG Pipeline

The RAG pipeline provides context-grounded evidence during message personalization.

```
       +----------------------------+
       |   User Context Vector      |
       |  (MiniLM-L6-v2 Embedder)   |
       +--------------+-------------+
                      |
                      v
      +---------------+---------------+
      |    Cosine Similarity Query    |  <-- Filter by Metadata (Phase, Style)
      +---------------+---------------+
                      |
                      v
        +-------------+-------------+
        |   Top K (e.g. K=2) Chunks |
        +-------------+-------------+
                      |
                      v
+---------------------+---------------------+
| Prompt Construction (Personalization)      |
|                                           |
| "Combine the retrieved Clinical Content:  |
|  {retrieved_chunks} with user state       |
|  to generate a safe, empathetic message." |
+---------------------+---------------------+
                      |
                      v
             +--------+--------+
             |    LLM Generation   |
             +-----------------+
```

1.  **Ingestion & Chunking**:
    *   Parse localized Markdown files in `knowledge_base/` using markdown header division (e.g. subheadings representing specific strategies like "Urge Surfing").
    *   Generate metadata for each chunk containing targets: `{"category": "coping_strategy", "emotion": "stressed", "risk": "high", "phase": "active"}`.
2.  **Vector Embedding**:
    *   Use a lightweight SentenceTransformer model (`all-MiniLM-L6-v2`) via PyTorch/Scikit-Learn to generate 384-dimensional dense vectors.
    *   Index embeddings in an in-memory vector store (numpy matrix + Cosine Similarity) or ChromaDB.
3.  **Context Matching Matrix**:
    *   When the RAG Knowledge Agent is triggered, it maps numerical risk scores and categorical check-in logs directly into a query vector:
        *   *Query text*: "Coping with [emotion] when craving is [craving_level] and lapse risk is [lapse_risk] during [occupation] while [environment]."
    *   A pre-filtering pass matches metadata (e.g. only fetching `high_risk_interventions` if `lapse_risk > 0.5`).
    *   Returns the top-2 chunks + sources to the Message Personalization Agent.

---

## 7. Deployment Architecture (Google Agent Runtime)

The application fits inside the Google Agent Runtime ecosystem, containerized and configured for auto-scaling.

```
+-------------------------------------------------------+
|                 Google Cloud Platform                 |
|                                                       |
|   +-----------------------------------------------+   |
|   |             Google Agent Runtime              |   |
|   |  - Orchestrates ADK Agents                     |   |
|   |  - Manages Agent Execution Loop               |   |
|   +-----------------------+-----------------------+   |
|                           |                           |
|                           v                           |
|   +-----------------------------------------------+   |
|   |              FastAPI Container                |   |
|   |  - Hosts Backend Router and Endpoint Hooks    |   |
|   |  - Connects Web Dashboard and Telegram        |   |
|   +-----------------------+-----------------------+   |
|                           |                           |
|                           v                           |
|   +-----------------------------------------------+   |
|   |              Local MCP Container              |   |
|   |  - Runs Cessation MCP Server                  |   |
|   |  - Loads PyTorch models, DB, ChromaDB         |   |
|   +-----------------------------------------------+   |
+-------------------------------------------------------+
```

*   **ADK Run Pipeline**:
    *   An orchestrator script uses the ADK Runner to load agent profiles (`root_agent.py`, `poll_agent.py`, etc.) and sets system policies.
*   **FastAPI Backend Host**:
    *   Serves the Web UI statically.
    *   Handles Telegram webhook callbacks from the Telegram server.
    *   Starts the local MCP Server process using standard Python subprocess pipes or HTTP/SSE streams.
*   **Environment Settings**:
    *   `TELEGRAM_BOT_TOKEN`: Key to verify bot interactions.
    *   `GEMINI_API_KEY`: API key for Gemini LLM prompting.
    *   `DATABASE_URL`: Location of the SQLite storage file.
    *   `ENVIRONMENT`: Set to `production` or `development`.

---

## 8. Dashboard Layout & Observability Mockup

The Web Observability Dashboard acts as a window into the multi-agent decision forest. Built with standard HTML5, CSS3 Glassmorphism, and Chart.js, it uses Server-Sent Events (SSE) to update in real time.

```
+----------------------------------------------------------------------------------------------------------------------+
|  [Logo] SMOKEFREE ACTIVE COACHING DASHBOARD -- OBSERVABILITY PANEL                          [ Jane Doe | Day 16 ]    |
+----------------------------------------------------------------------------------------------------------------------+
|  USER PROFILE CARD                         |  MULTI-AGENT SYSTEM PIPELINE REASONING (REAL-TIME LOGS)                 |
|  - Name: Jane Doe    Age: 32   Sex: Female |  12:04:05 [RootAgent] Invoking PollAgent...                             |
|  - Cigs/Day: 20    Time to First Cig: <5   |  12:04:06 [PollAgent] Check-in logged: Stressed, Alone, evening.        |
|  - Phase: 2 (Active Monitoring)            |  12:04:07 [RiskAgent] Running ML Risk Models. Selecting GRU (Lapse)...    |
|  - Preferred Style: Compassionate (Warm)   |  12:04:08 [RAGAgent] Querying Knowledge Base. Retrieved: ACT_surfing.md |
|  - Preferred Time: 19:30                   |  12:04:09 [PersonalAgent] Compiling prompt with safety rules...         |
|  - Days Smoke-Free: 16                     |  12:04:10 [ScheduleAgent] Scheduling next follow-up in 6 hours.         |
+--------------------------------------------+-------------------------------------------------------------------------+
|  REAL-TIME RISK EST. (GRU / RF)            |  MODEL EXPLAINABILITY (SHAP DELTA FACTORS)                              |
|                                            |                                                                         |
|  Craving Probability: [====== 72% ] (HIGH)  |  [+] Feeling Stressed           +18.2%  ======================          |
|  Lapse Probability:   [=== 45% ] (MEDIUM)   |  [+] Evening Time               +11.4%  ===========                     |
|                                            |  [+] Prior Lapse (Yesterday)     +14.0%  ================                |
|  *Selected Model: GRU (Sequence Model)*    |  [-] Days Smoke-Free (Day 16)   -9.1%   ---------                       |
+--------------------------------------------+-------------------------------------------------------------------------+
|  RAG KNOWLEDGE RETRIEVAL PANEL             |  MESSAGE PERSONALIZATION OUTPUT                                         |
|                                            |                                                                         |
|  - Selected RAG Chunk:                     |  Generated Prompt:                                                      |
|    "Urge Surfing (ACT): Notice your urge   |  "Role: Empathetic cessation coach. Use warm tone. Profile: Jane (32)...|
|     like a wave. Don't fight it; accept it  |   Retrieve: Urge Surfing snippet. Draft a short, supportive msg..."    |
|     and let it pass without smoking..."     |  ---------------------------------------------------------------------  |
|                                            |  Final Generated Message:                                               |
|  - Selection Rationale:                    |  "Hi Jane! It's normal to feel cravings when you're stressed. Let's     |
|    "User checked 'Stressed' and 'Alone'    |   ride this wave together. Cravings peak and fade within 10 minutes.   |
|     with high predicted craving risk.      |   Try to close your eyes, take 3 deep breaths, and let it surf..."      |
|     Urge Surfing is the approved ACT       |  [Sticker: Empathetic Fox Hug] [GIF: Ocean Wave Crashing]               |
|     intervention for this trigger combination." |                                                                         |
+--------------------------------------------+-------------------------------------------------------------------------+
|  CHAT SIMULATION INTERFACE (TELEGRAM SYNC)                                                                           |
|  [Agent]: Hi Jane! How are you feeling today? (12:00 PM)                                                             |
|  [User]: Stressed and alone at home. Cravings are hitting hard. (12:03 PM)                                           |
|  [Agent]: Hi Jane! It's normal to feel cravings when you're stressed... (12:04 PM)                                   |
+----------------------------------------------------------------------------------------------------------------------+
```

---

## 9. Security & Safety Guardrails Architecture

The system features multi-tiered safety checking on both inputs and outputs to prevent harm:

```
                  +-----------------------------------+
                  |        Raw User Message           |
                  +-----------------+-----------------+
                                    |
                                    v
                  +-----------------+-----------------+
                  |      Input Sanitization Layer     |
                  |  - Prompt Injection Check         |  --> Trigger block if violated
                  |  - Extreme Distress / Self-Harm   |  --> Emergency escalation
                  +-----------------+-----------------+
                                    |
                                    v
                  +-----------------+-----------------+
                  |      RAG Grounding & Prompt       |
                  |  - Clinical Boundaries            |
                  |  - Medical Disclaimer             |
                  +-----------------+-----------------+
                                    |
                                    v
                  +-----------------+-----------------+
                  |         LLM Generation            |
                  +-----------------+-----------------+
                                    |
                                    v
                  +-----------------+-----------------+
                  |      Output Guardrail Layer       |
                  |  - Prescription Scan              |  --> Rewrite if violates
                  |  - Diagnosis Sanitization         |  --> Rewrite if violates
                  |  - Hallucination Filter           |  --> Compare against RAG source
                  +-----------------+-----------------+
                                    |
                                    v
                  +-----------------+-----------------+
                  |        Final Message Output       |
                  +-----------------------------------+
```

### Safety Policy Elements
1.  **Medical Boundaries**:
    *   *No Diagnosis*: Prompt instructions explicitly forbid classifying medical conditions or giving psychological diagnoses.
    *   *No Prescriptions*: If the user mentions craving severe drugs or asks for prescription medicine (like Champix, Chantix, Zyban dosages), the system responds with a strict disclaimer and redirects to a licensed physician or pharmacist.
    *   *System Disclaimer*: Included in the onboarding welcome sequence and attached to the dashboard: `"This system is an AI behavioral assistant and does not provide medical advice, diagnosis, or prescription treatment. Seek help from a doctor for medical issues."`
2.  **Emergency Escalation**:
    *   An input filter parses texts for keywords indicating extreme medical emergencies or self-harm (e.g., "want to die", "kill myself", "chest pain", "heart attack").
    *   If detected, the agent immediately overrides the generation pipeline, responds with standard emergency helpline details (911 / 988 Suicide & Crisis Lifeline / 1-800-QUIT-NOW), and triggers an alert.
3.  **Hallucination & Grounding Filters**:
    *   RAG Grounding: The Message Personalization Agent must only use medical claims that exist in the retrieved RAG source document.
    *   Fact Check Filter: A regex-based post-processor scans outputs for invalid medication advice.
4.  **Prompt Injection & Security Sanitization**:
    *   Sanitizes inputs (stripping HTML, escape sequences).
    *   System prompt wrapper isolates the core instructions from user-input text blocks.

---

## 10. Milestones & Implementation Roadmap

```
+----------------------------------------------------------------------------------------------------------------------+
| MILESTONE 1: ML Model Development (RF & GRU)                                                        [================] |
| - Preprocess 'smokefree_data.xlsx' with sequence sliding window.                                                     |
| - Train Random Forest + PyTorch GRU. Evaluate metrics and output joblib/pth files.                                    |
| - Write 'predict.py' inference engine showing SHAP deltas and model evaluation results.                              |
+----------------------------------------------------------------------------------------------------------------------+
| MILESTONE 2: Local Database & MCP Server Setup                                                     [================] |
| - Define SQLite schema in database.py, implementing persistent long-term user memories.                              |
| - Implement the MCP Server exposing predict, RAG, memory, and schedule tools.                                         |
| - Parse and index the 'knowledge_base/' markdown files in ChromaDB/numpy vector index.                               |
+----------------------------------------------------------------------------------------------------------------------+
| MILESTONE 3: Multi-Agent Coordination via Google ADK                                                 [================] |
| - Build Root Agent to orchestrate workflow (Poll -> Risk -> RAG -> Personalization -> Schedule).                      |
| - Standardize prompt templates for Personalization Agent including medical disclaimers and safety boundaries.        |
| - Set up custom skill files (coaching, prediction, RAG, safety, scheduling).                                         |
+----------------------------------------------------------------------------------------------------------------------+
| MILESTONE 4: Client Interfaces Integration (Telegram & FastAPI Backend)                              [================] |
| - Build FastAPI service running the MCP client, routing API calls, and serving static files.                         |
| - Develop the Telegram Bot implementing the intake, daily check-in menus, and Q&A chat.                              |
| - Synchronize bot state with local memory database.                                                                  |
+----------------------------------------------------------------------------------------------------------------------+
| MILESTONE 5: Web Dashboard & Observability Panel                                                     [================] |
| - Build front-end dashboard with CSS Dark Mode and glassmorphism styling.                                            |
| - Connect UI via WebSockets/SSE to display risk meters, active agents, rationale, and RAG outputs.                   |
| - Add model explainability chart (visualizing SHAP/Feature importance weights).                                      |
+----------------------------------------------------------------------------------------------------------------------+
| MILESTONE 6: Testing, Safety Auditing, and Capstone Delivery                                         [================] |
| - Write test suite validating safety guardrails (disclaimers, prescription block, emergency override).              |
| - Run test checks on RF and GRU predictions and RAG retrieval accuracy.                                              |
| - Build the Google Agent Runtime configuration files and package project for submission.                             |
+----------------------------------------------------------------------------------------------------------------------+
```
