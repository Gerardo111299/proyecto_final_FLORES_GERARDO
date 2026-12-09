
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
