/* Controlador principal — Benchline Monitor v1.0.0 (KLION / IncliNalysis) */

let state = { sites: [], current: null, analysis: null };
const charts = {};
let siteMap = null;
let mapLayer = null;

function $(id) { return document.getElementById(id); }
function setStatus(msg) { $("statusMsg").textContent = msg; }

function initMenus() {
  document.querySelectorAll(".menu-btn").forEach(btn => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      const item = btn.closest(".menu-item");
      const open = item.classList.contains("open");
      closeMenus();
      if (!open) item.classList.add("open");
    });
  });
  document.addEventListener("click", closeMenus);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { closeMenus(); closeHelp(); }
    else if (e.key === "F1") { e.preventDefault(); openHelp("guide"); }
    else if (e.key === "F5" || (e.ctrlKey && e.key.toLowerCase() === "s")) { e.preventDefault(); saveAndAnalyze(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "d") { e.preventDefault(); toggleTheme(); }
    else if (e.ctrlKey && e.key.toLowerCase() === "p") { e.preventDefault(); switchTab("report"); refreshPreview(); }
    else if (e.altKey && ["1","2","3","4","5","6"].includes(e.key)) {
      e.preventDefault();
      switchTab(["tarp","inc","fukuzono","pz","settle","report"][parseInt(e.key, 10) - 1]);
    }
  });
}
function closeMenus() { document.querySelectorAll(".menu-item.open").forEach(x => x.classList.remove("open")); }

function toggleTheme() {
  const next = (document.documentElement.getAttribute("data-theme") || "light") === "light" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("monitor_theme", next);
  if (state.analysis) renderAll();
}

function switchTab(name) {
  closeMenus();
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === `tab-${name}`));
  setTimeout(() => {
    Object.values(charts).forEach(ch => ch && ch.resize());
    if (name === "tarp" && siteMap) siteMap.invalidateSize();
    if (name === "report") refreshPreview();
  }, 60);
}

async function boot() {
  const th = localStorage.getItem("monitor_theme");
  if (th) document.documentElement.setAttribute("data-theme", th);
  initMenus();
  await reloadSiteList();
  if (state.sites.length) await selectSite(state.sites[0].id);
}

async function reloadSiteList() {
  const d = await (await fetch("/api/sites")).json();
  state.sites = d.sites || [];
  $("siteSelect").innerHTML = state.sites.map(s => `<option value="${s.id}">${s.name}</option>`).join("");
  if (state.current) $("siteSelect").value = state.current.id;
}

async function selectSite(id) {
  const d = await (await fetch(`/api/sites/${id}`)).json();
  state.current = d.site;
  state.analysis = d.analysis;
  $("siteSelect").value = id;
  populateControls();
  renderAll();
  setStatus(`Sitio activo: ${state.current.name}`);
}

async function loadPreset(key) {
  closeMenus();
  const d = await (await fetch(`/api/presets/${key}`, { method: "POST" })).json();
  state.current = d.site;
  state.analysis = d.analysis;
  await reloadSiteList();
  populateControls();
  renderAll();
  setStatus(`Red preset cargada: ${d.site.name}`);
}

function populateControls() {
  const s = state.current;
  const th = s.tarp_thresholds || {};
  $("thIncY").value = (th.inc_disp_mm || {}).yellow ?? 15;
  $("thIncO").value = (th.inc_disp_mm || {}).orange ?? 30;
  $("thIncR").value = (th.inc_disp_mm || {}).red ?? 50;
  $("thPzR").value = (th.pz_ru || {}).red ?? 0.48;

  const incs = s.inclinometers || [];
  $("incSelect").innerHTML = incs.map((x, i) => `<option value="${i}">${x.id} — ${x.name}</option>`).join("");
  if (incs.length) {
    $("incAz").value = incs[0].azimuth_a_deg ?? 0;
    $("incFix").value = incs[0].fixity || "bottom";
    $("incChkLim").value = incs[0].checksum_limit ?? 50;
    $("incAutoBias").checked = Boolean(incs[0].auto_bias_correction);
  }

  const rc = s.report_config || {};
  $("repTpl").value = rc.template_style || "boletin_auscultacion_klion";
  $("repCompany").value = rc.company_name || "Benchline Auscultacion";
  $("sName").value = s.name || "";
  $("sClient").value = s.client || "";
  $("sLoc").value = s.location || "";
  $("repCode").value = rc.project_code || "";
  $("repEng").value = rc.engineer_name || "";
  $("repRevBy").value = rc.reviewer_name || "";
  $("repAppBy").value = rc.approver_name || "";
  $("repNotes").value = rc.notes || "";
}

