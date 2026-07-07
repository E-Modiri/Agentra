---
name: Risk Prediction Skill
description: Capability to run real-time craving and lapse risk probability predictions using trained ML models (Random Forest and PyTorch GRU) and SHAP explainability. Used by RiskAgent.
---

# Risk Prediction Skill

This skill governs the execution of machine learning inference models. It ensures inputs are preprocessed, formatted as tabular inputs (for RF) or sequence inputs (for GRU), and evaluated.

## Core Directives
1. **Model Selection**: Predict craving using PyTorch GRU. Predict lapse using Random Forest, as established by comparative testing.
2. **Feature Engineering**: Standardize inputs (`cigs_per_day` and `days_since_qd`) and one-hot encode categorical logs.
3. **Local Explainability**: Return SHAP feature importance contribution weights alongside probabilities.
