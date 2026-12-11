"""Ve do thi loss/accuracy theo epoch (train va validation).

SVM khong train theo epoch nen khong co duong cong nay. Script train them mot classifier
softmax (1 lop Dense) tren chinh cac embedding FaceNet de minh hoa qua trinh hoc.
Server van dung SVM trong Models/*.pkl.

Chay tu thu muc goc project (can chay src/plot_eval.py truoc de co cache embedding,
neu chua co thi script tu tinh):
    python src/plot_training.py
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import keras
from sklearn.model_selection import train_test_split

import plot_eval

PROJECT_DIR = plot_eval.PROJECT_DIR


def parse_args():
    ap = argparse.ArgumentParser(description="Ve do thi loss/accuracy theo epoch")
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--lr", type=float, default=0.05, help="learning rate SGD")
    ap.add_argument("--val_split", type=float, default=0.2, help="ti le anh train dung lam validation")
    ap.add_argument("--out", default=str(PROJECT_DIR / "Reports"))
    return ap.parse_args()


def main():
    args = parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Lay embedding (dung cache cua plot_eval neu co)
    paths = argparse.Namespace(
        train_dir=str(PROJECT_DIR / "Dataset" / "processed_image"),
        test_dir=str(PROJECT_DIR / "Dataset" / "test_processed_image"),
        model=str(PROJECT_DIR / "Models" / "20180402-114759.pb"),
        batch_size=100,
    )
    X_all, y_all, X_test, y_test = plot_eval.load_or_compute(paths, out_dir)

    class_names = sorted(set(y_all))
    to_idx = {name: i for i, name in enumerate(class_names)}
    y_all_i = np.array([to_idx[n] for n in y_all])
    y_test_i = np.array([to_idx[n] for n in y_test])

    X_train, X_val, y_train, y_val = train_test_split(
        X_all, y_all_i, test_size=args.val_split, stratify=y_all_i, random_state=0
    )
    print(f"Train {len(X_train)} | Validation {len(X_val)} | Test {len(X_test)}")

    keras.utils.set_random_seed(0)
    model = keras.Sequential([
        keras.Input(shape=(X_train.shape[1],)),
        keras.layers.Dense(len(class_names), activation="softmax"),
    ])
    model.compile(
        optimizer=keras.optimizers.SGD(learning_rate=args.lr),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=args.epochs, batch_size=32, verbose=0,
    ).history

    test_loss, test_acc = model.evaluate(X_test, y_test_i, verbose=0)
    print(f"Epoch 1:  train acc {history['accuracy'][0]:.3f}, val acc {history['val_accuracy'][0]:.3f}")
    print(f"Epoch {args.epochs}: train acc {history['accuracy'][-1]:.3f}, "
          f"val acc {history['val_accuracy'][-1]:.3f}")
    print(f"Tap test: loss {test_loss:.3f}, accuracy {test_acc:.3f}")

    epochs = np.arange(1, args.epochs + 1)
    fig, (ax_loss, ax_acc) = plt.subplots(1, 2, figsize=(12, 4.5))

    ax_loss.plot(epochs, history["loss"], label="Train")
    ax_loss.plot(epochs, history["val_loss"], label="Validation")
    ax_loss.set_title("Loss theo epoch")
    ax_loss.set_xlabel("Epoch")
    ax_loss.set_ylabel("Cross-entropy loss")

    ax_acc.plot(epochs, history["accuracy"], label="Train")
    ax_acc.plot(epochs, history["val_accuracy"], label="Validation")
    ax_acc.axhline(0.6, color="red", linestyle="--", label="Yeu cau 60%")
    ax_acc.set_title(f"Accuracy theo epoch (test cuoi: {test_acc:.1%})")
    ax_acc.set_xlabel("Epoch")
    ax_acc.set_ylabel("Accuracy")
    ax_acc.set_ylim(0, 1.05)

    for ax in (ax_loss, ax_acc):
        ax.grid(alpha=0.3)
        ax.legend()
    fig.suptitle(f"Softmax classifier tren embedding FaceNet (SGD lr={args.lr})")
    fig.tight_layout()
    path = out_dir / "training_curves.png"
    fig.savefig(path, dpi=150)
    print(f"Da luu {path}")

    metrics = {
        "model": "Dense softmax tren embedding FaceNet", "optimizer": "SGD", "lr": args.lr,
        "epochs": args.epochs, "n_train": int(len(X_train)), "n_val": int(len(X_val)), "n_test": int(len(X_test)),
        "test_loss": round(float(test_loss), 4), "test_accuracy": round(float(test_acc), 4),
        "history": {k: [round(float(v), 4) for v in vals] for k, vals in history.items()},
    }
    (out_dir / "training_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
