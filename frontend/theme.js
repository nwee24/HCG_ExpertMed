(() => {
  const STORAGE_KEY = "expertmed_theme";
  const VALID_MODES = ["auto", "light", "dark"];
  const MODES_META = {
    auto: { label: "Tự động", icon: "monitor", next: "light" },
    light: { label: "Sáng", icon: "sun", next: "dark" },
    dark: { label: "Tối", icon: "moon", next: "auto" },
  };
  const SVG_NS = "http://www.w3.org/2000/svg";

  function readSavedTheme() {
    try {
      const val = window.localStorage.getItem(STORAGE_KEY);
      return VALID_MODES.includes(val) ? val : "auto";
    } catch (_err) {
      return "auto";
    }
  }

  function saveTheme(mode) {
    try {
      if (mode === "auto") {
        window.localStorage.removeItem(STORAGE_KEY);
      } else {
        window.localStorage.setItem(STORAGE_KEY, mode);
      }
    } catch (_err) {
      /* Bỏ qua nếu trình duyệt chặn localStorage */
    }
  }

  function applyTheme(mode) {
    const safeMode = VALID_MODES.includes(mode) ? mode : "auto";
    const root = document.documentElement;
    if (safeMode === "auto") {
      root.removeAttribute("data-theme");
    } else {
      root.setAttribute("data-theme", safeMode);
    }

    document.querySelectorAll("[data-theme-option]").forEach((btn) => {
      const active = btn.getAttribute("data-theme-option") === safeMode;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", String(active));
    });

    const cycleBtn = document.getElementById("btnThemeCycle");
    if (cycleBtn) {
      const meta = MODES_META[safeMode];
      cycleBtn.setAttribute("aria-label", `Giao diện: ${meta.label}. Bấm để đổi.`);
      const labelEl = cycleBtn.querySelector("[data-theme-cycle-label]");
      if (labelEl) labelEl.textContent = meta.label;
      const svgEl = cycleBtn.querySelector("svg");
      if (svgEl) {
        while (svgEl.firstChild) svgEl.removeChild(svgEl.firstChild);
        const use = document.createElementNS(SVG_NS, "use");
        use.setAttribute("href", `/static/icons.svg#${meta.icon}`);
        svgEl.appendChild(use);
      }
    }
  }

  function setTheme(mode) {
    saveTheme(mode);
    applyTheme(mode);
  }

  function initThemeControls() {
    const current = readSavedTheme();
    applyTheme(current);

    document.querySelectorAll("[data-theme-option]").forEach((btn) => {
      btn.addEventListener("click", () => {
        setTheme(btn.getAttribute("data-theme-option"));
      });
    });

    const cycleBtn = document.getElementById("btnThemeCycle");
    if (cycleBtn) {
      cycleBtn.addEventListener("click", () => {
        const now = readSavedTheme();
        setTheme(MODES_META[now].next);
      });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initThemeControls);
  } else {
    initThemeControls();
  }
})();
