// ============================================================================
// DATA SOURCE
// Shared by every town page: each has its own data/ folder next to its index.html,
// and these paths are relative to that page. data/crashes.csv is built from NJDOT's
// public crash records. It has the same columns as the Hopewell Borough map's Google
// Sheet, so to maintain a town from a Sheet instead, import that file into one,
// publish it as CSV (File -> Share -> Publish to web -> CSV) and put the link in
// data-crashes on that page's #map.
// If the file can't be read the map says so rather than showing nothing.
// ============================================================================
const mapEl = document.getElementById('map');
const DATA_URL = mapEl.dataset.crashes || "data/crashes.csv";
// Optional: a town's older pedestrian and cyclist crashes, from before its full records
// start. They are pins only; with one kind of crash they would skew the ranking.
const OLDER_URL = mapEl.dataset.older;
const BOUNDARY_URL = "data/boundary.geojson";
const INTERSECTIONS_URL = "data/intersections.json";

// ---- Visual config -------------------------------------------------------
const TYPE_COLOR = { bicycle:"#2B6CB0", pedestrian:"#6B4C9A", vehicle:"#B0562B", other:"#5B6B73" };
const TYPE_LABEL = { bicycle:"Bicycle", pedestrian:"Pedestrian", vehicle:"Vehicle only", other:"Other" };
const SEV_COLOR  = { fatal:"#7A1F1F", injury:"#C9622A", property_damage:"#8C9A93" };
const SEV_LABEL  = { fatal:"Fatal", injury:"Injury", property_damage:"Property damage only" };

const ICONS = {
  bicycle: '<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round"><circle cx="6" cy="17" r="3.2"/><circle cx="18" cy="17" r="3.2"/><path d="M6 17l4-9h4l3 9M10 8h4M9.5 8L13 17"/></svg>',
  pedestrian: '<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="5" r="2.1" fill="white" stroke="none"/><path d="M12 8v5M12 13l-3 6M12 13l3 6M9 11l-2.5 2M15 11l2.5 2"/></svg>',
  vehicle: '<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 16l1.5-5.5A2 2 0 0 1 7.4 9h9.2a2 2 0 0 1 1.9 1.5L20 16"/><rect x="3" y="16" width="18" height="3.2" rx="1"/><circle cx="7.5" cy="19.2" r="1.3" fill="white" stroke="none"/><circle cx="16.5" cy="19.2" r="1.3" fill="white" stroke="none"/></svg>',
  other: '<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l9 16H3z"/><path d="M12 10v4"/><circle cx="12" cy="17" r="0.6" fill="white" stroke="none"/></svg>'
};

// ---- Map setup -------------------------------------------------------------
// Opens on the page's data-center; the boundary, once loaded, sets the exact view.
// markercluster needs a finite maxZoom, and the vector basemap doesn't set one.
const map = L.map('map', { zoomControl:false, maxZoom:19 }).setView(mapEl.dataset.center.split(',').map(Number), 12);
L.control.zoom({ position:'bottomright' }).addTo(map);
// Basemap: OpenFreeMap's "Positron" style -- no API key, no account, no request
// limit. It replaces CARTO's light_all, which now stamps "API KEY REQUIRED"
// across every tile and has no free tier to get a key from. Positron is the same
// style lineage as CARTO light, so the look is near-identical.
//
// These are VECTOR tiles, drawn by MapLibre GL. Every layer above the basemap --
// crash pins, the town boundary -- stays plain Leaflet;
// the maplibre-gl-leaflet plugin bridges the two.
L.maplibreGL({
  style: 'https://tiles.openfreemap.org/styles/positron',
  attribution: '&copy; <a href="https://openfreemap.org/">OpenFreeMap</a> ' +
               '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
}).addTo(map);

// ---- Panel sheet ------------------------------------------------------------
// Below 820px the panels sit under (or beside) the map in normal flow; the
// toggle lets the map go near full-screen. Above 820px #panels is
// display:contents and the button is hidden, so the class is inert there.
const appEl = document.getElementById('app');
const sheetToggle = document.getElementById('sheetToggle');

function setSheetCollapsed(collapsed){
  appEl.classList.toggle('sheet-collapsed', collapsed);
  sheetToggle.setAttribute('aria-expanded', String(!collapsed));
  map.invalidateSize();  // the map pane just changed height
}
sheetToggle.addEventListener('click', () => {
  setSheetCollapsed(!appEl.classList.contains('sheet-collapsed'));
});

