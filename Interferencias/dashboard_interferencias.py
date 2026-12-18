"""Dashboard de Interferencias AT&T (Dash).

Funciona para cualquier usuario que tenga sincronizada la carpeta de OneDrive:
  ~/OneDrive - AT&T Mexico/Interferencias/Tracker/Tracker_Interferencias.xlsx

También acepta el Excel junto al script/exe o la ruta por variable de entorno.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

import dash
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, dash_table, dcc, html
from openpyxl.utils import column_index_from_string

# ==============================================================================
# CONFIGURACIÓN
# ==============================================================================
PUERTO = 8066
NOMBRE_EXCEL = "Tracker_Interferencias.xlsx"
SUBRUTA_ONEDRIVE = Path("OneDrive - AT&T Mexico") / "Interferencias" / "Tracker"
VARIABLE_RUTA_EXCEL = "INTERFERENCIAS_EXCEL"
RUTA_HTML_SALIDA = "Dashboard_Interferencias.html"


def obtener_directorio_base() -> Path:
    """Carpeta del exe (frozen) o del script."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _candidatos_onedrive() -> list[Path]:
    """Posibles raíces de OneDrive (soporta ubicación personalizada)."""
    candidatos: list[Path] = []
    for clave in ("OneDriveCommercial", "OneDrive", "OneDriveConsumer"):
        val = os.environ.get(clave, "").strip()
        if val:
            candidatos.append(Path(val))
    for clave, val in os.environ.items():
        if clave.lower().startswith("onedrive"):
            v = val.strip()
            if v:
                candidatos.append(Path(v))
    candidatos.append(Path.home() / "OneDrive - AT&T Mexico")
    vistos: set[str] = set()
    unicos: list[Path] = []
    for c in candidatos:
        k = str(c).lower()
        if k not in vistos:
            vistos.add(k)
            unicos.append(c)
    return unicos


def resolver_ruta_excel() -> Path:
    """Resuelve la ruta del Excel de forma portable.

    Orden de prioridad:
    1) Variable de entorno INTERFERENCIAS_EXCEL
    2) Tracker_Interferencias.xlsx junto al script/exe
    3) Ruta estándar de OneDrive del usuario actual (auto-detectada)
    """
    env = os.environ.get(VARIABLE_RUTA_EXCEL, "").strip()
    if env:
        return Path(env).expanduser()

    local = obtener_directorio_base() / NOMBRE_EXCEL
    if local.is_file():
        return local

    for raiz in _candidatos_onedrive():
        candidato = raiz / "Interferencias" / "Tracker" / NOMBRE_EXCEL
        if candidato.is_file():
            return candidato

    return Path.home() / SUBRUTA_ONEDRIVE / NOMBRE_EXCEL


RUTA_EXCEL = resolver_ruta_excel()


CATEGORIAS_N = [
    "CRT",
    "Hardware Failure",
    "Jail jammers",
    "RF Hunting",
    "AT&T Legal Department",
    "CARRIER",
    "Intervendor Border",
]

PALETA = [
    "#1f77b4",
    "#ff7f0e",
    "#2ca02c",
    "#d62728",
    "#9467bd",
    "#8c564b",
    "#e377c2",
    "#7f7f7f",
    "#bcbd22",
    "#17becf",
]


def limpiar_nombre_col(col):
  return " ".join(str(col).replace("\n", " ").replace("\r", " ").split()).strip()


def leer_texto_por_letra(df, letra, default=""):
  idx = column_index_from_string(letra) - 1
  if 0 <= idx < len(df.columns):
    s = df.iloc[:, idx].fillna(default).astype(str).str.strip()
    return s.replace(
        {"0": default, "nan": default, "None": default, "": default}
    )
  return pd.Series(default, index=df.index)


def leer_fecha_por_letra(df, letra):
  idx = column_index_from_string(letra) - 1
  if 0 <= idx < len(df.columns):
    col = df.iloc[:, idx]
    if pd.api.types.is_datetime64_any_dtype(col):
      return col.astype("datetime64[ns]")
    return pd.to_datetime(
        col, format="mixed", dayfirst=True, errors="coerce"
    ).astype("datetime64[ns]")
  return pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")


def leer_numero_por_letra(df, letra):
  idx = column_index_from_string(letra) - 1
  if 0 <= idx < len(df.columns):
    return pd.to_numeric(df.iloc[:, idx], errors="coerce")
  return pd.Series(float("nan"), index=df.index)


