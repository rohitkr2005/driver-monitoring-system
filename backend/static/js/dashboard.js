(function () {
  let vehicles = [];
  let alerts = [];
  let messages = [];
  let trendChart = null;
  let typeChart = null;
  let autoRefreshTimer = null;

  const headings = {
    overview: "Command Overview",
    vehicles: "Fleet Vehicles",
    alerts: "Live Safety Alerts",
    messages: "Support Inbox",
    setup: "AI Setup & Account",
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatTime(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function severityBadge(sev) {
    const s = (sev || "warning").toLowerCase();
    const cls = s === "critical" ? "badge-critical" : s === "info" ? "badge-info" : "badge-warning";
    return `<span class="badge ${cls}">${escapeHtml(s)}</span>`;
  }

  function statusBadge(status) {
    const s = (status || "active").toLowerCase();
    const cls = s === "active" ? "badge-success" : s === "maintenance" ? "badge-warning" : "badge-muted";
    return `<span class="badge ${cls}">${escapeHtml(s)}</span>`;
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    if (res.status === 401) {
      window.location.href = "/login?next=/dashboard";
      throw new Error("Session expired");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (HTTP ${res.status})`);
    }
    return data;
  }

  // ==================== TABS & SIDEBAR ====================
  const sidebar = document.getElementById("dashSidebar");
  const overlay = document.getElementById("sidebarOverlay");

  function closeSidebar() {
    sidebar?.classList.remove("open");
    overlay?.classList.remove("open");
  }

  document.getElementById("sidebarToggleBtn")?.addEventListener("click", () => {
    sidebar?.classList.toggle("open");
    overlay?.classList.toggle("open");
  });
  overlay?.addEventListener("click", closeSidebar);

  function switchTab(tab) {
    document.querySelectorAll(".dash-nav-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tab);
    });
    ["overview", "vehicles", "alerts", "messages", "setup"].forEach((name) => {
      document.getElementById(`tab-${name}`)?.classList.toggle("hidden", name !== tab);
    });
    const heading = document.getElementById("dashHeading");
    if (heading) heading.textContent = headings[tab] || "Dashboard";
    closeSidebar();
  }

  document.querySelectorAll(".dash-nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.querySelectorAll("[data-switch-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.switchTab));
  });

  // ==================== MODALS ====================
  function openModal(id) {
    document.getElementById(id)?.classList.remove("hidden");
  }
  function closeModal(id) {
    document.getElementById(id)?.classList.add("hidden");
  }
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });

  // ==================== CHARTS ====================
  function renderCharts(stats) {
    if (typeof Chart === "undefined") return;

    const trendCtx = document.getElementById("trendChart");
    if (trendCtx) {
      const labels = (stats.daily_trend || []).map((d) => d.date);
      const values = (stats.daily_trend || []).map((d) => d.count);
      if (trendChart) trendChart.destroy();
      trendChart = new Chart(trendCtx, {
        type: "line",
        data: {
          labels,
          datasets: [
            {
              label: "Alerts",
              data: values,
              borderColor: "#22d3ee",
              backgroundColor: "rgba(34, 211, 238, 0.16)",
              fill: true,
              tension: 0.38,
              pointRadius: 4,
              pointBackgroundColor: "#22d3ee",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { color: "rgba(148,163,184,0.08)" }, ticks: { color: "#94a3b8" } },
            y: {
              beginAtZero: true,
              grid: { color: "rgba(148,163,184,0.08)" },
              ticks: { color: "#94a3b8", precision: 0 },
            },
          },
        },
      });
    }

    const typeCtx = document.getElementById("typeChart");
    if (typeCtx) {
      const items = stats.by_type && stats.by_type.length ? stats.by_type : [{ name: "No Alerts", value: 1 }];
      const hasData = Boolean(stats.by_type && stats.by_type.length);
      if (typeChart) typeChart.destroy();
      typeChart = new Chart(typeCtx, {
        type: "doughnut",
        data: {
          labels: items.map((i) => i.name),
          datasets: [
            {
              data: items.map((i) => i.value),
              backgroundColor: hasData
                ? ["#f43f5e", "#f59e0b", "#a78bfa", "#22d3ee", "#10b981", "#38bdf8"]
                : ["rgba(148,163,184,0.18)"],
              borderWidth: 0,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "66%",
          plugins: {
            legend: {
              position: "bottom",
              labels: { color: "#cbd5e1", padding: 14, boxWidth: 12 },
            },
          },
        },
      });
    }
  }

  // ==================== STATS & OVERVIEW ====================
  async function loadStats() {
    try {
      const stats = await api("/api/stats");
      document.getElementById("kpiVehicles").textContent = stats.total_vehicles ?? 0;
      document.getElementById("kpiActiveVehicles").textContent = stats.active_vehicles ?? 0;
      document.getElementById("kpiTotalAlerts").textContent = stats.total_alerts ?? 0;
      document.getElementById("kpiAlertsToday").textContent = stats.alerts_today ?? 0;
      document.getElementById("kpiCritical").textContent = stats.critical_alerts ?? 0;
      document.getElementById("kpiUnack").textContent = stats.unacknowledged_alerts ?? 0;

      const alertBadge = document.getElementById("navAlertBadge");
      if (alertBadge) {
        const count = stats.unacknowledged_alerts || 0;
        alertBadge.textContent = count;
        alertBadge.classList.toggle("hidden", count === 0);
      }

      const msgBadge = document.getElementById("navMsgBadge");
      if (msgBadge) {
        const count = stats.new_messages || 0;
        msgBadge.textContent = count;
        msgBadge.classList.toggle("hidden", count === 0);
      }

      renderCharts(stats);
      renderRecentAlerts(stats.recent_alerts || []);
    } catch (err) {
      window.sdvToast(err.message, "error");
    }
  }

  function renderRecentAlerts(list) {
    const tbody = document.getElementById("recentAlertsBody");
    if (!tbody) return;
    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No alerts logged yet. Click <strong>+ Simulate Alert</strong> or connect <code>driver_ai.py</code> to see live events.</td></tr>`;
      return;
    }
    tbody.innerHTML = list
      .map(
        (a) => `
      <tr>
        <td class="mono">${escapeHtml(a.vehicle_id)}</td>
        <td><strong>${escapeHtml(a.alert_type)}</strong></td>
        <td>${severityBadge(a.severity)}</td>
        <td style="color:var(--text-400);max-width:240px;">${escapeHtml(a.details || "—")}</td>
        <td style="color:var(--text-400);white-space:nowrap;">${formatTime(a.timestamp)}</td>
        <td>${a.acknowledged ? '<span class="badge badge-success">Reviewed</span>' : '<span class="badge badge-muted">Open</span>'}</td>
        <td>
          ${a.acknowledged ? "—" : `<button class="btn btn-success btn-sm" data-ack="${a.id}">Acknowledge</button>`}
        </td>
      </tr>`
      )
      .join("");
  }

  // ==================== VEHICLES ====================
  async function loadVehicles() {
    try {
      vehicles = await api("/api/vehicles");
      renderVehicles();
    } catch (err) {
      window.sdvToast(err.message, "error");
    }
  }

  function renderVehicles() {
    const tbody = document.getElementById("vehiclesTableBody");
    if (!tbody) return;
    const q = (document.getElementById("vehicleSearch")?.value || "").trim().toLowerCase();
    const st = document.getElementById("vehicleStatusFilter")?.value || "";

    const filtered = vehicles.filter((v) => {
      const matchesQ =
        !q ||
        (v.vehicle_no || "").toLowerCase().includes(q) ||
        (v.dashcam_id || "").toLowerCase().includes(q) ||
        (v.driver_name || "").toLowerCase().includes(q) ||
        (v.vehicle_model || "").toLowerCase().includes(q);
      const matchesS = !st || (v.status || "active") === st;
      return matchesQ && matchesS;
    });

    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No vehicles match your filter. Click <strong>+ Register Vehicle</strong> to add one.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map(
        (v) => `
      <tr>
        <td class="mono"><strong>${escapeHtml(v.vehicle_no)}</strong></td>
        <td class="mono">${escapeHtml(v.dashcam_id)}</td>
        <td>${escapeHtml(v.driver_name || "—")}</td>
        <td>${escapeHtml(v.vehicle_model || "—")}</td>
        <td>${statusBadge(v.status)}</td>
        <td style="color:var(--text-400);white-space:nowrap;">${formatTime(v.created_at)}</td>
        <td>
          <div class="actions-cell">
            <button class="btn btn-secondary btn-sm" data-edit-vehicle="${v.id}">Edit</button>
            <button class="btn btn-danger btn-sm" data-del-vehicle="${v.id}">Delete</button>
          </div>
        </td>
      </tr>`
      )
      .join("");
  }

  function openAddVehicleModal() {
    document.getElementById("vehicleModalTitle").textContent = "Register Vehicle";
    document.getElementById("editVehicleId").value = "";
    document.getElementById("vehicleForm").reset();
    document.getElementById("vehicleModalError").classList.add("hidden");
    openModal("vehicleModal");
  }

  document.getElementById("openAddVehicleBtn")?.addEventListener("click", openAddVehicleModal);
  document.getElementById("openAddVehicleTopBtn")?.addEventListener("click", openAddVehicleModal);
  document.getElementById("vehicleSearch")?.addEventListener("input", renderVehicles);
  document.getElementById("vehicleStatusFilter")?.addEventListener("change", renderVehicles);

  document.getElementById("vehicleForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const errBox = document.getElementById("vehicleModalError");
    errBox.classList.add("hidden");

    const id = document.getElementById("editVehicleId").value;
    const payload = {
      vehicle_no: document.getElementById("vNo").value.trim(),
      dashcam_id: document.getElementById("vCam").value.trim(),
      driver_name: document.getElementById("vDriver").value.trim() || null,
      vehicle_model: document.getElementById("vModel").value.trim() || null,
      status: document.getElementById("vStatus").value,
    };

    try {
      if (id) {
        await api(`/api/vehicles/${id}`, { method: "PUT", body: JSON.stringify(payload) });
        window.sdvToast("Vehicle updated!", "success");
      } else {
        await api("/api/vehicles", { method: "POST", body: JSON.stringify(payload) });
        window.sdvToast("Vehicle registered!", "success");
      }
      closeModal("vehicleModal");
      await Promise.all([loadVehicles(), loadStats()]);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  // ==================== ALERTS ====================
  async function loadAlerts() {
    try {
      alerts = await api("/api/alerts?limit=500");
      renderAlerts();
    } catch (err) {
      window.sdvToast(err.message, "error");
    }
  }

  function filteredAlerts() {
    const q = (document.getElementById("alertSearch")?.value || "").trim().toLowerCase();
    const sev = document.getElementById("alertSeverityFilter")?.value || "";
    const type = document.getElementById("alertTypeFilter")?.value || "";
    const ack = document.getElementById("alertAckFilter")?.value || "";

    return alerts.filter((a) => {
      const mQ =
        !q ||
        (a.vehicle_id || "").toLowerCase().includes(q) ||
        (a.alert_type || "").toLowerCase().includes(q) ||
        (a.details || "").toLowerCase().includes(q);
      const mSev = !sev || (a.severity || "").toLowerCase() === sev;
      const mType = !type || (a.alert_type || "").toUpperCase() === type;
      const mAck = !ack || String(Boolean(a.acknowledged)) === ack;
      return mQ && mSev && mType && mAck;
    });
  }

  function renderAlerts() {
    const tbody = document.getElementById("alertsTableBody");
    if (!tbody) return;
    const list = filteredAlerts();

    if (!list.length) {
      tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No alerts match your current filters.</td></tr>`;
      return;
    }

    tbody.innerHTML = list
      .map(
        (a) => `
      <tr>
        <td class="mono" style="color:var(--text-500);">#${a.id}</td>
        <td class="mono"><strong>${escapeHtml(a.vehicle_id)}</strong></td>
        <td>${escapeHtml(a.alert_type)}</td>
        <td>${severityBadge(a.severity)}</td>
        <td style="color:var(--text-400);max-width:260px;">${escapeHtml(a.details || "—")}</td>
        <td style="color:var(--text-400);white-space:nowrap;">${formatTime(a.timestamp)}</td>
        <td>${a.acknowledged ? '<span class="badge badge-success">Reviewed</span>' : '<span class="badge badge-muted">Open</span>'}</td>
        <td>
          <div class="actions-cell">
            ${a.acknowledged ? "" : `<button class="btn btn-success btn-sm" data-ack="${a.id}">Ack</button>`}
            <button class="btn btn-danger btn-sm" data-del-alert="${a.id}">Delete</button>
          </div>
        </td>
      </tr>`
      )
      .join("");
  }

  ["alertSearch", "alertSeverityFilter", "alertTypeFilter", "alertAckFilter"].forEach((id) => {
    document.getElementById(id)?.addEventListener("input", renderAlerts);
    document.getElementById(id)?.addEventListener("change", renderAlerts);
  });

  document.getElementById("autoRefreshAlerts")?.addEventListener("change", (e) => {
    if (e.target.checked) {
      autoRefreshTimer = setInterval(() => {
        loadAlerts();
        loadStats();
      }, 5000);
      window.sdvToast("Auto-refresh enabled (every 5s)", "info");
    } else if (autoRefreshTimer) {
      clearInterval(autoRefreshTimer);
      autoRefreshTimer = null;
    }
  });

  document.getElementById("exportCsvBtn")?.addEventListener("click", () => {
    const list = filteredAlerts();
    if (!list.length) {
      window.sdvToast("No alerts to export.", "info");
      return;
    }
    const headers = ["id", "vehicle_id", "alert_type", "severity", "details", "acknowledged", "timestamp"];
    const rows = list.map((a) =>
      headers
        .map((h) => `"${String(a[h] ?? "").replace(/"/g, '""')}"`)
        .join(",")
    );
    const csv = [headers.join(","), ...rows].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `safedrive-alerts-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
    window.sdvToast("Exported alerts to CSV!", "success");
  });

  // ==================== SIMULATE ALERT ====================
  document.getElementById("openSimulateBtn")?.addEventListener("click", () => openModal("simulateModal"));
  document.getElementById("openSimulateBtn2")?.addEventListener("click", () => openModal("simulateModal"));

  document.getElementById("simulateForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      vehicle_id: document.getElementById("simVehicle").value.trim(),
      alert_type: document.getElementById("simType").value,
      details: document.getElementById("simDetails").value.trim(),
    };
    try {
      await api("/api/alert", { method: "POST", body: JSON.stringify(payload) });
      closeModal("simulateModal");
      window.sdvToast(`Simulated ${payload.alert_type} alert logged!`, "success");
      await Promise.all([loadAlerts(), loadStats()]);
    } catch (err) {
      window.sdvToast(err.message, "error");
    }
  });

  // ==================== MESSAGES ====================
  async function loadMessages() {
    try {
      messages = await api("/api/contact");
      renderMessages();
    } catch (err) {
      window.sdvToast(err.message, "error");
    }
  }

  function renderMessages() {
    const tbody = document.getElementById("messagesTableBody");
    if (!tbody) return;
    if (!messages.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-state">No contact messages yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = messages
      .map(
        (m) => `
      <tr>
        <td>
          <strong>${escapeHtml(m.name)}</strong><br/>
          <span style="font-size:0.8rem;color:var(--text-400);">${escapeHtml(m.email)}</span>
        </td>
        <td style="max-width:380px;">
          <strong>${escapeHtml(m.subject)}</strong>
          <div style="font-size:0.84rem;color:var(--text-400);margin-top:4px;">${escapeHtml(m.message)}</div>
        </td>
        <td style="color:var(--text-400);white-space:nowrap;">${formatTime(m.created_at)}</td>
        <td>
          <select class="select" style="min-width:120px;padding:6px 10px;" data-msg-status="${m.id}">
            <option value="new" ${m.status === "new" ? "selected" : ""}>New</option>
            <option value="read" ${m.status === "read" ? "selected" : ""}>Read</option>
            <option value="resolved" ${m.status === "resolved" ? "selected" : ""}>Resolved</option>
          </select>
        </td>
        <td>
          <button class="btn btn-danger btn-sm" data-del-msg="${m.id}">Delete</button>
        </td>
      </tr>`
      )
      .join("");
  }

  // ==================== EVENT DELEGATION ====================
  document.addEventListener("click", async (e) => {
    const ackBtn = e.target.closest("[data-ack]");
    if (ackBtn) {
      try {
        await api(`/api/alerts/${ackBtn.dataset.ack}/acknowledge`, { method: "PATCH" });
        window.sdvToast("Alert marked as reviewed.", "success");
        await Promise.all([loadAlerts(), loadStats()]);
      } catch (err) {
        window.sdvToast(err.message, "error");
      }
      return;
    }

    const delAlertBtn = e.target.closest("[data-del-alert]");
    if (delAlertBtn) {
      if (!confirm("Delete this alert record?")) return;
      try {
        await api(`/api/alerts/${delAlertBtn.dataset.delAlert}`, { method: "DELETE" });
        window.sdvToast("Alert deleted.", "success");
        await Promise.all([loadAlerts(), loadStats()]);
      } catch (err) {
        window.sdvToast(err.message, "error");
      }
      return;
    }

    const editVBtn = e.target.closest("[data-edit-vehicle]");
    if (editVBtn) {
      const v = vehicles.find((x) => String(x.id) === String(editVBtn.dataset.editVehicle));
      if (!v) return;
      document.getElementById("vehicleModalTitle").textContent = "Edit Vehicle";
      document.getElementById("editVehicleId").value = v.id;
      document.getElementById("vNo").value = v.vehicle_no;
      document.getElementById("vCam").value = v.dashcam_id;
      document.getElementById("vDriver").value = v.driver_name || "";
      document.getElementById("vModel").value = v.vehicle_model || "";
      document.getElementById("vStatus").value = v.status || "active";
      document.getElementById("vehicleModalError").classList.add("hidden");
      openModal("vehicleModal");
      return;
    }

    const delVBtn = e.target.closest("[data-del-vehicle]");
    if (delVBtn) {
      if (!confirm("Remove this vehicle from your fleet?")) return;
      try {
        await api(`/api/vehicles/${delVBtn.dataset.delVehicle}`, { method: "DELETE" });
        window.sdvToast("Vehicle deleted.", "success");
        await Promise.all([loadVehicles(), loadStats()]);
      } catch (err) {
        window.sdvToast(err.message, "error");
      }
      return;
    }

    const delMsgBtn = e.target.closest("[data-del-msg]");
    if (delMsgBtn) {
      if (!confirm("Delete this message?")) return;
      try {
        await api(`/api/contact/${delMsgBtn.dataset.delMsg}`, { method: "DELETE" });
        window.sdvToast("Message deleted.", "success");
        await Promise.all([loadMessages(), loadStats()]);
      } catch (err) {
        window.sdvToast(err.message, "error");
      }
    }
  });

  document.addEventListener("change", async (e) => {
    const sel = e.target.closest("[data-msg-status]");
    if (sel) {
      try {
        await api(`/api/contact/${sel.dataset.msgStatus}`, {
          method: "PATCH",
          body: JSON.stringify({ status: sel.value }),
        });
        window.sdvToast("Message status updated.", "success");
        loadStats();
      } catch (err) {
        window.sdvToast(err.message, "error");
      }
    }
  });

  document.getElementById("refreshOverviewBtn")?.addEventListener("click", () => {
    loadStats();
    window.sdvToast("Dashboard refreshed.", "info");
  });
  document.getElementById("refreshMessagesBtn")?.addEventListener("click", loadMessages);

  document.getElementById("copyAlertUrlBtn")?.addEventListener("click", async () => {
    const text = document.getElementById("alertEndpointCode")?.textContent?.trim();
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      window.sdvToast("Alert endpoint URL copied!", "success");
    } catch {
      window.sdvToast("Could not copy automatically.", "error");
    }
  });

  document.getElementById("logoutBtn")?.addEventListener("click", async () => {
    try {
      await fetch("/api/logout", { method: "POST", credentials: "same-origin" });
    } finally {
      window.location.href = "/login";
    }
  });

  // Initial load
  loadStats();
  loadVehicles();
  loadAlerts();
  loadMessages();
})();
