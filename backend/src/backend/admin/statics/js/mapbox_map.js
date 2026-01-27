(function () {
  function initMap(element) {
    if (element.dataset.mapboxInitialized === "true") {
      return;
    }

    var token = element.dataset.mapboxToken;
    var lat = parseFloat(element.dataset.mapboxLat || "");
    var lng = parseFloat(element.dataset.mapboxLng || "");
    var zoom = parseFloat(element.dataset.mapboxZoom || "11");
    var style = element.dataset.mapboxStyle || "mapbox://styles/mapbox/streets-v12";

    if (!token || Number.isNaN(lat) || Number.isNaN(lng) || !window.mapboxgl) {
      return;
    }

    mapboxgl.accessToken = token;
    var map = new mapboxgl.Map({
      container: element,
      style: style,
      center: [lng, lat],
      zoom: zoom,
    });
    map.addControl(
      new mapboxgl.NavigationControl({ showCompass: false }),
      "top-right"
    );
    new mapboxgl.Marker().setLngLat([lng, lat]).addTo(map);
    element.dataset.mapboxInitialized = "true";
  }

  function initMaps() {
    if (!window.mapboxgl) {
      return;
    }
    document
      .querySelectorAll('[data-mapbox-map="true"]')
      .forEach(initMap);
  }

  if (document.readyState === "complete") {
    initMaps();
  } else {
    window.addEventListener("load", initMaps, { once: true });
  }
})();