function collectPayload() {
  const s = state.current;
  s.name = $("sName").value.trim() || s.name;
  s.client = $("sClient").value.trim();
  s.location = $("sLoc").value.trim();
  s.tarp_thresholds = s.tarp_thresholds || {};
  s.tarp_thresholds.inc_disp_mm = {
    yellow: parseFloat($("thIncY").value || "15"),
    orange: parseFloat($("thIncO").value || "30"),
    red: parseFloat($("thIncR").value || "50"),
  };
  s.tarp_thresholds.pz_ru = {
    ...(s.tarp_thresholds.pz_ru || { yellow: 0.28, orange: 0.36 }),
    red: parseFloat($("thPzR").value || "0.48"),
  };

  const idx = parseInt($("incSelect").value || "0", 10);
  if ((s.inclinometers || [])[idx]) {
    s.inclinometers[idx].azimuth_a_deg = parseFloat($("incAz").value || "0");
    s.inclinometers[idx].fixity = $("incFix").value;
    s.inclinometers[idx].checksum_limit = parseFloat($("incChkLim").value || "50");
    s.inclinometers[idx].auto_bias_correction = $("incAutoBias").checked;
  }

  s.report_config = {
    ...(s.report_config || {}),
    template_style: $("repTpl").value,
    company_name: $("repCompany").value.trim(),
    client_name: s.client,
    location: s.location,
    project_code: $("repCode").value.trim(),
    engineer_name: $("repEng").value.trim(),
    reviewer_name: $("repRevBy").value.trim(),
    approver_name: $("repAppBy").value.trim(),
    notes: $("repNotes").value.trim(),
  };
  return s;
}

async function saveAndAnalyze() {
  closeMenus();
  const payload = collectPayload();
  const d = await (await fetch(`/api/sites/${payload.id}/analyze`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  })).json();
  state.current = d.site;
  state.analysis = d.analysis;
  await reloadSiteList();
  renderAll();
  setStatus(`Red procesada · Nivel TARP ${state.analysis.tarp.overall_level}`);
}

function toggleAutoBias(val) { $("incAutoBias").checked = val; saveAndAnalyze(); }
function setFixity(m) { $("incFix").value = m; saveAndAnalyze(); }
function triggerCsvImport() { closeMenus(); $("csvInput").click(); }

async function handleCsvFile(input) {
  if (!input.files || !input.files[0]) return;
  const idx = parseInt($("incSelect").value || "0", 10);
  const incId = ((state.current.inclinometers || [])[idx] || {}).id || "INC-01";
  const dt = new Date().toISOString().slice(0, 10);
  const fd = new FormData();
  fd.append("file", input.files[0]);
  const r = await fetch(`/api/sites/${state.current.id}/import-inclinometer-csv?inc_id=${encodeURIComponent(incId)}&date=${dt}`, { method: "POST", body: fd });
  const d = await r.json();
  input.value = "";
  if (!r.ok) { alert(d.detail || "Error importando CSV"); return; }
  state.current = d.site;
  state.analysis = d.analysis;
  renderAll();
  setStatus(`Campaña CSV importada (${d.imported_rows} profundidades) en ${incId}`);
}

function loadB64(input, field) {
  if (!input.files || !input.files[0]) return;
  const rd = new FileReader();
  rd.onload = () => {
    state.current.report_config = state.current.report_config || {};
    state.current.report_config[field] = rd.result;
    setStatus(`Imagen cargada (${field}).`);
  };
  rd.readAsDataURL(input.files[0]);
}

function getChart(id) {
  if (!charts[id]) charts[id] = echarts.init($(id));
  return charts[id];
}

