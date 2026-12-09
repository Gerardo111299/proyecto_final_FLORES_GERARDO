import os
import pandas as pd
from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

proj_dir = r"C:\Users\ASUS\.gemini\antigravity\scratch\proyecto_simulacion_mod600"
resumen = pd.read_csv(os.path.join(proj_dir, "resultados_resumen.csv"))

doc = Document()

# Márgenes compactos para asegurar <= 4 páginas bien distribuidas
for sec in doc.sections:
    sec.top_margin = Cm(1.6)
    sec.bottom_margin = Cm(1.6)
    sec.left_margin = Cm(1.8)
    sec.right_margin = Cm(1.8)

style = doc.styles['Normal']
style.font.name = 'Calibri'
style.font.size = Pt(10)
style.paragraph_format.space_after = Pt(4)
style.paragraph_format.line_spacing = 1.12

NAVY = RGBColor(0x1B, 0x36, 0x5D)
ACCENT = RGBColor(0x0D, 0x6E, 0xFD)
DARK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x55, 0x55, 0x55)

def add_heading_styled(text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8 if level == 1 else 5)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.bold = True
    run.font.name = 'Calibri'
    run.font.size = Pt(13 if level == 1 else 11)
    run.font.color.rgb = NAVY if level == 1 else ACCENT
    return p

def set_cell_bg(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_color)
    tcPr.append(shd)

def format_table(table, col_widths=None):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    for i, row in enumerate(table.rows):
        for j, cell in enumerate(row.cells):
            if col_widths and j < len(col_widths):
                cell.width = Inches(col_widths[j])
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
                for r in p.runs:
                    r.font.size = Pt(8.5)
                    r.font.name = 'Calibri'
                    if i == 0:
                        r.bold = True
                        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            if i == 0:
                set_cell_bg(cell, '1B365D')
            elif i % 2 == 1:
                set_cell_bg(cell, 'F4F7FA')

# ============================================================
# PÁGINA 1: PORTADA + RESUMEN EJECUTIVO
# ============================================================
p_uni = doc.add_paragraph()
p_uni.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_uni.paragraph_format.space_before = Pt(18)
r1 = p_uni.add_run("UNIVERSIDAD BOLIVIANA DE INFORMÁTICA\nSUB SEDE LA PAZ — CARRERA DE INGENIERÍA DE SISTEMAS\n")
r1.bold = True
r1.font.size = Pt(12)
r1.font.color.rgb = NAVY

p_mat = doc.add_paragraph()
p_mat.alignment = WD_ALIGN_PARAGRAPH.CENTER
r2 = p_mat.add_run("MATERIA: SIMULACIÓN (MOD600)\nPROYECTO INDIVIDUAL FINAL — ETAPA 3")
r2.bold = True
r2.font.size = Pt(11)
r2.font.color.rgb = MUTED

p_tit = doc.add_paragraph()
p_tit.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_tit.paragraph_format.space_before = Pt(22)
p_tit.paragraph_format.space_after = Pt(18)
rt = p_tit.add_run("PROYECTO 9: SIMULACIÓN DEL SERVIDOR DE EMAIL TRANSACCIONAL (NotifyBolivia) BAJO ESTRÉS")
rt.bold = True
rt.font.size = Pt(16)
rt.font.color.rgb = NAVY

meta_table = doc.add_table(rows=5, cols=2)
meta_rows = [
    ("Estudiante:", "FLORES CHOQUE LUIS GERARDO"),
    ("Docente:", "MSc. Lic. Andrés Grover Albino Chambi"),
    ("Empresa / Caso:", "NotifyBolivia — Servidor SMTP transaccional en hora pico"),
    ("Dataset Auditado:", "P09_FLORES_CHOQUE_LUIS.csv (1,000 registros históricos)"),
    ("Fecha de Entrega:", "Diciembre de 2026"),
]
for idx, (k, v) in enumerate(meta_rows):
    c0, c1 = meta_table.rows[idx].cells[0], meta_table.rows[idx].cells[1]
    c0.paragraphs[0].add_run(k).bold = True
    c1.paragraphs[0].add_run(v)
    set_cell_bg(c0, 'EBF1F8')
    set_cell_bg(c1, 'FFFFFF')
meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
meta_table.style = 'Table Grid'

doc.add_paragraph().paragraph_format.space_before = Pt(10)

add_heading_styled("1. Resumen Ejecutivo", level=1)
row_a = resumen.loc[resumen["Escenario"].str.startswith("A:")].iloc[0]
row_b = resumen.loc[resumen["Escenario"].str.startswith("B:")].iloc[0]
row_c = resumen.loc[resumen["Escenario"].str.startswith("C:")].iloc[0]

