/* Centro de Ayuda y Verificación QA — Benchline Monitor */

function openHelp(tab = "guide") {
  document.getElementById("helpModal").classList.add("open");
  showHelpTab(tab);
}
function closeHelp() {
  document.getElementById("helpModal").classList.remove("open");
}

async function showHelpTab(tab) {
  document.querySelectorAll(".m-tab").forEach((b, i) => {
    b.classList.toggle("active", (i === 0 && tab === "guide") || (i === 1 && tab === "qa") || (i === 2 && tab === "shortcuts"));
  });
  const body = document.getElementById("helpBody");
  if (tab === "guide") {
    body.innerHTML = `
      <h4>1. Procesamiento Inclinométrico (IncliNalysis / ASTM D6230)</h4>
      <ul>
        <li><strong>Doble corrida (A0/A180 y B0/B180):</strong> ΔA = (A0 − A180)/2 · (L/K), eliminando el error cero de la sonda.</li>
        <li><strong>Checksum QC:</strong> Checksum = A0 + A180 (≈ 2·bias). Desviaciones superiores a ±50 unidades señalan errores sistemáticos, lectura saltada o deriva térmica.</li>
        <li><strong>Corrección Bias-Shift (Mikkelsen):</strong> Remueve desplazamientos sistemáticos de sesgo utilizando el tramo profundo estable empotrado o parámetros manuales por campaña.</li>
        <li><strong>Pronóstico Fukuzono (1/v):</strong> Regresión lineal de la velocidad inversa durante aceleración terciaria para estimar días remanentes hasta falla.</li>
      </ul>
      <h4>2. Piezómetros de Cuerda Vibrante y Consolidación Asaoka</h4>
      <ul>
        <li>Conversión directa desde dígitos B (f²/1000) con corrección térmica K<sub>T</sub> y compensación barométrica.</li>
        <li>Asaoka (1978): S<sub>i</sub> = β<sub>0</sub> + β<sub>1</sub>·S<sub>i−1</sub> ⇒ S<sub>∞</sub> = β<sub>0</sub>/(1 − β<sub>1</sub>) y grado de consolidación U%.</li>
      </ul>
      <h4>3. Protocolo de Umbrales TARP (KLION)</h4>
      <p>Evalúa automáticamente todos los sensores en 4 niveles (<strong>VERDE / AMARILLO / NARANJA / ROJO</strong>) con protocolos de respuesta de ingeniería y mapa de obra interactivo.</p>
    `;
  } else if (tab === "qa") {
    body.innerHTML = "<p>Ejecutando verificación analítica ASTM D6230 / Bias-Shift / VW / Asaoka...</p>";
    const r = await fetch("/api/benchmarks/verify");
    const d = await r.json();
    const rows = d.benchmarks.map(b => `
      <tr>
        <td><strong>${b.id}</strong></td><td>${b.case}</td><td><code>${b.ref}</code></td><td><code>${b.calc}</code></td>
        <td><span class="${b.pass ? 'badge-VERDE' : 'badge-ROJO'}">${b.pass ? 'APROBADO' : 'FALLO'}</span></td>
      </tr>`).join("");
    body.innerHTML = `
      <p><strong>Estado Global QA:</strong> <span class="${d.all_passed ? 'badge-VERDE' : 'badge-ROJO'}">${d.all_passed ? '4 / 4 CASOS APROBADOS' : 'REVISAR'}</span></p>
      <table class="data-table"><thead><tr><th>Código</th><th>Caso Analítico</th><th>Referencia</th><th>Calculado</th><th>Estado</th></tr></thead><tbody>${rows}</tbody></table>
    `;
  } else {
    body.innerHTML = `
      <table class="data-table"><thead><tr><th>Atajo</th><th>Acción</th></tr></thead><tbody>
        <tr><td><code>Ctrl + S</code> / <code>F5</code></td><td>Guardar y procesar red completa</td></tr>
        <tr><td><code>Ctrl + P</code></td><td>Actualizar vista previa del Boletín PDF</td></tr>
        <tr><td><code>Ctrl + D</code></td><td>Alternar tema Claro / Oscuro</td></tr>
        <tr><td><code>Alt + 1 .. Alt + 6</code></td><td>Cambiar de módulo (TARP, Inclinómetros, Fukuzono, Piezómetros, Asaoka, Boletín)</td></tr>
        <tr><td><code>F1</code> / <code>Esc</code></td><td>Abrir / cerrar Ayuda y menús</td></tr>
      </tbody></table>
    `;
  }
}
