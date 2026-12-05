/**
 * HeaLU Modular Live Sensor Data Provider & Chart Streamer
 * Designed so simulated providers can be swapped with ESP32 WebSocket/REST streams.
 */
class SensorDataProvider {
  constructor(initialLatest) {
    this.mode = 'resting';
    this.battery = initialLatest.battery || 86;
    this.steps = initialLatest.steps || 4200;
    this.hr = initialLatest.heart_rate || 74;
    this.spo2 = initialLatest.spo2 || 98.2;
    this.temp = initialLatest.body_temperature || 36.7;
    this.sysBp = initialLatest.systolic_bp || 118;
    this.diaBp = initialLatest.diastolic_bp || 76;
  }

  setMode(mode) {
    this.mode = mode;
  }

  nextPacket() {
    if (this.mode === 'resting') {
      this.hr = this._clamp(Math.round(this.hr + (Math.random() - 0.5) * 4), 64, 84);
      this.spo2 = Number(this._clamp(this.spo2 + (Math.random() - 0.5) * 0.4, 96.8, 99.4).toFixed(1));
      this.temp = Number(this._clamp(this.temp + (Math.random() - 0.5) * 0.1, 36.4, 36.9).toFixed(1));
      this.sysBp = this._clamp(Math.round(118 + (Math.random() - 0.5) * 6), 112, 126);
      this.diaBp = this._clamp(Math.round(76 + (Math.random() - 0.5) * 4), 70, 82);
      this.steps += Math.floor(Math.random() * 4);
    } else if (this.mode === 'exercise') {
      this.hr = this._clamp(Math.round(116 + (Math.random() - 0.5) * 14), 102, 134);
      this.spo2 = Number(this._clamp(97.5 + (Math.random() - 0.5) * 0.8, 96.2, 99.3).toFixed(1));
      this.temp = Number(this._clamp(37.1 + (Math.random() - 0.5) * 0.2, 36.8, 37.5).toFixed(1));
      this.sysBp = this._clamp(Math.round(134 + (Math.random() - 0.5) * 8), 124, 142);
      this.diaBp = this._clamp(Math.round(82 + (Math.random() - 0.5) * 4), 76, 88);
      this.steps += Math.floor(Math.random() * 18 + 8);
    } else if (this.mode === 'abnormal') {
      this.hr = this._clamp(Math.round(138 + (Math.random() - 0.4) * 12), 128, 154);
      this.spo2 = Number(this._clamp(89.2 + (Math.random() - 0.5) * 1.4, 87.5, 92.2).toFixed(1));
      this.temp = Number(this._clamp(38.6 + (Math.random() - 0.5) * 0.4, 38.1, 39.4).toFixed(1));
      this.sysBp = 152;
      this.diaBp = 96;
    }

    this.battery = Math.max(5, Number((this.battery - 0.02).toFixed(2)));
    return {
      heart_rate: this.hr,
      spo2: this.spo2,
      body_temperature: this.temp,
      systolic_bp: this.sysBp,
      diastolic_bp: this.diaBp,
      steps: this.steps,
      activity_status: this.mode === 'exercise' ? 'active' : 'resting',
      battery_percentage: Math.round(this.battery),
      is_simulated: true,
    };
  }