resumen_txt = (
    f"La empresa NotifyBolivia enfrenta pérdidas críticas de correos de confirmación durante eventos de alto tráfico "
    f"(200 correos/minuto) debido al rate limiting (8 %) aplicado por servidores de destino como Gmail y Outlook. "
    f"Mediante un modelo de simulación de eventos discretos en SimPy estadísticamente validado (prueba K-S y Chi-Cuadrado "
    f"sobre logs reales, análisis de estado transitorio por método de Welch y corrida de confirmación independiente con "
    f"intervalos de confianza al 95 % y error relativo ≤ 5 %), se evaluaron tres alternativas: (A) mantener la cola de 500 "
    f"sin reintentos, (B) implementar una cola de reintentos con backoff exponencial (1 s, 2 s, 4 s) y (C) ampliar la cola a 1,000.\n"
    f"Los resultados demuestran que ampliar la cola a 1,000 mensajes (C) es ineficaz: tanto A ({row_a['Pérdida media (%)']:.3f} %) "
    f"como C ({row_c['Pérdida media (%)']:.3f} %) fracasan porque el cuello de botella no es la capacidad de cola sino la falta de reintentos. "
    f"El Escenario B reduce la pérdida media a {row_b['Pérdida media (%)']:.5f} % (IC95: [{row_b['IC95 inf (%)']:.5f} %, "
    f"{row_b['IC95 sup (%)']:.5f} %]), cumpliendo ampliamente la meta < 0.1 % con 99.999998 % de latencias bajo 30 s. "
    f"Se recomienda APROBAR el Escenario B."
)
doc.add_paragraph(resumen_txt)

doc.add_page_break()

# ============================================================
# PÁGINA 2: METODOLOGÍA
# ============================================================
add_heading_styled("2. Metodología Estadística y Modelo de Simulación", level=1)

add_heading_styled("2.1 Ingesta, Depuración (Quality Gate) y Ajuste de Distribuciones", level=2)
doc.add_paragraph(
    "Se procesaron 1,000 registros del archivo P09_FLORES_CHOQUE_LUIS.csv. Al inspeccionar los datos crudos se "
    "detectaron 30 registros anómalos (3.0 %): 15 con valores -1.0 (errores de reloj/concurrencia) y 15 con tiempos de "
    "servicio de 9,999 ms asociados al código HTTP 504 (timeout). Aplicando el Quality Gate del laboratorio "
    "(0 < inter_arrival <= 100 s y 0 < service_time_ms <= 5,000 ms) se retuvieron n = 970 registros válidos "
    "(media entre llegadas = 3.2601 s, desv. est. = 3.2214 s; media de servicio = 2.5722 ms, desv. est. = 2.5439 ms)."
)

t_fit = doc.add_table(rows=5, cols=5)
fit_headers = ["Distribución", "Estadístico D (K-S)", "p-value K-S", "χ² (10 deciles)", "Veredicto (α = 0.05)"]
for j, h in enumerate(fit_headers):
    t_fit.rows[0].cells[j].text = h
fit_data = [
    ("Exponencial (λ = 0.3067/s)", "0.0237", "0.6358", "9.4845 (p = 0.3031)", "SE ACEPTA (Óptima)"),
    ("Weibull libre (k = 1.026)", "0.0145", "0.9849", "Equivale a Exp. (k≈1)", "Confirma Exponencial"),
    ("Weibull (k = 2.0, Lab)", "0.1621", "9.78e-23", "—", "SE RECHAZA"),
    ("Normal / Uniforme / Log-N", "0.0767 – 0.6397", "< 2.1e-5", "—", "SE RECHAZA"),
]
for i, fila in enumerate(fit_data, start=1):
    for j, val in enumerate(fila):
        t_fit.rows[i].cells[j].text = val
format_table(t_fit, [1.8, 1.1, 1.0, 1.4, 1.4])

doc.add_paragraph(
    "Adicionalmente, se verificó que el tiempo de servicio histórico también sigue una distribución Exponencial "
    "(D = 0.0251, p_KS = 0.5646; χ² = 11.2990, p = 0.1853) y se validó un Generador Congruencial Lineal (Hull-Dobell: "
    "M=65536, A=25173, C=13849) con Transformada Inversa X = -ln(U)/λ (K-S 2 muestras vs CSV: p = 0.3817)."
)

