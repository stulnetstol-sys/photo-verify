"""Обучение YOLO на датасете дефектов (Roboflow, формат YOLOv8).

Запуск:
  python train_defects.py --data defects_dataset/data.yaml --epochs 50
Лучше запускать в Google Colab с GPU (Runtime -> Change runtime type -> T4 GPU).
После обучения веса копируются в models/defects_best.pt, и verify/defects.py начнёт использовать их сам.
"""
import argparse
import os
import shutil


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="путь к data.yaml из Roboflow")
    ap.add_argument("--model", default="yolov8n.pt", help="базовая модель (n самая быстрая)")
    ap.add_argument("--epochs", type=int, default=50)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args()

    from ultralytics import YOLO
    model = YOLO(a.model)
    model.train(data=a.data, epochs=a.epochs, imgsz=a.imgsz, batch=a.batch)

    best = os.path.join(str(model.trainer.save_dir), "weights", "best.pt")
    os.makedirs("models", exist_ok=True)
    shutil.copy(best, os.path.join("models", "defects_best.pt"))
    print("Веса сохранены в models/defects_best.pt")

    best_model = YOLO(os.path.join("models", "defects_best.pt"))
    m = best_model.val(data=a.data, split="test")
    print(f"mAP50={m.box.map50:.3f}  precision={m.box.mp:.3f}  recall={m.box.mr:.3f}")
    print("Эти числа и картинки из runs/detect/val* идут в отчёт.")


if __name__ == "__main__":
    main()
