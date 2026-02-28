import os
import time
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

# ------------- НАСТРОЙКИ -------------
FILTER_NAME = "Общий фильтр для поиска товаров"

OUT_DIR = Path(r"C:\Users\rosto\Documents\Маркетплейсы\Выгрузки из SF\Категории")

# сюда позже вставим твои категории
CATEGORIES = [
    1,
    4,
    7,
    10,
    13,
    16,
    19,
    7711,
    2,
    5,
    8,
    11,
    14,
    17,
    20,
    7788,
    3,
    6,
    9,
    12,
    15,
    18,
    7789,
]


def get_date_range(weeks_back=1):
    """
    weeks_back=1 → прошлая неделя
    weeks_back=2 → 2 недели назад
    weeks_back=3 → 3 недели назад
    и т.д.
    """
    today = date.today()
    start = today - timedelta(days=today.weekday() + 7 * weeks_back)
    end = start + timedelta(days=6)
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


CHROME_USER_DATA_DIR = Path(
    r"C:\Users\rosto\Documents\Маркетплейсы\Выгрузки из SF\chrome_profile_sf_bot"
)
CHROME_PROFILE_DIRNAME = None
# -------------------------------------


def build_url(cat_id: int, d1: str, d2: str) -> str:
    return f"https://salesfinder.ru/ozon/category/{cat_id}/info/products?date={d1}&date2={d2}"


def safe_filename(s: str) -> str:
    bad = '<>:"/\\|?*'
    for ch in bad:
        s = s.replace(ch, "_")
    return s.strip()


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    d1, d2 = get_date_range(3)
    print("Period:", d1, d2)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=str(CHROME_USER_DATA_DIR),
            channel="chrome",
            headless=False,
            args=[],
            accept_downloads=True,
        )

        page = context.new_page()
        page.set_default_timeout(60_000)

        for cat_id in CATEGORIES:
            url = build_url(cat_id, d1, d2)
            print(f"\n=== Category {cat_id} ===")
            page.goto(url, wait_until="domcontentloaded")

            # ждём, пока страница "дозагрузится" (у тебя ~10 секунд)
            page.get_by_role("button", name="Фильтры").wait_for(
                state="visible", timeout=60_000
            )
            time.sleep(12)

            # Фильтры
            page.get_by_role("button", name="Фильтры").click()
            time.sleep(1)

            # Выбор сохраненного фильтра
            # Выбор сохраненного фильтра (через текст)
            # 1) клик по выпадашке вверху панели (где сейчас "Не выбрано")
            page.locator("text=Не выбрано").first.click()
            time.sleep(0.5)

            # 2) клик по нужному фильтру в выпавшем списке
            page.locator(f"text={FILTER_NAME}").first.click()
            time.sleep(0.5)

            # Применить
            page.get_by_role("button", name="Применить").click()

            # Ждём, пока таблица обновится (networkidle тут часто не наступает)
            time.sleep(6)

            # Экспорт
            with page.expect_download(timeout=180_000) as d:  # до 3 минут
                page.get_by_role("button", name="Экспорт").click()
            download = d.value

            cat_dir = OUT_DIR / f"cat_{cat_id}"
            cat_dir.mkdir(parents=True, exist_ok=True)

            fname = safe_filename(f"{d1}_{d2}__cat_{cat_id}__sf.xlsx")
            out_path = cat_dir / fname
            download.save_as(str(out_path))

            print("Saved:", out_path)
            time.sleep(2)

        context.close()


if __name__ == "__main__":
    main()
