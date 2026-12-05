(function () {
  var KEY = "nh_theme";

  function getTheme() {
    var saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") return saved;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(KEY, theme);
    var btn = document.getElementById("nh-theme-switch");
    if (btn) btn.textContent = theme === "light" ? "Dark Mode" : "Light Mode";
  }

  function toggleTheme() {
    var current = document.documentElement.getAttribute("data-theme") || getTheme();
    applyTheme(current === "light" ? "dark" : "light");
  }

  function mountSwitcher() {
    if (document.getElementById("nh-theme-switch")) return;
    var btn = document.createElement("button");
    btn.id = "nh-theme-switch";
    btn.className = "nh-theme-switch";
    btn.type = "button";
    btn.addEventListener("click", toggleTheme);
    document.body.appendChild(btn);
    applyTheme(getTheme());
  }

  // Ensure theme is applied even if page forgot inline boot script.
  applyTheme(getTheme());
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountSwitcher);
  } else {
    mountSwitcher();
  }
})();
