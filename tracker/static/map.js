// Draws the report's markers. Google calls initMap once its script has loaded.
function initMap() {
  const element = document.getElementById("map");
  const map = new google.maps.Map(element, {
    center: { lat: 37.935759, lng: -122.347532 },
    zoom: 14,
  });
  const info = new google.maps.InfoWindow();

  for (const item of JSON.parse(document.getElementById("markers").textContent)) {
    const marker = new google.maps.Marker({
      map,
      position: { lat: item.lat, lng: item.lng },
      title: item.address,
      icon: item.icon && element.dataset.icons + item.icon,
    });
    marker.addListener("click", () => {
      // Built as text, because addresses and tree names are typed in by people.
      const content = document.createElement("div");
      const heading = document.createElement("strong");
      heading.textContent = item.address;
      content.append(heading);
      for (const line of item.lines) {
        const row = document.createElement("div");
        row.textContent = line;
        content.append(row);
      }
      info.setContent(content);
      info.open({ map, anchor: marker });
    });
  }
}
