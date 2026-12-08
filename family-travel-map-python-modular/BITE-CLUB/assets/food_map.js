window.foodMap = (() => {
  let map;
  let glLayer;
  let rasterLayers = [];
  let baseVectorStyle = null;
  let vectorStylePromise = null;
  let userMarker;
  let currentStyle = 'minimal';
  let currentLang = 'zh';
  let lastPlaces = [];
  let lastDistricts = [];
  let districtLayers = [];
  let resizeBound = false;
  let unbindTrackpadGestures = null;
  let pendingStyleApply = false;
  const markers = new Map();
  const defaultCenter = [25.0173, 121.5397];
  const OPENFREEMAP_BRIGHT = 'https://tiles.openfreemap.org/styles/bright';

  const PIN_STYLES = {
    restaurant: {emoji: '🍜', bg: '#1d6b52'},
    drink: {emoji: '🧋', bg: '#c97b1e'},
    cafe: {emoji: '☕', bg: '#6f4e37'},
    bar: {emoji: '🍸', bg: '#354b76'},
  };

  function hasWebGL() {
    try {
      const c = document.createElement('canvas');
      return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
    } catch {
      return false;
    }
  }

  function applyToneClass(level) {
    const el = document.getElementById('food-map');
    if (!el) return;
    el.classList.remove('bite-map-tone-minimal', 'bite-map-tone-balanced', 'bite-map-tone-detailed');
    el.classList.add(`bite-map-tone-${level}`);
  }

  function fetchVectorBaseStyle() {
    if (baseVectorStyle) return Promise.resolve(baseVectorStyle);
    if (!vectorStylePromise) {
      vectorStylePromise = fetch(OPENFREEMAP_BRIGHT)
        .then((r) => {
          if (!r.ok) throw new Error(`HTTP ${r.status}`);
          return r.json();
        })
        .then((style) => {
          baseVectorStyle = style;
          return style;
        });
    }
    return vectorStylePromise;
  }

  function customizeVectorStyle(rawStyle, level, lang = 'zh') {
    const style = JSON.parse(JSON.stringify(rawStyle));
    const nameExpr = ['coalesce', ['get', 'name:zh-Hant'], ['get', 'name:zh'], ['get', 'name:nonlatin'], ['get', 'name'], ''];
    const EXCLUDE_ODD_PLACES = [
      ['!', ['in', '甲', nameExpr]],
      ['!', ['in', '池', nameExpr]],
      ['!', ['in', '埤', nameExpr]],
      ['!', ['in', '坡', nameExpr]],
      ['!', ['in', '埔', nameExpr]],
      ['!', ['in', '張犁', nameExpr]],
    ];
    const HIDE_RAIL_PREFIXES = ['railway', 'bridge-railway', 'tunnel-railway', 'cablecar'];
    const ALWAYS_HIDE = new Set([
      'water_name_point_label',
      'road_oneway',
      'road_oneway_opposite',
      'highway-path',
      'bridge-path',
      'bridge-path-casing',
      'tunnel-path',
      'highway-name-path',
    ]);
    const MINIMAL_HIDE = new Set([
      'landuse-commercial',
      'landuse-industrial',
      'landuse-cemetery',
      'landuse-hospital',
      'landuse-school',
      'landuse-railway',
      'highway-name-minor',
      'highway-shield-non-us',
      'highway-shield-us-interstate',
      'road_shield_us',
      'waterway_line_label',
      'water_name_line_label',
      'label_village',
      'airport',
    ]);
    const BALANCED_HIDE = new Set([
      'landuse-commercial',
      'landuse-industrial',
      'landuse-cemetery',
      'landuse-railway',
      'highway-shield-non-us',
      'highway-shield-us-interstate',
      'road_shield_us',
      'waterway_line_label',
      'water_name_line_label',
      'label_village',
    ]);

    for (const layer of style.layers || []) {
      const id = layer.id || '';
      layer.layout = layer.layout || {};
      layer.paint = layer.paint || {};

      // 1) 參考 Google Maps 清爽扁平色系：淺中性灰底、柔和薄荷綠公園、清透淡藍水體
      if (id === 'background') {
        layer.paint['background-color'] = '#eef0f2';
      } else if (id === 'landuse-residential' || id === 'landuse-suburb') {
        layer.paint['fill-color'] = '#eef0f2';
      } else if (id === 'park' || id === 'landcover-grass-park') {
        layer.paint['fill-color'] = '#cdebd0';
      } else if (id === 'landcover-wood' || id === 'landcover-grass') {
        layer.paint['fill-color'] = '#d7efd8';
      } else if (id === 'landuse-hospital') {
        layer.paint['fill-color'] = '#f3e7e9';
      } else if (id === 'landuse-school') {
        layer.paint['fill-color'] = '#e9eef2';
      } else if (id === 'water' || id === 'water-intermittent') {
        layer.paint['fill-color'] = '#aad6f7';
      } else if (id.startsWith('waterway-') && layer.type === 'line') {
        layer.paint['line-color'] = '#aad6f7';
      }

      // 2) 地圖文字語言控制：中文模式僅顯示中文（不含英文），英文模式顯示英文
      if (layer.type === 'symbol' && layer.layout['text-field']) {
        const tf = JSON.stringify(layer.layout['text-field']);
        if (tf.includes('name:latin') || tf.includes('name:nonlatin') || tf.includes('name_en') || tf.includes('"name"')) {
          if (lang === 'en') {
            layer.layout['text-field'] = ['coalesce', ['get', 'name:en'], ['get', 'name_en'], ['get', 'name:latin'], ['get', 'name']];
          } else {
            layer.layout['text-field'] = ['coalesce', ['get', 'name:zh-Hant'], ['get', 'name:zh'], ['get', 'name:nonlatin']];
          }
        }
      }

      // 3) 參考 Google Maps：移除所有道路外框粗線（*-casing），改以純淨無框扁平道路＋平滑寬度／透明度漸變
      if (id.endsWith('-casing') && (id.startsWith('highway-') || id.startsWith('bridge-') || id.startsWith('tunnel-'))) {
        layer.layout.visibility = 'none';
        continue;
      }

      if (ALWAYS_HIDE.has(id)) {
        layer.layout.visibility = 'none';
      }

      // 濾掉冷門／舊地籍地名（十二甲、八甲、五分埔、張犁、弄春池等），僅保留正式行政區
      if (id === 'label_other') {
        layer.filter = ['all', ['==', ['get', 'class'], 'suburb'], ...EXCLUDE_ODD_PLACES];
        layer.minzoom = 11;
      } else if (id === 'label_village') {
        layer.filter = ['all', ['==', ['get', 'class'], 'village'], ...EXCLUDE_ODD_PLACES];
        if (level === 'detailed') layer.minzoom = 15;
      }

      if (level === 'minimal') {
        if (MINIMAL_HIDE.has(id) || HIDE_RAIL_PREFIXES.some((p) => id.startsWith(p))) {
          layer.layout.visibility = 'none';
        }
      } else if (level === 'balanced') {
        if (BALANCED_HIDE.has(id) || HIDE_RAIL_PREFIXES.some((p) => id.startsWith(p))) {
          layer.layout.visibility = 'none';
        }
      }

      // 4) Google Maps 風格平滑漸變道路：縮小時自然變細淡化，不突兀消失、不加雜亂外框粗線
      if (layer.type === 'line' && (id.startsWith('highway-') || id.startsWith('bridge-') || id.startsWith('tunnel-'))) {
        const isTunnel = id.startsWith('tunnel-');
        if (id.includes('motorway-link')) {
          layer.minzoom = 11;
          layer.paint['line-color'] = isTunnel ? '#d4dde8' : '#c6d3e1';
          layer.paint['line-width'] = ['interpolate', ['exponential', 1.4], ['zoom'], 11, 0.8, 13, 1.8, 15, 3.8, 17, 6.5];
          layer.paint['line-opacity'] = isTunnel ? 0.7 : 0.95;
        } else if (id.includes('motorway')) {
          layer.minzoom = 5;
          layer.paint['line-color'] = isTunnel ? '#d2dce7' : '#c2cfe0';
          layer.paint['line-width'] = ['interpolate', ['exponential', 1.4], ['zoom'], 5, 0.7, 9, 1.6, 12, 3.2, 14, 5.2, 16, 8.8];
          layer.paint['line-opacity'] = isTunnel ? 0.72 : 0.96;
        } else if (id.includes('trunk') || id.includes('primary')) {
          layer.minzoom = 6;
          layer.paint['line-color'] = ['interpolate', ['linear'], ['zoom'], 7, '#d9e0e7', 10.5, '#f6f8fa', 12, '#ffffff'];
          layer.paint['line-width'] = ['interpolate', ['exponential', 1.4], ['zoom'], 6, 0.5, 9, 1.0, 11.5, 2.0, 13.5, 3.8, 15.5, 7.0, 17, 11];
          layer.paint['line-opacity'] = isTunnel
            ? ['interpolate', ['linear'], ['zoom'], 8, 0.35, 11, 0.65]
            : ['interpolate', ['linear'], ['zoom'], 6, 0.45, 9, 0.8, 11.5, 1];
        } else if (id.includes('secondary-tertiary') || id.includes('-link')) {
          layer.minzoom = 9.5;
          layer.paint['line-color'] = '#ffffff';
          layer.paint['line-width'] = ['interpolate', ['exponential', 1.4], ['zoom'], 9.5, 0.4, 11.5, 1.0, 13.5, 2.3, 15.5, 5.0, 17, 8.5];
          layer.paint['line-opacity'] = isTunnel
            ? ['interpolate', ['linear'], ['zoom'], 10, 0, 12, 0.55]
            : ['interpolate', ['linear'], ['zoom'], 9.5, 0, 11, 0.7, 12.5, 1];
        } else if (id.includes('minor') || id.includes('service-track')) {
          layer.minzoom = level === 'minimal' ? 14.5 : 11.8;
          layer.paint['line-color'] = '#ffffff';
          layer.paint['line-width'] = ['interpolate', ['exponential', 1.4], ['zoom'], 12, 0.45, 13.5, 1.15, 15, 2.6, 17, 5.8];
          layer.paint['line-opacity'] = isTunnel
            ? ['interpolate', ['linear'], ['zoom'], 12, 0, 13.8, 0.5]
            : level === 'minimal'
              ? ['interpolate', ['linear'], ['zoom'], 14.5, 0, 15.5, 0.9]
              : ['interpolate', ['linear'], ['zoom'], 11.8, 0, 13.0, 0.72, 14.2, 1];
        }
      }

      if (id === 'highway-area') {
        layer.minzoom = level === 'minimal' ? 15 : 13.5;
        layer.paint['fill-color'] = '#ffffff';
      }

      // 路名與字體層級：極簡不顯示干擾路名（放大至最細才顯示）；簡潔顯示主幹道路名；完整加次要街名與路牌
      if (id === 'highway-name-major') {
        layer.minzoom = level === 'minimal' ? 14.2 : level === 'balanced' ? 11.0 : 10.5;
        layer.layout['symbol-spacing'] = level === 'detailed' ? 280 : 380;
        layer.paint['text-color'] = '#4b5563';
        layer.paint['text-halo-color'] = '#ffffff';
        layer.paint['text-halo-width'] = 1.6;
      } else if (id === 'highway-name-minor') {
        layer.minzoom = level === 'detailed' ? 12.5 : 14.2;
        layer.layout['symbol-spacing'] = 300;
        layer.paint['text-color'] = '#6b7280';
        layer.paint['text-halo-color'] = '#ffffff';
        layer.paint['text-halo-width'] = 1.4;
      } else if (id.startsWith('label_')) {
        layer.paint['text-color'] = '#374151';
        layer.paint['text-halo-color'] = '#ffffff';
        layer.paint['text-halo-width'] = 1.6;
      }

      // 5) 建築物輪廓（極簡近景才出現 / 簡潔柔和顯示 / 完整提早且清晰顯示）
      if (id === 'building' || id === 'building-top') {
        layer.layout.visibility = 'visible';
        if (level === 'minimal') {
          layer.minzoom = 16;
          if (id === 'building') {
            layer.paint['fill-color'] = '#e4e7eb';
            layer.paint['fill-opacity'] = ['interpolate', ['linear'], ['zoom'], 16, 0, 16.8, 0.72];
          } else {
            layer.paint['fill-color'] = '#e8ebee';
            layer.paint['fill-outline-color'] = '#d7dce2';
            layer.paint['fill-opacity'] = ['interpolate', ['linear'], ['zoom'], 16, 0, 16.8, 0.8];
          }
        } else if (level === 'balanced') {
          layer.minzoom = 13.0;
          if (id === 'building') {
            layer.paint['fill-color'] = '#e1e6eb';
            layer.paint['fill-opacity'] = ['interpolate', ['linear'], ['zoom'], 13.0, 0.35, 14.5, 0.82];
          } else {
            layer.paint['fill-color'] = '#e7ebef';
            layer.paint['fill-outline-color'] = '#d2d9e0';
            layer.paint['fill-opacity'] = ['interpolate', ['linear'], ['zoom'], 13.0, 0.3, 14.5, 0.88];
          }
        } else {
          layer.minzoom = 11.5;
          if (id === 'building') {
            layer.paint['fill-color'] = '#d8dfe6';
            layer.paint['fill-opacity'] = 0.94;
          } else {
            layer.paint['fill-color'] = '#e2e7ec';
            layer.paint['fill-outline-color'] = '#bfc8d2';
            layer.paint['fill-opacity'] = 0.98;
          }
        }
      }

      // 6) POI 與大眾運輸層級差異：極簡全關 / 簡潔顯示捷運與火車站（不含公車站）/ 完整開啟地標與景點
      if (id === 'poi_r1' || id === 'poi_r7' || id === 'poi_r20') {
        layer.layout.visibility = level === 'detailed' ? 'visible' : 'none';
        if (level === 'detailed') {
          layer.minzoom = id === 'poi_r1' ? 11.5 : id === 'poi_r7' ? 12.5 : 13.5;
          if (layer.filter) {
            layer.filter = ['all', layer.filter, ...EXCLUDE_ODD_PLACES];
          }
        }
      } else if (id === 'poi_transit') {
        layer.layout.visibility = level === 'minimal' ? 'none' : 'visible';
        if (level === 'balanced') {
          layer.filter = ['all', ['match', ['get', 'class'], ['rail', 'airport'], true, false], ...EXCLUDE_ODD_PLACES];
          layer.minzoom = 11.0;
        } else if (level === 'detailed') {
          layer.filter = ['all', ['match', ['get', 'class'], ['rail', 'airport'], true, false], ...EXCLUDE_ODD_PLACES];
          layer.minzoom = 10.5;
        }
      }
    }
    return style;
  }

  function clearBaseLayers() {
    if (glLayer && map) {
      map.removeLayer(glLayer);
      glLayer = null;
    }
    for (const layer of rasterLayers) {
      if (map) map.removeLayer(layer);
    }
    rasterLayers = [];
  }

  function setRasterFallback(level) {
    clearBaseLayers();
    if (!map) return;
    if (level === 'minimal') {
      // z<=16 使用無建築輪廓層級，z>=17 放大至近景時才顯示細節建築
      const overview = L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
        {
          minZoom: 1,
          maxZoom: 16,
          maxNativeZoom: 14,
          attribution: 'Tiles &copy; Esri &mdash; &copy; OpenStreetMap contributors',
        },
      ).addTo(map);
      const closeup = L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
        {
          minZoom: 17,
          maxZoom: 19,
          maxNativeZoom: 18,
          attribution: 'Tiles &copy; Esri &mdash; &copy; OpenStreetMap contributors',
        },
      ).addTo(map);
      rasterLayers = [overview, closeup];
    } else if (level === 'balanced') {
      rasterLayers = [
        L.tileLayer(
          'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
          {
            maxNativeZoom: 18,
            maxZoom: 19,
            attribution: 'Tiles &copy; Esri &mdash; &copy; OpenStreetMap contributors',
          },
        ).addTo(map),
      ];
    } else {
      rasterLayers = [
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
          maxZoom: 19,
          attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        }).addTo(map),
      ];
    }
  }

  async function setStyle(level = currentStyle, lang = currentLang) {
    const key = ['minimal', 'balanced', 'detailed'].includes(level) ? level : 'minimal';
    const langKey = lang === 'en' ? 'en' : 'zh';
    currentStyle = key;
    currentLang = langKey;
    applyToneClass(key);
    if (!map) return;

    // 若地圖目前處於隱藏分頁（例如在「更多 → 設定」切換），延後至切回地圖顯示時立即重繪，避免隱藏畫布更新失效
    const el = document.getElementById('food-map');
    if (!el || el.offsetWidth === 0 || el.offsetHeight === 0) {
      pendingStyleApply = true;
      return;
    }
    pendingStyleApply = false;

    if (window.L?.maplibreGL && hasWebGL()) {
      try {
        const raw = await fetchVectorBaseStyle();
        if (currentStyle !== key || currentLang !== langKey) return;
        const styled = customizeVectorStyle(raw, key, langKey);
        if (glLayer && glLayer.getMaplibreMap) {
          const glMap = glLayer.getMaplibreMap();
          glMap.setStyle(styled, {diff: false});
          glMap.once('styledata', () => {
            if (glLayer && typeof glLayer._update === 'function') glLayer._update();
            glMap.resize();
            if (typeof glMap.triggerRepaint === 'function') glMap.triggerRepaint();
          });
          return;
        }
        clearBaseLayers();
        glLayer = L.maplibreGL({
          style: styled,
          attribution: '&copy; <a href="https://openfreemap.org">OpenFreeMap</a> &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        }).addTo(map);
        return;
      } catch {
        // 若向量圖資或 WebGL 不可用，平滑退回圖磚備援
      }
    }
    setRasterFallback(key);
  }

  async function setLanguage(lang = 'zh') {
    const langKey = lang === 'en' ? 'en' : 'zh';
    currentLang = langKey;
    await setStyle(currentStyle, langKey);
    if (lastPlaces.length) {
      setPlaces(lastPlaces);
    }
  }

  function buildPopup(place) {
    const popup = document.createElement('div');
    popup.className = 'bite-popup-card';
    const photoUrl = place.photo_url || (place.interior_image
      ? `https://images.unsplash.com/${place.interior_image}?auto=format&fit=crop&w=440&q=80`
      : '');
    if (photoUrl) {
      const photo = document.createElement('img');
      photo.className = 'bite-popup-photo';
      photo.src = photoUrl;
      photo.alt = `${place.name} 店內環境`;
      photo.loading = 'lazy';
      popup.append(photo);
    }

    const header = document.createElement('div');
    header.className = 'bite-popup-head';
    const name = document.createElement('div');
    name.className = 'bite-popup-title';
    name.textContent = place.name;
    header.append(name);

    const isEn = currentLang === 'en';
    const badges = document.createElement('div');
    badges.className = 'bite-popup-badges';
    if (place.saved) {
      const savedChip = document.createElement('span');
      savedChip.className = 'bite-popup-saved-chip';
      savedChip.textContent = isEn ? '★ Saved' : '★ 珍藏';
      badges.append(savedChip);
    }
    if (place.category) {
      const cat = document.createElement('span');
      cat.className = 'bite-popup-chip';
      cat.textContent = place.category;
      badges.append(cat);
    }
    if (place.open_now === true || place.open_now === false) {
      const open = document.createElement('span');
      open.className = place.open_now ? 'bite-popup-open is-open' : 'bite-popup-open is-closed';
      open.textContent = place.open_now ? (isEn ? 'Open' : '營業中') : (isEn ? 'Closed' : '休息中');
      badges.append(open);
    }
    popup.append(header, badges);

    const meta = document.createElement('div');
    meta.className = 'bite-popup-meta';
    const star = document.createElement('span');
    star.className = 'bite-popup-star';
    const reviewText = place.reviews ? ` (${place.reviews})` : '';
    star.textContent = `★ ${place.rating || '4.7'}${reviewText}`;
    const price = document.createElement('span');
    price.textContent = `· ${place.price || (isEn ? 'See menu' : '依店內消費')}`;
    meta.append(star, price);
    popup.append(meta);

    const actions = document.createElement('div');
    actions.className = 'bite-popup-actions';

    const saveBtn = document.createElement('button');
    saveBtn.type = 'button';
    saveBtn.className = place.saved ? 'bite-popup-save is-saved' : 'bite-popup-save';
    saveBtn.textContent = place.saved ? (isEn ? '★ Saved' : '★ 已珍藏') : (isEn ? '☆ Save' : '☆ 珍藏餐廳');
    saveBtn.addEventListener('click', (ev) => {
      ev.preventDefault();
      ev.stopPropagation();
      if (typeof window.emitEvent === 'function') {
        window.emitEvent('food_toggle_save', {id: place.id});
      }
    });
    actions.append(saveBtn);

    if (place.maps_url) {
      const link = document.createElement('a');
      link.className = 'bite-popup-link';
      link.href = place.maps_url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = 'Google Maps ↗';
      actions.append(link);
    }
    popup.append(actions);
    return popup;
  }

  function setPlaces(places) {
    lastPlaces = Array.isArray(places) ? places : [];
    if (!map) return;
    let openPopupId = null;
    for (const [id, marker] of markers.entries()) {
      if (marker.isPopupOpen && marker.isPopupOpen()) {
        openPopupId = id;
      }
      map.removeLayer(marker);
    }
    markers.clear();

    for (const place of places || []) {
      if (!Number.isFinite(place.lat) || !Number.isFinite(place.lng)) continue;
      const style = PIN_STYLES[place.kind] || PIN_STYLES.restaurant;
      const savedClass = place.saved ? 'bite-pin-inner is-saved' : 'bite-pin-inner';
      const starBadge = place.saved ? '<i class="bite-pin-star">★</i>' : '';
      const icon = L.divIcon({
        className: 'bite-leaflet-pin',
        html: `<span style="background:${style.bg}" class="${savedClass}">${style.emoji}${starBadge}</span>`,
        iconSize: [42, 42],
        iconAnchor: [21, 21],
      });
      const marker = L.marker([place.lat, place.lng], {
        icon,
        zIndexOffset: place.saved ? 500 : 0,
      }).addTo(map);
      marker.bindPopup(buildPopup(place), {maxWidth: 264, minWidth: 220});
      markers.set(place.id, marker);
      if (openPopupId && place.id === openPopupId) {
        marker.openPopup();
      }
    }
  }

  function setDistricts(districts) {
    lastDistricts = Array.isArray(districts) ? districts : [];
    if (!map) return;
    for (const layer of districtLayers) {
      map.removeLayer(layer);
    }
    districtLayers = [];
    for (const d of lastDistricts) {
      if (!Number.isFinite(d.lat) || !Number.isFinite(d.lng)) continue;
      const radius = Math.max(240, Math.min(720, Number(d.radius_m) || 380));
      const zone = L.circle([d.lat, d.lng], {
        radius,
        color: '#e5b83b',
        weight: 1.5,
        opacity: 0.72,
        dashArray: '4 4',
        fillColor: '#ffe97d',
        fillOpacity: 0.28,
        interactive: true,
      }).addTo(map);
      const distTxt = d.distance_text ? ` · ${d.distance_text}` : '';
      const countTxt = d.spot_count ? (currentLang === 'en' ? ` (${d.spot_count} spots)` : `（${d.spot_count} 家）`) : '';
      zone.bindTooltip(`${d.name || ''}${distTxt}${countTxt}`, {
        direction: 'top',
        sticky: true,
        opacity: 0.94,
      });
      districtLayers.push(zone);

      const labelHtml = `<div style="display:inline-flex;align-items:center;gap:4px;padding:2px 8px;border-radius:999px;background:rgba(255,248,209,.92);border:1px solid rgba(229,184,59,.7);color:#6e4e00;font-size:10.5px;font-weight:700;white-space:nowrap;box-shadow:0 2px 6px rgba(110,78,0,.14);transform:translate(-50%,-50%)"><span>${d.name || ''}</span>${d.distance_text ? `<span style="opacity:.82;font-weight:600">${d.distance_text}</span>` : ''}</div>`;
      const lbl = L.marker([d.lat, d.lng], {
        interactive: false,
        zIndexOffset: -120,
        icon: L.divIcon({
          className: 'bite-district-zone-lbl',
          html: labelHtml,
          iconSize: [0, 0],
          iconAnchor: [0, 0],
        }),
      }).addTo(map);
      districtLayers.push(lbl);
    }
  }

  function zoomAtPoint(containerPoint, targetZoom) {
    if (!map) return;
    const minZ = typeof map.getMinZoom === 'function' ? map.getMinZoom() : 3;
    const maxZ = typeof map.getMaxZoom === 'function' ? map.getMaxZoom() : 19;
    const nextZoom = Math.max(minZ, Math.min(maxZ, targetZoom));
    if (Math.abs(nextZoom - map.getZoom()) < 0.0001) return;
    const scale = map.getZoomScale(nextZoom);
    const viewHalf = map.getSize().divideBy(2);
    const centerOffset = containerPoint.subtract(viewHalf).multiplyBy(1 - 1 / scale);
    const newCenter = map.containerPointToLatLng(viewHalf.add(centerOffset));
    map.setView(newCenter, nextZoom, {animate: false});
  }

  function bindTrackpadGestures(leafletMap) {
    const container = leafletMap.getContainer();
    let gestureStartZoom = null;
    let gesturePoint = null;
    let zoomRaf = null;
    let targetZoom = null;
    let zoomAnchorPoint = null;
    let lastFrameTime = 0;

    const stopZoomAnimation = () => {
      if (zoomRaf !== null) {
        cancelAnimationFrame(zoomRaf);
        zoomRaf = null;
      }
      targetZoom = null;
      zoomAnchorPoint = null;
      lastFrameTime = 0;
    };

    const stepZoomAnimation = (now) => {
      if (targetZoom === null || !zoomAnchorPoint || !map) {
        stopZoomAnimation();
        return;
      }
      const currentZoom = map.getZoom();
      const diff = targetZoom - currentZoom;
      if (Math.abs(diff) < 0.001) {
        zoomAtPoint(zoomAnchorPoint, targetZoom);
        stopZoomAnimation();
        return;
      }
      const dt = lastFrameTime ? Math.min(0.05, (now - lastFrameTime) / 1000) : 1 / 60;
      lastFrameTime = now;
      // 柔和指數緩出（ease-out）：起手即刻跟手、尾端平滑減速停止
      const factor = 1 - Math.exp(-dt * 16);
      zoomAtPoint(zoomAnchorPoint, currentZoom + diff * factor);
      zoomRaf = requestAnimationFrame(stepZoomAnimation);
    };

    const scheduleZoomTo = (point, nextTarget) => {
      const minZ = typeof leafletMap.getMinZoom === 'function' ? leafletMap.getMinZoom() : 3;
      const maxZ = typeof leafletMap.getMaxZoom === 'function' ? leafletMap.getMaxZoom() : 19;
      const clampedTarget = Math.max(minZ, Math.min(maxZ, nextTarget));
      const wasIdle = zoomRaf === null;
      targetZoom = clampedTarget;
      zoomAnchorPoint = point;
      if (wasIdle) {
        // 起手立刻推進一小步消除延遲，小幅度捏合也能馬上看見縮放反應
        const cur = leafletMap.getZoom();
        zoomAtPoint(point, cur + (clampedTarget - cur) * 0.32);
        lastFrameTime = performance.now();
        zoomRaf = requestAnimationFrame(stepZoomAnimation);
      }
    };

    const onWheel = (e) => {
      if (e.target && e.target.closest && e.target.closest('.leaflet-popup')) {
        return;
      }
      e.preventDefault();
      e.stopPropagation();

      const scale = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 100 : 1;
      const dx = (e.deltaX || 0) * scale;
      const dy = (e.deltaY || 0) * scale;

      if (e.ctrlKey) {
        // 觸控板雙指撐開（dy < 0 放大）與雙指捏合（dy > 0 縮小）
        // 加入微幅動作補償曲線：輕微張合就能立刻反應，大幅度則維持平順不暴衝
        const clamped = Math.max(-60, Math.min(60, dy));
        const absDy = Math.abs(clamped);
        if (absDy < 0.01) return;
        const zoomStep = Math.sign(clamped) * (absDy * 0.026 + Math.pow(absDy, 0.72) * 0.032);
        const point = leafletMap.mouseEventToContainerPoint(e);
        const baseZoom = targetZoom !== null ? targetZoom : leafletMap.getZoom();
        scheduleZoomTo(point, baseZoom - zoomStep);
      } else if (Math.abs(dx) > 0.01 || Math.abs(dy) > 0.01) {
        // 觸控板雙指上下左右滑動一律平移地圖，不觸發縮放
        stopZoomAnimation();
        leafletMap.panBy([dx, dy], {animate: false});
      }
    };

    const onGestureStart = (e) => {
      e.preventDefault();
      stopZoomAnimation();
      gestureStartZoom = leafletMap.getZoom();
      gesturePoint = leafletMap.mouseEventToContainerPoint(e);
    };

    const onGestureChange = (e) => {
      e.preventDefault();
      if (gestureStartZoom === null) return;
      const point = gesturePoint || leafletMap.mouseEventToContainerPoint(e);
      const rawDelta = Math.log2(Math.max(0.1, e.scale || 1));
      const absDelta = Math.abs(rawDelta);
      const boostedDelta = absDelta < 0.001
        ? 0
        : Math.sign(rawDelta) * (absDelta * 1.65 + Math.pow(absDelta, 0.75) * 0.28);
      scheduleZoomTo(point, gestureStartZoom + boostedDelta);
    };

    const onGestureEnd = (e) => {
      e.preventDefault();
      gestureStartZoom = null;
      gesturePoint = null;
    };

    leafletMap.on('dragstart', stopZoomAnimation);
    container.addEventListener('wheel', onWheel, {passive: false});
    container.addEventListener('gesturestart', onGestureStart, {passive: false});
    container.addEventListener('gesturechange', onGestureChange, {passive: false});
    container.addEventListener('gestureend', onGestureEnd, {passive: false});

    return () => {
      stopZoomAnimation();
      leafletMap.off('dragstart', stopZoomAnimation);
      container.removeEventListener('wheel', onWheel);
      container.removeEventListener('gesturestart', onGestureStart);
      container.removeEventListener('gesturechange', onGestureChange);
      container.removeEventListener('gestureend', onGestureEnd);
    };
  }

  function init(places, style = 'minimal', lang = 'zh') {
    if (!window.L) throw new Error('Leaflet 地圖程式載入失敗');
    if (unbindTrackpadGestures) {
      unbindTrackpadGestures();
      unbindTrackpadGestures = null;
    }
    if (map) {
      map.remove();
      markers.clear();
      userMarker = null;
      glLayer = null;
      rasterLayers = [];
    }
    map = L.map('food-map', {
      scrollWheelZoom: false,
      doubleClickZoom: false,
      zoomSnap: 0,
      zoomDelta: 1,
      minZoom: 3,
      maxZoom: 19,
      zoomControl: false,
    }).setView(defaultCenter, 13);
    unbindTrackpadGestures = bindTrackpadGestures(map);
    setStyle(style, lang);
    L.control.zoom({position: 'topright'}).addTo(map);

    setPlaces(places);
    if (lastDistricts.length) setDistricts(lastDistricts);

    if (!resizeBound) {
      window.addEventListener('resize', resize);
      resizeBound = true;
    }
    requestAnimationFrame(() => map.invalidateSize());
    setTimeout(() => map && map.invalidateSize(), 180);
  }

  function setCenter(lat, lng, zoom = 14) {
    if (!map || !Number.isFinite(lat) || !Number.isFinite(lng)) return;
    map.flyTo([lat, lng], zoom, {duration: 0.55});
  }

  function focus(place) {
    const marker = markers.get(place.id);
    if (!map) return;
    if (marker) {
      map.flyTo(marker.getLatLng(), 15.5, {duration: 0.6});
      marker.openPopup();
    } else if (Number.isFinite(place.lat) && Number.isFinite(place.lng)) {
      map.flyTo([place.lat, place.lng], 15.5, {duration: 0.6});
    }
  }

  function getView() {
    if (!map) return {lat: defaultCenter[0], lng: defaultCenter[1], radius: 1200};
    const c = map.getCenter();
    const b = map.getBounds();
    const halfDist = map.distance(c, b.getNorthEast());
    const radius = Math.round(Math.max(400, Math.min(halfDist || 1200, 4000)));
    return {lat: c.lat, lng: c.lng, radius};
  }

  function locate(zoom = 14) {
    if (!map) return Promise.resolve({ok: false, lat: defaultCenter[0], lng: defaultCenter[1]});
    return new Promise((resolve) => {
      const fallback = () => {
        map.flyTo(defaultCenter, zoom, {duration: 0.6});
        resolve({ok: true, source: 'fallback', lat: defaultCenter[0], lng: defaultCenter[1]});
      };
      if (!navigator.geolocation) {
        fallback();
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = pos.coords.latitude;
          const lng = pos.coords.longitude;
          const latlng = [lat, lng];
          if (userMarker) {
            userMarker.setLatLng(latlng);
          } else {
            userMarker = L.circleMarker(latlng, {
              radius: 9,
              color: '#ffffff',
              weight: 3,
              fillColor: '#1d6b52',
              fillOpacity: 1,
            }).addTo(map);
            userMarker.bindPopup('你目前的位置');
          }
          map.flyTo(latlng, zoom, {duration: 0.6});
          resolve({ok: true, source: 'gps', lat, lng});
        },
        () => fallback(),
        {enableHighAccuracy: false, timeout: 4000, maximumAge: 60000},
      );
    });
  }

  function resize() {
    if (map) {
      requestAnimationFrame(() => {
        if (!map) return;
        map.invalidateSize();
        if (glLayer && glLayer.getMaplibreMap) {
          glLayer.getMaplibreMap().resize();
        }
        if (pendingStyleApply) {
          setStyle(currentStyle, currentLang);
        }
      });
    }
  }

  function getCurrentPosition() {
    return new Promise((resolve) => {
      if (!navigator.geolocation) {
        resolve({ok: false, reason: 'unsupported'});
        return;
      }
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          resolve({
            ok: true,
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
            accuracy: pos.coords.accuracy || 0,
            source: 'gps',
          });
        },
        (err) => {
          resolve({ok: false, reason: err && err.message ? err.message : 'denied'});
        },
        {enableHighAccuracy: true, timeout: 6000, maximumAge: 60000},
      );
    });
  }

  return {init, setPlaces, setDistricts, setStyle, setLanguage, setCenter, focus, getView, locate, getCurrentPosition, resize};
})();

