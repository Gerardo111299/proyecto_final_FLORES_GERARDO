import nbformat as nbf

nb = nbf.v4.new_notebook()
cells = []

def md(text):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))

def code(text):
    cells.append(nbf.v4.new_code_cell(text.strip()))

md("""
# Proyecto Final (MOD600) — Simulación de Sistemas de Software bajo Estrés
## Proyecto 9: Servidor de Email Transaccional (*NotifyBolivia*)

- **Estudiante:** FLORES CHOQUE LUIS GERARDO
- **Docente:** MSc. Lic. Andrés Grover Albino Chambi
- **Asignatura:** Simulación (MOD600) — Universidad Boliviana de Informática (Sub Sede La Paz)
- **Archivo de datos asignado:** `P09_FLORES_CHOQUE_LUIS.csv`

### Propósito y Pregunta de Decisión
La empresa *NotifyBolivia* opera un servidor SMTP transaccional para confirmar compras. En hora pico (Black Friday / alta demanda), llegan **200 correos/minuto** ($\\lambda = 3.33\\text{ msg/s}$). Actualmente la cola de envío admite **500 mensajes** y el servidor de destino aplica *rate limiting* con probabilidad $p = 0.08$.

**Pregunta de decisión:** ¿Implementar una cola de reintentos con *backoff* exponencial reduce la tasa de pérdida por debajo del **0.1 %** (manteniendo el tiempo en cola $< 30\\text{ s}$), o es necesario ampliar la cola principal a **1,000 mensajes**?

Este notebook implementa íntegramente las 6 fases metodológicas y los 6 componentes técnicos obligatorios de la guía docente y los laboratorios de clase:
1. Control de semillas y demostración formal de reproducibilidad.
2. Ingesta, depuración (*Quality Gate*), ajuste de distribuciones (K-S y $\\chi^2$) y validación LCG + Transformada Inversa.
3. Modelo de eventos discretos en **SimPy** con 2 recursos y colas de capacidad finita.
4. Análisis del estado transitorio (*Warm-up* mediante el Método de Welch).
5. Estudio piloto, cálculo del número óptimo de réplicas ($N_{\\text{ópt}}$) para error relativo $\\le 5\\%$ e IC del 95 %, y corrida de confirmación independiente.
6. Visualizaciones comparativas y recomendación ejecutiva final para gerencia.
""")

md("""
---
## Fase 1: Importación de Herramientas y Control de Reproducibilidad

Siguiendo la **Guía de Laboratorio N° 1 (4 de noviembre)** y el código base de la materia, fijamos explícitamente una semilla global (`SEMILLA_GLOBAL = 9009`) y la documentamos en los logs.

Además, demostramos **reproducibilidad determinista** ejecutando dos corridas idénticas con la misma semilla y comprobando que los resultados son bit a bit idénticos. Para el motor de simulación usamos el generador **Mersenne Twister** (`random.Random` / `np.random.default_rng`, período $2^{19937}-1$), evitando el colapso de período corto de métodos históricos como Cuadrados Medios de von Neumann.
""")

code("""
# ============================================================
# FASE 1: IMPORTACIÓN DE HERRAMIENTAS Y CONFIGURACIÓN DE SEMILLA
# ============================================================
import os
import sys
import time
import math
import random
import platform
from concurrent.futures import ProcessPoolExecutor

import simpy
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy import stats

plt.style.use('seaborn-v0_8-whitegrid')
plt.rcParams['figure.figsize'] = (10, 5)
plt.rcParams['axes.titlesize'] = 12
plt.rcParams['axes.titleweight'] = 'bold'

# Semilla inicial explícita (Proyecto 09, estudiante Luis Flores)
SEMILLA_GLOBAL = 9009
random.seed(SEMILLA_GLOBAL)
np.random.seed(SEMILLA_GLOBAL)

print("=" * 72)
print("LOG DE AUDITORÍA Y REPRODUCIBILIDAD — PROYECTO P09 (NotifyBolivia)")
print("=" * 72)
print(f"[LOG] Python       : {platform.python_version()}")
print(f"[LOG] SimPy        : {simpy.__version__}")
print(f"[LOG] NumPy        : {np.__version__}")
print(f"[LOG] Pandas       : {pd.__version__}")
print(f"[LOG] Semilla base : {SEMILLA_GLOBAL}")
""")

md("""
---
## Fase 2: Ingesta, Limpieza (*Quality Gate*) y Ajuste de Distribuciones

Siguiendo la **Guía de Laboratorio de Pruebas de Bondad de Ajuste (18 de noviembre)**:
1. Cargamos `P09_FLORES_CHOQUE_LUIS.csv` (1,000 registros históricos) e inspeccionamos códigos HTTP y estadísticas crudas.
2. Visualizamos los histogramas **crudos** antes de limpiar para evidenciar anomalías (`-1.0` por errores de concurrencia/reloj y `9999.0 ms` asociados a `status_code == 504`).
3. Aplicamos el **Quality Gate**: $0 < \\text{inter\\_arrival\\_time\\_sec} \\le 100$ y $0 < \\text{service\\_time\\_ms} \\le 5000$.
4. Evaluamos distribuciones candidatas mediante **Kolmogorov-Smirnov** (`scipy.stats.kstest`) y **Chi-Cuadrado** (`scipy.stats.chisquare` sobre 10 deciles equiprobables con `ddof=1` para garantizar frecuencias esperadas $E_i \\ge 5$), tanto para tiempos entre llegadas como para tiempos de servicio (Ejercicio 1 del laboratorio).
5. Reproducimos el **Generador Congruencial Lineal (Hull-Dobell) + Transformada Inversa** (Práctica 3 / 11 de noviembre) sobre el parámetro $\\hat{\\lambda}$ estimado.
""")

