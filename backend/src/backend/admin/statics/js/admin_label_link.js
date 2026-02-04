(function () {
  if (typeof render === "undefined") return;
  function escapeHtml(value) {
    const entityMap = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
      "/": "&#x2F;",
    };
    return String(value).replace(/[&<>"'\/]/g, function (s) {
      return entityMap[s];
    });
  }

  function normalizeValue(value) {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      return {
        url: value.url || value.href || value.link || null,
        label: value.label || value.text || null,
        model: value.model || null,
        identifier: value.identifier || null,
      };
    }
    return { url: value, label: null };
  }

  function buildLabel(info, fallback) {
    if (info.label) return info.label;
    if (info.model && info.identifier) {
      return info.model + " - " + info.identifier;
    }
    return fallback;
  }

  render.admin_label_link = function (data, type, full, meta, fieldOptions) {
    if (data == null) return null_column();
    if (Array.isArray(data) && data.length === 0) return empty_column();
    if (typeof data === "string" && data.trim() === "") return empty_column();
    const values = Array.isArray(data) ? data : [data];
    const linkLabelFallback =
      fieldOptions && fieldOptions.link_label
        ? fieldOptions.link_label
        : "View";
    if (type !== "display") {
      return values
        .map((value) => {
          const info = normalizeValue(value);
          return buildLabel(info, info.url || "");
        })
        .filter(Boolean)
        .join(", ");
    }
    const labels = values
      .map((value) => {
        const info = normalizeValue(value);
        return buildLabel(info, info.url || "");
      })
      .filter(Boolean);
    const title = escapeHtml(labels.join(", "));
    const links = values
      .map((value) => {
        const info = normalizeValue(value);
        if (!info.url) return "";
        const label = buildLabel(info, linkLabelFallback);
        return (
          '<a class="btn-link" href="' +
          escapeHtml(info.url) +
          '" target="_blank" rel="noopener noreferrer" aria-label="' +
          escapeHtml(label) +
          ' (opens in new tab)">' +
          escapeHtml(label) +
          "</a>"
        );
      })
      .filter(Boolean)
      .join(", ");
    if (!links) return empty_column();
    return (
      '<span class="align-middle d-inline-block text-truncate" data-toggle="tooltip" ' +
      "data-placement=\"bottom\" title='" +
      title +
      "' style=\"max-width: 30em;\">" +
      links +
      "</span>"
    );
  };
})();