// True only in the stacked layout, where the sheet is between the reader and
// the map. In the landscape column and on desktop, both are visible at once.
const stackedSheet = window.matchMedia('(max-width:819px) and (orientation:portrait)');

// Popups are bound once, so cap them against the narrowest viewport they may be
// opened in. The min-widths in CSS are vw-based and keep up with rotation.
const POPUP_OPTS = {
  maxWidth: Math.max(220, Math.min(300, window.innerWidth - 44)),
  autoPanPadding: [12, 12]
};

// Bound popups by the map pane rather than the window, so they stay inside the
// map in every layout. Leaflet fires 'resize' for window resizes, rotation and
// invalidateSize(), which is every way the pane can change.
function syncPopupCap(){
  const h = document.getElementById('map').clientHeight;
  document.documentElement.style.setProperty(
    '--popup-max-h', Math.max(150, h - 90) + 'px');
}
map.on('resize', syncPopupCap);
syncPopupCap();

// Opening a popup in the stacked layout means the reader is looking at the map,
// so hand the map the screen. update() re-runs Leaflet's auto-pan against the
// pane's new height.
map.on('popupopen', (e) => {
  appEl.classList.add('popup-open');
  if (stackedSheet.matches && !appEl.classList.contains('sheet-collapsed')){
    setSheetCollapsed(true);
    e.popup.update();
  }
});
map.on('popupclose', () => appEl.classList.remove('popup-open'));

let allCrashes = [];
let olderCrashes = [];
const clusters = L.markerClusterGroup({
  showCoverageOnHover:false,
  maxClusterRadius:44,
  iconCreateFunction: (c) => {
    const inside = c.getAllChildMarkers().map(m => m.options.severity);
    const worst = ['fatal','injury'].find(s => inside.includes(s)) || 'property_damage';
    return L.divIcon({ className:'', iconSize:[36,36], iconAnchor:[18,18],
      html:`<div class="cluster" style="border-color:${SEV_COLOR[worst]}">${inside.length}</div>` });
  }
}).addTo(map);
let activeTypes = new Set(['bicycle','pedestrian','vehicle','other']);

function makeIcon(crash){
  const ring = SEV_COLOR[crash.severity] || '#999';
  const fill = TYPE_COLOR[crash.crash_type] || '#666';
  const glyph = ICONS[crash.crash_type] || ICONS.other;
  const html = `
    <div style="
      width:30px;height:30px;border-radius:50%;
      background:${fill};
      border:3px solid ${ring};
      display:flex;align-items:center;justify-content:center;
      box-shadow:0 2px 6px rgba(0,0,0,0.35);">
      <div style="width:15px;height:15px;">${glyph}</div>
    </div>`;
  return L.divIcon({ html, className:'', iconSize:[30,30], iconAnchor:[15,15], popupAnchor:[0,-14] });
}

function popupHTML(crash){
  const typeColor = TYPE_COLOR[crash.crash_type] || '#666';
  const typeLabel = TYPE_LABEL[crash.crash_type] || 'Other';
  const sevLabel = SEV_LABEL[crash.severity] || crash.severity || 'Unknown';
  const sevColor = SEV_COLOR[crash.severity] || '#666';
  const dateStr = crash.date ? crash.date + (crash.time ? ' · ' + crash.time : '') : '';
  const src = crash.source_url ? `<a class="source" href="${escapeHTML(crash.source_url)}" target="_blank" rel="noopener">View source →</a>` : '';
  const desc = crash.description ? `<p class="desc">${escapeHTML(crash.description)}</p>` : '';
  return `
    <div class="popup">
      <span class="ptype" style="background:${typeColor}">${typeLabel}</span>
      <h3>${escapeHTML(crash.location || 'Unspecified location')}</h3>
      <div class="meta mono">${dateStr}</div>
      <div class="meta">${escapeHTML(crash.municipality || '')}</div>
      <div class="sev" style="color:${sevColor}">${sevLabel}</div>
      ${desc}
      ${src}
    </div>`;
}

function escapeHTML(s){
  return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
}

const isPlaced = (c) => !isNaN(c.lat) && !isNaN(c.lng);