add_heading_styled("2.2 Modelo SimPy, Estado Transitorio (Warm-up) y Diseño de Réplicas", level=2)
doc.add_paragraph(
    "• Puente histórico a estrés: El CSV valida la familia Exponencial; para evaluar el evento pico de Black Friday "
    "(Flores-Luis.md), el modelo SimPy parametriza llegadas Exponenciales a 200 correos/min (λ = 3.3333 msg/s, media 0.30 s), "
    "2 servidores SMTP paralelos (simpy.Resource, media de servicio = 0.40 s, utilización ρ = 66.7 %), rate limiting Bernoulli "
    "(p = 0.08) y, en el Escenario B, un recurso adicional (simpy.Container, capacidad 500) para reintentos con backoff "
    "exponencial (1 s, 2 s y 4 s; máx. 3 reintentos). Se verificó reproducibilidad bit a bit fijando SEMILLA_GLOBAL = 9009.\n"
    "• Warm-up (Método de Welch): Al iniciar vacío en t = 0, los primeros correos subestiman la latencia. Promediando "
    "20 réplicas independientes, la serie se estabiliza antes de n = 2,000. Cada réplica simula 103,000 correos, descartando "
    "2,000 iniciales (warm-up) y 1,000 finales (cool-down) para observar 100,000 correos puros en estado estacionario.\n"
    "• Piloto y N óptimo: Con un piloto de n0 = 30 réplicas y la fórmula t de Student para error relativo ≤ 5 % (95 % confianza), "
    "A y C requirieron N_opt = 1 (se ejecutaron N = 50 réplicas cada uno) y B requirió N_opt = 447 (al ser pérdida ≈ 0.004 % un "
    "evento raro); se ejecutaron N = 515 réplicas independientes en B con semillas no traslapadas (51.5 millones de correos)."
)

# Gráfico 1 y 2 en página 2
p_g12 = doc.add_paragraph()
p_g12.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_g12.add_run().add_picture(os.path.join(proj_dir, "grafico_1_ajuste_ks_chi2.png"), width=Inches(6.6))
p_cap1 = doc.add_paragraph("Figura 1: Validación estadística de datos históricos (ajuste Exponencial K-S y Chi-Cuadrado por deciles).")
p_cap1.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_cap1.runs[0].font.size = Pt(8.5)
p_cap1.runs[0].italic = True

doc.add_page_break()

# ============================================================
# PÁGINA 3: RESULTADOS Y GRÁFICOS PRINCIPALES
# ============================================================
add_heading_styled("3. Resultados de la Simulación (Estado Estacionario)", level=1)

p_g2 = doc.add_paragraph()
p_g2.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_g2.add_run().add_picture(os.path.join(proj_dir, "grafico_2_warmup_welch.png"), width=Inches(6.3))
p_cap2 = doc.add_paragraph("Figura 2: Identificación del período transitorio mediante el Método de Welch (20 réplicas, corte en n = 2,000).")
p_cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_cap2.runs[0].font.size = Pt(8.5)
p_cap2.runs[0].italic = True

add_heading_styled("3.1 Tabla Comparativa con Intervalos de Confianza al 95 %", level=2)
t_res = doc.add_table(rows=4, cols=8)
res_headers = [
    "Escenario", "N", "Pérdida (%)", "IC 95 % Pérdida",
    "Err. Rel.", "Espera Media (s)", "P99 (s)", "Máx SMTP / Total (s)"
]
for j, h in enumerate(res_headers):
    t_res.rows[0].cells[j].text = h

for i, row in enumerate([row_a, row_b, row_c], start=1):
    t_res.rows[i].cells[0].text = str(row["Escenario"])
    t_res.rows[i].cells[1].text = f"{int(row['Réplicas (N)'])}"
    t_res.rows[i].cells[2].text = f"{row['Pérdida media (%)']:.5f}%"
    t_res.rows[i].cells[3].text = f"[{row['IC95 inf (%)']:.5f}, {row['IC95 sup (%)']:.5f}]"
    t_res.rows[i].cells[4].text = f"{row['Error rel. pérdida (%)']:.2f}% ({row['Cumple 5%']})"
    t_res.rows[i].cells[5].text = f"{row['Espera media (s)']:.4f}"
    t_res.rows[i].cells[6].text = f"{row['P99 espera (s)']:.2f}"
    t_res.rows[i].cells[7].text = f"{row['Máx SMTP obs (s)']:.2f} / {row['Máx Total obs (s)']:.2f}"
format_table(t_res, [1.35, 0.4, 0.75, 1.3, 0.85, 0.75, 0.5, 0.9])

