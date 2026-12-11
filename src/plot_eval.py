"""Ve do thi danh gia model nhan dien khuon mat, luu PNG vao Reports/.

1. confusion_matrix.png   - ma tran nham lan tren tap test (SVM trong file .pkl)
2. embedding_pca.png      - embedding 512 chieu chieu xuong 2D bang PCA
3. learning_curve.png     - accuracy theo so anh train moi nguoi
4. confidence_hist.png    - phan bo do tin cay du doan so voi nguong 0.5

Chay tu thu muc goc project:
    python src/plot_eval.py
Embedding duoc cache vao Reports/embeddings.npz; xoa file nay neu doi dataset.
"""
import argparse
import json
import math
import pickle
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import tensorflow as tf
from sklearn.decomposition import PCA
from sklearn.metrics import ConfusionMatrixDisplay, accuracy_score, confusion_matrix
from sklearn.svm import SVC

sys.path.insert(0, str(Path(__file__).resolve().parent))
import facenet  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parents[1]
RECOGNITION_THRESHOLD = 0.5  # Giong src/face_rec_flask.py


def parse_args():
    ap = argparse.ArgumentParser(description="Ve do thi danh gia model")
    ap.add_argument("--train_dir", default=str(PROJECT_DIR / "Dataset" / "processed_image"))
    ap.add_argument("--test_dir", default=str(PROJECT_DIR / "Dataset" / "test_processed_image"))
    ap.add_argument("--model", default=str(PROJECT_DIR / "Models" / "20180402-114759.pb"))
    ap.add_argument("--classifier", default=str(PROJECT_DIR / "Models" / "facemodel_th1.01.pkl"))
    ap.add_argument("--out", default=str(PROJECT_DIR / "Reports"))
    ap.add_argument("--batch_size", type=int, default=100)
    ap.add_argument("--repeats", type=int, default=10, help="so lan lap moi diem cua learning curve")
    return ap.parse_args()


def load_split(data_dir):
    """Tra ve (paths, ten nguoi cua tung anh)."""
    dataset = facenet.get_dataset(data_dir)
    paths, labels = facenet.get_image_paths_and_labels(dataset)
    names = [dataset[i].name.replace("_", " ") for i in labels]
    return paths, np.array(names)


def compute_embeddings(path_lists, model_path, batch_size):
    """Chay FaceNet 1 lan cho nhieu danh sach anh, tra ve list mang embedding."""
    results = []
    with tf.Graph().as_default(), tf.compat.v1.Session() as sess:
        facenet.load_model(model_path)
        graph = tf.compat.v1.get_default_graph()
        images_ph = graph.get_tensor_by_name("input:0")
        embeddings = graph.get_tensor_by_name("embeddings:0")
        phase_train_ph = graph.get_tensor_by_name("phase_train:0")
        size = int(images_ph.get_shape()[1] or 160)

        for paths in path_lists:
            emb = np.zeros((len(paths), embeddings.get_shape()[1]))
            for b in range(math.ceil(len(paths) / batch_size)):
                s, e = b * batch_size, min((b + 1) * batch_size, len(paths))
                images = facenet.load_data(paths[s:e], False, False, size)
                emb[s:e] = sess.run(embeddings, {images_ph: images, phase_train_ph: False})
                print(f"  embedding {e}/{len(paths)}")
            results.append(emb)
    return results


def load_or_compute(args, out_dir):
    cache = out_dir / "embeddings.npz"
    train_paths, y_train = load_split(args.train_dir)
    test_paths, y_test = load_split(args.test_dir)

    if cache.exists():
        data = np.load(cache)
        if len(data["X_train"]) == len(train_paths) and len(data["X_test"]) == len(test_paths):
            print(f"Dung embedding da cache: {cache}")
            return data["X_train"], y_train, data["X_test"], y_test
        print("So anh da doi, tinh lai embedding")

    print(f"Tinh embedding cho {len(train_paths)} anh train + {len(test_paths)} anh test")
    X_train, X_test = compute_embeddings([train_paths, test_paths], args.model, args.batch_size)
    np.savez(cache, X_train=X_train, X_test=X_test)
    return X_train, y_train, X_test, y_test


