// static/app.js
document.addEventListener("DOMContentLoaded", function() {
  const customerSelect = document.getElementById("customer");
  const dateInput = document.getElementById("date");
  const generateBtn = document.getElementById("generateBtn");
  const downloadBtn = document.getElementById("downloadBtn");
  const kpisDiv = document.getElementById("kpis");
  const tableContainer = document.getElementById("tableContainer");
  const liveSummary = document.getElementById("liveSummary");

  const tabReport = document.getElementById("tabReport");
  const tabLive = document.getElementById("tabLive");
  const reportSection = document.getElementById("reportSection");
  const liveSection = document.getElementById("liveSection");

  // fill customers from server-rendered list via global template? If not, fetch via / to get embedded list.
  // Simpler: request customers by parsing from the page dataset (we passed server customers in render_template).
  // The server rendered customers into the select via templating injection.
  (function populateCustomers() {
    // server rendered list will be present in a global 'customers' variable if you embed it; fallback:
    fetch("/").then(r => r.text()).then(html => {
      // the server-rendered <select> will be empty; but we can parse the customers from the DOM if server put them in.
      // To be simple, use a heuristic: parse option text nodes if any exist, otherwise set a minimal fallback.
      // NOTE: Flask template already passed customers into page; to keep this simple, populate with a fixed initial set.
      const fallback = ["Imagica","BEL2","Caspro","Dunung","Kasturi","Mauryaa","Paranjape","BEL1","Vinathi_2","Vinathi_3","Vinathi_4","TMD","PGCIL"];
      for (const c of fallback) {
        const opt = document.createElement("option");
        opt.value = c; opt.text = c;
        customerSelect.appendChild(opt);
      }
    });
  })();

  // default date = today
  dateInput.value = new Date().toISOString().slice(0,10);

  generateBtn.addEventListener("click", async () => {
    const cust = customerSelect.value;
    const date = dateInput.value;
    if (!cust || !date) return alert("Select customer and date");
    kpisDiv.innerHTML = "Loading...";
    tableContainer.innerHTML = "";
    const resp = await fetch("/api/generate", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({customer: cust, date: date})
    });
    const data = await resp.json();
    if (data.error) return alert(data.error);
    // show kpis
    kpisDiv.innerHTML = `
      <div class="card">Daily(kWh): ${data.kpis.daily}</div>
      <div class="card">MTD(kWh): ${data.kpis.mtd}</div>
      <div class="card">YTD(kWh): ${data.kpis.ytd}</div>
      <div class="card">PLF%: ${data.kpis.plf_percent}</div>
    `;
    // render table
    const cols = data.columns || (data.table.length ? Object.keys(data.table[0]) : []);
    const table = document.createElement("table");
    table.className = "data-table";
    const thead = document.createElement("thead");
    const hrow = document.createElement("tr");
    for (const c of cols) {
      const th = document.createElement("th"); th.textContent = c; hrow.appendChild(th);
    }
    thead.appendChild(hrow);
    table.appendChild(thead);
    const tbody = document.createElement("tbody");
    for (const r of data.table) {
      const tr = document.createElement("tr");
      for (const c of cols) {
        const td = document.createElement("td"); td.textContent = r[c] ?? "";
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    tableContainer.appendChild(table);
  });

  downloadBtn.addEventListener("click", async () => {
    const cust = customerSelect.value;
    const date = dateInput.value;
    if (!cust || !date) return alert("Select customer and date");
    const resp = await fetch("/api/download-report", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({customer: cust, date: date})
    });
    if (!resp.ok) {
      const err = await resp.json();
      return alert("Download failed: " + (err.error || resp.statusText));
    }
    const blob = await resp.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${cust}_DGR_${date}.xlsx`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  });

  // tabs
  tabReport.addEventListener("click", ()=> {
    tabReport.classList.add("active");
    tabLive.classList.remove("active");
    reportSection.classList.remove("hidden");
    liveSection.classList.add("hidden");
  });
  tabLive.addEventListener("click", ()=> {
    tabLive.classList.add("active");
    tabReport.classList.remove("active");
    reportSection.classList.add("hidden");
    liveSection.classList.remove("hidden");
    fetchLive();
  });

  async function fetchLive() {
    liveSummary.innerHTML = "Loading...";
    const resp = await fetch("/api/live-summary");
    const data = await resp.json();
    if (data.plants) {
      let html = `<div class="card">Total Generation: ${data.total_generation} kWh</div>`;
      html += "<table class='data-table'><thead><tr><th>Plant</th><th>Daily (kWh)</th><th>PLF (%)</th></tr></thead><tbody>";
      for (const p of data.plants) {
        html += `<tr><td>${p.plant}</td><td>${p.daily_kwh}</td><td>${p.plf_percent}</td></tr>`;
      }
      html += "</tbody></table>";
      liveSummary.innerHTML = html;
    } else {
      liveSummary.innerHTML = "No data";
    }
    // auto-refresh every 60s
    setTimeout(fetchLive, 60000);
  }

  // initial live load
  // fetchLive();
});
