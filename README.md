# Benchline Monitor v1.0.0

Software técnico de escritorio de código abierto (MIT) para **auscultación e instrumentación geotécnica**, inspirado en el flujo profesional de **KLION (Sisgeo)** e **IncliNalysis (RST)** conforme a **ASTM D6230**.

## Capacidades principales

- **Inclinómetros (ASTM D6230 / IncliNalysis):** reducción bidireccional `A0/A180` y `B0/B180`, Checksums `A0+A180` / `B0+B180` con umbral `±50 u.`, corrección de sesgo **Bias-Shift (Mikkelsen)** manual y automática, rotación azimutal, gráficos sincronizados de 4 paneles (Acumulado, Incremental, Checksum QC, Vector Polar), detección de zona de cizalla y pronóstico de velocidad inversa **Fukuzono (`1/v`)**.
- **Piezómetros de Cuerda Vibrante (VW) y Casagrande:** conversión polinómica desde dígitos `B` (`f²/1000`), corrección térmica y barométrica, nivel freático, exceso `Δu`, relación `ru` y correlación con lluvia antecedente.
- **Celdas de Asentamiento y Consolidación Asaoka (1978):** regresión gráfica `S_i vs S_{i-1}` para `S_∞` y `U%`, más distorsión angular `β = ΔS / L` (Bjerrum / NSR-10).
- **Tablero TARP (KLION) y Mapa Offline:** semáforo normativo (`VERDE / AMARILLO / NARANJA / ROJO`) con mapa interactivo Leaflet y protocolos de respuesta.
- **Entregables:** 3 plantillas PDF corporativas (220 DPI, logos y firmas) + libro Excel formulado de 5 hojas (`.xlsx`).

## Instalación

```bash
pip install geomoni-studio
geomoni-studio
```
