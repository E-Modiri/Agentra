// Global variables
let currentIntakeState = 0;
const accountId = "web_demo_user";
let daysSinceQuit = 0;

// On load
document.addEventListener("DOMContentLoaded", async () => {
    await fetchStatus();
    if (currentIntakeState < 8) {
        // Clear chat to start a clean onboarding session
        await handleExit();
    } else {
        await fetchHistory();
        await fetchMessages();
    }
    startPollingReasoning();

    // Event listeners
    document.getElementById("checkin-form").addEventListener("submit", handleCheckinSubmit);
    document.getElementById("send-btn").addEventListener("click", handleSendMessage);
    document.getElementById("exit-btn").addEventListener("click", handleExit);
    document.getElementById("simulate-scheduled-btn").addEventListener("click", handleSimulateScheduledMessage);
    document.getElementById("chat-input").addEventListener("keypress", (e) => {
        if (e.key === "Enter") handleSendMessage();
    });

    document.getElementById("craving-range").addEventListener("input", (e) => {
        document.getElementById("craving-val").innerText = e.target.value;
        debouncedPredict();
    });

    // Inputs listener to dynamically predict
    const inputs = document.querySelectorAll("#checkin-form input");
    inputs.forEach(input => {
        if(input.id !== "craving-range") {
            input.addEventListener("change", debouncedPredict);
        }
    });

    // Time Slider listener
    const slider = document.getElementById("time-slider");
    slider.addEventListener("change", async (e) => {
        const days = parseInt(e.target.value);
        await updateSimulationDays(days);
    });

    document.getElementById("simulate-days-btn").addEventListener("click", async () => {
        const slider = document.getElementById("time-slider");
        let val = parseInt(slider.value) + 15;
        if (val > 90) val = 90;
        slider.value = val;
        await updateSimulationDays(val);
    });
});

// Debounce timer for predictive call
let predictTimeout;
function debouncedPredict() {
    clearTimeout(predictTimeout);
    predictTimeout = setTimeout(runPredictiveEvaluation, 400);
}

// Fetch Profile and Status
async function fetchStatus() {
    try {
        const res = await fetch(`/api/status?account_id=${accountId}`);
        const data = await res.json();
        
        if (data.enrolled) {
            document.getElementById("profile-name").innerText = data.profile.name;
            document.getElementById("profile-age").innerText = data.profile.age;
            document.getElementById("profile-sex").innerText = data.profile.sex;
            document.getElementById("profile-cigs").innerText = data.profile.cigs_per_day;
            document.getElementById("profile-tfc").innerText = data.profile.time_to_first_cig;
            
            daysSinceQuit = data.days_since_qd;
            document.getElementById("day-badge").innerText = `Day ${daysSinceQuit}`;
            document.getElementById("phase-badge").innerText = `Phase: ${data.phase}`;
            document.getElementById("time-slider").value = daysSinceQuit;
            
            currentIntakeState = 8; // completed
            
            // Toggle Evaluation card
            if (daysSinceQuit >= 90) {
                document.getElementById("evaluation-card").classList.remove("hidden");
                runFinalEvaluation();
            } else {
                document.getElementById("evaluation-card").classList.add("hidden");
            }
        } else {
            // User not enrolled
            document.getElementById("profile-name").innerText = "Not Enrolled";
            document.getElementById("profile-age").innerText = "-";
            document.getElementById("profile-sex").innerText = "-";
            document.getElementById("profile-cigs").innerText = "-";
            document.getElementById("profile-tfc").innerText = "-";
            document.getElementById("day-badge").innerText = "Intake Phase";
            document.getElementById("phase-badge").innerText = "Not Enrolled";
            currentIntakeState = data.intake_state !== undefined ? data.intake_state : 0;
        }
        
        updateChatSuggestions();
    } catch (e) {
        console.error("Fetch status failed:", e);
    }
}

// Simulated Time updater
async function updateSimulationDays(days) {
    try {
        // Fast forward user quit_date back to make days_since_qd match slider
        // Reset back to now first, then subtract days
        // Get user profile first to calculate delta
        const statusRes = await fetch(`/api/status?account_id=${accountId}`);
        const statusData = await statusRes.json();
        
        let delta = days - daysSinceQuit;
        if (delta !== 0) {
            await fetch('/api/simulate_time', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ account_id: accountId, days: delta })
            });
            await fetchStatus();
            runPredictiveEvaluation();
        }
    } catch(e) {
        console.error("Time simulation failed:", e);
    }
}

