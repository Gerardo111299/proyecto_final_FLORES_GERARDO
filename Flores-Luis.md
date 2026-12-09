# PROYECTO 9 — Servidor de email transaccional
**Estudiante:** FLORES CHOQUE LUIS GERARDO
**Materia:** Simulación (MOD600) — UBI La Paz

## Contexto
La empresa *NotifyBolivia* opera un servidor SMTP que envía correos de confirmación de compra. En hora pico, se generan 200 correos/minuto. El servidor tiene una cola de envío con capacidad para 500 mensajes.

## Problema
Cuando el servidor de destino (Gmail/Outlook) aplica *rate limiting*, los correos se acumulan en la cola. Si la cola supera los 500 mensajes, se pierden correos. Se evalúa implementar una cola de reintentos con *backoff* exponencial.

## Pregunta de decisión
¿Implementar una cola de reintentos con backoff exponencial reduce la tasa de pérdida de correos por debajo del 0.1%, o es necesario aumentar la capacidad de la cola a 1,000 mensajes?

## Variables clave
| Variable | Distribución sugerida | Parámetro |
|----------|----------------------|-----------|
| Tiempo entre llegadas de correos | Exponencial | λ = 3.33 msg/s |
| Tiempo de envío por correo | Exponencial | μ = 0.4s |
| Probabilidad de rate limiting | Bernoulli | p = 0.08 |
| Capacidad de la cola | Determinístico | 500 (actual) vs 1000 (propuesto) |

## Métrica objetivo
- Tasa de pérdida de correos < 0.1%
- Tiempo máximo en cola < 30s

## Entregable de decisión
Recomendar: (a) Mantener cola de 500 sin reintentos, (b) Implementar backoff exponencial, o (c) Aumentar capacidad a 1,000 mensajes.