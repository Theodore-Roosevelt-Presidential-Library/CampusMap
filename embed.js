/*
 * TRPL Campus 3D Map — embed loader.
 * Usage: <script src="https://campus.labs.trlibrary.com/embed.js" data-view="..." data-height="600"></script>
 * Optional data attributes:
 *   data-view    the "v" permalink token (camera angle, zoom, open POI). Omit for the default view.
 *   data-pois    URL of a custom POI JSON file to use instead of the default set
 *                (must be CORS-accessible). See README for the JSON shape and the
 *                postMessage API for injecting POIs without CORS.
 *   data-stop    open the map inside the Library at an interior stop, e.g. "in-the-arena" or
 *                "museum-store" (ids in interior.json). Overrides data-inside.
 *   data-inside  open inside the Library: "1" (main floor) or "2" (East Wing upper floor).
 *   data-trails  open in the Trails view (the whole trail network with its legend).
 *   data-trail   open on a trail, e.g. "106" (ids in trails.json). Add data-play to start the trail preview.
 *   data-walk    open on a campus walk: "boardwalk" or "green-roof-path". Add data-play to start its preview.
 *   data-directions  open with walking directions to an interior stop, e.g. "auditorium" or "museum-store"
 *                (ids in interior.json). The route is drawn from the parking lot with written steps beside it.
 *   data-from    where the directions start: "lot" (main parking lot, the default) or "drop" (the drop-off loop,
 *                with the bus loop, EV parking and ADA accessible parking).
 *   data-via     for upper-floor stops: "stairs" (default from the lot) or "elevator" (default from the drop-off).
 *   data-play    with data-directions (or data-trail), start the walk-through as soon as the map loads.
 *   data-height  iframe height. A number (px, default 600), any CSS length ("80vh",
 *                "calc(100vh - 120px)"), "100%" (fills its container if the container has
 *                a height; otherwise falls back to filling the viewport), or "fill"
 *                (dynamically fills the visible area below the map and tracks resizes).
 *   data-width   iframe width (default 100%).
 */
(function () {
  var s = document.currentScript;
  if (!s) return;
  var origin = new URL(s.src).origin;
  var view = s.getAttribute('data-view') || '';
  var pois = s.getAttribute('data-pois') || '';
  var stop = s.getAttribute('data-stop') || '';
  var inside = s.getAttribute('data-inside') || '';
  var trail = s.getAttribute('data-trail') || '';
  var to = s.getAttribute('data-directions') || '';
  var height = s.getAttribute('data-height') || '600';
  var width = s.getAttribute('data-width') || '100%';
  if (/^\d+$/.test(width)) width += 'px';

  var params = new URLSearchParams();
  if (view) params.set('v', view);
  if (pois) params.set('pois', pois);
  if (to) {
    params.set('to', to);
    if (s.getAttribute('data-from')) params.set('from', s.getAttribute('data-from'));
    if (s.getAttribute('data-via')) params.set('via', s.getAttribute('data-via'));
    if (s.hasAttribute('data-play')) params.set('play', '1');
  }
  else if (stop) params.set('stop', stop);
  else if (inside) params.set('inside', inside === '2' ? '2' : '1');
  if (to) { /* directions take over the view */ }
  else if (s.getAttribute('data-walk')) { params.set('walk', s.getAttribute('data-walk')); if (!s.hasAttribute('data-play')) params.set('still', '1'); }
  else if (trail) { params.set('trail', trail); if (s.hasAttribute('data-play')) params.set('play', '1'); }
  else if (s.hasAttribute('data-trails')) params.set('trails', '1');
  var qs = params.toString();
  var src = origin + '/' + (qs ? '?' + qs : '');
  var iframe = document.createElement('iframe');
  iframe.src = src;
  iframe.title = 'Theodore Roosevelt Presidential Library — Campus 3D Map';
  iframe.loading = 'lazy';
  iframe.setAttribute('allowfullscreen', '');
  iframe.setAttribute('allow', 'fullscreen; geolocation');
  iframe.style.cssText = 'display:block;border:0;width:' + width + ';';
  s.parentNode.insertBefore(iframe, s);

  // Dynamically fill the visible area from the map's top edge to the bottom of the window.
  function fillViewport(){
    var top = iframe.getBoundingClientRect().top;
    iframe.style.height = Math.max(320, Math.round(window.innerHeight - top)) + 'px';
  }
  function enableFill(){
    iframe.style.height = '400px';   // give it flow height, then measure
    fillViewport();
    setTimeout(fillViewport, 200);
    window.addEventListener('resize', fillViewport);
  }

  if (height === 'fill') {
    enableFill();
  } else {
    if (/^\d+$/.test(height)) height += 'px';
    iframe.style.height = height;    // e.g. 600, "80vh", "calc(100vh - 146px)", "100%"
    if (/%\s*$/.test(height)) {
      // A percentage height only resolves if the container has its own height;
      // if it collapses, fall back to filling the viewport so it never disappears.
      setTimeout(function(){ if (iframe.getBoundingClientRect().height < 40) enableFill(); }, 60);
    }
  }
})();