function renderAll() {
  const an = state.analysis;
  const tarp = an.tarp || {};
  const incs = an.inclinometers || [];
  const inc0 = incs[0] || {};
  const pzs = (an.piezometers || {}).piezometers || [];
  const sens = (an.settlements || {}).sensors || [];

  // KPIs
  const lvl = tarp.overall_level || "VERDE";
  $("kpiTarp").innerHTML = `<span class="badge-${lvl}">${lvl}</span>`;
  $("kpiTarpSub").textContent = `V:${tarp.counts?.VERDE||0} · A:${tarp.counts?.AMARILLO||0} · N:${tarp.counts?.NARANJA||0} · R:${tarp.counts?.ROJO||0}`;
  $("kpiIncMax").textContent = `${inc0.latest_max_mm ?? 0} mm`;
  $("kpiIncSub").textContent = `Cizalla Z=${inc0.shear_zone_depth_m ?? 0} m · ${inc0.latest_velocity_mm_day ?? 0} mm/d`;
  $("kpiQc").textContent = inc0.latest_checksum_status || "OK";
  $("kpiQcSub").textContent = inc0.auto_bias_correction ? "Bias-Shift Auto-Mikkelsen" : "Lectura directa ASTM";

  const pzMax = pzs.length ? pzs.reduce((a, b) => (b.latest_u_kpa > a.latest_u_kpa ? b : a), pzs[0]) : null;
  $("kpiPzMax").textContent = pzMax ? `${pzMax.latest_u_kpa} kPa` : "—";
  $("kpiPzSub").textContent = pzMax ? `${pzMax.id} · ru=${pzMax.latest_ru} · NF -${pzMax.latest_water_depth_m} m` : "Sin piezómetros";

  const sMax = sens.length ? sens.reduce((a, b) => (Math.abs(b.latest_mm) > Math.abs(a.latest_mm) ? b : a), sens[0]) : null;
  $("kpiSetMax").textContent = sMax ? `${sMax.latest_mm} mm` : "—";
  const sInfTxt = (sMax && sMax.asaoka && sMax.asaoka.valid) ? `S∞=${sMax.asaoka.s_inf_mm}mm (U=${sMax.asaoka.u_pct}%)` : `Dist. ${an.settlements?.angular_ratio_str || '-'}`;
  $("kpiSetSub").textContent = sInfTxt;

  // Tablero TARP
  $("tarpActionBanner").innerHTML = `<span class="badge-${lvl}">${lvl}</span> &nbsp; ${tarp.overall_action || ""}`;
  document.querySelector("#tarpTable tbody").innerHTML = (tarp.items || []).map(it => `
    <tr>
      <td><strong>${it.instrument_id}</strong></td><td>${it.category}</td><td>${it.metric}</td>
      <td>${it.qc}</td><td><span class="badge-${it.level}">${it.level}</span></td>
    </tr>
  `).join("");

  renderSiteMap(tarp.items || []);
  renderInclinometerTab();
  renderPiezometerTab();
  renderSettlementTab();
}

function renderSiteMap(items) {
  const lat0 = state.current.site_lat || 4.65;
  const lon0 = state.current.site_lon || -74.08;
  if (!siteMap) {
    siteMap = L.map("siteMap", { zoomControl: true }).setView([lat0, lon0], 16);
    // Capa base vectorial/grilla local segura (no depende de red externa)
    L.GridLayer.Debug = L.GridLayer.extend({
      createTile: function () {
        const tile = document.createElement("canvas");
        tile.width = 256; tile.height = 256;
        const ctx = tile.getContext("2d");
        ctx.fillStyle = "#eef2f6"; ctx.fillRect(0, 0, 256, 256);
        ctx.strokeStyle = "#d4dde7"; ctx.lineWidth = 1;
        for (let i = 0; i <= 256; i += 64) {
          ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, 256); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(256, i); ctx.stroke();
        }
        return tile;
      }
    });
    new L.GridLayer.Debug().addTo(siteMap);
    mapLayer = L.layerGroup().addTo(siteMap);
  }
  mapLayer.clearLayers();
  const colorMap = { VERDE: "#15803d", AMARILLO: "#ca8a04", NARANJA: "#ea580c", ROJO: "#dc2626" };
  const pts = [];
  items.forEach(it => {
    if (it.lat == null || it.lon == null) return;
    pts.push([it.lat, it.lon]);
    const col = colorMap[it.level] || "#0f766e";
    L.circleMarker([it.lat, it.lon], { radius: 9, color: "#fff", weight: 2, fillColor: col, fillOpacity: 0.92 })
      .bindPopup(`<strong>${it.instrument_id}</strong> (${it.category})<br/>${it.metric}<br/>Nivel TARP: <strong>${it.level}</strong>`)
      .bindTooltip(`${it.instrument_id} (${it.level})`, { direction: "top", offset: [0, -8] })
      .addTo(mapLayer);
  });
  if (pts.length >= 2) siteMap.fitBounds(pts, { padding: [36, 36], maxZoom: 17 });
  else siteMap.setView([lat0, lon0], 16);
}

