import io

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from progress_utils import build_tidy, guess_column

STATUS_COLORS = {
    "Selesai": "#2E7D32",
    "Berjalan": "#F9A825",
    "Belum Mulai": "#C62828",
}
GREEN = "#2E7D32"
AMBER = "#F9A825"
RED = "#C62828"
BUCKET_LABELS = ["0", "1–25", "26–50", "51–75", "76–99", "100"]
BUCKET_COLORS = ["#C62828", "#EF6C00", "#F9A825", "#9CCC65", "#66BB6A", "#2E7D32"]


@st.cache_data(show_spinner=False)
def list_sheets(data: bytes, filename: str) -> list:
    if filename.lower().endswith(".csv"):
        return []
    return pd.ExcelFile(io.BytesIO(data)).sheet_names


@st.cache_data(show_spinner=False)
def load_sheet(data: bytes, filename: str, sheet, header_row: int) -> pd.DataFrame:
    if filename.lower().endswith(".csv"):
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                return pd.read_csv(
                    io.BytesIO(data),
                    header=header_row - 1,
                    sep=None,
                    engine="python",
                    encoding=encoding,
                )
            except UnicodeDecodeError:
                continue
        raise ValueError("Encoding CSV tidak dikenali.")
    return pd.read_excel(io.BytesIO(data), sheet_name=sheet, header=header_row - 1)


