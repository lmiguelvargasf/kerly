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
  render.admin_link = function (data, type, full, meta, fieldOptions) {
    if (data == null) return null_column();
    if (Array.isArray(data) && data.length === 0) return empty_column();
    if (typeof data === "string" && data.trim() === "") return empty_column();
    const values = Array.isArray(data) ? data : [data];
    if (type !== "display") return values.join(",");
    const title = escapeHtml(values.join(","));
    const linkLabel =
      fieldOptions && fieldOptions.link_label
        ? fieldOptions.link_label
        : "Open Link";
    const links = values
      .map(
        (value) =>
          '<a class="btn-link" href="' +
          escapeHtml(value) +
          '" target="_blank" rel="noopener noreferrer" aria-label="' +
          linkLabel +
          ' (opens in new tab)">' +
          linkLabel +
          "</a>"
      )
      .join(", ");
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