def buscar_columna(df, candidatos, contiene_all=None, contiene_any=None):
  mapa_norm = {
      limpiar_nombre_col(c).upper().replace("_", " "): c for c in df.columns
  }
  for cand in candidatos:
    clave = limpiar_nombre_col(cand).upper().replace("_", " ")
    if clave in mapa_norm:
      return mapa_norm[clave]
  if contiene_all:
    req = [k.upper() for k in contiene_all]
    for c in df.columns:
      cu = limpiar_nombre_col(c).upper()
      if all(k in cu for k in req):
        return c
  if contiene_any:
    req = [k.upper() for k in contiene_any]
    for c in df.columns:
      cu = limpiar_nombre_col(c).upper()
      if any(k in cu for k in req):
        return c
  return None


def cargar_datos(ruta):
  print(f"Cargando archivo: {ruta}")
  try:
    df = pd.read_excel(ruta, sheet_name="ALL")
  except Exception:
    df = pd.read_excel(ruta)

  df.columns = [limpiar_nombre_col(c) for c in df.columns]

  # Lectura exacta por letra de columna de Excel
  df["_F_INI"] = leer_fecha_por_letra(df, "F")  # Col F: Fecha Inicio
  f_fin_raw = leer_fecha_por_letra(df, "I")  # Col I: Fecha Fin (Conteo)
  df["_ESTATUS_M"] = leer_texto_por_letra(df, "M", "")
  df["_RESP_N"] = leer_texto_por_letra(df, "N", "Sin Responsable")
  df["_SITIOS_P"] = leer_texto_por_letra(df, "P", "")
  df["_REGION_AE"] = leer_texto_por_letra(df, "AE", "")
  df["_STATUS_AN"] = leer_texto_por_letra(df, "AN", "")
  df["_ANTIGUEDAD_AO"] = leer_numero_por_letra(df, "AO")  # Col AO: Antigüedad
  df["_OWNER_AZ"] = leer_texto_por_letra(df, "AZ", "")
  df["_GERENTE_BD"] = leer_texto_por_letra(df, "BD", "")
  df["_ING_RF_BF"] = leer_texto_por_letra(df, "BF", "")

  # Conservar fechas reales de cierre en Col I; tratar como abiertas (NaT)
  # las celdas vacías o con =HOY() (fecha máxima del archivo) no cerradas.
  fecha_corte_excel = (
      f_fin_raw.max()
      if f_fin_raw.notna().any()
      else pd.Timestamp.today().normalize()
  )
  cerrados = {
      "SOLUCIONADO",
      "SOLUCIONADA",
      "CERRADO",
      "CERRADA",
      "DESISTIMIENTO",
  }
  es_cerrado = df["_ESTATUS_M"].str.upper().isin(cerrados)
  es_hoy_o_vacio = f_fin_raw.isna() | (f_fin_raw >= fecha_corte_excel)
  df["_F_FIN"] = f_fin_raw.where(~(es_hoy_o_vacio & ~es_cerrado), pd.NaT)

  # Columnas auxiliares para tabla y mapa
  col_id_att = buscar_columna(
      df,
      [
          "ID INTERFERENCIA AT&T",
          "ID INTERFERENCIA ATT",
          "ID_INTERFERENCIA_ATT",
          "ID INTERFERENCIA",
      ],
      contiene_all=["ID", "INTERFERENCIA"],
  )
  col_folio_crt = buscar_columna(
      df, ["FOLIO CRT", "Folio CRT"], contiene_all=["FOLIO", "CRT"]
  )
  col_incidente = buscar_columna(
      df, ["INCIDENTE", "Incidente"], contiene_all=["INCIDENTE"]
  )
  col_lat = buscar_columna(df, ["LAT", "LATITUD"], contiene_any=["LAT"])
  col_lon = buscar_columna(
      df, ["LONG", "LON", "LONGITUD"], contiene_any=["LONG", "LON"]
  )

  meta = {
      "col_id_att": col_id_att,
      "col_folio_crt": col_folio_crt,
      "col_incidente": col_incidente,
      "col_lat": col_lat,
      "col_lon": col_lon,
  }
  return df, meta


def _mostrar_error_inicio(mensaje: str) -> None:
    print(mensaje)
    if getattr(sys, "frozen", False):
        try:
            input("\nPresiona Enter para cerrar...")
        except EOFError:
            pass


def _df_vacio():
    df = pd.DataFrame()
    df["_F_INI"] = pd.Series(dtype="datetime64[ns]")
    df["_F_FIN"] = pd.Series(dtype="datetime64[ns]")
    for c in ["_ESTATUS_M","_RESP_N","_SITIOS_P","_REGION_AE","_STATUS_AN","_OWNER_AZ","_GERENTE_BD","_ING_RF_BF"]:
        df[c] = pd.Series(dtype="object")
    df["_ANTIGUEDAD_AO"] = pd.Series(dtype="float64")
    meta = {"col_id_att": None, "col_folio_crt": None, "col_incidente": None, "col_lat": None, "col_lon": None}
    return df, meta