def plot_confusion(y_true, y_pred, class_names, path):
    fig, ax = plt.subplots(figsize=(6, 5))
    ConfusionMatrixDisplay.from_predictions(
        y_true, y_pred, labels=class_names, cmap="Blues", ax=ax, colorbar=False
    )
    acc = accuracy_score(y_true, y_pred)
    ax.set_title(f"Confusion matrix - tap test (accuracy {acc:.1%}, n={len(y_true)})")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_pca(X_train, y_train, X_test, y_test, class_names, path):
    pca = PCA(n_components=2).fit(X_train)
    p_train, p_test = pca.transform(X_train), pca.transform(X_test)
    colors = plt.get_cmap("tab10")

    fig, ax = plt.subplots(figsize=(7, 6))
    for i, name in enumerate(class_names):
        m = y_train == name
        ax.scatter(p_train[m, 0], p_train[m, 1], s=12, alpha=0.4, color=colors(i), label=f"{name} (train)")
        m = y_test == name
        ax.scatter(p_test[m, 0], p_test[m, 1], s=60, marker="*", edgecolor="black",
                   linewidth=0.5, color=colors(i), label=f"{name} (test)")
    var = pca.explained_variance_ratio_
    ax.set_xlabel(f"PC1 ({var[0]:.1%} phuong sai)")
    ax.set_ylabel(f"PC2 ({var[1]:.1%} phuong sai)")
    ax.set_title("Embedding FaceNet chieu xuong 2D (PCA)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_learning_curve(X_train, y_train, X_test, y_test, class_names, repeats, path):
    """Moi diem: lay ngau nhien n anh/nguoi, train SVM, do accuracy tren tap test; lap `repeats` lan."""
    max_n = min(int((y_train == c).sum()) for c in class_names)
    sizes = [n for n in (1, 2, 3, 5, 10, 20, 50, 100, 150, 200) if n <= max_n]
    rng = np.random.default_rng(0)
    means, stds = [], []

    for n in sizes:
        scores = []
        for _ in range(repeats):
            idx = np.concatenate([
                rng.choice(np.flatnonzero(y_train == c), n, replace=False) for c in class_names
            ])
            model = SVC(kernel="linear").fit(X_train[idx], y_train[idx])
            scores.append(accuracy_score(y_test, model.predict(X_test)))
        means.append(np.mean(scores))
        stds.append(np.std(scores))
        print(f"  n={n:>3}/nguoi: accuracy {means[-1]:.3f} +- {stds[-1]:.3f}")

    means, stds = np.array(means), np.array(stds)
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.plot(sizes, means, marker="o")
    ax.fill_between(sizes, means - stds, means + stds, alpha=0.2)
    ax.axhline(0.6, color="red", linestyle="--", label="Yeu cau 60%")
    ax.set_xscale("log")
    ax.set_xticks(sizes)
    ax.set_xticklabels(sizes)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("So anh train moi nguoi (log)")
    ax.set_ylabel("Accuracy tren tap test")
    ax.set_title(f"Learning curve (trung binh {repeats} lan lay mau)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return [{"n": n, "mean": round(float(m), 4), "std": round(float(s), 4)} for n, m, s in zip(sizes, means, stds)]


def plot_confidence(proba, y_true, y_pred, path):
    conf = proba.max(axis=1)
    correct = y_true == y_pred
    bins = np.linspace(0, 1, 21)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.hist(conf[correct], bins=bins, alpha=0.7, label=f"Dung ({correct.sum()})")
    if (~correct).any():
        ax.hist(conf[~correct], bins=bins, alpha=0.7, color="tab:red", label=f"Sai ({(~correct).sum()})")
    ax.axvline(RECOGNITION_THRESHOLD, color="black", linestyle="--",
               label=f"Nguong Unknown ({RECOGNITION_THRESHOLD})")
    ax.set_xlabel("Do tin cay (xac suat lon nhat cua SVM)")
    ax.set_ylabel("So anh")
    ax.set_title("Phan bo do tin cay tren tap test")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    args = parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    X_train, y_train, X_test, y_test = load_or_compute(args, out_dir)

    with open(args.classifier, "rb") as f:
        model, class_names = pickle.load(f)
    proba = model.predict_proba(X_test)
    y_pred = np.array(class_names)[proba.argmax(axis=1)]
    print(f"Accuracy tap test ({Path(args.classifier).name}): {accuracy_score(y_test, y_pred):.3f}")

    plot_confusion(y_test, y_pred, class_names, out_dir / "confusion_matrix.png")
    plot_pca(X_train, y_train, X_test, y_test, class_names, out_dir / "embedding_pca.png")
    print("Learning curve:")
    curve = plot_learning_curve(X_train, y_train, X_test, y_test, class_names, args.repeats,
                                out_dir / "learning_curve.png")
    plot_confidence(proba, y_test, y_pred, out_dir / "confidence_hist.png")

    # Cho tab "Mo hinh" tren web doc
    conf = proba.max(axis=1)
    metrics = {
        "classifier": Path(args.classifier).name,
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "n_train": int(len(y_train)), "n_test": int(len(y_test)),
        "train_per_class": {c: int((y_train == c).sum()) for c in class_names},
        "test_per_class": {c: int((y_test == c).sum()) for c in class_names},
        "labels": list(class_names),
        "confusion": confusion_matrix(y_test, y_pred, labels=class_names).tolist(),
        "confidence": {"min": round(float(conf.min()), 4), "mean": round(float(conf.mean()), 4)},
        "learning_curve": curve,
    }
    (out_dir / "eval_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Da luu do thi vao {out_dir}")


if __name__ == "__main__":
    main()