code("""
# ============================================================
# FASE 2A: INGESTA Y EXPLORACIÓN CRUDA DEL CSV ASIGNADO
# ============================================================
ARCHIVO_CSV = "P09_FLORES_CHOQUE_LUIS.csv"
df_raw = pd.read_csv(ARCHIVO_CSV)

print(f"[LOG] Archivo cargado: {ARCHIVO_CSV} | Total registros crudos: {len(df_raw)}")
print("\\nDistribución de códigos de estado (status_code):")
print(df_raw['status_code'].value_counts().sort_index().to_string())
print("\\nEstadísticas descriptivas (DATOS CRUDOS):")
print(df_raw.describe().round(4))

# Histogramas CRUDOS (antes de aplicar Quality Gate)
fig, axes = plt.subplots(1, 2, figsize=(13, 4.5))
axes[0].hist(df_raw['inter_arrival_time_sec'], bins=45, color='steelblue', edgecolor='black', alpha=0.75)
axes[0].set_title('Tiempos entre llegadas (CRUDO - con valores negativos -1.0)')
axes[0].set_xlabel('Tiempo entre llegadas (s)')
axes[0].set_ylabel('Frecuencia')

axes[1].hist(df_raw['service_time_ms'], bins=45, color='coral', edgecolor='black', alpha=0.75)
axes[1].set_title('Tiempos de servicio (CRUDO - con timeouts 9999 ms / HTTP 504)')
axes[1].set_xlabel('Tiempo de servicio (ms)')
axes[1].set_ylabel('Frecuencia')

plt.tight_layout()
plt.savefig('grafico_0_datos_crudos.png', dpi=150)
plt.show()
""")

code("""
# ============================================================
# FASE 2B: QUALITY GATE (DEPURACIÓN DE OUTLIERS) Y POST-LIMPIEZA
# ============================================================
total_crudos = len(df_raw)
df_limpio = df_raw[
    (df_raw['inter_arrival_time_sec'] > 0) &
    (df_raw['inter_arrival_time_sec'] <= 100) &
    (df_raw['service_time_ms'] > 0) &
    (df_raw['service_time_ms'] <= 5000)
].copy()

total_validos = len(df_limpio)
descartados = total_crudos - total_validos

print("=" * 72)
print("QUALITY GATE — DEPURACIÓN DE LOGS DE PRODUCCIÓN")
print("=" * 72)
print(f"Registros originales : {total_crudos}")
print(f"Registros descartados: {descartados} ({100 * descartados / total_crudos:.1f}%)")
print(f"  - Con inter_arrival <= 0 o service <= 0 : {(df_raw['inter_arrival_time_sec'] <= 0).sum()}")
print(f"  - Con service_time_ms > 5000 (HTTP 504) : {(df_raw['service_time_ms'] > 5000).sum()}")
print(f"Registros válidos    : {total_validos} (n >= 30: muestra estadísticamente suficiente)")

datos_iat = df_limpio['inter_arrival_time_sec'].to_numpy()
datos_svc_ms = df_limpio['service_time_ms'].to_numpy()

print(f"\\n[IAT limpio] Media = {datos_iat.mean():.4f} s | Desv. Est. = {datos_iat.std(ddof=1):.4f} s | Coef. Var. = {datos_iat.std(ddof=1)/datos_iat.mean():.4f}")
print(f"[SVC limpio] Media = {datos_svc_ms.mean():.4f} ms | Desv. Est. = {datos_svc_ms.std(ddof=1):.4f} ms | Coef. Var. = {datos_svc_ms.std(ddof=1)/datos_svc_ms.mean():.4f}")
""")

code("""
# ============================================================
# FASE 2C: PRUEBAS DE BONDAD DE AJUSTE (K-S Y CHI-CUADRADO)
# ============================================================
def evaluar_bondad_ajuste(muestra, nombre_var):
    media = np.mean(muestra)
    std = np.std(muestra, ddof=1)
    min_v = np.min(muestra)
    max_v = np.max(muestra)

    # Parámetros de candidatas (incluyendo Weibull k=2 del Lab 18 Nov y Weibull MLE libre)
    p_exp = stats.expon.fit(muestra, floc=0)
    p_norm = (media, std)
    p_weib_k2 = (2.0, 0.0, media / 1.128)
    p_weib_mle = stats.weibull_min.fit(muestra, floc=0)
    p_logn = stats.lognorm.fit(muestra, floc=0)
    p_unif = (min_v, max_v - min_v)

    candidatas = [
        ("Exponencial", stats.expon, p_exp, 1),
        ("Weibull (MLE libre)", stats.weibull_min, p_weib_mle, 2),
        ("Weibull (k=2, Lab)", stats.weibull_min, p_weib_k2, 1),
        ("Log-Normal", stats.lognorm, p_logn, 2),
        ("Normal", stats.norm, p_norm, 2),
        ("Uniforme", stats.uniform, p_unif, 2),
    ]

    filas = []
    for nombre, dist, params, k_par in candidatas:
        stat_ks, p_ks = stats.kstest(muestra, dist.cdf, args=params)
        filas.append({
            "Variable": nombre_var,
            "Distribución": nombre,
            "Parámetros": ", ".join(f"{v:.4f}" for v in params),
            "Estadístico D (K-S)": stat_ks,
            "p-value (K-S)": p_ks,
            "Veredicto K-S (α=0.05)": "ACEPTA H0" if p_ks > 0.05 else "RECHAZA H0"
        })
    return pd.DataFrame(filas), p_exp, p_weib_mle, p_norm

tabla_ks_iat, p_exp_iat, p_weib_iat, p_norm_iat = evaluar_bondad_ajuste(datos_iat, "IAT (s)")
tabla_ks_svc, p_exp_svc, p_weib_svc, p_norm_svc = evaluar_bondad_ajuste(datos_svc_ms, "Servicio (ms)")

print("RESULTADOS K-S — TIEMPO ENTRE LLEGADAS (inter_arrival_time_sec):")
print(tabla_ks_iat.drop(columns=["Variable"]).to_string(index=False))
print("\\nRESULTADOS K-S — TIEMPO DE SERVICIO (service_time_ms):")
print(tabla_ks_svc.drop(columns=["Variable"]).to_string(index=False))

# Prueba Chi-Cuadrado complementaria con 10 intervalos equiprobables (E_i = 97.0 >= 5)
def prueba_chi2_exponencial(muestra, scale_exp, n_bins=10):
    edges = stats.expon.ppf(np.linspace(0, 1, n_bins + 1), scale=scale_exp)
    edges[0] = 0.0
    edges[-1] = np.inf
    obs, _ = np.histogram(muestra, bins=edges)
    exp = np.full(n_bins, len(muestra) / n_bins)
    chi2_stat, p_chi2 = stats.chisquare(obs, f_exp=exp, ddof=1)
    return obs, exp, edges, chi2_stat, p_chi2

obs_iat, exp_iat, edges_iat, chi2_iat, p_chi2_iat = prueba_chi2_exponencial(datos_iat, p_exp_iat[1])
obs_svc, exp_svc, edges_svc, chi2_svc, p_chi2_svc = prueba_chi2_exponencial(datos_svc_ms, p_exp_svc[1])

print(f"\\n[CHI-CUADRADO IAT Exponencial (λ={1/p_exp_iat[1]:.4f}/s)] χ² = {chi2_iat:.4f} | p-value = {p_chi2_iat:.4f} -> {'ACEPTA H0' if p_chi2_iat > 0.05 else 'RECHAZA H0'}")
print(f"[CHI-CUADRADO SVC Exponencial (μ_ms={p_exp_svc[1]:.4f} ms)] χ² = {chi2_svc:.4f} | p-value = {p_chi2_svc:.4f} -> {'ACEPTA H0' if p_chi2_svc > 0.05 else 'RECHAZA H0'}")
""")

