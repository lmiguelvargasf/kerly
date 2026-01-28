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
    var polygonsRaw = element.dataset.mapboxPolygons || "";
    var polygonRaw = element.dataset.mapboxPolygon || "";
    var pointsRaw = element.dataset.mapboxPoints || "";
    var radiusMeters = parseFloat(element.dataset.mapboxRadius || "");
    var polygons = null;
    var polygon = null;
    var points = null;

    if (polygonsRaw) {
      try {
        polygons = JSON.parse(polygonsRaw);
      } catch (error) {
        polygons = null;
      }
    }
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
    if (!Number.isNaN(radiusMeters) && radiusMeters > 0) {
      map.addControl(createRadiusToggleControl(), "top-left");
    }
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
      var hasPolygons = Array.isArray(polygons) && polygons.length > 0;
      if (hasPolygons) {
        var polygonFeatures = polygons
          .map(function (shape) {
            if (!shape) {
              return null;
            }
            if (shape.type === "Feature" && shape.geometry) {
              return shape;
            }
            if (shape.type === "Polygon" && shape.coordinates) {
              return {
                type: "Feature",
                geometry: shape,
                properties: {},
              };
            }
            return null;
          })
          .filter(function (feature) {
            return feature !== null;
          });
        if (polygonFeatures.length > 0 && !map.getSource("search-regions")) {
          map.addSource("search-regions", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: polygonFeatures,
            },
          });
        }
        if (!map.getLayer("search-regions-fill")) {
          map.addLayer({
            id: "search-regions-fill",
            type: "fill",
            source: "search-regions",
            paint: {
              "fill-color": "#2563eb",
              "fill-opacity": 0.2,
            },
          });
        }
        if (!map.getLayer("search-regions-outline")) {
          map.addLayer({
            id: "search-regions-outline",
            type: "line",
            source: "search-regions",
            paint: {
              "line-color": "#1d4ed8",
              "line-width": 2,
            },
          });
        }

        map.on("click", "search-regions-fill", function (event) {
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
        map.on("mouseenter", "search-regions-fill", function () {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", "search-regions-fill", function () {
          map.getCanvas().style.cursor = "";
        });
      } else if (polygon && polygon.type === "Polygon" && polygon.coordinates) {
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

        if (
          !Number.isNaN(radiusMeters) &&
          radiusMeters > 0 &&
          !map.getSource("search-radius")
        ) {
          map.addSource("search-radius", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: pointFeatures,
            },
          });
        }
        if (
          !Number.isNaN(radiusMeters) &&
          radiusMeters > 0 &&
          !map.getLayer("search-radius")
        ) {
          map.addLayer({
            id: "search-radius",
            type: "circle",
            source: "search-radius",
            paint: {
              "circle-radius": 0,
              "circle-color": "#9ca3af",
              "circle-opacity": 0.06,
              "circle-stroke-color": "#9ca3af",
              "circle-stroke-width": 1,
            },
          });
          map.setLayoutProperty("search-radius", "visibility", "none");
        }
      }

      if (Array.isArray(polygons) && polygons.length > 0) {
        var minLng = null;
        var maxLng = null;
        var minLat = null;
        var maxLat = null;

        polygons.forEach(function (shape) {
          var geometry = null;
          if (shape && shape.type === "Feature" && shape.geometry) {
            geometry = shape.geometry;
          } else if (shape && shape.type === "Polygon") {
            geometry = shape;
          }
          if (!geometry || !geometry.coordinates) {
            return;
          }
          var ring = geometry.coordinates[0] || [];
          ring.forEach(function (coord) {
            if (minLng === null) {
              minLng = coord[0];
              maxLng = coord[0];
              minLat = coord[1];
              maxLat = coord[1];
              return;
            }
            minLng = Math.min(minLng, coord[0]);
            maxLng = Math.max(maxLng, coord[0]);
            minLat = Math.min(minLat, coord[1]);
            maxLat = Math.max(maxLat, coord[1]);
          });
        });

        if (
          minLng !== null &&
          maxLng !== null &&
          minLat !== null &&
          maxLat !== null
        ) {
          map.fitBounds(
            [
              [minLng, minLat],
              [maxLng, maxLat],
            ],
            { padding: 40, duration: 0 }
          );
        }
      } else if (polygon && polygon.type === "Polygon" && polygon.coordinates) {
        var ring = polygon.coordinates[0] || [];
        if (ring.length > 0) {
          var singleMinLng = ring[0][0];
          var singleMaxLng = ring[0][0];
          var singleMinLat = ring[0][1];
          var singleMaxLat = ring[0][1];
          ring.forEach(function (coord) {
            singleMinLng = Math.min(singleMinLng, coord[0]);
            singleMaxLng = Math.max(singleMaxLng, coord[0]);
            singleMinLat = Math.min(singleMinLat, coord[1]);
            singleMaxLat = Math.max(singleMaxLat, coord[1]);
          });
          map.fitBounds(
            [
              [singleMinLng, singleMinLat],
              [singleMaxLng, singleMaxLat],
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

    function updateRadiusPixels() {
      if (
        Number.isNaN(radiusMeters) ||
        radiusMeters <= 0 ||
        !map.getLayer("search-radius")
      ) {
        return;
      }
      var metersPerPixel =
        (156543.03392 * Math.cos((lat * Math.PI) / 180)) /
        Math.pow(2, map.getZoom());
      var pixelRadius = radiusMeters / metersPerPixel;
      map.setPaintProperty("search-radius", "circle-radius", pixelRadius);
    }

    function createRadiusToggleControl() {
      function Control() {}
      Control.prototype.onAdd = function (controlMap) {
        this._map = controlMap;
        this._container = document.createElement("div");
        this._container.className = "mapboxgl-ctrl mapboxgl-ctrl-group";

        var label = document.createElement("label");
        label.style.display = "flex";
        label.style.alignItems = "center";
        label.style.gap = "6px";
        label.style.padding = "6px 8px";
        label.style.fontSize = "12px";

        var checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.checked = false;

        var text = document.createElement("span");
        text.textContent = "Show radius";

        label.appendChild(checkbox);
        label.appendChild(text);
        this._container.appendChild(label);

        checkbox.addEventListener("change", function () {
          if (!controlMap.getLayer("search-radius")) {
            return;
          }
          var visible = checkbox.checked ? "visible" : "none";
          controlMap.setLayoutProperty("search-radius", "visibility", visible);
          if (checkbox.checked) {
            updateRadiusPixels();
          }
        });

        controlMap.on("zoom", updateRadiusPixels);
        controlMap.on("move", updateRadiusPixels);

        return this._container;
      };
      Control.prototype.onRemove = function () {
        if (this._map) {
          this._map.off("zoom", updateRadiusPixels);
          this._map.off("move", updateRadiusPixels);
        }
        this._container.parentNode.removeChild(this._container);
        this._map = undefined;
      };

      return new Control();
    }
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
