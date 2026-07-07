import os
import json
import pandas as pd
import numpy as np
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import TensorDataset, DataLoader
from sklearn.model_selection import GroupShuffleSplit
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
import joblib

# Set random seed
np.random.seed(42)
torch.manual_seed(42)

def load_and_preprocess_data(filepath):
    print("Loading dataset...")
    df = pd.read_excel(filepath)
    
    # 1. Target variables
    # Craving: High Craving (severity >= 5)
    df['target_craving'] = (df['craving_severity'] >= 5).astype(int)
    # Lapse: Did smoke during craving
    df['target_lapse'] = df['craving_did_smoke'].astype(int)
    
    # 2. Features preprocessing
    # Numerical features
    num_cols = ['cigs_per_day', 'days_since_qd']
    
    # Prior event lapse (yes/no -> 1/0)
    df['prior_event_lapse'] = (df['prior_event_lapse'].astype(str).str.lower() == 'yes').astype(float)
    
    # Feel columns (9)
    feel_cols = [c for c in df.columns if 'craving_feeling' in c]
    # Env columns (6)
    env_cols = [c for c in df.columns if 'craving_env' in c]
    # Occupation columns (15)
    occ_cols = [c for c in df.columns if 'craving_occupation' in c]
    
    # Convert bool columns to float
    for c in feel_cols + env_cols + occ_cols:
        df[c] = df[c].astype(float)
        
    # Categorical columns
    cat_cols = ['time_to_first_cig', 'wkday_craving', 'time_of_day']
    # One-hot encoding
    df_encoded = pd.get_dummies(df, columns=cat_cols, drop_first=False)
    
    # Identify all encoded columns
    encoded_cols = [c for c in df_encoded.columns if any(cat in c for cat in cat_cols)]
    
    # Complete list of features
    feature_cols = num_cols + ['prior_event_lapse'] + feel_cols + env_cols + occ_cols + encoded_cols
    
    # Convert all feature columns to float
    for c in feature_cols:
        df_encoded[c] = df_encoded[c].astype(float)
        
    return df_encoded, feature_cols, num_cols

# GRU Model Definition
class GRUClassifier(nn.Module):
    def __init__(self, input_dim, hidden_dim, num_layers=1, dropout=0.2):
        super(GRUClassifier, self).__init__()
        self.hidden_dim = hidden_dim
        self.num_layers = num_layers
        self.gru = nn.GRU(input_dim, hidden_dim, num_layers, batch_first=True, dropout=dropout if num_layers > 1 else 0)
        self.fc = nn.Linear(hidden_dim, 1)
        self.sigmoid = nn.Sigmoid()
        
    def forward(self, x):
        out, _ = self.gru(x)
        # Take the output of the last sequence step
        out = out[:, -1, :]
        out = self.fc(out)
        return self.sigmoid(out)

def create_sequences(df, feature_cols, sequence_length=5):
    print("Creating sequences for GRU model...")
    sequences = []
    targets_craving = []
    targets_lapse = []
    
    # Group by account_id and sort by days_since_qd
    grouped = df.groupby('account_id')
    
    for account_id, group in grouped:
        group_sorted = group.sort_values('days_since_qd')
        features = group_sorted[feature_cols].values
        crav = group_sorted['target_craving'].values
        lapse = group_sorted['target_lapse'].values
        
        for i in range(len(features)):
            # If we don't have enough history, pad with zeros
            if i < sequence_length - 1:
                pad_size = sequence_length - (i + 1)
                seq = np.vstack([np.zeros((pad_size, features.shape[1])), features[:i+1]])
            else:
                seq = features[i - sequence_length + 1 : i + 1]
            sequences.append(seq)
            targets_craving.append(crav[i])
            targets_lapse.append(lapse[i])
            
    return np.array(sequences), np.array(targets_craving), np.array(targets_lapse)