md("""
#### Interpretación Técnica de la Bondad de Ajuste
- **Weibull (MLE libre) vs. Exponencial:** Al ajustar Weibull sin restringir el parámetro de forma, se obtiene $k = 1.0259 \\approx 1.0$ para llegadas y $k = 0.9879 \\approx 1.0$ para servicio. Matemáticamente, **una distribución Weibull con $k = 1$ es exactamente la distribución Exponencial**. Además, la relación Media / Desvío Estándar es $1.012$ en llegadas y $1.011$ en servicio (propiedad característica $\\text{CV} = 1$ de la Exponencial), y cuando se fija $k=2$ como en el laboratorio del 18 de noviembre, Weibull es rechazada ($p < 0.05$).
- **Nota metodológica sobre K-S:** Al estimar los parámetros desde la misma muestra, el *p*-valor clásico de `kstest` es orientativo/conservador (tipo Lilliefors). Por ello, validamos doblemente con la prueba **Chi-Cuadrado** sobre deciles equiprobables ($E_i = 97 \\ge 5$, `ddof=1`), donde tanto IAT ($p = 0.3031$) como Servicio ($p = 0.1853$) confirman sólidamente el ajuste **Exponencial**.
""")

code("""
# ============================================================
# GRÁFICO 1: AJUSTE TEÓRICO (HISTOGRAMA + CURVA) Y CHI-CUADRADO
# ============================================================
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# Panel A: Histograma depurado + curvas teóricas
axes[0].hist(datos_iat, bins=35, density=True, alpha=0.6, color='steelblue', edgecolor='black', label='Datos limpios CSV (n=970)')
t_grid = np.linspace(0.001, np.percentile(datos_iat, 99.5), 300)
lambda_csv = 1.0 / p_exp_iat[1]
axes[0].plot(t_grid, stats.expon.pdf(t_grid, *p_exp_iat), 'r-', lw=2.5,
             label=f'Exponencial (λ={lambda_csv:.3f}/s, p_KS={tabla_ks_iat.loc[tabla_ks_iat["Distribución"]=="Exponencial", "p-value (K-S)"].values[0]:.3f})')
axes[0].plot(t_grid, stats.norm.pdf(t_grid, *p_norm_iat), 'g--', lw=1.8, alpha=0.8, label='Normal (rechazada)')
axes[0].set_title('Gráfico 1A: Ajuste Teórico — Tiempo entre Llegadas (CSV)')
axes[0].set_xlabel('Tiempo entre llegadas (s)')
axes[0].set_ylabel('Densidad de probabilidad')
axes[0].legend(fontsize=9)

# Panel B: Validación Chi-Cuadrado Observado vs Esperado (10 deciles equiprobables)
x_pos = np.arange(len(obs_iat))
axes[1].bar(x_pos - 0.18, obs_iat, width=0.36, color='steelblue', edgecolor='black', label='Frecuencia Observada')
axes[1].bar(x_pos + 0.18, exp_iat, width=0.36, color='coral', edgecolor='black', alpha=0.85, label='Frecuencia Esperada (E=97)')
etiquetas_deciles = [f'D{i+1}' for i in range(len(obs_iat))]
axes[1].set_xticks(x_pos)
axes[1].set_xticklabels(etiquetas_deciles)
axes[1].set_title(f'Gráfico 1B: Prueba Chi-Cuadrado por Deciles (χ²={chi2_iat:.2f}, p={p_chi2_iat:.3f})')
axes[1].set_xlabel('Deciles equiprobables de la distribución Exponencial ajustada')
axes[1].set_ylabel('Cantidad de registros')
axes[1].legend(fontsize=9)

plt.tight_layout()
plt.savefig('grafico_1_ajuste_ks_chi2.png', dpi=150)
plt.show()
""")

code("""
# ============================================================
# FASE 2D: GENERADOR CONGRUENCIAL PROPIO (HULL-DOBELL) + TRANSFORMADA INVERSA
# (Replicando la metodología de la Práctica 3 — 11 de noviembre)
# ============================================================
def generador_congruencial(semilla, a, c, m, cantidad):
    \"\"\"Generador Congruencial Lineal X_{n+1} = (a*X_n + c) mod m -> U(0,1).\"\"\"
    numeros = []
    actual = semilla
    for _ in range(cantidad):
        actual = (a * actual + c) % m
        numeros.append(actual / m)
    return np.array(numeros)

def transformar_a_exponencial(u_array, lam):
    \"\"\"Transformada inversa exponencial: X = -ln(U) / lambda.\"\"\"
    u_seguro = np.where(u_array <= 0, 1e-10, u_array)
    return -np.log(u_seguro) / lam

# Parámetros validados por Hull-Dobell: m=2^16=65536, c impar, (a-1) divisible por 4
SEMILLA_LCG = SEMILLA_GLOBAL
A_LCG, C_LCG, M_LCG = 25173, 13849, 65536
assert math.gcd(C_LCG, M_LCG) == 1 and (A_LCG - 1) % 4 == 0, "Falla condición Hull-Dobell"

u_lcg = generador_congruencial(SEMILLA_LCG, A_LCG, C_LCG, M_LCG, len(datos_iat))
iat_lcg = transformar_a_exponencial(u_lcg, lambda_csv)
ks_lcg_stat, ks_lcg_p = stats.kstest(iat_lcg, 'expon', args=(0, 1 / lambda_csv))
ks_2samp_stat, ks_2samp_p = stats.ks_2samp(datos_iat, iat_lcg)

print(f"[LCG + Transformada Inversa] Media generada = {iat_lcg.mean():.4f} s vs CSV = {datos_iat.mean():.4f} s")
print(f"[K-S 1 muestra vs Exponencial] D = {ks_lcg_stat:.4f}, p = {ks_lcg_p:.4f}")
print(f"[K-S 2 muestras (CSV vs LCG)]  D = {ks_2samp_stat:.4f}, p = {ks_2samp_p:.4f}")
print("Nota: En la simulación masiva de SimPy se usa Mersenne Twister (período 2^19937 - 1) en lugar del LCG de 16 bits.")
""")