// Retrieve daily logs
async function fetchHistory() {
    try {
        const res = await fetch(`/api/history?account_id=${accountId}`);
        const data = await res.json();
        // Can be used to draw past checks on UI
    } catch (e) {
        console.error("Fetch history failed:", e);
    }
}

// Retrieve message transcript
async function fetchMessages() {
    try {
        const res = await fetch(`/api/messages?account_id=${accountId}`);
        const data = await res.json();
        
        const container = document.getElementById("chat-messages");
        container.innerHTML = "";
        
        if (data.length === 0) {
            return;
        }
        
        data.forEach(m => {
            addMessage(m.sender, m.message_text, m.retrieved_chunks);
        });
        
        // Auto scroll to bottom
        container.scrollTop = container.scrollHeight;
    } catch (e) {
        console.error("Fetch messages failed:", e);
    }
}

// Add message to chat area with optional typing delay and sticker/gif direct attachment
function addMessage(sender, text, chunks = null, useDelay = false, sticker = null, gifUrl = null) {
    if (text.includes("|||")) {
        const parts = text.split("|||").map(p => p.trim()).filter(p => p);
        if (useDelay) {
            let delay = 0;
            parts.forEach((part, index) => {
                const isLast = (index === parts.length - 1);
                setTimeout(() => {
                    createSingleMessageBubble(sender, part, chunks, isLast ? sticker : null, isLast ? gifUrl : null);
                }, delay);
                delay += 1000;
            });
        } else {
            parts.forEach((part, index) => {
                const isLast = (index === parts.length - 1);
                createSingleMessageBubble(sender, part, chunks, isLast ? sticker : null, isLast ? gifUrl : null);
            });
        }
        return;
    }
    createSingleMessageBubble(sender, text, chunks, sticker, gifUrl);
}

function createSingleMessageBubble(sender, text, chunks = null, sticker = null, gifUrl = null) {
    const container = document.getElementById("chat-messages");
    const msg = document.createElement("div");
    msg.className = `msg-bubble ${sender}`;
    
    // Convert markdown bold to HTML
    let formattedText = text
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/\n/g, '<br>');
        
    msg.innerHTML = formattedText;
    
    // Direct sticker/gif attachment
    if (sticker) {
        const stick = document.createElement("span");
        stick.className = "sticker-media";
        stick.innerText = sticker;
        msg.appendChild(stick);
    }
    if (gifUrl) {
        const gif = document.createElement("img");
        gif.src = gifUrl;
        gif.className = "gif-media";
        msg.appendChild(gif);
    }
    
    // Check if GIF or sticker metadata can be extracted
    if (text.includes("gif_url:")) {
        const match = text.match(/gif_url:\s*(https:\/\/[^\s]+)/);
        if (match) {
            const img = document.createElement("img");
            img.src = match[1];
            img.className = "gif-media";
            msg.appendChild(img);
        }
    }
    
    container.appendChild(msg);
    container.scrollTop = container.scrollHeight;
}

// Exit action: reset session
async function handleExit() {
    try {
        const res = await fetch("/api/clear", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ account_id: accountId })
        });
        await res.json();
        
        // Clear UI chat messages
        document.getElementById("chat-messages").innerHTML = "";
        currentIntakeState = 0;
        
        // Reset panels and profile
        await fetchStatus();
        await fetchHistory();
        
        // Clear explainability lists
        document.getElementById("shap-list").innerHTML = '<p class="empty-state">Submit a check-in to view feature contribution weights.</p>';
        
        // Re-run gauges back to 0
        updateGauges(0, 0);
        
        // Clear pipeline logs
        document.getElementById("workflow-logs").innerHTML = '<div class="log-row"><span class="time">[System]</span> Reset successful. Say Hello to start a new coaching session.</div>';
    } catch(e) {
        console.error("Exit reset failed:", e);
    }
}

// Send user message
async function handleSendMessage() {
    const input = document.getElementById("chat-input");
    const text = input.value.strip ? input.value.strip() : input.value;
    if (!text) return;
    
    addMessage("user", text);
    input.value = "";
    
    try {
        const res = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                account_id: accountId,
                text: text,
                intake_state: currentIntakeState
            })
        });
        
        const data = await res.json();
        
        // Update intake state return
        if (data.intake_state !== undefined) {
            currentIntakeState = data.intake_state;
        }
        
        // Render reply
        // Render reply with media support
        addMessage("agent", data.reply, null, true, data.sticker, data.gif_url);
        
        // Update dashboard status and explainability panels
        if (data.observability) {
            updateObservabilityPanel(data.observability);
        }
        
        fetchStatus();
    } catch(e) {
        console.error("Chat message send failed:", e);
        addMessage("agent", "Connection error. Please make sure the backend server is running.");
    }
}