function renderInclinometerTab() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3748" : "#e2e8f0";
  const idx = parseInt($("incSelect").value || "0", 10);
  const incRaw = (state.current.inclinometers || [])[idx];
  const inc = (state.analysis.inclinometers || [])[idx];
  if (!inc || inc.error) return;

  $("incAz").value = incRaw.azimuth_a_deg ?? 0;
  $("incFix").value = incRaw.fixity || "bottom";
  $("incChkLim").value = incRaw.checksum_limit ?? 50;
  $("incAutoBias").checked = Boolean(incRaw.auto_bias_correction);

  const pal = ["#94a3b8", "#38bdf8", "#0284c7", "#0f766e", "#d97706", "#be123c"];
  const eps = inc.epochs || [];
  const mkProfileChart = (elId, field, xName, extraLines) => {
    getChart(elId).setOption({
      backgroundColor: "transparent", tooltip: { trigger: "axis" },
      legend: { top: 2, type: "scroll", textStyle: { color: fg, fontSize: 10 } },
      grid: { left: 42, right: 14, top: 32, bottom: 36 },
      xAxis: { type: "value", name: xName, nameLocation: "middle", nameGap: 22, axisLabel: { color: fg, fontSize: 10 }, splitLine: { lineStyle: { color: gridC } } },
      yAxis: { type: "value", inverse: true, name: "Z(m)", axisLabel: { color: fg, fontSize: 10 }, splitLine: { lineStyle: { color: gridC } } },
      series: eps.map((ep, i) => ({
        name: ep.date.slice(5), type: "line", showSymbol: false,
        lineStyle: { width: i === eps.length - 1 ? 2.6 : 1.3, color: pal[i % pal.length] },
        data: (ep.profile || []).map(p => [p[field], p.depth_m]),
        markLine: (i === 0 && extraLines) ? extraLines : undefined,
      })),
    }, true);
  };

  mkProfileChart("chIncCumA", "cum_a_mm", "mm");
  mkProfileChart("chIncIncA", "inc_a_mm", "mm");
  const lim = incRaw.checksum_limit || 50;
  mkProfileChart("chIncChkA", "checksum_a", "u.", {
    silent: true, symbol: "none", lineStyle: { type: "dashed", color: "#dc2626" },
    data: [{ xAxis: lim }, { xAxis: -lim }],
  });

  // Polar A-B
  getChart("chIncPolar").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "item" },
    grid: { left: 44, right: 16, top: 24, bottom: 36 },
    xAxis: { type: "value", name: "Eje B (mm)", nameLocation: "middle", nameGap: 22, axisLabel: { color: fg, fontSize: 10 }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "value", name: "Eje A (mm)", axisLabel: { color: fg, fontSize: 10 }, splitLine: { lineStyle: { color: gridC } } },
    series: [{
      type: "line", symbolSize: 7, lineStyle: { width: 2.2, color: "#0f766e" }, itemStyle: { color: "#be123c" },
      data: eps.map(ep => [ep.top_cum_b_mm, ep.top_cum_a_mm]),
    }],
  }, true);

  // Tabla Checksum QC
  document.querySelector("#incEpochsTable tbody").innerHTML = eps.map(ep => `
    <tr>
      <td><strong>${ep.date}</strong></td><td>${ep.days_from_base}</td>
      <td>${ep.top_cum_a_mm.toFixed(2)}</td><td>${ep.top_cum_b_mm.toFixed(2)}</td>
      <td><strong>${ep.max_resultant_mm.toFixed(2)}</strong></td><td>${ep.shear_zone_depth_m.toFixed(1)}</td>
      <td>${ep.checksum_qc.mean_a} (±${ep.checksum_qc.max_dev_a})</td>
      <td>${ep.bias_note}</td>
      <td><span class="${ep.checksum_qc.status==='OK'?'badge-VERDE':'badge-ROJO'}">${ep.checksum_qc.status}</span></td>
    </tr>
  `).join("");

  // Tab 3: Fukuzono 1/v
  const ts = inc.time_series || [];
  const fuk = inc.fukuzono || {};
  $("fukStatusBox").innerHTML = `<strong>${inc.id} · Estado Fukuzono:</strong> ${fuk.status || "-"} (pendiente 1/v = ${fuk.slope ?? 0})`;
  getChart("chFukDisp").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    legend: { top: 4, textStyle: { color: fg } },
    grid: { left: 50, right: 50, top: 36, bottom: 36 },
    xAxis: { type: "category", data: ts.map(x => x.date), axisLabel: { color: fg } },
    yAxis: [
      { type: "value", name: "Despl. (mm)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
      { type: "value", name: "Vel. (mm/d)", axisLabel: { color: fg }, splitLine: { show: false } },
    ],
    series: [
      { name: "Desplazamiento (mm)", type: "line", yAxisIndex: 0, smooth: true, lineStyle: { width: 2.5, color: "#0f766e" }, data: ts.map(x => x.displacement_mm) },
      { name: "Velocidad (mm/d)", type: "bar", yAxisIndex: 1, barMaxWidth: 24, itemStyle: { color: "#d97706", opacity: 0.7 }, data: ts.map(x => x.velocity_mm_day) },
    ],
  }, true);
  getChart("chFukInv").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    grid: { left: 52, right: 20, top: 20, bottom: 36 },
    xAxis: { type: "value", name: "Días desde lectura cero", nameLocation: "middle", nameGap: 22, axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "value", name: "1/v (d/mm)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    series: [{
      name: "1/v", type: "line", symbolSize: 8, lineStyle: { width: 2.4, color: "#be123c" }, itemStyle: { color: "#be123c" },
      data: ts.filter(x => x.inv_velocity_day_mm !== null).map(x => [x.days, x.inv_velocity_day_mm]),
    }],
  }, true);
}