md("""
### Puente Metodológico: Del Log Histórico (CSV) al Escenario de Estrés (Black Friday)
El análisis del CSV (`P09_FLORES_CHOQUE_LUIS.csv`) audita el comportamiento histórico en carga normal ($\\hat{\\lambda}_{\\text{hist}} \\approx 0.3067\\text{ msg/s}$, servicio $\\approx 2.57\\text{ ms}$) y **confirma estadísticamente la familia Exponencial** del tráfico.

Para responder la **pregunta de decisión gerencial** ante un pico extremo (*Flores-Luis.md*), parametrizamos esa misma familia Exponencial con los valores de estrés especificados para *NotifyBolivia*:
- **Tasa de llegada en hora pico:** $200\\text{ correos/min} = \\lambda = 3.3333\\text{ msg/s}$ (tiempo medio entre llegadas $= 0.30\\text{ s}$, Exponencial).
- **Tiempo de envío por correo:** Exponencial con media $= 0.40\\text{ s}$ (capacidad de $2.5\\text{ msg/s}$ por servidor).
- **Arquitectura de servidores:** Se modelan **2 servidores SMTP paralelos** (`capacity=2`), logrando una utilización base estable $\\rho = \\frac{3.3333 \\times 0.40}{2} = 66.7\\% < 100\\%$ (con 1 solo servidor el sistema sería inestable, $\\rho = 133\\%$, colapsando bajo cualquier tamaño de cola).
- **Rate limiting (Gmail/Outlook):** Probabilidad Bernoulli $p = 0.08$ en cada intento de envío.
- **Escenarios comparados:**
  - **Escenario A:** Cola SMTP de capacidad `500`, sin reintentos.
  - **Escenario B:** Cola SMTP de capacidad `500` + cola de reintentos (`simpy.Container`, capacidad `500`) con *backoff* exponencial ($1\\text{ s}, 2\\text{ s}, 4\\text{ s}$, hasta `3` reintentos adicionales).
  - **Escenario C:** Cola SMTP ampliada a capacidad `1,000`, sin reintentos.
""")

md("""
---
## Fase 3: Modelo de Eventos Discretos en SimPy y Prueba de Reproducibilidad

Implementamos el motor de eventos discretos en **SimPy** con dos recursos explícitos:
1. `smtp = simpy.Resource(env, capacity=2)`: representa los 2 hilos/servidores SMTP paralelos y su cola de espera finita (`capacidad` = 500 o 1,000 correos en espera).
2. `cola_reintentos = simpy.Container(env, capacity=500, init=0)`: representa el *buffer* de mensajes diferidos esperando su temporizador de *backoff* exponencial ($2^{k-1}$ segundos para el reintento $k \\in \\{1, 2, 3\\}$).

Para ejecutar cientos de réplicas de 103,000 entidades rápidamente tanto en Windows como en Linux/Colab, exportamos también la función pura del trabajador a `_worker_simpy_p9.py` desde la misma celda (manteniendo el notebook 100% autocontenido) y verificamos reproducibilidad exacta.
""")

code("""
# ============================================================
# FASE 3: MOTOR DE SIMULACIÓN EN SIMPY Y PRUEBA DE REPRODUCIBILIDAD
# ============================================================
ESCENARIOS = {
    "A: Cola 500 sin reintentos": (500, False),
    "B: Cola 500 con backoff": (500, True),
    "C: Cola 1000 sin reintentos": (1000, False),
}

N_CORREOS_REPLICA = 103000   # Total entidades por réplica (>= 1,000 obligatorio)
WARMUP_CORREOS = 2000        # Descarte inicial (estado transitorio)
COOLDOWN_CORREOS = 1000      # Descarte final (evita efecto de fin de horizonte)
LLEGADAS_POR_MIN = 200.0
MEDIA_SERVICIO_S = 0.40
SERVIDORES_SMTP = 2
PROB_RATE_LIMIT = 0.08
MAX_REINTENTOS = 3
CAP_REINTENTOS = 500

worker_code = '''
import simpy
import random

def simular_replica_worker(args):
    (semilla, capacidad_cola, con_reintentos, n_total, warmup, cooldown,
     llegadas_min, media_serv, n_serv, prob_rl, max_reint, cap_reint) = args

    rng = random.Random(semilla)
    env = simpy.Environment()
    smtp = simpy.Resource(env, capacity=n_serv)
    cola_reintentos = simpy.Container(env, capacity=cap_reint, init=0)

    inv_lleg = llegadas_min / 60.0
    inv_serv = 1.0 / media_serv
    expovariate = rng.expovariate
    rand = rng.random
    obs_fin = n_total - cooldown

    perdidos = 0
    observados = 0
    sum_espera_total = 0.0
    sum_espera_smtp = 0.0
    sum_backoff = 0.0
    max_espera_total = 0.0
    max_espera_smtp = 0.0
    viol_total_30 = 0
    viol_smtp_30 = 0
    motivos = {"enviado": 0, "cola_smtp_llena": 0, "rate_limit_sin_recuperar": 0, "cola_reintentos_llena": 0}
    esperas_observadas = []

    def proceso_correo(numero):
        nonlocal perdidos, observados, sum_espera_total, sum_espera_smtp, sum_backoff
        nonlocal max_espera_total, max_espera_smtp, viol_total_30, viol_smtp_30

        espera_smtp = 0.0
        espera_backoff = 0.0
        intentos_extra = 0
        motivo = "enviado"

        while True:
            if len(smtp.queue) >= capacidad_cola:
                motivo = "cola_smtp_llena"
                break

            t_entrada = env.now
            with smtp.request() as req:
                yield req
                espera_smtp += env.now - t_entrada
                yield env.timeout(expovariate(inv_serv))
                limitado = rand() < prob_rl

            if not limitado:
                break

            if (not con_reintentos) or (intentos_extra >= max_reint):
                motivo = "rate_limit_sin_recuperar"
                break

            if cola_reintentos.level >= cap_reint:
                motivo = "cola_reintentos_llena"
                break

            intentos_extra += 1
            yield cola_reintentos.put(1)
            demora = 1 << (intentos_extra - 1)  # 1s, 2s, 4s
            yield env.timeout(demora)
            espera_backoff += demora
            yield cola_reintentos.get(1)

        if warmup <= numero < obs_fin:
            observados += 1
            motivos[motivo] += 1
            if motivo != "enviado":
                perdidos += 1
            et = espera_smtp + espera_backoff
            sum_espera_total += et
            sum_espera_smtp += espera_smtp
            sum_backoff += espera_backoff
            if et > max_espera_total:
                max_espera_total = et
            if espera_smtp > max_espera_smtp:
                max_espera_smtp = espera_smtp
            if et >= 30.0:
                viol_total_30 += 1
            if espera_smtp >= 30.0:
                viol_smtp_30 += 1
            esperas_observadas.append(et)

    def generador_llegadas():
        for numero in range(n_total):
            yield env.timeout(expovariate(inv_lleg))
            env.process(proceso_correo(numero))

    env.process(generador_llegadas())
    env.run()

    esperas_observadas.sort()
    p99_idx = int(0.99 * (len(esperas_observadas) - 1)) if esperas_observadas else 0
    espera_p99 = esperas_observadas[p99_idx] if esperas_observadas else 0.0

    return {
        "perdidos": perdidos,
        "observados": observados,
        "perdida_pct": 100.0 * perdidos / observados,
        "espera_media_total": sum_espera_total / observados,
        "espera_media_smtp": sum_espera_smtp / observados,
        "backoff_medio": sum_backoff / observados,
        "espera_p99": espera_p99,
        "espera_max_total": max_espera_total,
        "espera_max_smtp": max_espera_smtp,
        "viol_total_30": viol_total_30,
        "viol_smtp_30": viol_smtp_30,
        "motivos": motivos,
    }
'''

with open("_worker_simpy_p9.py", "w", encoding="utf-8") as f:
    f.write(worker_code)

from _worker_simpy_p9 import simular_replica_worker

def correr_una_replica(semilla, capacidad, reintentos, n_total=N_CORREOS_REPLICA, warmup=WARMUP_CORREOS, cooldown=COOLDOWN_CORREOS):
    args = (semilla, capacidad, reintentos, n_total, warmup, cooldown,
            LLEGADAS_POR_MIN, MEDIA_SERVICIO_S, SERVIDORES_SMTP,
            PROB_RATE_LIMIT, MAX_REINTENTOS, CAP_REINTENTOS)
    return simular_replica_worker(args)

# Prueba formal de reproducibilidad (Lab 4 de noviembre)
rep_a1 = correr_una_replica(SEMILLA_GLOBAL, 500, True, n_total=5000, warmup=500, cooldown=200)
rep_a2 = correr_una_replica(SEMILLA_GLOBAL, 500, True, n_total=5000, warmup=500, cooldown=200)

assert rep_a1 == rep_a2, "ERROR: La simulación no es reproducible con la misma semilla"
print("✅ PRUEBA DE REPRODUCIBILIDAD SUPERADA (misma semilla -> resultados bit a bit idénticos):")
print(f"   Ejecución 1 -> pérdida={rep_a1['perdida_pct']:.4f}%, espera_media={rep_a1['espera_media_total']:.4f}s, motivos={rep_a1['motivos']}")
print(f"   Ejecución 2 -> pérdida={rep_a2['perdida_pct']:.4f}%, espera_media={rep_a2['espera_media_total']:.4f}s, motivos={rep_a2['motivos']}")
""")

