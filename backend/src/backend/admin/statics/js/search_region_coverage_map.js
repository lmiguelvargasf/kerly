(function () {
  function initMap(element) {
    if (element.dataset.coverageInitialized === "true") {
      return;
    }

    var token = element.dataset.coverageToken;
    var lat = parseFloat(element.dataset.coverageLat || "");
    var lng = parseFloat(element.dataset.coverageLng || "");
    var zoom = parseFloat(element.dataset.coverageZoom || "11");
    var style =
      element.dataset.coverageStyle || "mapbox://styles/mapbox/streets-v12";
    var polygonsScriptId = element.dataset.coveragePolygonsId || "";
    var polygons = null;

    if (polygonsScriptId) {
      var polygonsScript = document.getElementById(polygonsScriptId);
      if (polygonsScript && polygonsScript.textContent) {
        try {
          polygons = JSON.parse(polygonsScript.textContent.trim());
        } catch (error) {
          polygons = null;
        }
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

    map.on("load", function () {
      var features = Array.isArray(polygons) ? polygons : [];
      if (features.length === 0) {
        return;
      }

      if (!map.getSource("coverage-regions")) {
        map.addSource("coverage-regions", {
          type: "geojson",
          data: {
            type: "FeatureCollection",
            features: features,
          },
        });
      }

      if (!map.getLayer("coverage-regions-fill")) {
        map.addLayer({
          id: "coverage-regions-fill",
          type: "fill",
          source: "coverage-regions",
          paint: {
            "fill-color": "#2563eb",
            "fill-opacity": 0.2,
          },
        });
      }

      if (!map.getLayer("coverage-regions-outline")) {
        map.addLayer({
          id: "coverage-regions-outline",
          type: "line",
          source: "coverage-regions",
          paint: {
            "line-color": "#1d4ed8",
            "line-width": 2,
          },
        });
      }

      map.on("click", "coverage-regions-fill", function (event) {
        if (!event.features || event.features.length === 0) {
          return;
        }
        var feature = event.features[0];
        var regionName =
          feature.properties && feature.properties.name
            ? feature.properties.name
            : "Region";
        new mapboxgl.Popup({ closeButton: true, closeOnClick: true })
          .setLngLat(event.lngLat)
          .setHTML("<strong>" + regionName + "</strong>")
          .addTo(map);
      });

      map.on("mouseenter", "coverage-regions-fill", function () {
        map.getCanvas().style.cursor = "pointer";
      });

      map.on("mouseleave", "coverage-regions-fill", function () {
        map.getCanvas().style.cursor = "";
      });

      var bounds = new mapboxgl.LngLatBounds();
      features.forEach(function (feature) {
        if (!feature || !feature.geometry || !feature.geometry.coordinates) {
          return;
        }
        var ring = feature.geometry.coordinates[0] || [];
        ring.forEach(function (coord) {
          bounds.extend(coord);
        });
      });
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, { padding: 40, duration: 0 });
      }
    });

    element.dataset.coverageInitialized = "true";
  }

  function initMaps() {
    if (!window.mapboxgl) {
      return;
    }
    document.querySelectorAll('[data-coverage-map="true"]').forEach(initMap);
  }

  if (document.readyState === "complete") {
    initMaps();
  } else {
    window.addEventListener("load", initMaps, { once: true });
  }
})();