def evaluate_model(y_true, y_pred_prob, model_name):
    y_pred = (y_pred_prob >= 0.5).astype(int)
    acc = accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    try:
        auc = roc_auc_score(y_true, y_pred_prob)
    except Exception:
        auc = 0.5
    print(f"[{model_name}] Acc: {acc:.4f} | Prec: {prec:.4f} | Rec: {rec:.4f} | F1: {f1:.4f} | AUC: {auc:.4f}")
    return {"accuracy": acc, "precision": prec, "recall": rec, "f1_score": f1, "auc_score": auc}

def train_gru(X_train, y_train, X_test, y_test, input_dim, epochs=5, batch_size=256):
    print("Training GRU...")
    # Handle class imbalance by computing pos_weight
    pos_count = np.sum(y_train)
    neg_count = len(y_train) - pos_count
    pos_weight = torch.tensor([neg_count / max(1, pos_count)], dtype=torch.float32)
    
    # Create datasets
    train_dataset = TensorDataset(torch.tensor(X_train, dtype=torch.float32), torch.tensor(y_train, dtype=torch.float32))
    test_dataset = TensorDataset(torch.tensor(X_test, dtype=torch.float32), torch.tensor(y_test, dtype=torch.float32))
    
    train_loader = DataLoader(train_dataset, batch_size=batch_size, shuffle=True)
    
    model = GRUClassifier(input_dim=input_dim, hidden_dim=64, num_layers=1)
    optimizer = optim.Adam(model.parameters(), lr=0.005)
    criterion = nn.BCELoss() # since we have Sigmoid at output of forward
    
    for epoch in range(epochs):
        model.train()
        total_loss = 0
        for batch_x, batch_y in train_loader:
            optimizer.zero_grad()
            pred = model(batch_x).squeeze()
            # If batch size is 1, squeeze will collapse all dimensions. Ensure 1D:
            if pred.dim() == 0:
                pred = pred.unsqueeze(0)
            loss = criterion(pred, batch_y)
            loss.backward()
            optimizer.step()
            total_loss += loss.item() * batch_x.size(0)
        print(f"Epoch {epoch+1}/{epochs} - Loss: {total_loss/len(y_train):.4f}")
        
    model.eval()
    with torch.no_grad():
        test_x = torch.tensor(X_test, dtype=torch.float32)
        preds = model(test_x).squeeze().numpy()
        
    return model, preds