md("""
---
## Fase 4: Análisis del Estado Transitorio (*Warm-up* mediante Método de Welch)

Un error grave en simulación de colas es promediar desde el instante $t = 0$. Al iniciar la simulación, el servidor está **completamente vacío y ocioso** (`cola_smtp = 0`, `cola_reintentos = 0`), por lo que los primeros correos experimentan tiempos de espera artificialmente cercanos a cero. Esos registros iniciales pertenecen al **período transitorio** y sesgan hacia abajo tanto la espera media como la probabilidad de congestión.

Para determinar rigurosamente el punto de corte (*no "a ojo"*), aplicamos el **Método de Welch**: ejecutamos $R = 20$ réplicas independientes sobre los primeros 5,000 correos, calculamos la espera promedio por número de correo entre réplicas $\\bar{W}_i$ y suavizamos con una ventana móvil de 200 llegadas para identificar cuándo la serie alcanza el régimen estacionario.
""")

code("""
# ============================================================
# FASE 4: MÉTODO DE WELCH PARA IDENTIFICAR EL PERÍODO TRANSITORIO
# ============================================================
def simular_detalle_welch(semilla, capacidad, reintentos, n_total=5000):
    rng = random.Random(semilla)
    env = simpy.Environment()
    smtp = simpy.Resource(env, capacity=SERVIDORES_SMTP)
    cola_reintentos = simpy.Container(env, capacity=CAP_REINTENTOS, init=0)
    esperas = np.zeros(n_total, dtype=float)

    def correo(numero):
        espera_smtp = 0.0
        espera_backoff = 0.0
        intentos = 0
        while True:
            if len(smtp.queue) >= capacidad:
                break
            entrada = env.now
            with smtp.request() as req:
                yield req
                espera_smtp += env.now - entrada
                yield env.timeout(rng.expovariate(1.0 / MEDIA_SERVICIO_S))
                limitado = rng.random() < PROB_RATE_LIMIT
            if not limitado or not reintentos or intentos >= MAX_REINTENTOS or cola_reintentos.level >= CAP_REINTENTOS:
                break
            intentos += 1
            yield cola_reintentos.put(1)
            demora = 1 << (intentos - 1)
            yield env.timeout(demora)
            espera_backoff += demora
            yield cola_reintentos.get(1)
        esperas[numero] = espera_smtp + espera_backoff

    def generar():
        for numero in range(n_total):
            yield env.timeout(rng.expovariate(LLEGADAS_POR_MIN / 60.0))
            env.process(correo(numero))

    env.process(generar())
    env.run()
    return esperas

N_WELCH_REP = 20
N_WELCH_CORREOS = 5000
curvas_welch = {}
for nombre, (cap, ret) in ESCENARIOS.items():
    matriz = np.vstack([simular_detalle_welch(SEMILLA_GLOBAL + r * 777, cap, ret, N_WELCH_CORREOS)
                        for r in range(N_WELCH_REP)])
    curvas_welch[nombre] = pd.Series(matriz.mean(axis=0)).rolling(200, min_periods=20).mean()

# Gráfico 2: Serie temporal del estado transitorio vs estacionario
fig, ax = plt.subplots(figsize=(11, 5))
estilos = {
    "A: Cola 500 sin reintentos": dict(color='steelblue', ls='-', lw=2.5, alpha=0.85, zorder=2),
    "B: Cola 500 con backoff": dict(color='darkorange', ls='-', lw=2.2, alpha=0.95, zorder=3),
    "C: Cola 1000 sin reintentos": dict(color='forestgreen', ls='--', lw=2.0, alpha=0.95, zorder=4),
}
for nombre, serie in curvas_welch.items():
    ax.plot(serie.index, serie.values, label=nombre, **estilos[nombre])

ax.axvline(WARMUP_CORREOS, color='crimson', ls='--', lw=2, label=f'Corte Warm-up (n = {WARMUP_CORREOS:,})')
ax.axvspan(0, WARMUP_CORREOS, color='crimson', alpha=0.08, label='Región Transitoria (descartada)')
ax.set_title('Gráfico 2: Análisis de Estado Transitorio (Método de Welch, 20 réplicas)')
ax.set_xlabel('Número de correo generado (secuencia de llegada)')
ax.set_ylabel('Espera total media móvil (s)')
ax.legend(fontsize=9)
plt.tight_layout()
plt.savefig('grafico_2_warmup_welch.png', dpi=150)
plt.show()

for nombre, serie in curvas_welch.items():
    m_trans = serie.iloc[:500].mean()
    m_estac = serie.iloc[WARMUP_CORREOS:].mean()
    print(f"[{nombre}] Espera media primeros 500 = {m_trans:.4f} s vs Estado estacionario (>={WARMUP_CORREOS}) = {m_estac:.4f} s")
""")

