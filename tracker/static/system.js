// The System page's map test. Google reports a refused key only in the browser.
(() => {
  const button = document.getElementById("map-button");
  const result = document.getElementById("map-result");
  const element = document.getElementById("map");
  let failed = false;
  let timer;

  function show(passed, text) {
    clearTimeout(timer);
    failed = failed || !passed;
    const box = document.createElement("div");
    box.className = `alert alert-${passed ? "success" : "danger"}`;
    const heading = document.createElement("strong");
    heading.textContent = passed ? "Passed" : "Failed";
    box.append(heading, document.createElement("br"), text);
    result.replaceChildren(box);
  }

  // Google calls this by name when it refuses the key, which can be after the map appears.
  window.gm_authFailure = () => {
    show(false, "Google refused the map key. Check that GOOGLE_MAPS_API_KEY is right, that the " +
      `Maps JavaScript API is turned on for it, and that its allowed websites include ${location.origin}. ` +
      "The browser console shows Google's exact error. Reload this page to try again.");
  };

  window.startMapTest = () => {
    element.hidden = false;
    const position = { lat: 37.935759, lng: -122.347532 };
    const map = new google.maps.Map(element, { center: position, zoom: 14 });
    new google.maps.Marker({ map, position, title: "Richmond City Hall" });
    google.maps.event.addListenerOnce(map, "tilesloaded", () => {
      if (!failed) {
        show(true, "Google accepted the key and the map loaded. It should show streets and one pin, " +
          "without \"For development purposes only\" across it.");
      }
    });
  };

  button.addEventListener("click", () => {
    button.disabled = true;
    result.textContent = "Loading…";
    const script = document.createElement("script");
    const query = new URLSearchParams({ key: button.dataset.key, loading: "async", callback: "startMapTest" });
    script.src = `https://maps.googleapis.com/maps/api/js?${query}`;
    script.onerror = () => show(false, "Your browser could not reach Google Maps. An ad blocker or " +
      "network filter can cause this. Reload this page to try again.");
    timer = setTimeout(() => show(false, "The map did not finish loading within 20 seconds. " +
      "Reload this page to try again."), 20000);
    document.head.append(script);
  });
})();
