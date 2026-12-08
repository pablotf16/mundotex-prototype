(() => {
  function showAlert(message, type = "success") {
    const el = document.getElementById("global-alert");
    if (!el) return;
    el.textContent = message;
    el.className = `alert ${type}`;
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function hideAlert() {
    const el = document.getElementById("global-alert");
    if (!el) return;
    el.className = "alert hidden";
    el.textContent = "";
  }

  async function apiFetch(url, options = {}, triggerBtn = null) {
    if (triggerBtn) triggerBtn.disabled = true;
    try {
      const resp = await fetch(url, {
        headers: { "Content-Type": "application/json", ...(options.headers || {}) },
        ...options,
      });
      if (resp.status === 401) {
        window.location.href = "/login";
        throw new Error("Tu sesión expiró. Inicia sesión nuevamente.");
      }
      const data = await resp.json().catch(() => ({ ok: false, error: "Error de respuesta." }));
      if (!resp.ok || !data.ok) {
        throw new Error(data.error || "No se pudo completar la operación.");
      }
      return data;
    } finally {
      if (triggerBtn) triggerBtn.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    const sidebar = document.getElementById("sidebar");
    const backdrop = document.getElementById("sidebar-backdrop");
    const hamburger = document.getElementById("btn-hamburger");

    function setDrawer(open) {
      if (!sidebar || !backdrop || !hamburger) return;
      sidebar.classList.toggle("open", open);
      backdrop.classList.toggle("open", open);
      hamburger.setAttribute("aria-expanded", open ? "true" : "false");
    }

    if (hamburger) {
      hamburger.addEventListener("click", () => {
        setDrawer(!sidebar.classList.contains("open"));
      });
    }
    if (backdrop) {
      backdrop.addEventListener("click", () => setDrawer(false));
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") setDrawer(false);
    });
  });

  window.MundoTex = {
    showAlert,
    hideAlert,
    apiFetch,
  };
})();