// Pins that share a spot need no fanning out here: clicking a cluster zooms in,
// and one whose crashes are all at the same point spreads them on click.
function render(){
  const showOlder = document.getElementById('showOlder')?.checked;
  const visible = allCrashes.concat(showOlder ? olderCrashes : []).filter(c => activeTypes.has(c.crash_type) && isPlaced(c));
  clusters.clearLayers();
  clusters.addLayers(visible.map(crash =>
    L.marker([crash.lat, crash.lng], { icon: makeIcon(crash), severity: crash.severity })
      .bindPopup(popupHTML(crash), POPUP_OPTS)));
  document.getElementById('statCount').textContent = visible.length;
}

const yearSpan = (crashes) => {
  const years = crashes.map(c => c.date.slice(0, 4)).filter(Boolean).sort();
  const first = years[0], last = years[years.length - 1];
  return first === last ? first : `${first}–${last}`;
};

// Say what the map covers, from the data itself: the years, and how many
// crashes on record have no usable location and so have no pin.
function renderCoverage(){
  const span = yearSpan(allCrashes);
  if (!span) return;
  document.getElementById('years').textContent = `, ${span}`;
  const missing = allCrashes.filter(c => !isPlaced(c)).length;
  document.getElementById('coverage').textContent =
    `${allCrashes.length} crashes on record, ${span}. ` +
    (missing ? `${missing} could not be located and are not on the map. ` : '') +
    'Pin positions are approximate.';
}

// Like the boundary, an extra: without it the map still works, so just log.
function loadOlder(){
  if (!OLDER_URL) return;
  Papa.parse(OLDER_URL, {
    download:true, header:true, skipEmptyLines:true,
    complete: (res) => {
      olderCrashes = res.data.map(normalizeRow);
      if (!olderCrashes.length) return;
      const span = yearSpan(olderCrashes);
      const missing = olderCrashes.filter(c => !isPlaced(c)).length;
      document.getElementById('olderSpan').textContent = span;
      document.getElementById('olderRow').hidden = false;
      document.getElementById('olderNote').textContent =
        `For ${span}, only the ${olderCrashes.length} pedestrian and cyclist crashes on record are included` +
        (missing ? ` (${missing} could not be located)` : '') +
        '. They do not count toward the intersection ranking.';
      render();
    },
    error: (err) => console.error('Could not load the older crashes', err)
  });
}

// ---- Most dangerous intersections --------------------------------------------
// Crashes near each junction, weighted by the worst injury, with the same weights
// as the Hopewell map's repaving list. It covers every crash type, whatever the
// checkboxes say, so the ranking doesn't shift under the reader.
const DANGER_RADIUS_M = 76;   // 250 ft, a common cut-off for "at an intersection"
// A traffic circle is one intersection and carries its own, larger radius_m.
const radiusOf = (i) => i.radius_m || DANGER_RADIUS_M;
const DANGER_POINTS = {
  onFoot:  { fatal:12, injury:6, property_damage:2 },     // pedestrian or cyclist
  vehicle: { fatal:4,  injury:2, property_damage:0.5 }
};
const isOnFoot = (c) => c.crash_type === 'pedestrian' || c.crash_type === 'bicycle';

function rankIntersections(intersections){
  const ranked = intersections.map(i => ({ ...i, at:L.latLng(i.lat, i.lng), score:0, crashes:[] }));
  // Each crash counts once, at its nearest junction (a circle's distance is from its ring).
  allCrashes.filter(isPlaced).forEach(c => {
    let best = null, bestM = DANGER_RADIUS_M;
    ranked.forEach(i => {
      const m = i.at.distanceTo([c.lat, c.lng]) - (radiusOf(i) - DANGER_RADIUS_M);
      if (m <= bestM){ best = i; bestM = m; }
    });
    if (!best) return;
    best.crashes.push(c);
    best.score += DANGER_POINTS[isOnFoot(c) ? 'onFoot' : 'vehicle'][c.severity] || 0;
  });
  return ranked.filter(i => i.score > 0).sort((a, b) => b.score - a.score);
}

function dangerSummary(i){
  const n = (test) => i.crashes.filter(test).length;
  const fatal = n(c => c.severity === 'fatal'), injury = n(c => c.severity === 'injury');
  const onFoot = n(isOnFoot);
  const harm = [fatal && `${fatal} fatal`, injury && `${injury} with injuries`].filter(Boolean).join(', ');
  return `${i.crashes.length} crash${i.crashes.length === 1 ? '' : 'es'}` +
    (harm ? `, <span class="harm">${harm}</span>` : '') +
    (onFoot ? ` (${onFoot} pedestrian/cyclist)` : '') + `<br>score ${i.score}`;
}