function renderPiezometerTab() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3748" : "#e2e8f0";
  const pzr = state.analysis.piezometers || {};
  const pzs = pzr.piezometers || [];
  const rain = pzr.rainfall || [];
  const dates = rain.map(r => r.date);
  const cols = ["#0284c7", "#0f766e", "#7c3aed", "#b45309"];

  const series = [
    { name: "Lluvia (mm)", type: "bar", yAxisIndex: 1, itemStyle: { color: "rgba(59,130,246,0.35)" }, data: rain.map(r => r.rain_mm) },
    ...pzs.map((pz, i) => ({
      name: `${pz.id} u(kPa)`, type: "line", yAxisIndex: 0, smooth: true,
      lineStyle: { width: 2.3, color: cols[i % cols.length] },
      data: dates.map(dt => { const hit = (pz.series || []).find(x => x.date === dt); return hit ? hit.u_kpa : null; }),
    })),
  ];
  getChart("chPzRain").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    legend: { top: 4, textStyle: { color: fg } },
    grid: { left: 52, right: 52, top: 38, bottom: 36 },
    xAxis: { type: "category", data: dates, axisLabel: { color: fg } },
    yAxis: [
      { type: "value", name: "u (kPa)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
      { type: "value", inverse: true, name: "Lluvia (mm)", axisLabel: { color: fg }, splitLine: { show: false } },
    ],
    series,
  }, true);

  document.querySelector("#pzSummaryTable tbody").innerHTML = pzs.map(pz => `
    <tr>
      <td><strong>${pz.id}</strong></td><td style="text-align:left">${pz.name}</td><td>${pz.type.toUpperCase()}</td>
      <td>${pz.tip_depth_m.toFixed(1)}</td><td><strong>${pz.latest_u_kpa.toFixed(1)}</strong></td>
      <td>${pz.latest_delta_u_kpa >= 0 ? "+" : ""}${pz.latest_delta_u_kpa.toFixed(1)}</td>
      <td>${pz.latest_water_depth_m.toFixed(2)}</td><td><strong>${pz.latest_ru.toFixed(3)}</strong></td>
      <td>${pz.corr_rain_7d.toFixed(2)}</td>
    </tr>
  `).join("");
}