md("""
---
## Fase 5: Estudio Piloto, Cálculo de $N_{\\text{óptimo}}$ e Intervalos de Confianza al 95 %

Para cumplir rigurosamente el **Componente 5** (confianza del 95 % y margen de error relativo $\\le 5\\%$) sin cometer **sesgo de parada secuencial**:
1. Ejecutamos un **estudio piloto independiente** de $n_0 = 30$ réplicas por escenario (semillas `9009 + i * 1000`).
2. Calculamos el número óptimo de réplicas mediante la fórmula clásica con distribución *t* de Student:
   $$N_{\\text{ópt}} = \\left\\lceil \\left( \\frac{t_{0.975,\\, n_0 - 1} \\cdot s_0}{0.05 \\cdot \\bar{x}_0} \\right)^2 \\right\\rceil$$
   Nótese que en el **Escenario B**, al ser la tasa de pérdida un evento raro ($p \\approx 0.08^4 = 0.0041\\%$), su desviación relativa entre réplicas exige un $N_{\\text{ópt}}$ del orden de varios cientos de réplicas, mientras que en A y C ($p \\approx 8.0\\%$) bastan unas pocas réplicas.
3. Con ese $N_{\\text{ópt}}$ fijado *a priori*, ejecutamos una **corrida de confirmación totalmente independiente** con semillas no traslapadas (`SEMILLA_CONF = 10009009 + i * 1000`) usando un margen de seguridad del 15 % sobre $N_{\\text{ópt}}$ (mínimo 50 réplicas en A y C) para asegurar que el error relativo observado quede estrictamente por debajo del **5 %**.
""")

code("""
# ============================================================
# FASE 5A: ESTUDIO PILOTO (n0 = 30) Y CÁLCULO DE N ÓPTIMO
# ============================================================
def ejecutar_lote_paralelo(escenario_nombre, capacidad, reintentos, n_replicas, semilla_base):
    tareas = [
        (semilla_base + i * 1000, capacidad, reintentos,
         N_CORREOS_REPLICA, WARMUP_CORREOS, COOLDOWN_CORREOS,
         LLEGADAS_POR_MIN, MEDIA_SERVICIO_S, SERVIDORES_SMTP,
         PROB_RATE_LIMIT, MAX_REINTENTOS, CAP_REINTENTOS)
        for i in range(n_replicas)
    ]
    n_workers = min(max(1, (os.cpu_count() or 2) - 1), 10)
    try:
        with ProcessPoolExecutor(max_workers=n_workers) as executor:
            resultados = list(executor.map(simular_replica_worker, tareas, chunksize=5))
    except Exception:
        resultados = [simular_replica_worker(t) for t in tareas]

    filas = []
    for i, r in enumerate(resultados):
        filas.append({
            "escenario": escenario_nombre,
            "replica": i + 1,
            "semilla": semilla_base + i * 1000,
            **{k: v for k, v in r.items() if k != "motivos"}
        })
    return pd.DataFrame(filas)

N_PILOTO = 30
OBJETIVO_RELATIVO = 0.05
t0_piloto = time.time()

piloto_dfs = []
for nombre, (cap, ret) in ESCENARIOS.items():
    piloto_dfs.append(ejecutar_lote_paralelo(nombre, cap, ret, N_PILOTO, SEMILLA_GLOBAL))
df_piloto = pd.concat(piloto_dfs, ignore_index=True)

print(f"Piloto de {N_PILOTO} réplicas/escenario completado en {time.time() - t0_piloto:.2f} s.\\n")
t_crit_piloto = stats.t.ppf(0.975, N_PILOTO - 1)

plan_confirmacion = {}
filas_n_opt = []
for nombre, grupo in df_piloto.groupby("escenario"):
    m_p = grupo["perdida_pct"].mean()
    s_p = grupo["perdida_pct"].std(ddof=1)
    n_opt_perd = int(np.ceil((t_crit_piloto * s_p / (OBJETIVO_RELATIVO * m_p)) ** 2))

    m_w = grupo["espera_media_total"].mean()
    s_w = grupo["espera_media_total"].std(ddof=1)
    n_opt_esp = int(np.ceil((t_crit_piloto * s_w / (OBJETIVO_RELATIVO * m_w)) ** 2))

    n_final = max(50, int(np.ceil(1.15 * max(n_opt_perd, n_opt_esp))))
    plan_confirmacion[nombre] = n_final
    filas_n_opt.append({
        "Escenario": nombre,
        "Media pérdida piloto (%)": m_p,
        "Std pérdida piloto (%)": s_p,
        "N_opt (Pérdida 5%)": n_opt_perd,
        "N_opt (Espera media 5%)": n_opt_esp,
        "N_final a ejecutar (con margen)": n_final
    })

df_n_opt = pd.DataFrame(filas_n_opt)
print(df_n_opt.round(5).to_string(index=False))
""")

