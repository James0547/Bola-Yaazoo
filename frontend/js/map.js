// Leaflet is loaded from CDN in the HTML pages before this file.
const BYMap = {
  create(elId, center = [5.6037, -0.1870], zoom = 13) {
    const map = L.map(elId, { zoomControl: true }).setView(center, zoom);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "© OpenStreetMap contributors",
    }).addTo(map);
    return map;
  },

  houseIcon() {
    return L.divIcon({
      className: "",
      html: `<div style="font-size:26px;line-height:1;">🏠</div>`,
      iconSize: [30, 30],
      iconAnchor: [15, 30],
    });
  },

  tricycleIcon(colour = "yellow") {
    const bg = colour === "yellow" ? "#FFC107" : "#0A7A42";
    return L.divIcon({
      className: "",
      html: `<div style="background:${bg};width:34px;height:34px;border-radius:50%;
              display:flex;align-items:center;justify-content:center;font-size:18px;
              box-shadow:0 2px 8px rgba(0,0,0,.25);border:2px solid white;">🛺</div>`,
      iconSize: [34, 34],
      iconAnchor: [17, 17],
    });
  },

  marker(lat, lng, icon, popupHtml = null) {
    const m = L.marker([lat, lng], { icon }).addTo(this._map || (this._map = null));
    return m;
  },

  haversineKm(lat1, lng1, lat2, lng2) {
    const R = 6371;
    const dLat = ((lat2 - lat1) * Math.PI) / 180;
    const dLng = ((lng2 - lng1) * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos((lat1 * Math.PI) / 180) *
        Math.cos((lat2 * Math.PI) / 180) *
        Math.sin(dLng / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(a));
  },

  fmtEta(km) {
    if (km == null) return "";
    // assume ~25 km/h tricycle speed in town
    const mins = Math.max(1, Math.round((km / 25) * 60));
    if (mins < 60) return `${mins} min${mins > 1 ? "s" : ""}`;
    const h = Math.floor(mins / 60);
    const m = mins % 60;
    return `${h}h ${m}m`;
  },

  fmtDistance(km) {
    if (km == null) return "";
    if (km < 1) return `${Math.round(km * 1000)} m`;
    return `${km.toFixed(1)} km`;
  },
};