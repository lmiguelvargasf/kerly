(() => {
  const parser = new DOMParser();

  function decodeHtmlEntities(value) {
    const doc = parser.parseFromString(value, "text/html");
    return doc.body ? doc.body.textContent ?? "" : "";
  }

  function initPrettyJsonViewers() {
    document.querySelectorAll(".pretty-json-viewer").forEach((container) => {
      const dataId = container.dataset.jsonId;
      const fallbackId = container.dataset.fallbackId;
      const dataEl = dataId ? document.getElementById(dataId) : null;
      if (!dataEl) {
        return;
      }

      let json;
      try {
        const raw = dataEl.textContent || "null";
        json = JSON.parse(decodeHtmlEntities(raw));
      } catch (error) {
        return;
      }

      if (fallbackId) {
        const fallback = document.getElementById(fallbackId);
        if (fallback) {
          fallback.textContent = JSON.stringify(json, null, 2);
        }
      }

      if (typeof JSONEditor === "undefined") {
        return;
      }

      container.innerHTML = "";
      container.style.height = "320px";

      const editor = new JSONEditor(container, {
        mode: "view",
        modes: ["view"],
        mainMenuBar: false,
        navigationBar: false,
        statusBar: false,
        onEditable: function () {
          return false;
        },
      });
      editor.set(json);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initPrettyJsonViewers, {
      once: true,
    });
  } else {
    initPrettyJsonViewers();
  }
})();