  _clamp(val, min, max) {
    return Math.min(max, Math.max(min, val));
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const bootEl = document.getElementById('live-monitor-boot');
  if (!bootEl) return;

  const initial = JSON.parse(bootEl.textContent);
  const provider = new SensorDataProvider({ ...initial.latest, battery: initial.battery });

  let streaming = true;
  let persistEnabled = true;
  let autoEmergency = false;
  let tickCount = 0;

  const toggleBtn = document.getElementById('toggle-stream-btn');
  const modeSelect = document.getElementById('sim-mode-select');
  const persistCheckbox = document.getElementById('persist-db-toggle');
  const autoEmCheckbox = document.getElementById('auto-emergency-toggle');
  const packetLogBody = document.getElementById('live-packet-log');

  const hrCtx = document.getElementById('liveHrChart');
  const spo2TempCtx = document.getElementById('liveSpo2TempChart');

  const hrChart = new Chart(hrCtx, {
    type: 'line',
    data: {
      labels: [...initial.labels],
      datasets: [{
        label: 'Heart Rate (BPM)',
        data: [...initial.heart_rates],
        borderColor: '#fb7185',
        backgroundColor: 'rgba(251, 113, 133, 0.16)',
        tension: 0.35,
        fill: true,
        pointRadius: 3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 250 },
      plugins: { legend: { labels: { color: '#94a3b8' } } },
      scales: {
        x: { ticks: { color: '#64748b', maxTicksLimit: 8 }, grid: { color: 'rgba(148,163,184,0.08)' } },
        y: { ticks: { color: '#fb7185' }, grid: { color: 'rgba(148,163,184,0.08)' }, suggestedMin: 45, suggestedMax: 150 },
      },
    },
  });

  const spo2TempChart = new Chart(spo2TempCtx, {
    type: 'line',
    data: {
      labels: [...initial.labels],
      datasets: [
        {
          label: 'SpO2 (%)',
          data: [...initial.spo2],
          borderColor: '#06b6d4',
          backgroundColor: 'rgba(6, 182, 212, 0.12)',
          tension: 0.35,
          yAxisID: 'y',
        },
        {
          label: 'Temperature (°C)',
          data: [...initial.temperatures],
          borderColor: '#f59e0b',
          tension: 0.35,
          yAxisID: 'y1',
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 250 },
      plugins: { legend: { labels: { color: '#94a3b8' } } },
      scales: {
        x: { ticks: { color: '#64748b', maxTicksLimit: 8 }, grid: { color: 'rgba(148,163,184,0.08)' } },
        y: { position: 'left', ticks: { color: '#06b6d4' }, grid: { color: 'rgba(148,163,184,0.08)' }, suggestedMin: 86, suggestedMax: 100 },
        y1: { position: 'right', ticks: { color: '#f59e0b' }, grid: { drawOnChartArea: false }, suggestedMin: 35, suggestedMax: 40 },
      },
    },
  });

  function classifyPacket(pkt) {
    const reasons = [];
    let status = 'normal';
    if (pkt.heart_rate < 45 || pkt.heart_rate > 135) { status = 'critical'; reasons.push(`Critical HR ${pkt.heart_rate} BPM`); }
    else if (pkt.heart_rate < 55 || pkt.heart_rate > 105) { status = 'warning'; reasons.push(`Elevated HR ${pkt.heart_rate} BPM`); }

    if (pkt.spo2 < 90) { status = 'critical'; reasons.push(`Critical SpO2 ${pkt.spo2}%`); }
    else if (pkt.spo2 < 95) { if (status !== 'critical') status = 'warning'; reasons.push(`Low SpO2 ${pkt.spo2}%`); }

    if (pkt.body_temperature >= 39.0) { status = 'critical'; reasons.push(`High Temp ${pkt.body_temperature}°C`); }
    else if (pkt.body_temperature >= 37.6) { if (status !== 'critical') status = 'warning'; reasons.push(`Fever Temp ${pkt.body_temperature}°C`); }

    return { status, reasons };
  }

  function updateUI(pkt, status, reasons, timeStr) {
    document.getElementById('live-hr-val').textContent = pkt.heart_rate;
    document.getElementById('live-spo2-val').textContent = pkt.spo2.toFixed(1);
    document.getElementById('live-temp-val').textContent = pkt.body_temperature.toFixed(1);
    document.getElementById('live-bp-val').textContent = `${pkt.systolic_bp}/${pkt.diastolic_bp}`;
    document.getElementById('live-steps-val').textContent = pkt.steps;
    document.getElementById('live-battery-val').textContent = `${pkt.battery_percentage}%`;
    document.getElementById('live-last-tick').textContent = timeStr;

    const statusBadge = document.getElementById('live-overall-badge');
    statusBadge.className = `badge badge-${status}`;
    statusBadge.innerHTML = `<span class="status-dot ${status}"></span> ${status.toUpperCase()}`;

    const anomalyBanner = document.getElementById('live-anomaly-alert');
    if (status === 'normal') {
      anomalyBanner.style.display = 'none';
    } else {
      anomalyBanner.style.display = 'flex';
      document.getElementById('live-anomaly-text').textContent = reasons.join(' • ');
    }

    // Push to charts (sliding window 22 points)
    const pushPoint = (chart, label, values) => {
      chart.data.labels.push(label);
      values.forEach((v, idx) => chart.data.datasets[idx].data.push(v));
      if (chart.data.labels.length > 22) {
        chart.data.labels.shift();
        chart.data.datasets.forEach((ds) => ds.data.shift());
      }
      chart.update();
    };
    pushPoint(hrChart, timeStr, [pkt.heart_rate]);
    pushPoint(spo2TempChart, timeStr, [pkt.spo2, pkt.body_temperature]);

    // Prepend packet row
    if (packetLogBody) {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td class="mono">${timeStr}</td>
        <td class="mono">${pkt.heart_rate} BPM</td>
        <td class="mono">${pkt.spo2.toFixed(1)}%</td>
        <td class="mono">${pkt.body_temperature.toFixed(1)}°C</td>
        <td class="mono">${pkt.systolic_bp}/${pkt.diastolic_bp}</td>
        <td><span class="badge badge-${status}">${status.toUpperCase()}</span></td>
        <td><span class="badge badge-sim">Simulated</span></td>
      `;
      packetLogBody.prepend(tr);
      while (packetLogBody.children.length > 10) {
        packetLogBody.removeChild(packetLogBody.lastChild);
      }
    }
  }

  async function persistPacket(pkt) {
    try {
      const resp = await fetch('/api/readings/ingest/', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': window.HeaLU.getCsrfToken(),
        },
        body: JSON.stringify({
          ...pkt,
          create_alert: true,
          auto_emergency: autoEmergency,
        }),
      });
      const res = await resp.json();
      if (res.emergency) {
        window.HeaLU.triggerEmergency('abnormal_hr', true, pkt);
      }
    } catch (e) {
      console.warn('Background telemetry save skipped:', e);
    }
  }

  async function tick(forcePersist = false) {
    const pkt = provider.nextPacket();
    const { status, reasons } = classifyPacket(pkt);
    const timeStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    updateUI(pkt, status, reasons, timeStr);
    tickCount += 1;
    if (persistEnabled && (forcePersist || status !== 'normal' || tickCount % 4 === 0)) {
      await persistPacket(pkt);
    }
  }

  modeSelect.addEventListener('change', (e) => {
    provider.setMode(e.target.value);
    tick(true);
  });

  persistCheckbox.addEventListener('change', (e) => {
    persistEnabled = e.target.checked;
  });

  autoEmCheckbox.addEventListener('change', (e) => {
    autoEmergency = e.target.checked;
  });

  toggleBtn.addEventListener('click', () => {
    streaming = !streaming;
    toggleBtn.innerHTML = streaming
      ? '<i data-lucide="pause"></i> Pause Stream'
      : '<i data-lucide="play"></i> Resume Stream';
    window.HeaLU.initLucide();
  });

  document.getElementById('inject-sample-btn').addEventListener('click', () => tick(true));

  setInterval(() => {
    if (streaming) tick(false);
  }, 2500);
});