let dangerCircle = null;
function showIntersection(i){
  // in the stacked layout the list is below the map, so get out of its way
  if (stackedSheet.matches) setSheetCollapsed(true);
  map.closePopup();
  if (dangerCircle) dangerCircle.remove();
  // the circle is exactly what was counted
  dangerCircle = L.circle(i.at, { radius:radiusOf(i), interactive:false,
    color:'#7A1F1F', weight:2, fillOpacity:0.06 }).addTo(map);
  map.fitBounds(dangerCircle.getBounds(), { maxZoom:17, animate:false });
}

function renderDanger(intersections){
  const top = rankIntersections(intersections).slice(0, 5);
  if (!top.length) return;
  const panel = document.getElementById('danger');
  panel.querySelector('ol').innerHTML = top.map((i, n) => `
    <li><button type="button">
      <span class="rank">${n + 1}</span>
      <span><span class="iname">${escapeHTML(i.name)}</span>
        <span class="why">${dangerSummary(i)}</span></span>
    </button></li>`).join('');
  panel.querySelectorAll('button').forEach((b, n) =>
    b.addEventListener('click', () => showIntersection(top[n])));
  const missing = allCrashes.filter(c => !isPlaced(c)).length;
  const { vehicle:v, onFoot:f } = DANGER_POINTS;
  panel.querySelector('.caveat').textContent =
    `Score: ${v.fatal} per fatal crash, ${v.injury} per injury crash, ${v.property_damage} per ` +
    `property-damage crash; ${f.fatal}, ${f.injury} and ${f.property_damage} if a pedestrian or ` +
    `cyclist was involved. Counts all crash types, ${yearSpan(allCrashes)}, within 250 ft, or 250 ft of the edge of a traffic circle. Not adjusted for traffic, so ` +
    'busy roads rank higher. Close scores are effectively ties' +
    (missing ? `, and the ${missing} crashes that could not be located are not counted.` : '.');
  panel.hidden = false;
}

// Like the boundary, an extra: without it the map still works, so just log.
function loadDanger(){
  fetch(INTERSECTIONS_URL)
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(renderDanger)
    .catch(err => console.error('Could not load the intersections', err));
}

function normalizeRow(r){
  return {
    id: r.id,
    date: (r.date || '').trim(),
    time: (r.time || '').trim(),
    municipality: (r.municipality || '').trim(),
    location: (r.location || '').trim(),
    lat: parseFloat(r.lat),
    lng: parseFloat(r.lng),
    crash_type: (r.crash_type || 'other').trim().toLowerCase(),
    severity: (r.severity || 'property_damage').trim().toLowerCase(),
    description: (r.description || '').trim(),
    source_url: (r.source_url || '').trim()
  };
}

function showError(){
  clusters.clearLayers();
  allCrashes = [];
  olderCrashes = [];
  const el = document.getElementById('statCount');
  el.textContent = '—';
  el.title = 'Could not load the crash data.';
  document.querySelector('#stats .label').textContent = 'data unavailable';
}

// The town line, for orientation: in a township the edge is off-screen as soon
// as you zoom in. Its absence costs only the outline, so a failure is just logged.
function loadBoundary(){
  fetch(BOUNDARY_URL)
    .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(geo => {
      const line = L.geoJSON(geo, { interactive:false,
        style:{ color:'#1F2E2B', weight:2, opacity:0.55, dashArray:'6,5', fill:false } }).addTo(map);
      map.fitBounds(line.getBounds(), { padding:[16, 16], animate:false });
    })
    .catch(err => console.error('Could not load the town boundary', err));
}

function init(){
  loadBoundary();
  Papa.parse(DATA_URL, {
    download:true,
    header:true,
    skipEmptyLines:true,
    complete: (res) => {
      allCrashes = res.data.map(normalizeRow);
      render();
      renderCoverage();
      loadDanger();
      loadOlder();
    },
    error: () => { console.error('Could not load crash data from DATA_URL'); showError(); }
  });
}

// ---- Controls ---------------------------------------------------------------
document.querySelectorAll('.check-row input[data-type]').forEach(cb => {
  cb.addEventListener('change', () => {
    const t = cb.dataset.type;
    if (cb.checked) activeTypes.add(t); else activeTypes.delete(t);
    render();
  });
});
document.getElementById('showOlder')?.addEventListener('change', render);

init();