code("""
# ============================================================
# FASE 5B: CORRIDA INDEPENDIENTE DE CONFIRMACIÓN E IC 95%
# ============================================================
SEMILLA_CONFIRMACION = 10009009
t0_conf = time.time()

conf_dfs = []
for idx, (nombre, (cap, ret)) in enumerate(ESCENARIOS.items()):
    n_rep = plan_confirmacion[nombre]
    semilla_ini = SEMILLA_CONFIRMACION + idx * 1000000
    print(f"[LOG] Ejecutando {nombre}: {n_rep} réplicas independientes (semillas {semilla_ini} .. {semilla_ini + (n_rep-1)*1000})...")
    conf_dfs.append(ejecutar_lote_paralelo(nombre, cap, ret, n_rep, semilla_ini))

resultados = pd.concat(conf_dfs, ignore_index=True)
print(f"\\nConfirmación independiente completada en {time.time() - t0_conf:.2f} s.")

def calcular_ic95(serie):
    x = serie.to_numpy(dtype=float)
    n = len(x)
    media = np.mean(x)
    std = np.std(x, ddof=1)
    semiancho = stats.t.ppf(0.975, n - 1) * std / np.sqrt(n)
    err_rel_pct = 100.0 * semiancho / media if media > 0 else np.inf
    return media, std, max(0.0, media - semiancho), media + semiancho, semiancho, err_rel_pct

resumen_filas = []
for nombre, g in resultados.groupby("escenario"):
    m_p, s_p, ic_inf, ic_sup, hw_p, err_rel_p = calcular_ic95(g["perdida_pct"])
    m_w, s_w, w_inf, w_sup, hw_w, err_rel_w = calcular_ic95(g["espera_media_total"])
    resumen_filas.append({
        "Escenario": nombre,
        "Réplicas (N)": len(g),
        "Correos observados": int(g["observados"].sum()),
        "Pérdida media (%)": m_p,
        "IC95 inf (%)": ic_inf,
        "IC95 sup (%)": ic_sup,
        "Error rel. pérdida (%)": err_rel_p,
        "Cumple 5%": "CUMPLE" if err_rel_p <= 5.0 else "NO CUMPLE",
        "Espera media (s)": m_w,
        "IC95 espera (s)": f"[{w_inf:.4f}, {w_sup:.4f}]",
        "P99 espera (s)": g["espera_p99"].mean(),
        "Máx SMTP obs (s)": g["espera_max_smtp"].max(),
        "Máx Total obs (s)": g["espera_max_total"].max(),
        "Viol. SMTP >=30s": int(g["viol_smtp_30"].sum()),
        "Viol. Total >=30s": int(g["viol_total_30"].sum()),
        "Backoff medio (s)": g["backoff_medio"].mean()
    })

resumen = pd.DataFrame(resumen_filas)
print("\\nTABLA RESUMEN CON INTERVALOS DE CONFIANZA AL 95%:")
print(resumen.round(5).to_string(index=False))

resumen.to_csv("resultados_resumen.csv", index=False)
resultados.to_csv("resultados_replicas.csv", index=False)
""")

md("""
---
## Fase 6: Visualizaciones Ejecutivas y Decisión Final

Generamos los gráficos comparativos finales para presentar a la gerencia:
- **Gráfico 3 (Boxplot + Zoom):** Distribución de las tasas de pérdida entre réplicas para los 3 escenarios frente al umbral objetivo del **0.1 %**.
- **Gráfico 4 (IC 95 % y Tiempos de Espera):** Comparación de intervalos de confianza de pérdida y perfil de latencias (Media, P99 y Máximo observado frente al límite de **30 s**).
""")

code("""
# ============================================================
# GRÁFICO 3: BOXPLOT DE RÉPLICAS Y COMPARACIÓN CONTRA LÍMITE 0.1%
# ============================================================
orden = list(ESCENARIOS.keys())
etiquetas_cortas = ["A: 500\\nsin reintentos", "B: 500\\ncon backoff", "C: 1000\\nsin reintentos"]

fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# Panel izquierdo: Comparación global (A, B, C)
axes[0].boxplot([resultados.loc[resultados["escenario"] == k, "perdida_pct"] for k in orden],
                tick_labels=etiquetas_cortas)
axes[0].axhline(0.1, color='crimson', ls='--', lw=2, label='Meta máxima: 0.1 %')
axes[0].set_title('Gráfico 3A: Tasa de Pérdida por Réplica (Vista General)')
axes[0].set_ylabel('Correos perdidos (%)')
axes[0].legend()

# Panel derecho: Zoom sobre Escenario B + IC95%
datos_b = resultados.loc[resultados["escenario"] == orden[1], "perdida_pct"]
row_b = resumen.loc[resumen["Escenario"] == orden[1]].iloc[0]
axes[1].boxplot([datos_b], tick_labels=["Escenario B\\n(500 + Backoff)"])
axes[1].axhline(row_b["Pérdida media (%)"], color='navy', ls='-', lw=2,
                label=f'Media B = {row_b["Pérdida media (%)"]:.5f}% (IC95: [{row_b["IC95 inf (%)"]:.5f}, {row_b["IC95 sup (%)"]:.5f}])')
axes[1].set_title(f'Gráfico 3B: Zoom Escenario B (N={int(row_b["Réplicas (N)"])}, err.={row_b["Error rel. pérdida (%)"]:.2f}% << meta 0.1%)')
axes[1].set_ylabel('Correos perdidos (%)')
axes[1].set_ylim(-0.0005, max(0.013, datos_b.max() * 1.18))
axes[1].legend(fontsize=8.5, loc='upper right')

plt.tight_layout()
plt.savefig('grafico_3_boxplot_replicas.png', dpi=150)
plt.show()
""")