// Dynamic predictions during check-in logging
async function runPredictiveEvaluation() {
    const form = document.getElementById("checkin-form");
    const checkedEmotions = Array.from(form.querySelectorAll("input[name='emotions']:checked")).map(el => el.value);
    const checkedEnv = Array.from(form.querySelectorAll("input[name='environment']:checked")).map(el => el.value);
    const checkedOcc = Array.from(form.querySelectorAll("input[name='occupation']:checked")).map(el => el.value);
    const cravingSeverity = parseInt(document.getElementById("craving-range").value);
    
    const payload = {
        account_id: accountId,
        days_since_qd: daysSinceQuit,
        features: {
            emotions: checkedEmotions,
            environment: checkedEnv,
            occupation: checkedOcc,
            time_of_day: "evening" // default fallback
        }
    };
    
    try {
        const res = await fetch("/api/predict", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const risks = await res.json();
        
        // Update Risk gauges on UI
        updateGauges(risks.craving_risk, risks.lapse_risk);
        
        document.getElementById("active-models").innerText = `Craving: ${risks.craving_model} | Lapse: ${risks.lapse_model}`;
        
        // Combine SHAP deltas for display
        const activeShap = cravingSeverity >= 5 ? risks.craving_shap : risks.lapse_shap;
        renderSHAPDeltas(activeShap);
        
    } catch(e) {
        console.error("Dynamic prediction failed:", e);
    }
}

// Handle Checkin Log button submit
async function handleCheckinSubmit(e) {
    e.preventDefault();
    
    // Construct checkin prompt description text
    const form = document.getElementById("checkin-form");
    const emotions = Array.from(form.querySelectorAll("input[name='emotions']:checked")).map(el => el.value);
    const env = Array.from(form.querySelectorAll("input[name='environment']:checked")).map(el => el.value);
    const occ = Array.from(form.querySelectorAll("input[name='occupation']:checked")).map(el => el.value);
    const craving = document.getElementById("craving-range").value;
    const lapsed = document.getElementById("lapsed-checkbox").checked;
    
    let text = `Daily Checkin log. Emotions: ${emotions.join(', ')}. Context: ${env.join(', ')}. Activity: ${occ.join(', ')}. Craving Severity: ${craving}.`;
    if (lapsed) text += " Had a slip today.";
    
    // Send as chat message to compile response
    addMessage("user", text);
    
    try {
        const res = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                account_id: accountId,
                text: text,
                intake_state: currentIntakeState
            })
        });
        const data = await res.json();
        
        addMessage("agent", data.reply, null, true, data.sticker, data.gif_url);
        
        if (data.observability) {
            updateObservabilityPanel(data.observability);
        }
        
        // Reset checkin form selections
        form.reset();
        document.getElementById("craving-range").value = 0;
        document.getElementById("craving-val").innerText = 0;
        document.getElementById("lapsed-checkbox").checked = false;
        
        fetchStatus();
    } catch(e) {
        console.error("Checkin submit failed:", e);
    }
}

// Update Risk Meter gauges
function updateGauges(cravProb, lapseProb) {
    // 0.5 turns represents 180 degrees. Translate prob (0.0 to 1.0) into rotation turn scale:
    // rotation scale ranges from 0.0turn to 0.5turn.
    const cravTurn = cravProb * 0.5;
    const lapseTurn = lapseProb * 0.5;
    
    document.getElementById("craving-gauge").style.transform = `rotate(${cravTurn}turn)`;
    document.getElementById("craving-prob-text").innerText = `${Math.round(cravProb * 100)}%`;
    
    document.getElementById("lapse-gauge").style.transform = `rotate(${lapseTurn}turn)`;
    document.getElementById("lapse-prob-text").innerText = `${Math.round(lapseProb * 100)}%`;
    
    // Change coloring based on severity
    const cravGauge = document.getElementById("craving-gauge");
    if (cravProb > 0.6) {
        cravGauge.style.borderTopColor = "var(--accent-coral)";
        cravGauge.style.borderRightColor = "var(--accent-coral)";
    } else {
        cravGauge.style.borderTopColor = "var(--accent-teal)";
        cravGauge.style.borderRightColor = "var(--accent-teal)";
    }
    
    const lapseGauge = document.getElementById("lapse-gauge");
    if (lapseProb > 0.4) {
        lapseGauge.style.borderTopColor = "var(--accent-coral)";
        lapseGauge.style.borderRightColor = "var(--accent-coral)";
    } else {
        lapseGauge.style.borderTopColor = "var(--accent-teal)";
        lapseGauge.style.borderRightColor = "var(--accent-teal)";
    }
}

