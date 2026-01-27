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
    var polygonRaw = element.dataset.mapboxPolygon || "";
    var polygon = null;

    if (polygonRaw) {
      try {
        polygon = JSON.parse(polygonRaw);
      } catch (error) {
        polygon = null;
      }
    }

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
    if (polygon && polygon.type === "Polygon" && polygon.coordinates) {
      map.on("load", function () {
        if (!map.getSource("search-region")) {
          map.addSource("search-region", {
            type: "geojson",
            data: {
              type: "Feature",
              geometry: polygon,
            },
          });
        }
        if (!map.getLayer("search-region-fill")) {
          map.addLayer({
            id: "search-region-fill",
            type: "fill",
            source: "search-region",
            paint: {
              "fill-color": "#2563eb",
              "fill-opacity": 0.2,
            },
          });
        }
        if (!map.getLayer("search-region-outline")) {
          map.addLayer({
            id: "search-region-outline",
            type: "line",
            source: "search-region",
            paint: {
              "line-color": "#1d4ed8",
              "line-width": 2,
            },
          });
        }

        var ring = polygon.coordinates[0] || [];
        if (ring.length > 0) {
          var minLng = ring[0][0];
          var maxLng = ring[0][0];
          var minLat = ring[0][1];
          var maxLat = ring[0][1];
          ring.forEach(function (coord) {
            minLng = Math.min(minLng, coord[0]);
            maxLng = Math.max(maxLng, coord[0]);
            minLat = Math.min(minLat, coord[1]);
            maxLat = Math.max(maxLat, coord[1]);
          });
          map.fitBounds(
            [
              [minLng, minLat],
              [maxLng, maxLat],
            ],
            { padding: 40, duration: 0 }
          );
        }
      });
    }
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