def _cargar_inicial():
    if RUTA_EXCEL.is_file():
        return cargar_datos(str(RUTA_EXCEL))
    # Permite importar el módulo sin el Excel (p. ej. análisis de PyInstaller).
    # La ejecución real (__main__) valida y muestra un mensaje claro.
    print(f"[aviso] No se encontró el Excel en: {RUTA_EXCEL}")
    return _df_vacio()


df_base, META = _cargar_inicial()

vig_dic26 = df_base[
    df_base["_F_INI"].notna()
    & df_base["_F_INI"].lt("2027-01-01")
    & (df_base["_F_FIN"].isna() | df_base["_F_FIN"].ge("2027-01-01"))
]
print(f"Filas totales: {len(df_base)} | Activos Dic-26: {len(vig_dic26)}")
print("Desglose Dic-26:", vig_dic26["_RESP_N"].value_counts().to_dict())

fechas_validas = df_base["_F_INI"].dropna()
FECHA_MIN_ALLOWED = (
    fechas_validas.min().date()
    if not fechas_validas.empty
    else pd.Timestamp("2019-01-01").date()
)
FECHA_MAX_ALLOWED = max(
    fechas_validas.max().date()
    if not fechas_validas.empty
    else pd.Timestamp("2026-12-31").date(),
    pd.Timestamp("2027-12-31").date(),
)

FECHA_MIN_DEFAULT = pd.Timestamp("2025-01-01").date()
FECHA_MAX_DEFAULT = pd.Timestamp("2026-12-31").date()
MESES_BASE = pd.date_range(start="2025-01-01", end="2026-12-01", freq="MS")


def obtener_meses_rango(fecha_ini, fecha_fin):
  f0 = (
      pd.Timestamp(fecha_ini).to_period("M").to_timestamp()
      if fecha_ini
      else pd.Timestamp("2025-01-01")
  )
  f1 = (
      pd.Timestamp(fecha_fin).to_period("M").to_timestamp()
      if fecha_fin
      else pd.Timestamp("2026-12-01")
  )
  if fecha_fin and pd.Timestamp(fecha_fin) >= pd.Timestamp("2026-12-01"):
    f1 = max(f1, pd.Timestamp("2026-12-01"))
  if f0 > f1:
    f0, f1 = f1, f0
  rango = pd.date_range(start=f0, end=f1, freq="MS")
  return rango if len(rango) > 0 else MESES_BASE


def formato_etiquetas_mes(meses):
  return [m.strftime("%b-%y") for m in meses]


def fig_vacia(titulo):
  fig = go.Figure()
  fig.update_layout(
      title=titulo,
      xaxis={"visible": False},
      yaxis={"visible": False},
      annotations=[{
          "text": "Sin datos para los filtros seleccionados",
          "xref": "paper",
          "yref": "paper",
          "x": 0.5,
          "y": 0.5,
          "showarrow": False,
          "font": {"size": 14, "color": "#666"},
      }],
      plot_bgcolor="white",
      paper_bgcolor="white",
      margin={"l": 40, "r": 20, "t": 45, "b": 35},
  )
  return fig


# ==============================================================================
# 2. GRÁFICAS CON FÓRMULAS EXACTAS DE EXCEL
# ==============================================================================
def casos_vigentes_excel(df, corte_siguiente):
  sub = df[df["_F_INI"].notna()].copy()
  sub = sub[sub["_F_INI"].lt(corte_siguiente)]
  sub = sub[sub["_F_FIN"].isna() | sub["_F_FIN"].ge(corte_siguiente)]
  return sub


def graf_interference_status(df, meses):
  if df.empty or len(meses) == 0:
    return fig_vacia("Interference Status")

  resp_clean = df["_RESP_N"].astype(str).str.strip()
  otros_cats = sorted([
      c
      for c in resp_clean.unique()
      if c and c not in CATEGORIAS_N and c != "Sin Responsable"
  ])
  orden_cats = CATEGORIAS_N + otros_cats

  filas = []
  for m in meses:
    corte = m + pd.offsets.MonthBegin(1)
    vig = casos_vigentes_excel(df, corte)
    conteos = vig["_RESP_N"].astype(str).str.strip().value_counts().to_dict()
    fila = {c: int(conteos.get(c, 0)) for c in orden_cats}
    fila["_MES"] = m
    filas.append(fila)

  tabla = pd.DataFrame(filas).set_index("_MES")
  cats_activas = [c for c in orden_cats if tabla[c].sum() > 0]
  if not cats_activas:
    return fig_vacia("Interference Status")

  etiquetas = formato_etiquetas_mes(meses)
  totales = tabla[cats_activas].sum(axis=1).astype(int).tolist()

  fig = go.Figure()
  for idx, cat in enumerate(cats_activas):
    y_vals = tabla[cat].astype(int).tolist()
    fig.add_trace(
        go.Bar(
            name=cat,
            x=etiquetas,
            y=y_vals,
            marker_color=PALETA[idx % len(PALETA)],
            text=[v if v >= 8 else "" for v in y_vals],
            textposition="inside",
            insidetextanchor="middle",
            textfont={"color": "white", "size": 10},
        )
    )

  fig.add_trace(
      go.Scatter(
          x=etiquetas,
          y=totales,
          mode="text",
          text=[str(t) if t > 0 else "" for t in totales],
          textposition="top center",
          textfont={"color": "#111", "size": 11, "weight": "bold"},
          showlegend=False,
          hoverinfo="skip",
      )
  )

  fig.update_layout(
      barmode="stack",
      title="Interference Status",
      xaxis={"title": "Month"},
      yaxis={"title": "Cumulative Cases"},
      plot_bgcolor="white",
      paper_bgcolor="white",
      legend={"orientation": "h", "y": -0.22},
      margin={"l": 45, "r": 20, "t": 45, "b": 85},
  )
  return fig


