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
    var pointsRaw = element.dataset.mapboxPoints || "";
    var polygon = null;
    var points = null;

    if (polygonRaw) {
      try {
        polygon = JSON.parse(polygonRaw);
      } catch (error) {
        polygon = null;
      }
    }
    if (pointsRaw) {
      try {
        points = JSON.parse(pointsRaw);
      } catch (error) {
        points = null;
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
    var marker = new mapboxgl.Marker({ color: "#f97316" })
      .setLngLat([lng, lat])
      .addTo(map);
    var popup = new mapboxgl.Popup({ closeButton: true, closeOnClick: true });
    var markerEl = marker.getElement();
    markerEl.addEventListener("click", function (event) {
      event.stopPropagation();
      var label =
        "<div><strong>Latitude</strong>: " +
        lat.toFixed(6) +
        "</div><div><strong>Longitude</strong>: " +
        lng.toFixed(6) +
        "</div>";
      popup.setLngLat([lng, lat]).setHTML(label).addTo(map);
    });

    map.on("load", function () {
      if (polygon && polygon.type === "Polygon" && polygon.coordinates) {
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
      }

      if (Array.isArray(points) && points.length > 0) {
        var pointFeatures = points.map(function (position) {
          return {
            type: "Feature",
            geometry: {
              type: "Point",
              coordinates: position,
            },
          };
        });
        if (!map.getSource("search-points")) {
          map.addSource("search-points", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: pointFeatures,
            },
          });
        }
        if (!map.getLayer("search-points")) {
          map.addLayer({
            id: "search-points",
            type: "circle",
            source: "search-points",
            paint: {
              "circle-radius": 4,
              "circle-color": "#9ca3af",
              "circle-stroke-color": "#6b7280",
              "circle-stroke-width": 1,
            },
          });
        }
      }

      if (polygon && polygon.type === "Polygon" && polygon.coordinates) {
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
      } else if (Array.isArray(points) && points.length > 0) {
        var minPLng = points[0][0];
        var maxPLng = points[0][0];
        var minPLat = points[0][1];
        var maxPLat = points[0][1];
        points.forEach(function (coord) {
          minPLng = Math.min(minPLng, coord[0]);
          maxPLng = Math.max(maxPLng, coord[0]);
          minPLat = Math.min(minPLat, coord[1]);
          maxPLat = Math.max(maxPLat, coord[1]);
        });
        map.fitBounds(
          [
            [minPLng, minPLat],
            [maxPLng, maxPLat],
          ],
          { padding: 40, duration: 0 }
        );
      }
    });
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
