import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout
from sklearn.preprocessing import MinMaxScaler
from sklearn.model_selection import train_test_split
import joblib
import os

# Config
COIN_LIST = ['SUI/USDT', 'XRP/USDT', 'AAVE/USDT', 'SOL/USDT']
SEQ_LEN = 96
LOOKAHEAD = 24 # 24 hours lookahead for H1 candles
THRESHOLD = 0.03 # 3%

def create_dataset(X, y, time_steps=1):
    Xs, ys = [], []
    for i in range(len(X) - time_steps):
        v = X[i:(i + time_steps)]
        Xs.append(v)
        ys.append(y[i + time_steps])
    return np.array(Xs), np.array(ys)

def label_regime(row):
    # 0: Flat, 1: Bull, 2: Bear
    if row['future_change'] > THRESHOLD:
        return 1 # Bull
    elif row['future_change'] < -THRESHOLD:
        return 2 # Bear
    else:
        return 0 # Flat

def build_model(input_shape):
    model = Sequential()
    # "Same architecture as before" (implied standard robust LSTM)
    model.add(LSTM(64, return_sequences=True, input_shape=input_shape))
    model.add(Dropout(0.2))
    model.add(LSTM(64, return_sequences=False))
    model.add(Dropout(0.2))
    model.add(Dense(32, activation='relu'))
    model.add(Dense(3, activation='softmax')) # 3 classes: Flat, Bull, Bear
    
    model.compile(loss='sparse_categorical_crossentropy', optimizer='adam', metrics=['accuracy'])
    return model

def main():
    print("TensorFlow Version:", tf.__version__)
    
    for coin in COIN_LIST:
        coin_name = coin.replace('/', '')
        csv_file = f"h1_data_{coin_name}.csv"
        
        if not os.path.exists(csv_file):
            print(f"Skipping {coin}: {csv_file} not found.")
            continue
            
        print(f"\nProcessing {coin}...")
        
        # 1. Load Data
        df = pd.read_csv(csv_file, index_col=0, parse_dates=True)
        print(f"Loaded {len(df)} rows.")
        
        # 2. Labeling
        # Calculate future change over LOOKAHEAD period
        df['future_close'] = df['close'].shift(-LOOKAHEAD)
        df['future_change'] = (df['future_close'] - df['close']) / df['close']
        
        # Drop NaN created by shift
        df.dropna(subset=['future_change'], inplace=True)
        
        # Apply labeling
        df['regime'] = df.apply(label_regime, axis=1)
        
        # Check class distribution
        counts = df['regime'].value_counts()
        print("Class distribution:\n", counts)
        
        # 3. Preprocessing
        # Features: All columns except 'regime', 'future_close', 'future_change'
        # Note: We should probably drop 'open','high','low','close','volume' if they are raw values
        # and we used them to create indicators. However, usually they are kept but normalized.
        # We will use all available numeric columns as features.
        feature_cols = [c for c in df.columns if c not in ['regime', 'future_close', 'future_change', 'timestamp']]
        
        # Check for NaNs/Infs in features just in case
        df = df.replace([np.inf, -np.inf], np.nan).dropna(subset=feature_cols)
        
        X = df[feature_cols].values
        y = df['regime'].values
        
        # Normalize
        scaler = MinMaxScaler()
        X_scaled = scaler.fit_transform(X)
        
        # Save Scaler
        scaler_file = f"scaler_{coin_name}.pkl"
        joblib.dump(scaler, scaler_file)
        print(f"Saved scaler to {scaler_file}")
        
        # Create Sequences
        X_seq, y_seq = create_dataset(X_scaled, y, SEQ_LEN)
        
        # 4. Train/Test Split
        # Time-series split (no shuffle)
        split = int(len(X_seq) * 0.8)
        X_train, X_test = X_seq[:split], X_seq[split:]
        y_train, y_test = y_seq[:split], y_seq[split:]
        
        print(f"Train shape: {X_train.shape}, Test shape: {X_test.shape}")
        
        if len(X_train) == 0:
            print("Not enough data to train. Skipping.")
            continue

        # 5. Build and Train Model
        model = build_model((X_train.shape[1], X_train.shape[2]))
        
        # Early stopping could be added but sticking to simple fit for now as per prompt
        history = model.fit(
            X_train, y_train,
            epochs=10, # Keeping it short for demo/cloud environment
            batch_size=64,
            validation_data=(X_test, y_test),
            verbose=1
        )
        
        # 6. Save Model
        model_file = f"model_{coin_name}.h5"
        model.save(model_file)
        print(f"Saved model to {model_file}")

if __name__ == "__main__":
    main()