def graf_moving_interference(df, meses):
  if df.empty or len(meses) == 0:
    return fig_vacia("Moving Interference")

  etiquetas = formato_etiquetas_mes(meses)
  nuevos_vals = []

  resp_clean = df["_RESP_N"].astype(str).str.strip()
  otros_cats = sorted([
      c
      for c in resp_clean.unique()
      if c and c not in CATEGORIAS_N and c != "Sin Responsable"
  ])
  orden_cats = CATEGORIAS_N + otros_cats
  resueltos_por_resp = {r: [] for r in orden_cats}

  for m in meses:
    inicio_m = m
    fin_m = m + pd.offsets.MonthBegin(1)

    ini_ok = df[df["_F_INI"].notna()]
    ini_ok = ini_ok[ini_ok["_F_INI"].ge(inicio_m)]
    ini_ok = ini_ok[ini_ok["_F_INI"].lt(fin_m)]
    nuevos_vals.append(int(len(ini_ok)))

    cerrados_mes = df[df["_F_FIN"].notna()]
    cerrados_mes = cerrados_mes[cerrados_mes["_F_FIN"].ge(inicio_m)]
    cerrados_mes = cerrados_mes[cerrados_mes["_F_FIN"].lt(fin_m)]
    cont_c = (
        cerrados_mes["_RESP_N"].astype(str).str.strip().value_counts().to_dict()
    )
    for r in orden_cats:
      resueltos_por_resp[r].append(-int(cont_c.get(r, 0)))

  fig = go.Figure()
  fig.add_trace(
      go.Bar(
          name="News",
          x=etiquetas,
          y=nuevos_vals,
          marker_color="#1f77b4",
          text=[v if v > 0 else "" for v in nuevos_vals],
          textposition="outside",
          textfont={"size": 10},
      )
  )

  for idx, r in enumerate(orden_cats):
    y_neg = resueltos_por_resp[r]
    if any(v < 0 for v in y_neg):
      fig.add_trace(
          go.Bar(
              name=f"Solved - {r}",
              x=etiquetas,
              y=y_neg,
              marker_color=PALETA[(idx + 1) % len(PALETA)],
              text=[abs(v) if abs(v) >= 4 else "" for v in y_neg],
              textposition="inside",
              insidetextanchor="middle",
              textfont={"color": "white", "size": 9},
          )
      )

  fig.update_layout(
      barmode="relative",
      title="Moving Interference",
      xaxis={"title": "Month"},
      yaxis={
          "title": "Cases (News + / Solved -)",
          "zeroline": True,
          "zerolinecolor": "#444",
      },
      plot_bgcolor="white",
      paper_bgcolor="white",
      legend={"orientation": "h", "y": -0.25},
      margin={"l": 45, "r": 20, "t": 45, "b": 90},
  )
  return fig


