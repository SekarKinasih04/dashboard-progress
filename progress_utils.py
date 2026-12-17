import re

import numpy as np
import pandas as pd


def guess_column(columns, keys):
    for column in columns:
        name = str(column).lower()
        if any(key in name for key in keys):
            return column
    return None


def parse_progress_series(series: pd.Series):
    values = []
    plain = []

    for value in series:
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            values.append(np.nan)
            plain.append(False)
            continue

        if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
            values.append(float(value))
            plain.append(True)
            continue

        text = str(value).strip().lower().replace("\u00a0", "")
        if text in {"", "-", "--", "nan", "none", "null", "n/a"}:
            values.append(np.nan)
            plain.append(False)
            continue

        if text.endswith("%"):
            text = text[:-1].strip()
            is_plain = False
        else:
            is_plain = True

        text = text.replace(" ", "")

        match = re.match(r"^(\d+(?:[.,]\d+)?)/(\d+(?:[.,]\d+)?)$", text)
        if match:
            done = float(match.group(1).replace(",", "."))
            total = float(match.group(2).replace(",", "."))
            values.append(done / total * 100 if total else np.nan)
            plain.append(False)
            continue

        try:
            values.append(float(text.replace(",", ".")))
            plain.append(is_plain)
        except ValueError:
            values.append(np.nan)
            plain.append(False)

    return (
        pd.Series(values, index=series.index, dtype=float),
        pd.Series(plain, index=series.index, dtype=bool),
    )


def interpret_progress(values: pd.Series, plain: pd.Series, column_name, mode: str) -> pd.Series:
    result = values.astype(float)
    multiply_mask = plain & result.between(0, 1, inclusive="both")

    if mode == "Fraksi":
        result = result.mask(multiply_mask, result * 100)
    elif mode == "Otomatis":
        valid = result.dropna()
        if len(valid):
            header = str(column_name).lower()
            header_hint = any(key in header for key in ("%", "persen", "pct"))
            has_fraction = bool((multiply_mask & (result > 0) & (result < 1)).any())
            if valid.max() <= 1 and (has_fraction or header_hint):
                result = result.mask(multiply_mask, result * 100)
            else:
                partial = multiply_mask & (result > 0) & (result < 1)
                result = result.mask(partial, result * 100)

    return result.clip(lower=0, upper=100)


def derive_status(progress: pd.Series) -> pd.Series:
    return progress.map(
        lambda value: "Selesai" if value >= 100 else ("Belum Mulai" if value <= 0 else "Berjalan")
    )


def build_tidy(df, name_col, progress_col, pic_col, status_col, mode):
    values, plain = parse_progress_series(df[progress_col])
    progress = interpret_progress(values, plain, progress_col, mode)

    tidy = pd.DataFrame(
        {
            "Kegiatan": df[name_col].astype(str).str.strip(),
            "Progress": progress,
        }
    )

    if pic_col:
        tidy["PIC"] = df[pic_col].fillna("—").astype(str).str.strip()
    else:
        tidy["PIC"] = "—"

    if status_col:
        tidy["Status"] = df[status_col].fillna("—").astype(str).str.strip()
    else:
        tidy["Status"] = derive_status(progress)

    tidy = tidy[~tidy["Kegiatan"].str.lower().isin({"", "nan", "none", "null"})]
    tidy = tidy[tidy["Progress"].notna()]
    return tidy.reset_index(drop=True)