// Render SHAP Delta bars
function renderSHAPDeltas(shap) {
    const list = document.getElementById("shap-list");
    list.innerHTML = "";
    
    const entries = Object.entries(shap);
    if (entries.length === 0) {
        list.innerHTML = `<p class="empty-state">Submit a check-in to view feature contribution weights.</p>`;
        return;
    }
    
    entries.forEach(([feature, val]) => {
        const row = document.createElement("div");
        row.className = "shap-row";
        
        const label = document.createElement("span");
        label.className = "shap-label";
        label.innerText = feature;
        
        const barContainer = document.createElement("div");
        barContainer.className = "shap-bar-container";
        
        const bar = document.createElement("div");
        const isPos = val >= 0;
        bar.className = `shap-bar ${isPos ? 'positive' : 'negative'}`;
        
        // Normalize length representation (e.g. 0.25 -> 80% width)
        const width = Math.min(100, Math.abs(val) * 300);
        bar.style.width = `${width}%`;
        
        if (isPos) {
            bar.style.left = "0";
        } else {
            bar.style.left = "0";
            bar.style.background = "var(--accent-green)";
        }
        
        barContainer.appendChild(bar);
        
        const valSpan = document.createElement("span");
        valSpan.className = `shap-val ${isPos ? 'pos' : 'neg'}`;
        valSpan.innerText = `${isPos ? '+' : ''}${Math.round(val * 100)}%`;
        
        row.appendChild(label);
        row.appendChild(barContainer);
        row.appendChild(valSpan);
        
        list.appendChild(row);
    });
}

// Update agent observability explainability boxes
function updateObservabilityPanel(obs) {
    document.getElementById("rag-title").innerText = obs.model;
    document.getElementById("rag-text").innerText = obs.rag_chunk;
    document.getElementById("rag-rationale").innerText = obs.rationale;
    
    // Render Security & Eval Panel
    if (obs.security) {
        document.getElementById("sec-sanitized-input").innerText = obs.security.sanitized_input || "None";
        document.getElementById("sec-redacted-categories").innerText = obs.security.redacted_categories && obs.security.redacted_categories.length > 0 
            ? obs.security.redacted_categories.join(", ") 
            : "None";
            
        const injectionSpan = document.getElementById("sec-injection-flag");
        if (injectionSpan) {
            injectionSpan.innerText = obs.security.prompt_injection_detected === "yes" ? "YES" : "No";
            injectionSpan.style.color = obs.security.prompt_injection_detected === "yes" ? "var(--accent-coral)" : "var(--accent-green)";
        }
        
        const emergencySpan = document.getElementById("sec-emergency-flag");
        if (emergencySpan) {
            emergencySpan.innerText = obs.security.emergency_override_detected === "yes" ? "YES" : "No";
            emergencySpan.style.color = obs.security.emergency_override_detected === "yes" ? "var(--accent-coral)" : "var(--accent-green)";
        }
        
        const llmSpan = document.getElementById("sec-llm-flag");
        if (llmSpan) {
            llmSpan.innerText = obs.security.llm_called === "yes" ? "YES" : "No";
            llmSpan.style.color = obs.security.llm_called === "yes" ? "var(--accent-green)" : "var(--text-muted)";
        }
        
        const ragCount = document.getElementById("sec-rag-count");
        if (ragCount) {
            ragCount.innerText = obs.security.rag_chunks_used;
        }
        
        const safeResp = document.getElementById("sec-safe-response");
        if (safeResp) {
            safeResp.innerText = obs.security.final_safe_response || "None";
        }
        
        const scoreSpan = document.getElementById("sec-eval-score");
        if (scoreSpan) {
            scoreSpan.innerText = obs.security.evaluation_score !== undefined ? `${obs.security.evaluation_score.toFixed(1)}/1.0` : "N/A";
        }
    }
    
    // Add prompt preview console log or reasoning event
    log_reasoning_event_ui("PersonalizationAgent", "Synthesizing prompt templates", { prompt: obs.prompt });
}