function renderSettlementTab() {
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  const fg = isDark ? "#cbd5e1" : "#334155";
  const gridC = isDark ? "#2a3748" : "#e2e8f0";
  const setr = state.analysis.settlements || {};
  const sens = setr.sensors || [];
  const cols = ["#0f766e", "#2563eb", "#b45309"];

  getChart("chSetTime").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "axis" },
    legend: { top: 4, textStyle: { color: fg } },
    grid: { left: 52, right: 20, top: 36, bottom: 36 },
    xAxis: { type: "value", name: "Días", nameLocation: "middle", nameGap: 22, axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "value", inverse: true, name: "S (mm)", axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    series: sens.map((sn, i) => ({
      name: sn.id, type: "line", smooth: true, lineStyle: { width: 2.4, color: cols[i % cols.length] },
      data: (sn.series || []).map(x => [x.days, x.settlement_mm]),
    })),
  }, true);

  const asa = (sens[0] || {}).asaoka || {};
  $("asaokaSummary").innerHTML = `
    <div class="sum-item"><span>Asentamiento Final S∞</span><strong>${asa.valid ? asa.s_inf_mm + " mm" : "N/A"}</strong></div>
    <div class="sum-item"><span>Consolidación U%</span><strong>${asa.valid ? asa.u_pct + " %" : "N/A"}</strong></div>
    <div class="sum-item"><span>Distorsión Angular β</span><strong>${setr.angular_ratio_str || "-"}</strong></div>
  `;
  const maxS = asa.valid ? Math.max(asa.s_inf_mm * 1.1, 20) : 50;
  getChart("chAsaoka").setOption({
    backgroundColor: "transparent", tooltip: { trigger: "item" },
    grid: { left: 50, right: 20, top: 20, bottom: 36 },
    xAxis: { type: "value", name: "S(i-1) mm", max: Math.round(maxS), axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    yAxis: { type: "value", name: "S(i) mm", max: Math.round(maxS), axisLabel: { color: fg }, splitLine: { lineStyle: { color: gridC } } },
    series: [
      { name: "Recta 45°", type: "line", showSymbol: false, lineStyle: { type: "dashed", color: "#94a3b8" }, data: [[0, 0], [maxS, maxS]] },
      { name: "Asaoka", type: "line", symbolSize: 8, lineStyle: { width: 2.2, color: "#be123c" }, data: (asa.points || []).map(p => [p.s_prev, p.s_curr]) },
    ],
  }, true);
}

function exportFile(fmt, tplOverride) {
  closeMenus();
  if (!state.current) return;
  const tpl = tplOverride || $("repTpl").value;
  const qs = fmt === "pdf" ? `?template=${encodeURIComponent(tpl)}` : "";
  window.location.href = `/api/sites/${state.current.id}/export/${fmt}${qs}`;
}

function refreshPreview() {
  if (!state.current) return;
  const tpl = $("repTpl").value;
  $("pdfFrame").src = `/api/sites/${state.current.id}/export/pdf?template=${encodeURIComponent(tpl)}&inline=1&t=${Date.now()}`;
}
async function saveAndPreview() { await saveAndAnalyze(); refreshPreview(); }

window.addEventListener("resize", () => Object.values(charts).forEach(ch => ch && ch.resize()));
window.addEventListener("DOMContentLoaded", boot);
