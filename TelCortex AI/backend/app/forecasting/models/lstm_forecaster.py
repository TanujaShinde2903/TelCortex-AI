"""
lstm_forecaster — LSTM-based time-series forecasting stub.

Full implementation requires PyTorch (torch) and is activated by:
    pip install torch
    FORECAST_MODEL_ALGORITHM=lstm

The class defines the complete BaseForecastModel interface upfront so all
callers and the ForecastRegistry remain unaffected when the implementation
is later filled in.

Architecture (when torch is available):
    Input  → LSTM(hidden=128, layers=2) → Dropout(0.2) → Linear → Output
    Sequence length: configurable (default: 14 days)
    Training: Adam optimiser, MSE loss, early stopping on val_loss
    Intervals: Monte Carlo dropout (T=50 forward passes)
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from app.forecasting.models.base_forecaster import BaseForecastModel

logger = logging.getLogger(__name__)


def _check_torch() -> None:
    try:
        import torch  # noqa: F401
    except ImportError as exc:
        raise ImportError(
            "torch is not installed. Activate with: pip install torch\n"
            "Then set FORECAST_MODEL_ALGORITHM=lstm in your environment.\n"
            "Alternatively, use 'xgboost' or 'prophet' which have no extra dependencies."
        ) from exc


class LSTMForecaster(BaseForecastModel):
    """
    LSTM time-series forecaster (requires torch).

    Args:
        seq_len:       Number of past timesteps fed to the LSTM. Defaults to 14.
        hidden_size:   Number of LSTM hidden units per layer. Defaults to 128.
        num_layers:    Number of stacked LSTM layers. Defaults to 2.
        dropout:       Dropout probability between LSTM layers. Defaults to 0.2.
        epochs:        Maximum training epochs. Defaults to 100.
        patience:      Early stopping patience in epochs. Defaults to 10.
        learning_rate: Adam learning rate. Defaults to 1e-3.
        batch_size:    Mini-batch size. Defaults to 32.
        mc_samples:    Monte Carlo dropout samples for prediction intervals. Defaults to 50.
    """

    algorithm = "lstm"

    def __init__(
        self,
        seq_len: int = 14,
        hidden_size: int = 128,
        num_layers: int = 2,
        dropout: float = 0.2,
        epochs: int = 100,
        patience: int = 10,
        learning_rate: float = 1e-3,
        batch_size: int = 32,
        mc_samples: int = 50,
        **kwargs,
    ) -> None:
        _check_torch()
        self.seq_len = seq_len
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.dropout = dropout
        self.epochs = epochs
        self.patience = patience
        self.learning_rate = learning_rate
        self.batch_size = batch_size
        self.mc_samples = mc_samples
        self._net = None
        self._scaler = None
        self._feature_names: list[str] = []

    # ------------------------------------------------------------------ #
    # BaseForecastModel interface                                          #
    # ------------------------------------------------------------------ #

    def fit(self, X: pd.DataFrame, y: pd.Series) -> None:
        import time
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader, TensorDataset
        from sklearn.preprocessing import StandardScaler

        _check_torch()
        self._feature_names = list(X.columns)
        X_arr = X.values.astype(np.float32)
        y_arr = y.values.astype(np.float32)

        # Scale features
        self._scaler = StandardScaler()
        X_scaled = self._scaler.fit_transform(X_arr)

        # Build sequences
        Xs, ys = self._make_sequences(X_scaled, y_arr)
        if len(Xs) == 0:
            raise ValueError(
                f"Not enough rows ({len(X_arr)}) to build sequences "
                f"of length {self.seq_len}."
            )

        dataset = TensorDataset(
            torch.tensor(Xs, dtype=torch.float32),
            torch.tensor(ys, dtype=torch.float32),
        )
        loader = DataLoader(dataset, batch_size=self.batch_size, shuffle=False)

        # Build network
        self._net = _LSTMNet(
            input_size=X_arr.shape[1],
            hidden_size=self.hidden_size,
            num_layers=self.num_layers,
            dropout=self.dropout,
        )
        optimiser = torch.optim.Adam(self._net.parameters(), lr=self.learning_rate)
        criterion = nn.MSELoss()

        t = time.time()
        best_loss = float("inf")
        patience_counter = 0

        logger.info(
            "[LSTMForecaster] fit() — X.shape=%s seq_len=%d epochs=%d",
            X_arr.shape, self.seq_len, self.epochs,
        )

        for epoch in range(self.epochs):
            self._net.train()
            epoch_loss = 0.0
            for X_batch, y_batch in loader:
                optimiser.zero_grad()
                pred = self._net(X_batch).squeeze(-1)
                loss = criterion(pred, y_batch)
                loss.backward()
                optimiser.step()
                epoch_loss += loss.item()

            avg_loss = epoch_loss / len(loader)
            if avg_loss < best_loss:
                best_loss = avg_loss
                patience_counter = 0
            else:
                patience_counter += 1
                if patience_counter >= self.patience:
                    logger.info(
                        "[LSTMForecaster] early stopping at epoch %d — best_loss=%.6f",
                        epoch + 1, best_loss,
                    )
                    break

        logger.info(
            "[LSTMForecaster] fit complete — elapsed=%.1fs best_loss=%.6f",
            time.time() - t, best_loss,
        )

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        self._require_fitted()
        return self._predict_internal(X, mc_dropout=False)

    def predict_with_intervals(
        self,
        X: pd.DataFrame,
        confidence: float = 0.95,
    ) -> pd.DataFrame:
        self._require_fitted()
        # Monte Carlo dropout: run T forward passes with dropout active
        samples = np.stack([
            self._predict_internal(X, mc_dropout=True)
            for _ in range(self.mc_samples)
        ])
        yhat = samples.mean(axis=0)
        alpha = 1.0 - confidence
        yhat_lower = np.percentile(samples, 100 * alpha / 2, axis=0)
        yhat_upper = np.percentile(samples, 100 * (1 - alpha / 2), axis=0)
        return pd.DataFrame({
            "yhat": yhat,
            "yhat_lower": yhat_lower,
            "yhat_upper": yhat_upper,
        })

    def get_feature_importances(self) -> dict[str, float]:
        # LSTMs do not have native feature importances.
        # Use FeatureImportanceExplainer with permutation importance instead.
        return {}

    def is_fitted(self) -> bool:
        return self._net is not None

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _make_sequences(
        self, X: np.ndarray, y: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        Xs, ys = [], []
        for i in range(self.seq_len, len(X)):
            Xs.append(X[i - self.seq_len: i])
            ys.append(y[i])
        return np.array(Xs), np.array(ys)

    def _predict_internal(self, X: pd.DataFrame, mc_dropout: bool) -> np.ndarray:
        import torch

        X_arr = X.values.astype(np.float32)
        X_scaled = self._scaler.transform(X_arr)
        # Pad first seq_len rows with zeros to maintain output length
        pad = np.zeros((self.seq_len, X_scaled.shape[1]), dtype=np.float32)
        X_padded = np.vstack([pad, X_scaled])
        Xs, _ = self._make_sequences(X_padded, np.zeros(len(X_padded)))

        self._net.train(mc_dropout)
        with torch.no_grad():
            tensor = torch.tensor(Xs, dtype=torch.float32)
            preds = self._net(tensor).squeeze(-1).numpy()

        # Align output length with input length
        return preds[: len(X)]


class _LSTMNet:
    """Minimal LSTM network definition (torch.nn.Module)."""

    def __new__(cls, input_size: int, hidden_size: int, num_layers: int, dropout: float):
        import torch.nn as nn

        class _Net(nn.Module):
            def __init__(self):
                super().__init__()
                self.lstm = nn.LSTM(
                    input_size=input_size,
                    hidden_size=hidden_size,
                    num_layers=num_layers,
                    dropout=dropout if num_layers > 1 else 0.0,
                    batch_first=True,
                )
                self.drop = nn.Dropout(dropout)
                self.fc = nn.Linear(hidden_size, 1)

            def forward(self, x):
                out, _ = self.lstm(x)
                out = self.drop(out[:, -1, :])
                return self.fc(out)

        return _Net()