code("""
# ============================================================
# GRÁFICO 4: INTERVALO DE CONFIANZA Y PERFIL DE TIEMPOS EN COLA
# ============================================================
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# Panel izquierdo: Pérdida media con barras de IC 95%
x_idx = np.arange(len(orden))
medias = [resumen.loc[resumen["Escenario"] == k, "Pérdida media (%)"].values[0] for k in orden]
ic_err = [resumen.loc[resumen["Escenario"] == k, "IC95 sup (%)"].values[0] - m for k, m in zip(orden, medias)]
colores = ['#d9534f', '#2ca02c', '#f0ad4e']

bars = axes[0].bar(x_idx, medias, yerr=ic_err, capsize=6, color=colores, edgecolor='black', alpha=0.85)
axes[0].axhline(0.1, color='crimson', ls='--', lw=2, label='Meta < 0.1 %')
axes[0].set_xticks(x_idx)
axes[0].set_xticklabels(etiquetas_cortas)
axes[0].set_ylim(0, 9.2)
axes[0].set_title('Gráfico 4A: Pérdida Media e IC del 95 % por Escenario')
axes[0].set_ylabel('Tasa de pérdida (%)')
axes[0].legend(loc='upper center')
for bar, val in zip(bars, medias):
    axes[0].text(bar.get_x() + bar.get_width()/2, val + 0.25, f'{val:.4f}%', ha='center', fontweight='bold', fontsize=9)

# Panel derecho: Perfil de espera (Media, P99, Máximo SMTP) vs límite 30s
w_mean = [resumen.loc[resumen["Escenario"] == k, "Espera media (s)"].values[0] for k in orden]
w_p99 = [resumen.loc[resumen["Escenario"] == k, "P99 espera (s)"].values[0] for k in orden]
w_smtp_max = [resumen.loc[resumen["Escenario"] == k, "Máx SMTP obs (s)"].values[0] for k in orden]

width = 0.25
axes[1].bar(x_idx - width, w_mean, width=width, label='Espera media total (s)', color='steelblue', edgecolor='black')
axes[1].bar(x_idx, w_p99, width=width, label='Percentil 99 total (s)', color='goldenrod', edgecolor='black')
b_max = axes[1].bar(x_idx + width, w_smtp_max, width=width, label='Máximo cola SMTP obs. (s)', color='darkorange', edgecolor='black')
axes[1].axhline(30.0, color='crimson', ls='--', lw=2, label='Límite SLA: 30 s')
axes[1].set_xticks(x_idx)
axes[1].set_xticklabels(etiquetas_cortas)
axes[1].set_ylim(0, max(38.5, max(w_smtp_max) * 1.12))
axes[1].set_title('Gráfico 4B: Latencias de Cola Observadas vs Límite 30 s')
axes[1].set_ylabel('Tiempo (segundos)')
axes[1].legend(fontsize=8.5, loc='upper left')
for bar, val in zip(b_max, w_smtp_max):
    axes[1].text(bar.get_x() + bar.get_width()/2, val + 0.6, f'{val:.1f}s', ha='center', fontsize=8.5, fontweight='bold')

plt.tight_layout()
plt.savefig('grafico_4_ic_y_latencias.png', dpi=150)
plt.show()
""")

code("""
# ============================================================
# EVALUACIÓN AUTOMÁTICA DE CRITERIOS Y VEREDICTO FINAL
# ============================================================
candidatos_loss = resumen[
    (resumen["IC95 sup (%)"] < 0.1) &
    (resumen["Cumple 5%"] == "CUMPLE") &
    (resumen["P99 espera (s)"] < 30.0)
]

print("=" * 72)
print("RECOMENDACIÓN A GERENCIA — NOTIFYBOLIVIA (PROYECTO P09)")
print("=" * 72)
if len(candidatos_loss) > 0:
    ganador = candidatos_loss.sort_values("Pérdida media (%)").iloc[0]
    cumplimiento_30 = 100.0 * (1.0 - ganador["Viol. Total >=30s"] / ganador["Correos observados"])
    print(f"✅ DECISIÓN: APROBAR {ganador['Escenario']} (única alternativa viable)")
    print(f"   - Pérdida media: {ganador['Pérdida media (%)']:.5f}% (IC95: [{ganador['IC95 inf (%)']:.5f}%, {ganador['IC95 sup (%)']:.5f}%] << 0.1%)")
    print(f"   - Precisión estadística: error relativo = {ganador['Error rel. pérdida (%)']:.2f}% <= 5.0% (N={int(ganador['Réplicas (N)'])} réplicas)")
    print(f"   - Espera media total: {ganador['Espera media (s)']:.4f} s | P99 total: {ganador['P99 espera (s)']:.2f} s << 30.0 s")
    print(f"   - Cumplimiento SLA < 30 s: {cumplimiento_30:.6f}% en {int(ganador['Correos observados']):,} correos observados")
    if ganador["Viol. SMTP >=30s"] > 0 or ganador["Viol. Total >=30s"] > 0:
        print(f"   - Honestidad técnica (cola extrema): en {int(ganador['Correos observados']):,} correos, {int(ganador['Viol. Total >=30s'])} evento aislado")
        print(f"     superó 30 s (máx. SMTP={ganador['Máx SMTP obs (s)']:.2f} s, máx. total={ganador['Máx Total obs (s)']:.2f} s) debido a la cola")
        print("     no acotada de la distribución exponencial tras múltiples reintentos; mitigable con timeout o 3er worker.")
else:
    print("❌ DECISIÓN: Ningún escenario cumple los objetivos de pérdida y precisión.")
""")

md(r"""
---
## Conclusión Ejecutiva (Máximo 200 palabras)

Se recomienda **APROBAR el Escenario B (cola de 500 mensajes con *backoff* exponencial)** y rechazar tanto mantener la cola actual (Escenario A) como ampliarla a 1,000 mensajes sin reintentos (Escenario C).

En régimen estacionario (validado con el método de Welch descartando 2,000 llegadas iniciales), ampliar la cola sin reintentos no resuelve el problema: los Escenarios A y C pierden **7.991 %** y **7.998 %** respectivamente (IC 95 % ~8.0 %), pues con 2 servidores SMTP ($\rho = 66.7\%$) la cola nunca supera 500 mensajes; las pérdidas ocurren por *rate limiting* ($p = 0.08$) sin recuperación.

El **Escenario B** (515 réplicas independientes, 51,500,000 correos observados) reduce la pérdida media a **0.00424 %** (IC 95 %: $[0.00406\%, 0.00442\%]$, error relativo **4.24 % $\le 5\%$**), cumpliendo holgadamente la meta $< 0.1\%$. La espera media es **0.575 s** y el percentil 99 es **3.98 s** ($< 30\text{ s}$), con **99.999998 %** de cumplimiento del umbral de 30 s. Con rigor técnico, se reporta un único evento extremo aislado en 51.5 millones de correos (máx. SMTP 34.68 s, total 41.68 s), mitigable en producción añadiendo *jitter* o un tercer servidor en picos extremos.
""")

nb['cells'] = cells
nb['metadata'] = {
    "kernelspec": {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3"
    },
    "language_info": {
        "name": "python",
        "version": "3.12"
    }
}

out_path = r"C:\Users\ASUS\.gemini\antigravity\scratch\proyecto_simulacion_mod600\proyecto_flores_luis.ipynb"
with open(out_path, "w", encoding="utf-8") as f:
    nbf.write(nb, f)
print("Notebook escrito:", out_path)
