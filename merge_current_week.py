from pathlib import Path
import re
import pandas as pd

BASE_DIR = Path(r"C:\Users\rosto\Documents\Маркетплейсы\Выгрузки из SF\Категории")
MERGED_DIR = BASE_DIR / "merged"
MERGED_DIR.mkdir(parents=True, exist_ok=True)

SKU_COL = "SKU"

def main():
    files = [f for f in BASE_DIR.rglob("cat_*/*.xlsx") if not f.name.startswith("~$")]
    if not files:
        raise FileNotFoundError(f"Не нашёл xlsx в {BASE_DIR}\\cat_*\\*.xlsx")

    frames = []
    for f in files:
        # category_id из имени папки cat_123
        m = re.search(r"cat_(\d+)", str(f.parent))
        cat_id = int(m.group(1)) if m else None

        df = pd.read_excel(f)

        if SKU_COL not in df.columns:
            raise ValueError(f"В файле {f} нет колонки '{SKU_COL}'. Колонки: {list(df.columns)}")

        df.insert(0, "category_id", cat_id)
        df.insert(1, "source_file", f.name)
        frames.append(df)

    out = pd.concat(frames, ignore_index=True)

    out_path = MERGED_DIR / "current_week.xlsx"
    out.to_excel(out_path, index=False)
    print("OK. Saved:", out_path)

if __name__ == "__main__":
    main()