def main():
    filepath = "smokefree_data.xlsx"
    df, feature_cols, num_cols = load_and_preprocess_data(filepath)
    
    # Scale numerical columns
    scaler = StandardScaler()
    df[num_cols] = scaler.fit_transform(df[num_cols])
    
    # Save standard scaler parameters
    scaler_means = scaler.mean_.tolist()
    scaler_stds = scaler.scale_.tolist()
    
    # User-level split to prevent data leakage
    print("Performing user-level train-test split...")
    gss = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(gss.split(df, groups=df['account_id']))
    
    df_train = df.iloc[train_idx]
    df_test = df.iloc[test_idx]
    
    print(f"Train users: {df_train['account_id'].nunique()}, Test users: {df_test['account_id'].nunique()}")
    print(f"Train records: {len(df_train)}, Test records: {len(df_test)}")
    
    # Random Forest training
    print("\n--- Training Random Forest Models ---")
    rf_craving = RandomForestClassifier(n_estimators=100, max_depth=12, class_weight='balanced', random_state=42, n_jobs=-1)
    rf_craving.fit(df_train[feature_cols], df_train['target_craving'])
    rf_craving_probs = rf_craving.predict_proba(df_test[feature_cols])[:, 1]
    rf_crav_metrics = evaluate_model(df_test['target_craving'].values, rf_craving_probs, "RF Craving")
    
    rf_lapse = RandomForestClassifier(n_estimators=100, max_depth=12, class_weight='balanced', random_state=42, n_jobs=-1)
    rf_lapse.fit(df_train[feature_cols], df_train['target_lapse'])
    rf_lapse_probs = rf_lapse.predict_proba(df_test[feature_cols])[:, 1]
    rf_lapse_metrics = evaluate_model(df_test['target_lapse'].values, rf_lapse_probs, "RF Lapse")
    
    # Create Sequence data for GRU
    seq_data, target_crav_seq, target_lapse_seq = create_sequences(df, feature_cols, sequence_length=5)
    
    # Generate user sequencing map for splitting
    seq_accounts = []
    for account_id, group in df.groupby('account_id'):
        seq_accounts.extend([account_id] * len(group))
    seq_accounts = np.array(seq_accounts)
    
    # Do user-level split on sequences
    unique_users = np.unique(seq_accounts)
    np.random.shuffle(unique_users)
    split_border = int(len(unique_users) * 0.8)
    train_users = set(unique_users[:split_border])
    
    train_mask = np.array([u in train_users for u in seq_accounts])
    test_mask = ~train_mask
    
    X_train_seq = seq_data[train_mask]
    y_train_crav = target_crav_seq[train_mask]
    y_train_lapse = target_lapse_seq[train_mask]
    
    X_test_seq = seq_data[test_mask]
    y_test_crav = target_crav_seq[test_mask]
    y_test_lapse = target_lapse_seq[test_mask]
    
    print(f"\nSequence Train samples: {len(X_train_seq)}, Test samples: {len(X_test_seq)}")
    
    print("\n--- Training GRU Models ---")
    gru_craving, gru_craving_probs = train_gru(X_train_seq, y_train_crav, X_test_seq, y_test_crav, input_dim=len(feature_cols), epochs=5)
    gru_crav_metrics = evaluate_model(y_test_crav, gru_craving_probs, "GRU Craving")
    
    gru_lapse, gru_lapse_probs = train_gru(X_train_seq, y_train_lapse, X_test_seq, y_test_lapse, input_dim=len(feature_cols), epochs=5)
    gru_lapse_metrics = evaluate_model(y_test_lapse, gru_lapse_probs, "GRU Lapse")
    
    # Compare models based on F1-Score
    better_craving = "GRU" if gru_crav_metrics['f1_score'] > rf_crav_metrics['f1_score'] else "RF"
    better_lapse = "GRU" if gru_lapse_metrics['f1_score'] > rf_lapse_metrics['f1_score'] else "RF"
    
    print(f"\nCraving prediction superior model: {better_craving} (RF: {rf_crav_metrics['f1_score']:.4f} vs GRU: {gru_crav_metrics['f1_score']:.4f})")
    print(f"Lapse prediction superior model: {better_lapse} (RF: {rf_lapse_metrics['f1_score']:.4f} vs GRU: {gru_lapse_metrics['f1_score']:.4f})")
    
    # Save artifacts
    print("\nSaving trained models...")
    os.makedirs('models', exist_ok=True)
    joblib.dump(rf_craving, 'models/craving_rf.joblib')
    joblib.dump(rf_lapse, 'models/lapse_rf.joblib')
    torch.save(gru_craving.state_dict(), 'models/craving_gru.pth')
    torch.save(gru_lapse.state_dict(), 'models/lapse_gru.pth')
    
    # Export metadata
    metadata = {
        "better_craving_model": better_craving,
        "better_lapse_model": better_lapse,
        "feature_columns": feature_cols,
        "numerical_columns": num_cols,
        "scaler_means": scaler_means,
        "scaler_stds": scaler_stds,
        "metrics": {
            "rf_craving": rf_crav_metrics,
            "rf_lapse": rf_lapse_metrics,
            "gru_craving": gru_crav_metrics,
            "gru_lapse": gru_lapse_metrics
        }
    }
    
    with open('models/model_metadata.json', 'w') as f:
        json.dump(metadata, f, indent=4)
    print("Saved model_metadata.json")

if __name__ == "__main__":
    main()
