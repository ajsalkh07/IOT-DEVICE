document.addEventListener('DOMContentLoaded', () => {
  const dataEl = document.getElementById('analytics-charts-data');
  if (!dataEl || !window.Chart) return;
  const c = JSON.parse(dataEl.textContent);

  const commonOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { labels: { color: '#94a3b8', font: { size: 11.5 } } } },
    scales: {
      x: { ticks: { color: '#64748b', maxTicksLimit: 8 }, grid: { color: 'rgba(148,163,184,0.08)' } },
      y: { ticks: { color: '#94a3b8' }, grid: { color: 'rgba(148,163,184,0.08)' } },
    },
  };

  new Chart(document.getElementById('hrTrendChart'), {
    type: 'line',
    data: {
      labels: c.ts_labels,
      datasets: [{
        label: 'Heart Rate (BPM)',
        data: c.hr_series,
        borderColor: '#fb7185',
        backgroundColor: 'rgba(251, 113, 133, 0.14)',
        fill: true,
        tension: 0.32,
      }],
    },
    options: commonOptions,
  });

  new Chart(document.getElementById('spo2TrendChart'), {
    type: 'line',
    data: {
      labels: c.ts_labels,
      datasets: [{
        label: 'SpO2 (%)',
        data: c.spo2_series,
        borderColor: '#06b6d4',
        backgroundColor: 'rgba(6, 182, 212, 0.14)',
        fill: true,
        tension: 0.32,
      }],
    },
    options: {
      ...commonOptions,
      scales: {
        ...commonOptions.scales,
        y: { ...commonOptions.scales.y, suggestedMin: 90, suggestedMax: 100 },
      },
    },
  });

  new Chart(document.getElementById('tempTrendChart'), {
    type: 'line',
    data: {
      labels: c.ts_labels,
      datasets: [{
        label: 'Body Temp (°C)',
        data: c.temp_series,
        borderColor: '#f59e0b',
        backgroundColor: 'rgba(245, 158, 11, 0.12)',
        fill: true,
        tension: 0.32,
      }],
    },
    options: {
      ...commonOptions,
      scales: {
        ...commonOptions.scales,
        y: { ...commonOptions.scales.y, suggestedMin: 35.5, suggestedMax: 38.5 },
      },
    },
  });

  new Chart(document.getElementById('activityBarChart'), {
    type: 'bar',
    data: {
      labels: c.daily_labels,
      datasets: [{
        label: 'Daily Steps',
        data: c.daily_steps,
        backgroundColor: 'rgba(20, 184, 166, 0.55)',
        borderColor: '#14b8a6',
        borderWidth: 1,
        borderRadius: 6,
      }],
    },
    options: commonOptions,
  });

  new Chart(document.getElementById('weeklyComparisonChart'), {
    type: 'bar',
    data: {
      labels: c.week_labels,
      datasets: [
        {
          label: 'Current 7 Days Avg HR',
          data: c.cur_week_hr,
          backgroundColor: 'rgba(6, 182, 212, 0.65)',
          borderRadius: 6,
        },
        {
          label: 'Previous 7 Days Avg HR',
          data: c.prev_week_hr,
          backgroundColor: 'rgba(148, 163, 184, 0.30)',
          borderRadius: 6,
        },
      ],
    },
    options: commonOptions,
  });
});
