/* Stocker Interactive Dashboard, Charts, Search & Trade Modal JS */

document.addEventListener("DOMContentLoaded", () => {
  initTradeModal();
  initStockSearchFilter();
  initDashboardCharts();
  initPortfolioChart();
  initStockChartModal();
});

function formatUSD(value) {
  return "$" + Number(value || 0).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function initTradeModal() {
  const modalEl = document.getElementById("tradeModal");
  if (!modalEl) return;

  const form = document.getElementById("tradeForm");
  const titleEl = document.getElementById("tradeModalLabel");
  const symbolInput = document.getElementById("tradeSymbolInput");
  const symbolLabel = document.getElementById("tradeStockSymbol");
  const nameLabel = document.getElementById("tradeStockName");
  const priceLabel = document.getElementById("tradeStockPrice");
  const ownedLabel = document.getElementById("tradeSharesOwned");
  const qtyInput = document.getElementById("tradeQuantity");
  const totalLabel = document.getElementById("tradeEstimatedTotal");
  const submitBtn = document.getElementById("tradeSubmitBtn");

  let activePrice = 0;

  function updateEstimate() {
    const qty = Math.max(0, parseInt(qtyInput.value || "0", 10));
    totalLabel.textContent = formatUSD(qty * activePrice);
  }

  qtyInput.addEventListener("input", updateEstimate);

  document.querySelectorAll(".trade-trigger").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.action || "BUY";
      const symbol = btn.dataset.symbol || "";
      const name = btn.dataset.name || "";
      const price = parseFloat(btn.dataset.price || "0");
      const owned = parseInt(btn.dataset.owned || "0", 10);

      activePrice = price;
      symbolInput.value = symbol;
      symbolLabel.textContent = symbol;
      nameLabel.textContent = name;
      priceLabel.textContent = formatUSD(price);
      ownedLabel.textContent = String(owned);
      qtyInput.value = "1";

      if (action === "SELL") {
        form.action = "/stocks/sell";
        titleEl.textContent = `Sell ${symbol}`;
        submitBtn.textContent = "Confirm Sell";
        submitBtn.className = "btn btn-danger px-4 fw-semibold";
        qtyInput.max = String(Math.max(1, owned));
      } else {
        form.action = "/stocks/buy";
        titleEl.textContent = `Buy ${symbol}`;
        submitBtn.textContent = "Confirm Buy";
        submitBtn.className = "btn btn-success px-4 fw-semibold";
        qtyInput.max = "1000000";
      }
      updateEstimate();
    });
  });
}

function initStockSearchFilter() {
  const input = document.getElementById("stockSearchInput");
  const cards = document.querySelectorAll(".stock-card-item");
  if (!input || !cards.length) return;

  input.addEventListener("input", () => {
    const q = input.value.trim().toLowerCase();
    cards.forEach((card) => {
      const text = card.dataset.search || "";
      card.style.display = !q || text.includes(q) ? "" : "none";
    });
  });
}

function buildLineChart(ctx, stock) {
  const history = Array.isArray(stock.price_history) && stock.price_history.length
    ? stock.price_history
    : [stock.price];
  const labels = history.map((_, idx) => `T-${history.length - 1 - idx}`);
  labels[labels.length - 1] = "Now";

  const isUp = history[history.length - 1] >= history[0];
  const color = isUp ? "#10b981" : "#ef4444";

  return new Chart(ctx, {
    type: "line",
    data: {
      labels,
      datasets: [
        {
          label: `${stock.symbol} Price (USD)`,
          data: history,
          borderColor: color,
          backgroundColor: isUp ? "rgba(16, 185, 129, 0.12)" : "rgba(239, 68, 68, 0.12)",
          fill: true,
          tension: 0.35,
          pointRadius: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
      },
      scales: {
        y: {
          ticks: {
            callback: (val) => "$" + val,
          },
        },
      },
    },
  });
}

function buildAllocationChart(ctx, holdings) {
  const palette = ["#2563eb", "#10b981", "#f59e0b", "#8b5cf6", "#ef4444", "#06b6d4", "#ec4899"];
  return new Chart(ctx, {
    type: "doughnut",
    data: {
      labels: holdings.map((h) => h.symbol),
      datasets: [
        {
          data: holdings.map((h) => h.market_value),
          backgroundColor: holdings.map((_, idx) => palette[idx % palette.length]),
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "bottom",
        },
      },
    },
  });
}

function initDashboardCharts() {
  const priceCanvas = document.getElementById("dashboardPriceChart");
  const selectEl = document.getElementById("dashboardStockSelect");
  const stocks = window.STOCKER_STOCKS || [];

  if (priceCanvas && stocks.length && typeof Chart !== "undefined") {
    let chartInstance = buildLineChart(priceCanvas.getContext("2d"), stocks[0]);
    if (selectEl) {
      selectEl.addEventListener("change", () => {
        const selected = stocks.find((s) => s.symbol === selectEl.value);
        if (selected) {
          chartInstance.destroy();
          chartInstance = buildLineChart(priceCanvas.getContext("2d"), selected);
        }
      });
    }
  }

  const allocCanvas = document.getElementById("dashboardAllocationChart");
  const holdings = window.STOCKER_HOLDINGS || [];
  if (allocCanvas && holdings.length && typeof Chart !== "undefined") {
    buildAllocationChart(allocCanvas.getContext("2d"), holdings);
  }
}

function initPortfolioChart() {
  const canvas = document.getElementById("portfolioAllocationChart");
  const holdings = window.STOCKER_HOLDINGS || [];
  if (canvas && holdings.length && typeof Chart !== "undefined") {
    buildAllocationChart(canvas.getContext("2d"), holdings);
  }
}

function initStockChartModal() {
  const modalEl = document.getElementById("chartModal");
  const canvas = document.getElementById("modalStockChart");
  const titleEl = document.getElementById("chartModalTitle");
  const stocks = window.STOCKER_STOCKS || [];
  if (!modalEl || !canvas || typeof Chart === "undefined") return;

  let modalChart = null;
  document.querySelectorAll(".chart-trigger").forEach((btn) => {
    btn.addEventListener("click", () => {
      const symbol = btn.dataset.symbol;
      const stock = stocks.find((s) => s.symbol === symbol);
      if (!stock) return;
      titleEl.textContent = `${stock.symbol} – ${stock.name} Price Trend`;
      if (modalChart) modalChart.destroy();
      modalChart = buildLineChart(canvas.getContext("2d"), stock);
    });
  });
}
