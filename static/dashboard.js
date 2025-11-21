// static/dashboard.js
document.addEventListener("DOMContentLoaded", function() {
  const fetchBtn = document.getElementById("fetch");
  const downloadBtn = document.getElementById("download");
  const customer = document.getElementById("customer");
  const start = document.getElementById("start");
  const end = document.getElementById("end");
  const kpisArea = document.getElementById("kpisArea");

  fetchBtn.addEventListener("click", async () => {
    const payload = { customer: customer.value, start_date: start.value, end_date: end.value };
    kpisArea.innerHTML = "Loading...";
    const resp = await fetch("/api/get-kpis", {
      method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(payload)
    });
    const data = await resp.json();
    if (data.error) {
      kpisArea.innerHTML = "Error: " + data.error;
      return;
    }
    const rows = data.rows;
    if (!rows || rows.length === 0) {
      kpisArea.innerHTML = "No data";
      return;
    }
    let html = "<table style='width:100%;border-collapse:collapse'><thead><tr><th>Date</th><th>Daily</th><th>MTD</th><th>YTD</th><th>PLF%</th></tr></thead><tbody>";
    for (const r of rows) {
      html += `<tr><td>${r.date}</td><td>${r.daily}</td><td>${r.mtd}</td><td>${r.ytd}</td><td>${r.plf ?? '-'}</td></tr>`;
    }
    html += "</tbody></table>";
    kpisArea.innerHTML = html;
  });

  if (downloadBtn) {
    downloadBtn.addEventListener("click", async () => {
      const payload = { customer: customer.value, start_date: start.value, end_date: end.value };
      const resp = await fetch("/download-report", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify(payload)
      });
      if (!resp.ok) {
        const err = await resp.json();
        alert("Download error: " + (err.error || resp.statusText));
        return;
      }
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${customer.value}_DGR_${start.value}_to_${end.value}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    });
  }
});