def graf_interference_age(df):
  if df.empty or df["_F_INI"].isna().all():
    return fig_vacia("Interference Age")

  corte_actual = pd.Timestamp.today().to_period(
      "M"
  ).to_timestamp() + pd.offsets.MonthBegin(1)
  activos = casos_vigentes_excel(df, corte_actual)

  if activos.empty:
    return fig_vacia("Interference Age")

  hoy = pd.Timestamp.today().normalize()
  dias = activos["_ANTIGUEDAD_AO"].fillna((hoy - activos["_F_INI"]).dt.days)

  bins = [-1e9, 5, 15, 30, 60, 90, 120, 240, 365, 1e9]
  labels = [
      "<=5",
      ">5<=15",
      ">15<=30",
      ">30<=60",
      ">60<=90",
      ">90<=120",
      ">120<=240",
      ">240<=365",
      ">365",
  ]
  activos = activos.copy()
  activos["RANGO_EDAD"] = pd.cut(dias, bins=bins, labels=labels, right=True)
  activos["_RESP_CLEAN"] = activos["_RESP_N"].astype(str).str.strip()

  otros_cats = sorted([
      c
      for c in activos["_RESP_CLEAN"].unique()
      if c and c not in CATEGORIAS_N and c != "Sin Responsable"
  ])
  orden_cats = CATEGORIAS_N + otros_cats

  piv = (
      activos.groupby(["RANGO_EDAD", "_RESP_CLEAN"], observed=False)
      .size()
      .unstack(fill_value=0)
      .reindex(index=labels, columns=orden_cats, fill_value=0)
  )

  cats_activas = [c for c in orden_cats if piv[c].sum() > 0]
  if not cats_activas:
    return fig_vacia("Interference Age")

  totales = piv[cats_activas].sum(axis=1).astype(int).tolist()

  fig = go.Figure()
  for idx, cat in enumerate(cats_activas):
    y_vals = piv[cat].astype(int).tolist()
    fig.add_trace(
        go.Bar(
            name=cat,
            x=labels,
            y=y_vals,
            marker_color=PALETA[idx % len(PALETA)],
            text=[v if v > 0 else "" for v in y_vals],
            textposition="inside",
            insidetextanchor="middle",
            textfont={"color": "white", "size": 10},
        )
    )

  fig.add_trace(
      go.Scatter(
          x=labels,
          y=totales,
          mode="text",
          text=[str(t) if t > 0 else "" for t in totales],
          textposition="top center",
          textfont={"color": "#111", "size": 11, "weight": "bold"},
          showlegend=False,
          hoverinfo="skip",
      )
  )

  fig.update_layout(
      barmode="stack",
      title="Interference Age (Activas por Responsable Col N)",
      xaxis={"title": "Días (Col AO)"},
      yaxis={"title": "Active Cases"},
      plot_bgcolor="white",
      paper_bgcolor="white",
      legend={"orientation": "h", "y": -0.22},
      margin={"l": 45, "r": 20, "t": 45, "b": 85},
  )
  return fig


def graf_crt_y_jail_jammers(df, meses):
  """Solo casos activos al corte (eje positivo) para CRT y Jail jammers."""
  if df.empty or len(meses) == 0:
    return fig_vacia("CRT and Jail Jammers")

  etiquetas = formato_etiquetas_mes(meses)
  proc_crt, proc_jj = [], []

  for m in meses:
    fin_m = m + pd.offsets.MonthBegin(1)
    vig = casos_vigentes_excel(df, fin_m)
    resp_vig = vig["_RESP_N"].astype(str).str.strip().str.upper()
    proc_crt.append(int((resp_vig == "CRT").sum()))
    proc_jj.append(int(resp_vig.isin({"JAIL JAMMERS", "JAIL JAMMER"}).sum()))

  if sum(proc_crt) + sum(proc_jj) == 0:
    return fig_vacia("CRT and Jail Jammers")

  totales = [c + j for c, j in zip(proc_crt, proc_jj)]

  fig = go.Figure()
  fig.add_trace(
      go.Bar(
          name="CRT",
          x=etiquetas,
          y=proc_crt,
          marker_color="#ff7f0e",
          text=[v if v > 0 else "" for v in proc_crt],
          textposition="inside",
          insidetextanchor="middle",
          textfont={"color": "white", "size": 10},
      )
  )
  fig.add_trace(
      go.Bar(
          name="Jail jammers",
          x=etiquetas,
          y=proc_jj,
          marker_color="#2ca02c",
          text=[v if v > 0 else "" for v in proc_jj],
          textposition="inside",
          insidetextanchor="middle",
          textfont={"color": "white", "size": 10},
      )
  )
  fig.add_trace(
      go.Scatter(
          x=etiquetas,
          y=totales,
          mode="text",
          text=[str(t) if t > 0 else "" for t in totales],
          textposition="top center",
          textfont={"color": "#111", "size": 11, "weight": "bold"},
          showlegend=False,
          hoverinfo="skip",
      )
  )

  fig.update_layout(
      barmode="stack",
      title="CRT and Jail Jammers",
      xaxis={"title": "Monthly"},
      yaxis={"title": "Active / Open Cases at Cutoff"},
      plot_bgcolor="white",
      paper_bgcolor="white",
      legend={"orientation": "h", "y": -0.22},
      margin={"l": 45, "r": 20, "t": 45, "b": 85},
  )
  return fig