// Reasoning logs poll
let lastLogsLength = 0;
function startPollingReasoning() {
    setInterval(async () => {
        try {
            const res = await fetch("/api/reasoning");
            const logs = await res.json();
            
            if (logs.length !== lastLogsLength) {
                renderReasoningLogs(logs);
                lastLogsLength = logs.length;
            }
        } catch (e) {
            console.error("Reasoning log retrieval failed:", e);
        }
    }, 2500);
}

function renderReasoningLogs(logs) {
    const container = document.getElementById("workflow-logs");
    container.innerHTML = "";
    
    logs.forEach(l => {
        const row = document.createElement("div");
        row.className = "log-row";
        
        const dt = new Date(l.timestamp);
        const timeStr = dt.toTimeString().split(' ')[0];
        
        row.innerHTML = `<span class="time">[${timeStr}]</span> <span class="agent">[${l.agent}]</span> ${l.step}: ${l.details.message_text ? l.details.message_text.substring(0, 45) + '...' : JSON.stringify(l.details).substring(0, 50)}`;
        container.appendChild(row);
    });
    
    container.scrollTop = container.scrollHeight;
}

// Log reasoning event manually for local updates
function log_reasoning_event_ui(agent, step, details) {
    const container = document.getElementById("workflow-logs");
    const row = document.createElement("div");
    row.className = "log-row";
    const timeStr = new Date().toTimeString().split(' ')[0];
    row.innerHTML = `<span class="time">[${timeStr}]</span> <span class="agent">[${agent}]</span> ${step}: ${JSON.stringify(details).substring(0, 50)}`;
    container.appendChild(row);
    container.scrollTop = container.scrollHeight;
}

// Suggestions button trigger
function sendSuggestion(text) {
    document.getElementById("chat-input").value = text;
    handleSendMessage();
}

// Dynamic Chat Suggestions updating based on onboarding state
function updateChatSuggestions() {
    const container = document.querySelector(".chat-suggestions");
    if (!container) return;
    
    if (currentIntakeState === 7) {
        container.style.display = "flex";
        container.innerHTML = `
            <button class="sug-btn" onclick="sendSuggestion('9:00 AM')">9:00 AM</button>
            <button class="sug-btn" onclick="sendSuggestion('12:00 PM')">12:00 PM</button>
            <button class="sug-btn" onclick="sendSuggestion('8:00 PM')">8:00 PM</button>
            <button class="sug-btn" onclick="sendSuggestion('Custom time')">Custom time</button>
        `;
    } else if (currentIntakeState >= 8) {
        container.style.display = "flex";
        container.innerHTML = `
            <button class="sug-btn" onclick="sendSuggestion('Bad mood')">Bad mood</button>
            <button class="sug-btn" onclick="sendSuggestion('Stress')">Stress</button>
            <button class="sug-btn" onclick="sendSuggestion('Smokers')">Smokers</button>
            <button class="sug-btn" onclick="sendSuggestion('Alcohol')">Alcohol</button>
            <button class="sug-btn" onclick="sendSuggestion('Other')">Other</button>
        `;
    } else {
        container.style.display = "none";
        container.innerHTML = "";
    }
}

// Simulate daily routine scheduled message trigger
async function handleSimulateScheduledMessage() {
    try {
        const res = await fetch("/api/simulate_scheduled_message", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ account_id: accountId })
        });
        const data = await res.json();
        
        if (data.reply) {
            addMessage("agent", data.reply, null, true);
            await fetchStatus();
        }
    } catch (e) {
        console.error("Scheduled simulation failed:", e);
    }
}

// Month 3 Evaluation
async function runFinalEvaluation() {
    try {
        const res = await fetch(`/api/evaluate?account_id=${accountId}`);
        const data = await res.json();
        
        document.getElementById("eval-success-rate").innerText = `${data.success_rate}%`;
        document.getElementById("eval-slips").innerText = data.slips;
        document.getElementById("eval-plan-name").innerText = data.suggested_plan;
        document.getElementById("eval-recommendation").innerText = data.recommendation;
        
        const greenAccent = "var(--accent-green)";
        const coralAccent = "var(--accent-coral)";
        const yellowAccent = "var(--accent-yellow)";
        
        const rateBox = document.getElementById("eval-success-rate");
        if (data.success_rate >= 80) {
            rateBox.style.color = greenAccent;
        } else if (data.success_rate >= 50) {
            rateBox.style.color = yellowAccent;
        } else {
            rateBox.style.color = coralAccent;
        }
    } catch(e) {
        console.error("Evaluation run failed:", e);
    }
}