def clean_frame(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df = df.dropna(how="all")

    names, seen = [], {}
    for column in df.columns:
        name = str(column).strip()
        if name == "" or name.lower().startswith("unnamed"):
            name = f"Kolom {len(names) + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
        else:
            seen[name] = 0
        names.append(name)
    df.columns = names

    return df.loc[:, [column for column in df.columns if not df[column].isna().all()]]


def pick_person_column(columns, exclude):
    candidates = [column for column in columns if column != exclude]
    for keys in (
        ["pic", "penanggung", "pj", "petugas", "pelaksana", "owner"],
        ["nama", "orang", "personil", "anggota", "pegawai", "staf", "karyawan", "user"],
    ):
        found = guess_column(candidates, keys)
        if found:
            return found
    return None


def render_welcome():
    st.title("Dashboard Monitoring Progress Kegiatan")
    st.markdown(
        "Upload file Excel atau CSV, lalu dashboard akan menampilkan progress tiap kegiatan "
        "dalam bentuk grafik."
    )
    st.markdown(
        "1. Upload file di sidebar kiri.\n"
        "2. Pilih sheet dan baris header bila diperlukan.\n"
        "3. Petakan kolom kegiatan, progress, PIC, dan status.\n"
        "4. Dashboard menampilkan grafik otomatis."
    )
    st.info(
        "Format progress yang didukung: angka (75), persen (75%), pecahan (0,75), "
        "atau rasio (3/4)."
    )


def render_dashboard(df: pd.DataFrame, filename: str, sheet, header_row: int):
    columns = list(df.columns)

    name_guess = guess_column(
        columns,
        ["kegiatan", "nama", "uraian", "pekerjaan", "aktivitas", "task", "indikator", "sub"],
    ) or columns[0]
    progress_guess = guess_column(
        columns,
        ["progress", "progres", "capaian", "realisasi", "penyelesaian", "persen", "pct", "%"],
    ) or columns[min(1, len(columns) - 1)]
    pic_guess = pick_person_column(columns, name_guess)
    status_guess = guess_column(columns, ["status", "keterangan", "tahap", "state"])

    st.sidebar.divider()
    st.sidebar.header("Pemetaan Kolom")
    name_col = st.sidebar.selectbox(
        "Kolom kegiatan", columns, index=columns.index(name_guess)
    )
    progress_col = st.sidebar.selectbox(
        "Kolom progress", columns, index=columns.index(progress_guess)
    )
    pic_options = ["(tidak ada)"] + columns
    status_options = ["(tidak ada)"] + columns
    pic_col = st.sidebar.selectbox(
        "Kolom Nama Orang / PIC (opsional)",
        pic_options,
        index=pic_options.index(pic_guess) if pic_guess else 0,
    )
    status_col = st.sidebar.selectbox(
        "Kolom status (opsional)",
        status_options,
        index=status_options.index(status_guess) if status_guess else 0,
    )
    mode = st.sidebar.radio(
        "Interpretasi nilai progress 0–1",
        ["Otomatis", "Persen", "Fraksi"],
        help="Otomatis: nilai 0–1 yang mengandung pecahan dianggap fraksi dan dikali 100.",
    )

    if name_col == progress_col:
        st.warning("Kolom kegiatan dan kolom progress tidak boleh sama.")
        st.stop()

    pic_col = None if pic_col == "(tidak ada)" else pic_col
    status_col = None if status_col == "(tidak ada)" else status_col

    tidy = build_tidy(df, name_col, progress_col, pic_col, status_col, mode)
    if tidy.empty:
        st.title("Dashboard Monitoring Progress Kegiatan")
        st.warning(
            "Tidak ada baris dengan progress yang bisa dibaca. Periksa pemetaan kolom "
            "atau format nilai progress."
        )
        st.markdown(f"**Contoh nilai pada kolom progress yang dipilih ({progress_col}):**")
        st.write(df[progress_col].head(15).tolist())
        st.caption(
            "Jika nilai di atas bukan angka atau persen, ganti **Kolom progress** "
            "atau **Baris header** di sidebar kiri."
        )
        with st.expander("Pratinjau data asli", expanded=True):
            st.dataframe(df.head(20), hide_index=True, width="stretch")
        st.stop()

    st.sidebar.divider()
    st.sidebar.header("Filter")
    query = st.sidebar.text_input("Cari kegiatan", "")
    statuses = sorted(tidy["Status"].astype(str).unique())
    selected_statuses = st.sidebar.multiselect("Status", statuses, default=statuses)
    selected_pics = None
    if pic_col:
        pics = sorted(tidy["PIC"].astype(str).unique())
        selected_pics = st.sidebar.multiselect("PIC", pics, default=pics)
    top_n = st.sidebar.slider(
        "Maks. kegiatan di grafik batang",
        min_value=1,
        max_value=max(1, len(tidy)),
        value=min(15, max(1, len(tidy))),
    )

    view = tidy[tidy["Status"].astype(str).isin(selected_statuses)]
    if selected_pics is not None:
        view = view[view["PIC"].astype(str).isin(selected_pics)]
    if query:
        view = view[
            view["Kegiatan"].str.contains(query, case=False, na=False, regex=False)
        ]

    st.title("Dashboard Monitoring Progress Kegiatan")
    st.caption(
        f"File: {filename} • Sheet: {sheet if sheet else 'CSV'} • "
        f"Header baris {header_row} • {len(df)} baris data"
    )

    if view.empty:
        st.info("Tidak ada data yang sesuai filter.")
        st.stop()

    if len(tidy) < len(df):
        st.caption(
            f"{len(df) - len(tidy)} baris dilewati karena nama kegiatan kosong "
            "atau progress tidak terbaca."
        )

    average = float(view["Progress"].mean())
    done = int((view["Progress"] >= 100).sum())
    not_started = int((view["Progress"] <= 0).sum())

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Kegiatan", len(view))
    m2.metric("Rata-rata Progress", f"{average:.1f}%")
    m3.metric("Selesai", done)
    m4.metric("Belum Mulai", not_started)

    gauge_color = GREEN if average >= 80 else AMBER if average >= 50 else RED
    gauge = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=average,
            number={"suffix": "%", "font": {"size": 40}},
            gauge={
                "axis": {"range": [0, 100], "tickwidth": 1},
                "bar": {"color": gauge_color, "thickness": 0.75},
                "bgcolor": "white",
                "steps": [
                    {"range": [0, 50], "color": "#FDECEA"},
                    {"range": [50, 80], "color": "#FFF6DA"},
                    {"range": [80, 100], "color": "#E6F4EA"},
                ],
            },
            title={"text": "Rata-rata Progress", "font": {"size": 16}},
        )
    )
    gauge.update_layout(
        height=260,
        margin={"l": 20, "r": 20, "t": 50, "b": 10},
        paper_bgcolor="rgba(0,0,0,0)",
    )

    status_counts = (
        view["Status"].astype(str).value_counts().rename_axis("Status").reset_index(name="Jumlah")
    )
    status_donut = go.Figure(
        go.Pie(
            labels=status_counts["Status"],
            values=status_counts["Jumlah"],
            hole=0.55,
            marker={
                "colors": [
                    STATUS_COLORS.get(status, "#607D8B")
                    for status in status_counts["Status"]
                ]
            },
            textinfo="label+percent",
            sort=False,
        )
    )
    status_donut.update_layout(
        title={"text": "Distribusi Status", "font": {"size": 16}},
        height=260,
        margin={"l": 10, "r": 10, "t": 50, "b": 10},
        showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)",
    )

    buckets = pd.cut(
        view["Progress"],
        bins=[-0.001, 0.5, 25, 50, 75, 99.5, 100.001],
        labels=BUCKET_LABELS,
        include_lowest=True,
    )
    bucket_counts = buckets.value_counts().reindex(BUCKET_LABELS, fill_value=0)
    distribution = go.Figure(
        go.Bar(
            x=BUCKET_LABELS,
            y=bucket_counts.to_numpy(),
            marker={"color": BUCKET_COLORS, "line": {"color": "white", "width": 1}},
            text=bucket_counts.to_numpy(),
            textposition="outside",
            cliponaxis=False,
        )
    )
    distribution.update_layout(
        title={"text": "Sebaran Progress (%)", "font": {"size": 16}},
        height=260,
        margin={"l": 10, "r": 10, "t": 50, "b": 30},
        bargap=0.35,
        yaxis={"title": "Jumlah kegiatan", "rangemode": "tozero"},
        paper_bgcolor="rgba(0,0,0,0)",
    )

    chart_cols = st.columns([1, 1, 1.2])
    chart_cols[0].plotly_chart(gauge, width="stretch", config={"displayModeBar": False})
    chart_cols[1].plotly_chart(status_donut, width="stretch", config={"displayModeBar": False})
    chart_cols[2].plotly_chart(distribution, width="stretch", config={"displayModeBar": False})

    bar_data = (
        view.sort_values("Progress", ascending=False).head(top_n).sort_values("Progress")
    )
    bars = go.Figure(
        go.Bar(
            x=bar_data["Progress"],
            y=bar_data["Kegiatan"],
            orientation="h",
            marker={
                "color": bar_data["Progress"],
                "colorscale": "RdYlGn",
                "cmin": 0,
                "cmax": 100,
                "line": {"color": "rgba(0,0,0,0.15)", "width": 1},
            },
            text=[f"{value:.0f}%" for value in bar_data["Progress"]],
            textposition="outside",
            cliponaxis=False,
            customdata=bar_data[["Status", "PIC"]].to_numpy(),
            hovertemplate=(
                "<b>%{y}</b><br>Progress: %{x:.1f}%<br>"
                "Status: %{customdata[0]}<br>PIC: %{customdata[1]}<extra></extra>"
            ),
        )
    )
    bars.update_layout(
        title={
            "text": f"Progress per Kegiatan ({len(bar_data)} dari {len(view)})",
            "font": {"size": 16},
        },
        height=max(380, 28 * len(bar_data) + 120),
        margin={"l": 10, "r": 40, "t": 50, "b": 30},
        xaxis={"title": "Progress (%)", "range": [0, 110]},
        yaxis={"automargin": True},
        bargap=0.3,
        paper_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(bars, width="stretch", config={"displayModeBar": False})

    st.divider()
    st.subheader("Progress per Orang")
    if pic_col:
        person_frame = view.assign(
            _selesai=view["Progress"] >= 100,
            _berjalan=(view["Progress"] > 0) & (view["Progress"] < 100),
            _belum=view["Progress"] <= 0,
        )
        person_summary = (
            person_frame.groupby("PIC")
            .agg(
                Jumlah_Kegiatan=("Progress", "size"),
                Selesai=("_selesai", "sum"),
                Berjalan=("_berjalan", "sum"),
                Belum_Mulai=("_belum", "sum"),
                Rata_rata=("Progress", "mean"),
            )
            .reset_index()
        )

        detail_map = {}
        for person, group in view.groupby("PIC"):
            ordered = group.sort_values("Progress", ascending=False)
            detail_map[person] = "; ".join(
                f"{row.Kegiatan} ({row.Progress:.0f}%)" for row in ordered.itertuples()
            )
        person_summary["Rincian Kegiatan"] = person_summary["PIC"].map(detail_map)
        person_summary = person_summary.sort_values("Rata_rata", ascending=False)

        chart_people = person_summary.sort_values("Rata_rata")
        people_chart = go.Figure(
            go.Bar(
                x=chart_people["Rata_rata"],
                y=chart_people["PIC"],
                orientation="h",
                marker={
                    "color": chart_people["Rata_rata"],
                    "colorscale": "RdYlGn",
                    "cmin": 0,
                    "cmax": 100,
                    "line": {"color": "rgba(0,0,0,0.15)", "width": 1},
                },
                text=[
                    f"{average:.0f}% ({count} kegiatan)"
                    for average, count in zip(
                        chart_people["Rata_rata"], chart_people["Jumlah_Kegiatan"]
                    )
                ],
                textposition="outside",
                cliponaxis=False,
                customdata=chart_people[
                    ["Jumlah_Kegiatan", "Selesai", "Berjalan", "Belum_Mulai"]
                ].to_numpy(),
                hovertemplate=(
                    "<b>%{y}</b><br>Rata-rata progress: %{x:.1f}%<br>"
                    "Jumlah kegiatan: %{customdata[0]}<br>"
                    "Selesai: %{customdata[1]} • Berjalan: %{customdata[2]} • "
                    "Belum Mulai: %{customdata[3]}<extra></extra>"
                ),
            )
        )
        people_chart.update_layout(
            title={"text": "Rata-rata Progress per Orang", "font": {"size": 16}},
            height=max(320, 46 * len(chart_people) + 110),
            margin={"l": 10, "r": 150, "t": 50, "b": 30},
            xaxis={"title": "Rata-rata progress (%)", "range": [0, 130]},
            yaxis={"automargin": True},
            bargap=0.3,
            paper_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(people_chart, width="stretch", config={"displayModeBar": False})

        people_table = person_summary[
            [
                "PIC",
                "Jumlah_Kegiatan",
                "Selesai",
                "Berjalan",
                "Belum_Mulai",
                "Rata_rata",
                "Rincian Kegiatan",
            ]
        ].rename(
            columns={
                "PIC": "Nama / PIC",
                "Jumlah_Kegiatan": "Jumlah Kegiatan",
                "Belum_Mulai": "Belum Mulai",
                "Rata_rata": "Rata-rata Progress",
            }
        )
        st.markdown("**Tabel Penjelasan per Orang**")
        st.dataframe(
            people_table,
            hide_index=True,
            width="stretch",
            height=min(600, 60 + 35 * len(people_table)),
            column_config={
                "Rata-rata Progress": st.column_config.ProgressColumn(
                    "Rata-rata Progress", min_value=0, max_value=100, format="%.0f%%"
                ),
                "Rincian Kegiatan": st.column_config.TextColumn(
                    "Rincian Kegiatan (progress)", width="large"
                ),
            },
        )
        st.caption(
            "Tabel di atas menjelaskan grafik: jumlah kegiatan per orang, status "
            "berdasarkan progress, rata-rata progress, dan rincian tiap kegiatan."
        )
    else:
        st.info(
            "Kolom nama orang belum dipetakan. Pilih kolom nama orang/PIC di sidebar "
            "pada **Kolom Nama Orang / PIC** untuk menampilkan progress per orang."
        )

    with st.expander("Tabel detail"):
        table = view.copy()
        if not pic_col:
            table = table.drop(columns=["PIC"])
        table = table.sort_values("Progress", ascending=False)
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            height=min(600, 60 + 35 * len(table)),
            column_config={
                "Progress": st.column_config.ProgressColumn(
                    "Progress", min_value=0, max_value=100, format="%.0f%%"
                )
            },
        )
        st.download_button(
            "Unduh data (CSV)",
            table.to_csv(index=False).encode("utf-8-sig"),
            file_name="progress_kegiatan.csv",
            mime="text/csv",
        )

    with st.expander("Pratinjau data asli"):
        st.dataframe(df.head(50), hide_index=True, width="stretch")


def main():
    st.set_page_config(
        page_title="Dashboard Monitoring Progress",
        layout="wide",
    )
    st.sidebar.title("Monitoring Progress")
    uploaded = st.sidebar.file_uploader(
        "Upload file Excel atau CSV", type=["xlsx", "xlsm", "xls", "csv"]
    )

    if uploaded is None:
        render_welcome()
        return

    data = uploaded.getvalue()
    filename = uploaded.name

    try:
        sheets = list_sheets(data, filename)
        sheet = st.sidebar.selectbox("Sheet", sheets, index=0) if sheets else None
        header_row = int(
            st.sidebar.number_input(
                "Baris header", min_value=1, max_value=50, value=1, step=1
            )
        )
        df = load_sheet(data, filename, sheet, header_row)
    except Exception as exc:
        st.title("Dashboard Monitoring Progress Kegiatan")
        st.error(f"Gagal membaca file: {exc}")
        return

    df = clean_frame(df)
    if df.empty or len(df.columns) == 0:
        st.title("Dashboard Monitoring Progress Kegiatan")
        st.warning("File tidak berisi data pada sheet/baris header yang dipilih.")
        return

    render_dashboard(df, filename, sheet, header_row)


if __name__ == "__main__":
    main()