def graf_geographic_location(df):
  col_lat = META["col_lat"]
  col_lon = META["col_lon"]
  if (
      not col_lat
      or not col_lon
      or col_lat not in df.columns
      or col_lon not in df.columns
  ):
    return fig_vacia("Geographic Location")

  geo = df.copy()
  geo["_LAT"] = pd.to_numeric(geo[col_lat], errors="coerce")
  geo["_LON"] = pd.to_numeric(geo[col_lon], errors="coerce")
  geo = geo.dropna(subset=["_LAT", "_LON"])
  if geo.empty:
    return fig_vacia("Geographic Location")

  fig = go.Figure(
      go.Scattermap(
          lat=geo["_LAT"],
          lon=geo["_LON"],
          mode="markers",
          marker={"size": 8, "color": "#1f77b4"},
          text=geo["_RESP_N"] + " | " + geo["_ESTATUS_M"],
      )
  )
  fig.update_layout(
      title="Geographic Location",
      map={
          "style": "open-street-map",
          "center": {
              "lat": float(geo["_LAT"].mean()),
              "lon": float(geo["_LON"].mean()),
          },
          "zoom": 4.5,
      },
      margin={"l": 10, "r": 10, "t": 45, "b": 10},
  )
  return fig


# ==============================================================================
# 3. OPCIONES DE LOS 9 FILTROS Y LAYOUT
# ==============================================================================
def opciones_dropdown(serie):
  vals = sorted({
      str(v).strip()
      for v in serie.dropna()
      if str(v).strip()
      and str(v).strip() not in {"0", "nan", "None", "Sin Responsable"}
  })
  return [{"label": "Todos", "value": "TODOS"}] + [
      {"label": v, "value": v} for v in vals
  ]


OPTS_ESTATUS_M = opciones_dropdown(df_base["_ESTATUS_M"])
OPTS_RESP_N = opciones_dropdown(df_base["_RESP_N"])
OPTS_SITIOS_P = opciones_dropdown(df_base["_SITIOS_P"])
OPTS_REGION_AE = opciones_dropdown(df_base["_REGION_AE"])
OPTS_OWNER_AZ = opciones_dropdown(df_base["_OWNER_AZ"])
OPTS_GERENTE_BD = opciones_dropdown(df_base["_GERENTE_BD"])
OPTS_ING_RF_BF = opciones_dropdown(df_base["_ING_RF_BF"])
OPTS_STATUS_AN = opciones_dropdown(df_base["_STATUS_AN"])

COLUMNAS_TABLA = [
    {"name": "ID INTERFERENCIA AT&T", "id": "ID INTERFERENCIA ATT"},
    {"name": "Folio CRT", "id": "Folio CRT"},
    {"name": "Incidente", "id": "Incidente"},
    {"name": "Estatus (Col M)", "id": "Estatus"},
    {"name": "Responsable Actual (Col N)", "id": "Responsable Actual"},
    {"name": "Sitios Afectados (Col P)", "id": "Sitios Afectados"},
    {"name": "Región PCS (Col AE)", "id": "Region PCS"},
    {"name": "Owner Triage (Col AZ)", "id": "Owner Triage"},
    {"name": "Gerente (Col BD)", "id": "Gerente"},
    {"name": "Ingeniero RF (Col BF)", "id": "Ingeniero RF"},
    {"name": "Status (Col AN)", "id": "Status"},
]

app = dash.Dash(__name__, suppress_callback_exceptions=True)
app.title = "Interference Dashboard"

