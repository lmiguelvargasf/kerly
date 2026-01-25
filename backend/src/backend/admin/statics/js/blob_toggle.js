(() => {
  const TOGGLE_SELECTOR = ".expandable-blob-toggle";

  function setButtonState(button, expanded) {
    button.textContent = expanded ? "Hide content" : "View content";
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
