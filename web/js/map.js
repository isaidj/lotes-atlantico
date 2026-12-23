/* ==========================================================================
   Lotes Atlántico — Interactive Map Controller (Leaflet + SVG Fallback)
   ========================================================================== */

(function (global) {
  'use strict';

  const FOCUS_VIEWS = {
    all: { center: [10.76, -74.94], zoom: 10 },
    barranquilla: { center: [10.9878, -74.7889], zoom: 12 },
    'via-al-mar': { center: [10.895, -75.015], zoom: 11 },
    oriental: { center: [10.785, -74.765], zoom: 11 }
  };

  const SOIL_COLORS = {
    urbano: '#13262F',
    expansion: '#C4552D',
    campestre: '#1B7A5E',
    rural: '#7D6B38',
    comercial: '#2A6373'
  };

  function formatShortCOP(amount) {
    if (!amount || isNaN(amount)) return '$—';
    const millions = amount / 1e6;
    if (millions >= 1000) {
      return '$' + (millions / 1000).toFixed(2).replace(/\.00$/, '').replace('.', ',') + 'B';
    }
    return '$' + (millions >= 100 ? Math.round(millions) : Number(millions.toFixed(1)).toString().replace('.', ',')) + 'M';
  }

  function formatFullCOP(amount) {
    if (!amount || isNaN(amount)) return '$0';
    return new Intl.NumberFormat('es-CO', {
      style: 'currency',
      currency: 'COP',
      maximumFractionDigits: 0
    }).format(amount);
  }

  function getZoneColor(precioM2) {
    if (precioM2 >= 800000) return '#C4552D';
    if (precioM2 >= 350000) return '#C6861E';
    if (precioM2 >= 180000) return '#2A6373';
    return '#1B7A5E';
  }

  class AtlanticoMap {
    constructor(containerId, callbacks) {
      this.containerId = containerId;
      this.callbacks = callbacks || {};
      this.useLeaflet = typeof global.L !== 'undefined';
      this.map = null;
      this.markersLayer = null;
      this.zonesLayer = null;
      this.tileLayers = {};
      this.activeBasemap = 'topo';
      this.showZones = true;
      this.selectedLotId = null;
      this.pickMode = false;
      this.currentLots = [];
      this.currentZones = [];
      this.markersById = new Map();
      this.fallbackBounds = { minLat: 10.22, maxLat: 11.12, minLng: -75.32, maxLng: -74.66 };
      this._init();
    }

    _init() {
      const container = document.getElementById(this.containerId);
      if (!container) return;

      if (this.useLeaflet) {
        try {
          this.map = L.map(this.containerId, {
            center: FOCUS_VIEWS.all.center,
            zoom: FOCUS_VIEWS.all.zoom,
            zoomControl: false,
            preferCanvas: true
          });

          L.control.zoom({ position: 'bottomright' }).addTo(this.map);

          this.tileLayers.topo = L.tileLayer(
            'https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}',
            {
              attribution: 'Tiles &copy; Esri &mdash; Esri, Garmin, USGS, OpenStreetMap contributors',
              maxZoom: 18
            }
          );

          this.tileLayers.street = L.tileLayer(
            'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}',
            {
              attribution: 'Tiles &copy; Esri',
              maxZoom: 18
            }
          );

          this.tileLayers.osm = L.tileLayer(
            'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
            {
              attribution: '&copy; OpenStreetMap contributors',
              maxZoom: 19
            }
          );

          this.tileLayers.topo.addTo(this.map);

          this.zonesLayer = L.layerGroup().addTo(this.map);
          this.markersLayer = L.layerGroup().addTo(this.map);

          this.map.on('click', (e) => {
            if (this.pickMode && this.callbacks.onPickCoords) {
              this.callbacks.onPickCoords(
                Number(e.latlng.lat.toFixed(5)),
                Number(e.latlng.lng.toFixed(5))
              );
            }
          });
          return;
        } catch (err) {
          console.warn('Leaflet falló al inicializar, usando mapa SVG cartográfico:', err);
          this.useLeaflet = false;
        }
      }

      this._renderFallbackSVG();
    }

    invalidateSize() {
      if (this.useLeaflet && this.map) {
        setTimeout(() => this.map.invalidateSize(), 120);
      }
    }

    cycleBasemap() {
      if (!this.useLeaflet || !this.map) return 'Cartográfico SVG';
      const order = ['topo', 'street', 'osm'];
      const labels = {
        topo: 'Mapa: Relieve',
        street: 'Mapa: Calles',
        osm: 'Mapa: OSM'
      };
      const nextIdx = (order.indexOf(this.activeBasemap) + 1) % order.length;
      const nextKey = order[nextIdx];
      this.map.removeLayer(this.tileLayers[this.activeBasemap]);
      this.tileLayers[nextKey].addTo(this.map);
      this.activeBasemap = nextKey;
      return labels[nextKey];
    }

    setFocus(focusKey) {
      const target = FOCUS_VIEWS[focusKey] || FOCUS_VIEWS.all;
      if (this.useLeaflet && this.map) {
        this.map.flyTo(target.center, target.zoom, { duration: 0.7 });
      }
    }

    focusLot(lot) {
      if (!lot) return;
      this.selectedLotId = lot.id;
      if (this.useLeaflet && this.map) {
        if (typeof lot.lat === 'number' && typeof lot.lng === 'number') {
          this.map.flyTo([lot.lat, lot.lng], Math.max(this.map.getZoom(), 13), { duration: 0.6 });
        }
        const marker = this.markersById.get(lot.id);
        if (marker) {
          marker.openPopup();
        }
        this._refreshMarkerSelection();
      } else {
        this._renderFallbackSVG();
      }
    }

    setPickMode(enabled) {
      this.pickMode = !!enabled;
      const container = document.getElementById(this.containerId);
      if (container) {
        container.style.cursor = this.pickMode ? 'crosshair' : '';
      }
    }

    toggleZones(visible) {
      this.showZones = typeof visible === 'boolean' ? visible : !this.showZones;
      if (this.useLeaflet && this.map && this.zonesLayer) {
        if (this.showZones) {
          this.zonesLayer.addTo(this.map);
        } else {
          this.map.removeLayer(this.zonesLayer);
        }
      } else {
        this._renderFallbackSVG();
      }
      return this.showZones;
    }

    renderZones(zones) {
      this.currentZones = Array.isArray(zones) ? zones : [];
      if (!this.useLeaflet || !this.zonesLayer) {
        this._renderFallbackSVG();
        return;
      }

      this.zonesLayer.clearLayers();
      this.currentZones.forEach((zone) => {
        if (typeof zone.lat !== 'number' || typeof zone.lng !== 'number') return;
        const color = getZoneColor(zone.precio_m2_promedio || 0);
        const radius = Math.max(1800, Math.min(Number(zone.radio_m) || 3500, 7000));

        const circle = L.circle([zone.lat, zone.lng], {
          radius: radius,
          color: color,
          weight: 1.5,
          opacity: 0.65,
          fillColor: color,
          fillOpacity: 0.14
        });

        const tooltipHtml = `
          <div style="font-family:'Plus Jakarta Sans',sans-serif;font-size:12px;line-height:1.4;">
            <strong style="color:#13262F;">${this._esc(zone.nombre)}</strong><br>
            <span style="font-family:'JetBrains Mono',monospace;font-weight:700;color:${color};">
              ${formatFullCOP(zone.precio_m2_promedio)}/m²
            </span>
            · <span style="color:#1B7A5E;font-weight:600;">+${zone.valorizacion_anual_pct || 0}%/año</span>
          </div>
        `;
        circle.bindTooltip(tooltipHtml, { direction: 'top', sticky: true });
        circle.on('click', () => {
          if (!this.pickMode && this.callbacks.onZoneClick) {
            this.callbacks.onZoneClick(zone);
          }
        });
        circle.addTo(this.zonesLayer);
      });

      if (!this.showZones && this.map.hasLayer(this.zonesLayer)) {
        this.map.removeLayer(this.zonesLayer);
      }
    }

    renderLots(lots, selectedId) {
      this.currentLots = Array.isArray(lots) ? lots : [];
      if (selectedId !== undefined) this.selectedLotId = selectedId;

      if (!this.useLeaflet || !this.markersLayer) {
        this._renderFallbackSVG();
        return;
      }

      this.markersLayer.clearLayers();
      this.markersById.clear();

      this.currentLots.forEach((lot) => {
        if (typeof lot.lat !== 'number' || typeof lot.lng !== 'number') return;
        const safeSoil = Object.prototype.hasOwnProperty.call(SOIL_COLORS, lot.tipo_suelo) ? lot.tipo_suelo : 'campestre';
        const soilClass = 'soil-' + safeSoil;
        const customClass = lot._isCustom ? ' is-custom' : '';
        const selectedClass = lot.id === this.selectedLotId ? ' selected' : '';
        const label = formatShortCOP(lot.precio_cop);

        const icon = L.divIcon({
          className: 'custom-lot-marker',
          html: `<div class="lot-pin ${soilClass}${customClass}${selectedClass}" data-lot-id="${this._esc(lot.id)}">${this._esc(label)}</div>`,
          iconSize: [0, 0],
          iconAnchor: [0, 0]
        });

        const marker = L.marker([lot.lat, lot.lng], { icon });

        const riskBadge = lot.riesgo_juridico === 'bajo'
          ? '<span style="color:#1B7A5E;font-weight:700;">● Riesgo bajo</span>'
          : lot.riesgo_juridico === 'alto'
            ? '<span style="color:#B9382C;font-weight:700;">● Riesgo alto</span>'
            : '<span style="color:#C6861E;font-weight:700;">● Verificar papeles</span>';

        const popupHtml = `
          <div class="map-popup-body">
            <div class="map-popup-muni">${this._esc(lot.municipio)} · ${this._esc(lot.sector || '')}</div>
            <div class="map-popup-title">${this._esc(lot.titulo)}</div>
            <div class="map-popup-price">${formatFullCOP(lot.precio_cop)}</div>
            <div class="map-popup-meta">
              ${Number(lot.area_m2 || 0).toLocaleString('es-CO')} m² · ${formatFullCOP(lot.precio_m2)}/m²<br>
              ${riskBadge} · Score ${lot._score || 0}/100
            </div>
            <button type="button" class="btn btn-primary btn-sm" style="width:100%;" data-open-detail="${this._esc(lot.id)}">
              Ver ficha completa
            </button>
          </div>
        `;

        marker.bindPopup(popupHtml, { maxWidth: 270, closeButton: true });
        marker.on('click', () => {
          this.selectedLotId = lot.id;
          this._refreshMarkerSelection();
          if (this.callbacks.onLotMarkerClick) {
            this.callbacks.onLotMarkerClick(lot.id);
          }
        });
        marker.on('popupopen', (e) => {
          const el = e.popup.getElement();
          if (!el) return;
          const btn = el.querySelector('[data-open-detail]');
          if (btn) {
            btn.addEventListener('click', () => {
              if (this.callbacks.onOpenDetail) {
                this.callbacks.onOpenDetail(lot.id);
              }
            });
          }
        });

        marker.addTo(this.markersLayer);
        this.markersById.set(lot.id, marker);
      });
    }

    _refreshMarkerSelection() {
      const pins = document.querySelectorAll('.lot-pin');
      pins.forEach((pin) => {
        pin.classList.toggle('selected', pin.getAttribute('data-lot-id') === this.selectedLotId);
      });
    }

    _project(lat, lng, width, height) {
      const b = this.fallbackBounds;
      const x = ((lng - b.minLng) / (b.maxLng - b.minLng)) * width;
      const y = ((b.maxLat - lat) / (b.maxLat - b.minLat)) * height;
      return { x, y };
    }

    _unproject(x, y, width, height) {
      const b = this.fallbackBounds;
      const lng = b.minLng + (x / width) * (b.maxLng - b.minLng);
      const lat = b.maxLat - (y / height) * (b.maxLat - b.minLat);
      return { lat: Number(lat.toFixed(5)), lng: Number(lng.toFixed(5)) };
    }

    _renderFallbackSVG() {
      const container = document.getElementById(this.containerId);
      if (!container) return;

      const W = 900;
      const H = 680;

      // Silueta estilizada del Departamento del Atlántico (tierra firme entre Mar Caribe y Río Magdalena)
      const atlanticoCoastCoords = [
        [11.09, -74.85], [11.03, -74.90], [10.99, -74.96], [10.91, -75.04],
        [10.81, -75.15], [10.76, -75.23], [10.65, -75.24], [10.52, -75.21],
        [10.35, -75.12], [10.26, -74.95], [10.30, -74.82], [10.45, -74.76],
        [10.62, -74.73], [10.78, -74.74], [10.92, -74.76], [11.04, -74.80],
        [11.09, -74.85]
      ];
      const polyPoints = atlanticoCoastCoords
        .map(([lat, lng]) => {
          const p = this._project(lat, lng, W, H);
          return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
        })
        .join(' ');

      let zonesSvg = '';
      if (this.showZones) {
        this.currentZones.forEach((z) => {
          if (typeof z.lat !== 'number' || typeof z.lng !== 'number') return;
          const p = this._project(z.lat, z.lng, W, H);
          const color = getZoneColor(z.precio_m2_promedio || 0);
          const r = Math.max(16, Math.min(44, (z.radio_m || 3500) / 140));
          zonesSvg += `
            <g class="svg-zone" data-zone-id="${this._esc(z.id)}" style="cursor:pointer;">
              <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="${r.toFixed(1)}"
                fill="${color}" fill-opacity="0.16" stroke="${color}" stroke-width="1.5" stroke-opacity="0.65" />
              <text x="${p.x.toFixed(1)}" y="${(p.y + r + 11).toFixed(1)}" text-anchor="middle"
                font-size="10" font-weight="600" fill="#435761" font-family="Plus Jakarta Sans, sans-serif">
                ${this._esc(z.municipio || z.nombre)}
              </text>
            </g>
          `;
        });
      }

      let markersSvg = '';
      this.currentLots.forEach((lot) => {
        if (typeof lot.lat !== 'number' || typeof lot.lng !== 'number') return;
        const p = this._project(lot.lat, lot.lng, W, H);
        const bg = SOIL_COLORS[lot.tipo_suelo] || '#1B7A5E';
        const isSel = lot.id === this.selectedLotId;
        const lbl = formatShortCOP(lot.precio_cop);
        markersSvg += `
          <g class="svg-lot-pin" data-lot-id="${this._esc(lot.id)}" style="cursor:pointer;" transform="translate(${p.x.toFixed(1)},${p.y.toFixed(1)})">
            <rect x="-24" y="-12" width="48" height="22" rx="11"
              fill="${bg}" stroke="${isSel ? '#FDE68A' : '#FFFDF9'}" stroke-width="${isSel ? '3' : '2'}" />
            <text x="0" y="3" text-anchor="middle" font-size="10" font-weight="700"
              fill="#FFFDF9" font-family="JetBrains Mono, monospace">${lbl}</text>
          </g>
        `;
      });

      container.innerHTML = `
        <div class="fallback-map-wrap">
          <svg id="fallback-atlantico-svg" viewBox="0 0 ${W} ${H}" width="100%" height="100%" preserveAspectRatio="xMidYMid meet">
            <defs>
              <linearGradient id="seaGrad" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stop-color="#D7E5E8"/>
                <stop offset="100%" stop-color="#E7EFEF"/>
              </linearGradient>
            </defs>
            <rect width="${W}" height="${H}" fill="url(#seaGrad)" />
            <text x="145" y="130" font-size="13" font-weight="600" letter-spacing="3" fill="#5D8490" font-family="Plus Jakarta Sans, sans-serif">MAR CARIBE</text>
            <text x="790" y="340" font-size="11" font-weight="600" letter-spacing="2" fill="#5D8490" transform="rotate(-82 790 340)" font-family="Plus Jakarta Sans, sans-serif">RÍO MAGDALENA</text>
            <polygon points="${polyPoints}" fill="#F6F3EC" stroke="#B9B09E" stroke-width="2" />
            ${zonesSvg}
            ${markersSvg}
          </svg>
          <div class="fallback-map-note">Vista cartográfica offline del Atlántico · Haz clic en cualquier pin para ver la ficha</div>
        </div>
      `;

      const svg = container.querySelector('#fallback-atlantico-svg');
      if (!svg) return;

      svg.querySelectorAll('.svg-lot-pin').forEach((el) => {
        el.addEventListener('click', (evt) => {
          evt.stopPropagation();
          const lotId = el.getAttribute('data-lot-id');
          if (this.callbacks.onOpenDetail) this.callbacks.onOpenDetail(lotId);
        });
      });

      svg.addEventListener('click', (evt) => {
        if (!this.pickMode || !this.callbacks.onPickCoords) return;
        const rect = svg.getBoundingClientRect();
        const x = ((evt.clientX - rect.left) / rect.width) * W;
        const y = ((evt.clientY - rect.top) / rect.height) * H;
        const coords = this._unproject(x, y, W, H);
        this.callbacks.onPickCoords(coords.lat, coords.lng);
      });
    }

    _esc(str) {
      return String(str == null ? '' : str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }
  }

  global.AtlanticoMap = AtlanticoMap;
})(window);