p_g3 = doc.add_paragraph()
p_g3.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_g3.paragraph_format.space_before = Pt(6)
p_g3.add_run().add_picture(os.path.join(proj_dir, "grafico_3_boxplot_replicas.png"), width=Inches(6.5))
p_cap3 = doc.add_paragraph("Figura 3: Comparación de tasas de pérdida por réplica (A, B, C) y detalle del Escenario B vs límite 0.1 %.")
p_cap3.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_cap3.runs[0].font.size = Pt(8.5)
p_cap3.runs[0].italic = True

doc.add_page_break()

# ============================================================
# PÁGINA 4: LATENCIAS + RECOMENDACIÓN FINAL
# ============================================================
p_g4 = doc.add_paragraph()
p_g4.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_g4.add_run().add_picture(os.path.join(proj_dir, "grafico_4_ic_y_latencias.png"), width=Inches(6.5))
p_cap4 = doc.add_paragraph("Figura 4: Pérdida media con IC 95 % (izquierda) y latencias media, P99 y máxima SMTP frente al límite de 30 s (derecha).")
p_cap4.alignment = WD_ALIGN_PARAGRAPH.CENTER
p_cap4.runs[0].font.size = Pt(8.5)
p_cap4.runs[0].italic = True

add_heading_styled("4. Recomendación Final a Gerencia", level=1)
doc.add_paragraph(
    "VEREDICTO: APROBAR LA OPCIÓN (B) — IMPLEMENTAR COLA DE REINTENTOS CON BACKOFF EXPONENCIAL.",
).runs[0].bold = True

doc.add_paragraph(
    f"1. Por qué se RECHAZAN (A) y (C): Mantener la cola de 500 sin reintentos ({row_a['Pérdida media (%)']:.3f} % de pérdida) "
    f"o duplicarla a 1,000 sin reintentos ({row_c['Pérdida media (%)']:.3f} % de pérdida) produce resultados prácticamente idénticos "
    f"y viola por un factor de 80× el objetivo (< 0.1 %). Al operar con 2 servidores SMTP (ρ = 66.7 %), la cola nunca supera los "
    f"500 lugares: el 100 % de las pérdidas en A y C se debe al rechazo directo por rate limiting (8 %) sin mecanismo de recuperación.\n"
    f"2. Por qué se APRUEBA (B): La cola de reintentos con backoff exponencial (1 s, 2 s, 4 s) reduce la tasa de pérdida media a "
    f"{row_b['Pérdida media (%)']:.5f} % (IC95: [{row_b['IC95 inf (%)']:.5f} %, {row_b['IC95 sup (%)']:.5f} %], error relativo "
    f"{row_b['Error rel. pérdida (%)']:.2f} % ≤ 5 %), reduciendo las fallas en un 99.95 % porque solo se pierden los correos que "
    f"sufren 4 bloqueos consecutivos (0.08⁴ = 0.0041 %). La espera media total es de apenas {row_b['Espera media (s)']:.3f} s "
    f"y el percentil 99 es {row_b['P99 espera (s)']:.2f} s (muy por debajo de 30 s).\n"
    f"3. Honestidad técnica y mitigación en producción: Sobre {int(row_b['Correos observados']):,} correos simulados en el "
    f"Escenario B, el 99.999998 % cumplió el umbral < 30 s, observándose exactamente 1 evento extremo aislado (0.0000019 %) con "
    f"{row_b['Máx SMTP obs (s)']:.2f} s en cola SMTP ({row_b['Máx Total obs (s)']:.2f} s total incluyendo 7 s de backoff), producto de la "
    f"cola infinita teórica de la distribución exponencial. Se recomienda desplegar el Escenario B añadiendo jitter aleatorio al backoff "
    f"y habilitando autoescalado a un 3.er worker SMTP si el tráfico superara los 250 correos/minuto."
)

add_heading_styled("5. Limitaciones y Alcance del Modelo", level=2)
doc.add_paragraph(
    "El modelo asume llegadas y servicios exponenciales estacionarios durante el pico, una probabilidad de rate limiting "
    "independiente de 8 % (sin modelar bloqueos dinámicos por IP/reputación de Gmail u Outlook) y hasta 3 reintentos. "
    "Estos supuestos permiten comparar arquitecturas en igualdad de condiciones reproducibles, pero deben complementarse "
    "con pruebas de carga controladas en entorno de staging antes del evento Black Friday."
)

out_docx = os.path.join(proj_dir, "informe_flores_luis.docx")
doc.save(out_docx)
print("Informe Word generado:", out_docx)