window.foodGestures = (() => {
  let bound = false;
  let currentIdx = 2;
  let tabCount = 5;

  function getScreen() {
    return document.querySelector('.bite-phone-screen') || document.querySelector('.bite-shell');
  }

  function getDockSlider() {
    return document.querySelector('.bite-dock-slider');
  }

  function getMain() {
    return document.querySelector('.bite-main');
  }

  function setTabIndex(idx, visible = true) {
    const slider = getDockSlider();
    if (!slider) return;
    if (typeof idx === 'number' && idx >= 0 && idx < tabCount) {
      currentIdx = idx;
      slider.style.setProperty('--tab-idx', String(idx));
    }
    slider.style.setProperty('--swipe-shift', '0%');
    slider.style.opacity = visible ? '1' : '0';
  }

  function setPreview(ratio) {
    const clamped = Math.max(-0.32, Math.min(0.32, ratio));
    const slider = getDockSlider();
    if (slider && slider.style.opacity !== '0') {
      slider.classList.add('is-dragging');
      slider.style.setProperty('--swipe-shift', `${(clamped * 100).toFixed(1)}%`);
    }
    const main = getMain();
    if (main) {
      main.style.transition = 'none';
      main.style.opacity = String(Math.max(0.72, 1 - Math.abs(clamped) * 0.75));
      main.style.transform = `translateX(${(-clamped * 42).toFixed(1)}px)`;
    }
  }

  function resetPreview() {
    const slider = getDockSlider();
    if (slider) {
      slider.classList.remove('is-dragging');
      slider.style.setProperty('--swipe-shift', '0%');
    }
    const main = getMain();
    if (main) {
      main.style.transition = 'opacity .22s ease, transform .24s cubic-bezier(.22,1,.36,1)';
      main.style.opacity = '1';
      main.style.transform = 'translateX(0)';
    }
  }

  function animateEnter(dir = 0) {
    const main = getMain();
    if (!main) return;
    const offset = dir > 0 ? 22 : dir < 0 ? -22 : 0;
    main.style.transition = 'none';
    main.style.opacity = '0';
    main.style.transform = `translateX(${offset}px)`;
    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        main.style.transition = 'opacity .28s ease-out, transform .32s cubic-bezier(.22,1,.36,1)';
        main.style.opacity = '1';
        main.style.transform = 'translateX(0)';
      });
    });
  }

  function isInHorizontalScrollZone(target) {
    let el = target;
    while (el && el !== document.body && el !== document.documentElement) {
      if (el.nodeType === 1) {
        const cls = el.classList;
        if (
          cls &&
          (cls.contains('bite-hscroll') ||
            cls.contains('bite-quick-replies') ||
            cls.contains('bite-story-thumbs') ||
            cls.contains('bite-map-filters') ||
            cls.contains('q-slider') ||
            cls.contains('q-tabs'))
        ) {
          return true;
        }
        const style = window.getComputedStyle ? window.getComputedStyle(el) : null;
        if (style) {
          const ox = style.overflowX;
          if ((ox === 'auto' || ox === 'scroll') && el.scrollWidth > el.clientWidth + 1) {
            return true;
          }
        }
      }
      el = el.parentElement;
    }
    return false;
  }

  function shouldIgnoreTarget(target) {
    if (!target || !target.closest) return false;
    return !!(
      target.closest('#food-map') ||
      target.closest('.bite-map-panel') ||
      target.closest('.q-dialog') ||
      target.closest('.q-menu') ||
      target.closest('.bite-spectrum-card') ||
      target.closest('.q-slider') ||
      target.closest('input, textarea, select')
    );
  }

  function commitSwipe(dir) {
    const slider = getDockSlider();
    if (slider) {
      slider.classList.remove('is-dragging');
      slider.style.setProperty('--swipe-shift', '0%');
      const nextIdx = Math.max(0, Math.min(tabCount - 1, currentIdx + dir));
      if (nextIdx !== currentIdx && slider.style.opacity !== '0') {
        slider.style.setProperty('--tab-idx', String(nextIdx));
      }
    }
    const main = getMain();
    if (main) {
      main.style.transition = 'opacity .14s ease-out, transform .14s ease-out';
      main.style.opacity = '0';
      main.style.transform = `translateX(${dir > 0 ? -18 : 18}px)`;
    }
    setTimeout(() => {
      if (typeof window.emitEvent === 'function') {
        window.emitEvent('food_swipe_tab', {dir});
      }
    }, 95);
  }

  function init() {
    if (bound) return;
    const screen = getScreen();
    if (!screen) return;
    bound = true;

    let accumX = 0;
    let lockedUntil = 0;
    let lastWheelAt = 0;
    let lastHScrollAt = 0;
    let snapTimer = null;

    // 聊天室單則訊息左右滑動回覆（同時支援 MacBook 雙指輕滑與手機單指滑動）
    let msgSwipeRow = null;
    let msgSwipeAccum = 0;
    let msgSwipeTimer = null;
    let msgSwipeLockUntil = 0;

    function findReplyableMsgRow(target) {
      if (!target || !target.closest) return null;
      return target.closest('.bite-msg-row[data-reply-enabled="1"]');
    }

    function setMsgSwipeVisual(row, shiftPx) {
      if (!row) return;
      const body = row.querySelector('.bite-msg-swipe-body');
      const badge = row.querySelector('.bite-swipe-reply-badge');
      const clamped = Math.max(-46, Math.min(46, shiftPx));
      if (body) {
        body.style.transition = 'none';
        body.style.transform = `translateX(${clamped.toFixed(1)}px)`;
      }
      if (badge) {
        const prog = Math.min(1, Math.abs(clamped) / 26);
        badge.style.opacity = String(prog.toFixed(2));
        badge.style.transform = `scale(${(0.75 + prog * 0.25).toFixed(2)})`;
        if (clamped < 0) {
          badge.style.left = 'auto';
          badge.style.right = '4px';
        } else {
          badge.style.right = 'auto';
          badge.style.left = '4px';
        }
      }
    }

    function resetMsgSwipeVisual(row) {
      if (!row) return;
      const body = row.querySelector('.bite-msg-swipe-body');
      const badge = row.querySelector('.bite-swipe-reply-badge');
      if (body) {
        body.style.transition = 'transform .22s cubic-bezier(.22,1,.36,1)';
        body.style.transform = 'translateX(0)';
      }
      if (badge) {
        badge.style.opacity = '0';
        badge.style.transform = 'scale(0.75)';
      }
    }

    function triggerMsgReply(row) {
      if (!row) return;
      const roomKey = row.getAttribute('data-room-key') || '';
      const msgIdx = parseInt(row.getAttribute('data-msg-idx') || '-1', 10);
      resetMsgSwipeVisual(row);
      if (roomKey && msgIdx >= 0 && typeof window.emitEvent === 'function') {
        window.emitEvent('food_chat_reply', {room_key: roomKey, msg_idx: msgIdx});
      }
    }

    const onWheel = (e) => {
      if (e.ctrlKey || shouldIgnoreTarget(e.target)) return;
      const scale = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 100 : 1;
      const dx = (e.deltaX || 0) * scale;
      const dy = (e.deltaY || 0) * scale;
      if (Math.abs(dx) <= Math.abs(dy) * 1.05 || Math.abs(dx) < 0.5) return;

      const now = performance.now();
      // 1) 若在聊天訊息泡泡上左右滑動 → 優先執行「滑動回覆」，不觸發換頁
      const msgRow = findReplyableMsgRow(e.target);
      if (msgRow) {
        e.preventDefault();
        lastHScrollAt = now;
        if (now < msgSwipeLockUntil) {
          if (Math.abs(dx) >= 2) msgSwipeLockUntil = Math.max(msgSwipeLockUntil, now + 90);
          return;
        }
        if (msgSwipeRow && msgSwipeRow !== msgRow) {
          resetMsgSwipeVisual(msgSwipeRow);
          msgSwipeAccum = 0;
        }
        msgSwipeRow = msgRow;
        msgSwipeAccum += -dx; // 自然滑動方向與手勢一致
        clearTimeout(msgSwipeTimer);
        setMsgSwipeVisual(msgRow, msgSwipeAccum * 0.9);
        if (Math.abs(msgSwipeAccum) >= 24 || Math.abs(dx) >= 14) {
          const targetRow = msgRow;
          msgSwipeRow = null;
          msgSwipeAccum = 0;
          msgSwipeLockUntil = now + 380;
          triggerMsgReply(targetRow);
          return;
        }
        msgSwipeTimer = setTimeout(() => {
          resetMsgSwipeVisual(msgSwipeRow);
          msgSwipeRow = null;
          msgSwipeAccum = 0;
        }, 160);
        return;
      }

      // 2) 任何橫向捲動區塊（最近查詢、其他商圈、分類列、快捷回覆、照片縮圖列等）一律優先橫向捲動，不切換分頁
      if (isInHorizontalScrollZone(e.target)) {
        lastHScrollAt = now;
        if (accumX !== 0) {
          accumX = 0;
          resetPreview();
        }
        return;
      }
      // 剛滑完橫向區塊或剛滑動回覆的短暫慣性緩衝內，避免游標微偏誤觸換頁
      if (now - lastHScrollAt < 340) {
        return;
      }

      e.preventDefault();
      if (now - lastWheelAt > 180) {
        accumX = 0;
      }
      lastWheelAt = now;

      if (now < lockedUntil) {
        // 吸收 MacBook 觸控板慣性餘滑，確保單次輕滑只切換一頁
        if (Math.abs(dx) >= 2.2) {
          lockedUntil = Math.max(lockedUntil, now + 90);
        }
        return;
      }

      accumX += dx;
      clearTimeout(snapTimer);
      const ratio = accumX / 72;
      setPreview(ratio);

      // 輕輕小範圍滑動（累積 22px 或單次輕撥 ≥ 14px）即順暢換頁
      if (Math.abs(accumX) >= 22 || Math.abs(dx) >= 14) {
        const dir = (accumX || dx) > 0 ? 1 : -1;
        accumX = 0;
        lockedUntil = now + 320;
        commitSwipe(dir);
        return;
      }

      snapTimer = setTimeout(() => {
        accumX = 0;
        resetPreview();
      }, 150);
    };

    let touchStartX = 0;
    let touchStartY = 0;
    let touchStartTime = 0;
    let touchActive = false;
    let touchLocked = false;
    let touchLastDx = 0;
    let touchMsgRow = null;

    const onTouchStart = (e) => {
      if (e.touches.length !== 1 || shouldIgnoreTarget(e.target) || isInHorizontalScrollZone(e.target)) {
        touchActive = false;
        touchMsgRow = null;
        return;
      }
      touchStartX = e.touches[0].clientX;
      touchStartY = e.touches[0].clientY;
      touchStartTime = performance.now();
      touchMsgRow = findReplyableMsgRow(e.target);
      touchActive = true;
      touchLocked = false;
      touchLastDx = 0;
    };

    const onTouchMove = (e) => {
      if (!touchActive || e.touches.length !== 1) return;
      const dx = e.touches[0].clientX - touchStartX;
      const dy = e.touches[0].clientY - touchStartY;
      if (!touchLocked) {
        if (Math.abs(dy) > 10 && Math.abs(dy) >= Math.abs(dx) * 1.1) {
          touchActive = false;
          touchMsgRow = null;
          return;
        }
        if (Math.abs(dx) > 5 && Math.abs(dx) > Math.abs(dy) * 1.05) {
          if (isInHorizontalScrollZone(e.target)) {
            touchActive = false;
            touchMsgRow = null;
            return;
          }
          touchLocked = true;
        } else {
          return;
        }
      }
      e.preventDefault();
      touchLastDx = dx;
      if (touchMsgRow) {
        setMsgSwipeVisual(touchMsgRow, dx * 0.72);
      } else {
        setPreview(-dx / 92);
      }
    };

    const onTouchEnd = () => {
      if (!touchActive || !touchLocked) {
        touchActive = false;
        touchLocked = false;
        touchMsgRow = null;
        return;
      }
      const dx = touchLastDx;
      const dt = Math.max(1, performance.now() - touchStartTime);
      const velocity = Math.abs(dx) / dt;
      const replyRow = touchMsgRow;
      touchActive = false;
      touchLocked = false;
      touchLastDx = 0;
      touchMsgRow = null;
      if (replyRow) {
        if (Math.abs(dx) >= 24 || (Math.abs(dx) >= 14 && velocity >= 0.2)) {
          triggerMsgReply(replyRow);
        } else {
          resetMsgSwipeVisual(replyRow);
        }
        return;
      }
      // 小幅滑動（≥ 22px）或輕快一撥（≥ 12px 且速度夠快）立即換頁
      if (Math.abs(dx) >= 22 || (Math.abs(dx) >= 12 && velocity >= 0.22)) {
        // 手指往右滑（dx > 0）→ 切至左邊分頁（dir = -1）；往左滑（dx < 0）→ 切至右邊分頁（dir = +1）
        commitSwipe(dx > 0 ? -1 : 1);
      } else {
        resetPreview();
      }
    };

    // 訊息項目雙指點擊（右鍵 contextmenu）與長按選單（檢舉／刪除／封鎖／主頁／靜音）
    let longPressTimer = null;
    let longPressOrigin = null;
    let suppressClickUntil = 0;

    function emitChatContext(el) {
      if (!el) return;
      const ctx = el.getAttribute('data-chat-ctx') || '';
      const msgIdx = parseInt(el.getAttribute('data-chat-msg-idx') || '-1', 10);
      if (ctx && typeof window.emitEvent === 'function') {
        window.emitEvent('food_chat_context', {ctx, msg_idx: Number.isNaN(msgIdx) ? -1 : msgIdx});
      }
    }

    const cancelLongPress = () => {
      if (longPressTimer !== null) {
        clearTimeout(longPressTimer);
        longPressTimer = null;
      }
      longPressOrigin = null;
    };

    const onContextMenu = (e) => {
      const ctxEl = e.target && e.target.closest ? e.target.closest('[data-chat-ctx]') : null;
      if (!ctxEl) return;
      e.preventDefault();
      e.stopPropagation();
      cancelLongPress();
      emitChatContext(ctxEl);
    };

    const onPointerDown = (e) => {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      const ctxEl = e.target && e.target.closest ? e.target.closest('[data-chat-ctx]') : null;
      if (!ctxEl) return;
      cancelLongPress();
      longPressOrigin = {x: e.clientX, y: e.clientY};
      longPressTimer = setTimeout(() => {
        longPressTimer = null;
        longPressOrigin = null;
        suppressClickUntil = performance.now() + 500;
        emitChatContext(ctxEl);
      }, 440);
    };

    const onPointerMove = (e) => {
      if (!longPressOrigin) return;
      if (Math.hypot(e.clientX - longPressOrigin.x, e.clientY - longPressOrigin.y) > 8) {
        cancelLongPress();
      }
    };

    const onCaptureClick = (e) => {
      if (performance.now() < suppressClickUntil) {
        e.preventDefault();
        e.stopPropagation();
      }
    };

    screen.addEventListener('wheel', onWheel, {passive: false});
    screen.addEventListener('touchstart', onTouchStart, {passive: true});
    screen.addEventListener('touchmove', onTouchMove, {passive: false});
    screen.addEventListener('touchend', onTouchEnd, {passive: true});
    screen.addEventListener('touchcancel', onTouchEnd, {passive: true});
    screen.addEventListener('contextmenu', onContextMenu, true);
    screen.addEventListener('pointerdown', onPointerDown, {passive: true});
    screen.addEventListener('pointermove', onPointerMove, {passive: true});
    screen.addEventListener('pointerup', cancelLongPress, {passive: true});
    screen.addEventListener('pointercancel', cancelLongPress, {passive: true});
    screen.addEventListener('click', onCaptureClick, true);
  }

  return {init, setTabIndex, animateEnter};
})();

window.foodCopyText = (text) => {
  const s = String(text || '');
  if (!s) return;
  if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
    navigator.clipboard.writeText(s).catch(() => {});
    return;
  }
  try {
    const ta = document.createElement('textarea');
    ta.value = s;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
  } catch {
    // ignore clipboard fallback errors
  }
};