app.layout = html.Div(
    style={
        "fontFamily": "Segoe UI, Arial, sans-serif",
        "backgroundColor": "#f4f6f9",
        "padding": "16px",
    },
    children=[
        html.H2(
            "Interference Dashboard",
            style={"marginBottom": "12px", "color": "#1b263b"},
        ),
        html.Div(
            style={
                "display": "grid",
                "gridTemplateColumns": "1.4fr 1fr 1fr 1fr 1fr",
                "gap": "10px",
                "backgroundColor": "white",
                "padding": "12px 12px 6px 12px",
                "borderRadius": "8px 8px 0 0",
                "boxShadow": "0 1px 3px rgba(0,0,0,0.08)",
            },
            children=[
                html.Div([
                    html.Label(
                        "Fecha Inicio (Col F)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.DatePickerRange(
                        id="f-fecha",
                        min_date_allowed=FECHA_MIN_ALLOWED,
                        max_date_allowed=FECHA_MAX_ALLOWED,
                        start_date=FECHA_MIN_DEFAULT,
                        end_date=FECHA_MAX_DEFAULT,
                        display_format="DD/MM/YYYY",
                        style={"width": "100%"},
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Estatus (Col M)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-estatus-m",
                        options=OPTS_ESTATUS_M,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Responsable Actual (Col N)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-resp-n",
                        options=OPTS_RESP_N,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Sitios Afectados (Col P)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-sitios-p",
                        options=OPTS_SITIOS_P,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Región PCS (Col AE)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-region-ae",
                        options=OPTS_REGION_AE,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
            ],
        ),
        html.Div(
            style={
                "display": "grid",
                "gridTemplateColumns": "repeat(4, 1fr)",
                "gap": "10px",
                "backgroundColor": "white",
                "padding": "6px 12px 12px 12px",
                "borderRadius": "0 0 8px 8px",
                "marginBottom": "14px",
                "boxShadow": "0 1px 3px rgba(0,0,0,0.08)",
            },
            children=[
                html.Div([
                    html.Label(
                        "Owner Triage (Col AZ)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-owner-az",
                        options=OPTS_OWNER_AZ,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Gerente (Col BD)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-gerente-bd",
                        options=OPTS_GERENTE_BD,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Ingeniero RF (Col BF)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-ing-rf-bf",
                        options=OPTS_ING_RF_BF,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
                html.Div([
                    html.Label(
                        "Status (Col AN)",
                        style={"fontWeight": "600", "fontSize": "12px"},
                    ),
                    dcc.Dropdown(
                        id="f-status-an",
                        options=OPTS_STATUS_AN,
                        value="TODOS",
                        clearable=False,
                    ),
                ]),
            ],
        ),
        html.Div(
            style={
                "display": "grid",
                "gridTemplateColumns": "1fr 1fr",
                "gap": "14px",
                "marginBottom": "14px",
            },
            children=[dcc.Graph(id="g-status"), dcc.Graph(id="g-moving")],
        ),
        html.Div(
            style={
                "display": "grid",
                "gridTemplateColumns": "1fr 1fr",
                "gap": "14px",
                "marginBottom": "14px",
            },
            children=[dcc.Graph(id="g-age"), dcc.Graph(id="g-crt-jj")],
        ),
        html.Div(
            style={"marginBottom": "14px"}, children=[dcc.Graph(id="g-geo")]
        ),
        html.Div(
            style={
                "backgroundColor": "white",
                "padding": "12px",
                "borderRadius": "8px",
                "boxShadow": "0 1px 3px rgba(0,0,0,0.08)",
            },
            children=[
                html.H4("Tabla General de Casos", style={"marginTop": 0}),
                dash_table.DataTable(
                    id="tabla-casos",
                    columns=COLUMNAS_TABLA,
                    data=[],
                    filter_action="native",
                    sort_action="native",
                    page_size=15,
                    style_table={"overflowX": "auto"},
                    style_cell={
                        "textAlign": "left",
                        "fontSize": "12px",
                        "padding": "6px 8px",
                        "whiteSpace": "normal",
                        "height": "auto",
                    },
                    style_header={
                        "backgroundColor": "#1b263b",
                        "color": "white",
                        "fontWeight": "bold",
                    },
                ),
            ],
        ),
    ],
)


@app.callback(
    [
        Output("g-status", "figure"),
        Output("g-moving", "figure"),
        Output("g-age", "figure"),
        Output("g-crt-jj", "figure"),
        Output("g-geo", "figure"),
        Output("tabla-casos", "data"),
    ],
    [
        Input("f-fecha", "start_date"),
        Input("f-fecha", "end_date"),
        Input("f-estatus-m", "value"),
        Input("f-resp-n", "value"),
        Input("f-sitios-p", "value"),
        Input("f-region-ae", "value"),
        Input("f-owner-az", "value"),
        Input("f-gerente-bd", "value"),
        Input("f-ing-rf-bf", "value"),
        Input("f-status-an", "value"),
    ],
)
def actualizar_dashboard(
    start_date,
    end_date,
    estatus_m,
    resp_n,
    sitios_p,
    region_ae,
    owner_az,
    gerente_bd,
    ing_rf_bf,
    status_an,
):
  try:
    dff = df_base.copy()

    if start_date and end_date:
      f_ini_dt = pd.Timestamp(start_date)
      f_fin_dt = (
          pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
      )
      mask_fecha = [
          True
          if pd.isna(fi)
          else (fi <= f_fin_dt and (pd.isna(ff) or ff >= f_ini_dt))
          for fi, ff in zip(dff["_F_INI"].tolist(), dff["_F_FIN"].tolist())
      ]
      dff = dff[mask_fecha]

    if estatus_m and estatus_m != "TODOS":
      dff = dff[dff["_ESTATUS_M"] == estatus_m]
    if resp_n and resp_n != "TODOS":
      dff = dff[dff["_RESP_N"] == resp_n]
    if sitios_p and sitios_p != "TODOS":
      dff = dff[dff["_SITIOS_P"] == sitios_p]
    if region_ae and region_ae != "TODOS":
      dff = dff[dff["_REGION_AE"] == region_ae]
    if owner_az and owner_az != "TODOS":
      dff = dff[dff["_OWNER_AZ"] == owner_az]
    if gerente_bd and gerente_bd != "TODOS":
      dff = dff[dff["_GERENTE_BD"] == gerente_bd]
    if ing_rf_bf and ing_rf_bf != "TODOS":
      dff = dff[dff["_ING_RF_BF"] == ing_rf_bf]
    if status_an and status_an != "TODOS":
      dff = dff[dff["_STATUS_AN"] == status_an]

    meses = obtener_meses_rango(start_date, end_date)

    fig_st = graf_interference_status(dff, meses)
    fig_mv = graf_moving_interference(dff, meses)
    fig_ag = graf_interference_age(dff)
    fig_cj = graf_crt_y_jail_jammers(dff, meses)
    fig_ge = graf_geographic_location(dff)

    c_id = META["col_id_att"]
    c_crt = META["col_folio_crt"]
    c_inc = META["col_incidente"]

    df_tabla = pd.DataFrame({
        "ID INTERFERENCIA ATT": (
            dff[c_id].fillna("").astype(str).str.strip()
            if c_id and c_id in dff.columns
            else ""
        ),
        "Folio CRT": (
            dff[c_crt].fillna("").astype(str).str.strip()
            if c_crt and c_crt in dff.columns
            else ""
        ),
        "Incidente": (
            dff[c_inc].fillna("").astype(str).str.strip()
            if c_inc and c_inc in dff.columns
            else ""
        ),
        "Estatus": dff["_ESTATUS_M"],
        "Responsable Actual": dff["_RESP_N"],
        "Sitios Afectados": dff["_SITIOS_P"],
        "Region PCS": dff["_REGION_AE"],
        "Owner Triage": dff["_OWNER_AZ"],
        "Gerente": dff["_GERENTE_BD"],
        "Ingeniero RF": dff["_ING_RF_BF"],
        "Status": dff["_STATUS_AN"],
    })

    return (
        fig_st,
        fig_mv,
        fig_ag,
        fig_cj,
        fig_ge,
        df_tabla.to_dict("records"),
    )
  except Exception:
    print("Error en callback actualizar_dashboard:")
    traceback.print_exc()
    return (
        fig_vacia("Interference Status"),
        fig_vacia("Moving Interference"),
        fig_vacia("Interference Age"),
        fig_vacia("CRT and Jail Jammers"),
        fig_vacia("Geographic Location"),
        [],
    )

def _resolver_ruta_html() -> Path:
    """Guarda el HTML junto al Excel (OneDrive) o junto al exe como fallback."""
    carpeta_excel = RUTA_EXCEL.parent
    if carpeta_excel.is_dir():
        return carpeta_excel / RUTA_HTML_SALIDA
    return obtener_directorio_base() / RUTA_HTML_SALIDA


def exportar_html_onedrive():
    ruta_html = _resolver_ruta_html()
    try:
        res = actualizar_dashboard(
            FECHA_MIN_DEFAULT.isoformat(),
            FECHA_MAX_DEFAULT.isoformat(),
            "TODOS", "TODOS", "TODOS", "TODOS", "TODOS", "TODOS", "TODOS", "TODOS",
        )
        figuras = [item for item in res if isinstance(item, go.Figure)]
        ruta_html.parent.mkdir(parents=True, exist_ok=True)
        with open(ruta_html, "w", encoding="utf-8") as f:
            f.write("<html><head><meta charset='utf-8'>")
            f.write("<title>Dashboard Interferencias AT&T</title>")
            f.write(
                "<style>body{font-family:Arial,sans-serif;background:#f5f7fa;padding:20px;}"
                "h1{color:#0057b8;}.grafica{background:white;padding:15px;margin-bottom:25px;"
                "border-radius:8px;box-shadow:0 2px 6px rgba(0,0,0,.1);}</style></head><body>"
            )
            f.write("<h1>Dashboard de Interferencias AT&amp;T</h1>")
            f.write(f"<p>Actualizado: {pd.Timestamp.now().strftime('%d/%m/%Y %H:%M')}</p>")
            for i, fig in enumerate(figuras):
                f.write("<div class='grafica'>")
                f.write(fig.to_html(full_html=False, include_plotlyjs=("cdn" if i == 0 else False)))
                f.write("</div>")
            f.write("</body></html>")
        print(f"HTML exportado: {ruta_html}")
    except Exception:
        print("No se pudo exportar el HTML (el dashboard web sigue funcionando):")
        traceback.print_exc()


if __name__ == "__main__":
    print(f"Datos cargados desde: {RUTA_EXCEL}")
    url = f"http://127.0.0.1:{PUERTO}/"
    exportar_html_onedrive()
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"Abriendo en navegador: {url}")
    print("Presiona Ctrl+C para detener.")
    try:
        run = getattr(app, "run", None) or app.run_server
        run(host="127.0.0.1", port=PUERTO, debug=False)
    except OSError as error:
        _mostrar_error_inicio(
            f"No se pudo iniciar el servidor en el puerto {PUERTO}.\n"
            f"Puede que otro programa ya lo esté usando.\n\nDetalle: {error}"
        )
        sys.exit(1)
