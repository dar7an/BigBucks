/* Charts consume /api/series and /api/compare. Dates are chronological; cumulative is P_t/P_0 − 1. */
const BigBucksCharts = (() => {
  const ink = "#1a3d32";
  const muted = "#5c736b";
  const brand = "#1f5c47";
  const spy = "#3a4d8f";
  const grid = "rgba(26, 61, 50, 0.12)";

  async function getJson(url) {
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    if (!res.ok) throw new Error("Could not load chart data.");
    return res.json();
  }

  function mount(id) {
    const host = document.getElementById(id);
    if (!host) return null;
    host.innerHTML = "";
    const canvas = document.createElement("canvas");
    host.appendChild(canvas);
    return canvas;
  }

  function pct(v) {
    return `${(v * 100).toFixed(0)}%`;
  }

  function defaults() {
    return {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "nearest", intersect: false },
      plugins: {
        legend: { labels: { color: ink, font: { family: "system-ui" } } },
      },
      scales: {
        x: { ticks: { color: muted, maxTicksLimit: 8 }, grid: { color: grid } },
        y: { ticks: { color: muted }, grid: { color: grid } },
      },
    };
  }

  function chart(id, config) {
    const canvas = mount(id);
    if (!canvas || typeof Chart === "undefined") return;
    config.options = { ...defaults(), ...(config.options || {}) };
    new Chart(canvas, config);
  }

  function lineChart(id, labels, datasets, yAsPercent = false) {
    const cfg = {
      type: "line",
      data: { labels, datasets },
    };
    if (yAsPercent) {
      cfg.options = {
        scales: {
          y: { ticks: { color: muted, callback: pct }, grid: { color: grid } },
        },
      };
    }
    chart(id, cfg);
  }

  function lineDataset(label, values, color, width = 2) {
    return {
      label,
      data: values,
      borderColor: color,
      backgroundColor: color,
      pointRadius: 0,
      borderWidth: width,
      tension: 0.08,
    };
  }

  function histogram(values, bins = 30) {
    if (!values.length) return { labels: [], counts: [] };
    const min = Math.min(...values);
    const max = Math.max(...values);
    const span = max - min || 1;
    const counts = Array.from({ length: bins }, () => 0);
    values.forEach((v) => {
      const idx = Math.min(bins - 1, Math.floor(((v - min) / span) * bins));
      counts[idx] += 1;
    });
    const labels = counts.map((_, i) => pct(min + ((i + 0.5) / bins) * span));
    return { labels, counts };
  }

  function regression(x, y) {
    const n = Math.min(x.length, y.length);
    if (n < 2) return [];
    let sx = 0;
    let sy = 0;
    let sxy = 0;
    let sxx = 0;
    for (let i = 0; i < n; i += 1) {
      sx += x[i];
      sy += y[i];
      sxy += x[i] * y[i];
      sxx += x[i] * x[i];
    }
    const denom = n * sxx - sx * sx;
    const slope = denom === 0 ? 0 : (n * sxy - sx * sy) / denom;
    const intercept = (sy - slope * sx) / n;
    return x.map((v) => ({ x: v, y: slope * v + intercept })).sort((a, b) => a.x - b.x);
  }

  async function quote(ticker) {
    const data = await getJson(`/api/series/${encodeURIComponent(ticker)}`);
    const dates = data.dates;
    const prices = data.adj_close;
    const daily = [];
    for (let i = 1; i < prices.length; i += 1) {
      daily.push(prices[i] / prices[i - 1] - 1);
    }
    const dailyDates = dates.slice(1);

    lineChart("plotchart", dates, [lineDataset(ticker, prices, brand)]);
    chart("DailyChangeScatterChart", {
      type: "scatter",
      data: {
        datasets: [{
          label: "Daily return",
          data: daily.map((y, i) => ({ x: i, y })),
          backgroundColor: brand,
          pointRadius: 2,
        }],
      },
      options: {
        scales: {
          x: {
            type: "linear",
            ticks: { color: muted, maxTicksLimit: 8, callback: (v) => dailyDates[v] || "" },
            grid: { color: grid },
          },
          y: { ticks: { color: muted, callback: pct }, grid: { color: grid } },
        },
      },
    });

    const hist = histogram(daily);
    chart("returnHistogram", {
      type: "bar",
      data: { labels: hist.labels, datasets: [{ label: "Count", data: hist.counts, backgroundColor: brand }] },
    });

    chart("autocorrelationChart", {
      type: "scatter",
      data: {
        datasets: [{
          label: "Sessions",
          data: daily.slice(1).map((y, i) => ({ x: daily[i], y })),
          backgroundColor: brand,
          pointRadius: 2,
        }],
      },
      options: {
        scales: {
          x: { title: { display: true, text: "Yesterday", color: muted }, ticks: { color: muted, callback: pct }, grid: { color: grid } },
          y: { title: { display: true, text: "Today", color: muted }, ticks: { color: muted, callback: pct }, grid: { color: grid } },
        },
      },
    });
  }

  async function compare(ticker) {
    const data = await getJson(`/api/compare/${encodeURIComponent(ticker)}`);
    lineChart("comparisonChartSPY", data.dates, [
      lineDataset(ticker, data.a_cum, brand),
      lineDataset("SPY", data.b_cum, spy),
    ], true);
    lineChart("dailyChangeChartSPY", data.daily_dates, [
      lineDataset(ticker, data.a_daily, brand, 1.5),
      lineDataset("SPY", data.b_daily, spy, 1.5),
    ], true);
    chart("scatterChartSPY", {
      type: "scatter",
      data: {
        datasets: [
          {
            label: "Sessions",
            data: data.a_daily.map((y, i) => ({ x: data.b_daily[i], y })),
            backgroundColor: brand,
            pointRadius: 2,
          },
          {
            label: "OLS fit",
            data: regression(data.b_daily, data.a_daily),
            showLine: true,
            borderColor: spy,
            backgroundColor: spy,
            pointRadius: 0,
            borderWidth: 2,
          },
        ],
      },
      options: {
        scales: {
          x: { title: { display: true, text: "SPY", color: muted }, ticks: { color: muted, callback: pct }, grid: { color: grid } },
          y: { title: { display: true, text: ticker, color: muted }, ticks: { color: muted, callback: pct }, grid: { color: grid } },
        },
      },
    });
  }

  function frontier(points, vol, ret, gmv) {
    const canvas = document.getElementById("frontier");
    if (!canvas || typeof Chart === "undefined") return;
    const datasets = [{
      label: "Unconstrained frontier",
      data: (points || []).map(([x, y]) => ({ x, y })),
      showLine: true,
      borderColor: brand,
      backgroundColor: brand,
      pointRadius: 2,
      borderWidth: 2,
    }];
    if (gmv) {
      datasets.push({
        label: "Global min variance",
        data: [{ x: gmv[0], y: gmv[1] }],
        backgroundColor: spy,
        borderColor: spy,
        pointRadius: 6,
      });
    }
    datasets.push({
      label: "Your book",
      data: vol == null || ret == null ? [] : [{ x: vol, y: ret }],
      backgroundColor: "#b42318",
      borderColor: "#b42318",
      pointRadius: 7,
    });
    new Chart(canvas, {
      type: "scatter",
      data: { datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { labels: { color: ink, font: { family: "system-ui" } } } },
        scales: {
          x: { title: { display: true, text: "Annualized volatility", color: muted }, ticks: { color: muted, callback: pct }, grid: { color: grid } },
          y: { title: { display: true, text: "Annualized expected return", color: muted }, ticks: { color: muted, callback: pct }, grid: { color: grid } },
        },
      },
    });
  }

  return { quote, compare, frontier };
})();
