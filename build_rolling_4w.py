from pathlib import Path
import re
import pandas as pd

BASE_DIR = Path(r"C:\Users\rosto\Documents\Маркетплейсы\Выгрузки из SF\Категории")
MERGED_DIR = BASE_DIR / "merged"
ROLLING_DIR = BASE_DIR / "rolling"
ROLLING_DIR.mkdir(parents=True, exist_ok=True)

CURRENT_FILE = MERGED_DIR / "current_week.xlsx"

SKU_COL = "SKU"
REV_COL = "Выручка за 7 дн"
QTY_COL = "Продано за 7 дн (шт)"
META_COLS = ["Товар", "Кол-во запросов", "Цена", "Текущий остаток (шт)", "Впервые"]

AGE_MAX_DAYS = 28
MIN_REV_WEEK1 = 30000  # порог выручки за неделю для сигнала
MIN_REV_WEEK2 = 15000  # чтобы не ловить мусор, если Week-3 ещё пустая
MIN_QTY_WEEK1 = 10  # запасной порог по штукам

WEEK_FILE_RE = re.compile(r"week__\d{4}-\d{2}-\d{2}__\d{4}-\d{2}-\d{2}\.xlsx$")


def detect_week_from_current(df: pd.DataFrame) -> str:
    """
    Пытаемся вытащить период из source_file:
    2026-02-16_2026-02-22__cat_2__sf.xlsx -> 2026-02-16__2026-02-22
    """
    if "source_file" not in df.columns:
        raise ValueError(
            "В current_week.xlsx нет колонки source_file — не могу определить неделю."
        )

    pat = re.compile(r"(\d{4}-\d{2}-\d{2})_(\d{4}-\d{2}-\d{2})__")
    for v in df["source_file"].dropna().astype(str).head(200):
        m = pat.search(v)
        if m:
            return f"{m.group(1)}__{m.group(2)}"

    raise ValueError(
        "Не удалось определить неделю из source_file. Проверь имя выгрузки."
    )


def save_week_snapshot(week_key: str):
    """
    Сохраняем current_week.xlsx как week__YYYY-MM-DD__YYYY-MM-DD.xlsx (итог недели).
    """
    week_path = MERGED_DIR / f"week__{week_key}.xlsx"
    if not week_path.exists():
        df = pd.read_excel(CURRENT_FILE)
        df.to_excel(week_path, index=False)
        print("Saved weekly snapshot:", week_path)
    else:
        print("Weekly snapshot already exists:", week_path)


def keep_only_last_4_weeks():
    files = sorted(
        [f for f in MERGED_DIR.glob("week__*.xlsx") if WEEK_FILE_RE.search(f.name)]
    )
    if len(files) <= 4:
        return files
    # удаляем самые старые
    to_delete = files[:-4]
    for f in to_delete:
        f.unlink(missing_ok=True)
        print("Deleted old week:", f.name)
    return files[-4:]


def load_week_file(path: Path, include_meta: bool = False) -> pd.DataFrame:
    df = pd.read_excel(path)

    needed = [SKU_COL, REV_COL, QTY_COL]
    for c in needed:
        if c not in df.columns:
            raise ValueError(f"В файле {path.name} нет колонки '{c}'")

    cols = [SKU_COL, REV_COL, QTY_COL]

    if include_meta:
        for c in META_COLS:
            if c in df.columns:
                cols.append(c)

    return df[cols].copy()


def main():
    if not CURRENT_FILE.exists():
        raise FileNotFoundError(f"Нет файла: {CURRENT_FILE}")

    current_df = pd.read_excel(CURRENT_FILE)

    week_key = detect_week_from_current(current_df)
    print("Detected week:", week_key)

    save_week_snapshot(week_key)

    # оставляем только 4 последних недели (если функция есть в файле)
    try:
        keep_only_last_4_weeks()
    except Exception:
        pass

    week_files = sorted(
        [f for f in MERGED_DIR.glob("week__*.xlsx")], key=lambda p: p.name
    )
    if not week_files:
        raise ValueError("Нет weekly-файлов в merged (week__*.xlsx)")

    latest_week_file = week_files[-1]

    base = load_week_file(latest_week_file, include_meta=True).rename(
        columns={
            REV_COL: "Week-1_Выручка",
            QTY_COL: "Week-1_Шт",
        }
    )

    for i, wf in enumerate(reversed(week_files[:-1]), start=2):
        wdf = load_week_file(wf, include_meta=False).rename(
            columns={
                REV_COL: f"Week-{i}_Выручка",
                QTY_COL: f"Week-{i}_Шт",
            }
        )
        base = base.merge(wdf, on=SKU_COL, how="left")

    # числовые гарантии
    for c in base.columns:
        if "Выручка" in str(c) or "_Шт" in str(c):
            base[c] = pd.to_numeric(base[c], errors="coerce").fillna(0)

    # Впервые = число дней
    if "Впервые" in base.columns:
        base["AgeDays"] = pd.to_numeric(base["Впервые"], errors="coerce")
    else:
        base["AgeDays"] = None

    if "Week-2_Выручка" in base.columns:
        base["Growth_1_2"] = base["Week-1_Выручка"] / base["Week-2_Выручка"].replace(
            {0: 1}
        )
    else:
        base["Growth_1_2"] = None

    if "Week-3_Выручка" in base.columns:
        base["Growth_2_3"] = base["Week-2_Выручка"] / base["Week-3_Выручка"].replace(
            {0: 1}
        )
    else:
        base["Growth_2_3"] = None

    base["IsNew_28d"] = base["AgeDays"].apply(
        lambda x: pd.notna(x) and x <= AGE_MAX_DAYS
    )
    base["HasRev"] = base["Week-1_Выручка"] >= MIN_REV_WEEK1

    base["GrowthOK"] = (
        (base["Week-3_Выручка"] > 0)
        & (base["Week-1_Выручка"] > base["Week-2_Выручка"])
        & (base["Week-2_Выручка"] > base["Week-3_Выручка"])
    ) | (
        (base["Week-3_Выручка"] == 0)
        & (base["Week-1_Выручка"] > base["Week-2_Выручка"])
        & (base["Week-2_Выручка"] >= MIN_REV_WEEK2)
    )

    base["QtyOK"] = base["Week-1_Шт"] >= MIN_QTY_WEEK1
    base["Signal"] = (
        base["IsNew_28d"] & (base["HasRev"] | base["QtyOK"]) & base["GrowthOK"]
    )

    signals = base[base["Signal"]].sort_values(
        by=["Week-1_Выручка", "Growth_1_2"], ascending=[False, False]
    )

    all_sorted = base.sort_values(
        by=["Week-1_Выручка", "AgeDays", "Growth_1_2"], ascending=[False, True, False]
    )

    out_path = ROLLING_DIR / "rolling_4w.xlsx"
    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        signals.to_excel(writer, sheet_name="Signals", index=False)
        all_sorted.to_excel(writer, sheet_name="All", index=False)

    print("OK. Saved rolling:", out_path)
    print("Signals count:", len(signals))


if __name__ == "__main__":
    main()
