(() => {
  const TOGGLE_SELECTOR = ".expandable-blob-toggle";

  function getLabel(button, expanded) {
    const label = expanded
      ? button.dataset.expandedLabel
      : button.dataset.collapsedLabel;
    return label || (expanded ? "Hide content" : "View content");
  }

  function setButtonState(button, expanded) {
    button.textContent = getLabel(button, expanded);
    button.setAttribute("aria-expanded", String(expanded));
  }

  function toggleBlobContent(button) {
    const targetId = button.dataset.blobTarget;
    if (!targetId) {
      return;
    }
    const contentElement = document.getElementById(targetId);
    if (!contentElement) {
      return;
    }
    const expanded = contentElement.classList.toggle("expanded");
    setButtonState(button, expanded);
  }

  function initExpandableBlobs() {
    document.querySelectorAll(TOGGLE_SELECTOR).forEach((button) => {
      button.addEventListener("click", () => toggleBlobContent(button));
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initExpandableBlobs, {
      once: true,
    });
  } else {
    initExpandableBlobs();
  }
})();
