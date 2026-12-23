/* ==========================================================================
   Lotes Atlántico — Main Application Controller
   ========================================================================== */

(function (global) {
  'use strict';

  const LS_FAVORITES = 'lotes_atlantico_favorites_v1';
  const LS_NOTES = 'lotes_atlantico_notes_v1';
  const LS_CUSTOM_LOTS = 'lotes_atlantico_custom_lots_v1';

  const SOIL_LABELS = {
    urbano: 'Urbano',
    expansion: 'Expansión',
    campestre: 'Campestre',
    rural: 'Rural',
    comercial: 'Comercial'
  };

  const LEGAL_LABELS = {
    escritura_publica: 'Escritura pública',
    matricula_independiente: 'Matrícula independiente',
    desenglobe_en_tramite: 'Desenglobe en trámite',
    derecho_posesion: 'Derecho de posesión',
    verificar: 'Por verificar'
  };

  const DATA_TYPE_LABELS = {
    listado_real: 'Listado real',
    proyecto_loteo: 'Proyecto de loteo',
    referencia_mercado: 'Referencia de mercado',
    usuario: 'Agregado por ti'
  };

  const SERVICE_LABELS = {
    disponible: { text: 'Disponible', cls: 'badge-emerald' },
    pavimentada: { text: 'Pavimentada', cls: 'badge-emerald' },
    placa_huella: { text: 'Placa huella', cls: 'badge-sea' },
    en_gestion: { text: 'En gestión', cls: 'badge-amber' },
    pozo_o_tanque: { text: 'Pozo / tanque', cls: 'badge-amber' },
    destapada: { text: 'Destapada', cls: 'badge-amber' },
    no_confirmado: { text: 'Por confirmar', cls: 'badge-neutral' }
  };

  // Fallback minimalista si los JSON aún no se han cargado
  const FALLBACK_ZONAS = {
    metadata: { updated_at: '2026-12-23', region: 'Atlántico, Colombia' },
    zonas: [
      {
        id: 'puerto-colombia',
        nombre: 'Puerto Colombia / Corredor Universitario',
        municipio: 'Puerto Colombia',
        corredor: 'Vía al Mar / Corredor Universitario',
        lat: 10.9878, lng: -74.9547, radio_m: 4500,
        precio_m2_min: 450000, precio_m2_promedio: 900000, precio_m2_max: 2200000,
        valorizacion_anual_pct: 11.5, tiempo_baq_min: 20,
        perfil: 'Alta valorización residencial y universitaria',
        servicios_operadores: { agua: 'Triple A', energia: 'Air-e', gas: 'Gases del Caribe' },
        ventajas: ['Cercanía inmediata a Barranquilla', 'Alta liquidez residencial'],
        riesgos: ['Precio/m² alto cerca al mar', 'Verificar erosión costera en Salgar'],
        ideal_para: 'Vivienda familiar y alta valorización',
        portales_busqueda: {
          fincaraiz: 'https://www.fincaraiz.com.co/venta/lotes/puerto-colombia/atlantico',
          metrocuadrado: 'https://www.metrocuadrado.com/lote/venta/puerto-colombia/',
          mercadolibre: 'https://listado.mercadolibre.com.co/inmuebles/terrenos-y-lotes/venta/atlantico/puerto-colombia/'
        }
      },
      {
        id: 'tubara',
        nombre: 'Tubará / Vía al Mar',
        municipio: 'Tubará',
        corredor: 'Vía al Mar / Costa Caribe',
        lat: 10.876, lng: -74.978, radio_m: 5000,
        precio_m2_min: 90000, precio_m2_promedio: 195000, precio_m2_max: 420000,
        valorizacion_anual_pct: 12.0, tiempo_baq_min: 35,
        perfil: 'Parcelaciones campestres y turismo costero',
        servicios_operadores: { agua: 'Triple A / Acueducto Costero', energia: 'Air-e', gas: 'Gases del Caribe' },
        ventajas: ['Excelente relación área/precio', 'Proyección turística Vía al Mar'],
        riesgos: ['Validar escritura individual y agua potable'],
        ideal_para: 'Primer terreno campestre con alta valorización',
        portales_busqueda: {
          fincaraiz: 'https://www.fincaraiz.com.co/venta/lotes/tubara/atlantico',
          mercadolibre: 'https://listado.mercadolibre.com.co/inmuebles/terrenos-y-lotes/venta/atlantico/tubara/'
        }
      }
    ]
  };

  const FALLBACK_LOTES = {
    metadata: { updated_at: '2026-12-23', region: 'Atlántico y Barranquilla, Colombia', sources_consulted: ['Fallback'] },
    lotes: [
      {
        id: 'demo-001',
        titulo: 'Parcela campestre de referencia — Vía al Mar',
        municipio: 'Tubará',
        sector: 'Vía al Mar Km 28',
        lat: 10.8812, lng: -74.9815,
        precio_cop: 78000000, area_m2: 450, precio_m2: 173333,
        tipo_suelo: 'campestre',
        servicios: { agua: 'disponible', energia: 'disponible', gas: 'en_gestion', vias: 'pavimentada' },
        estado_juridico: 'escritura_publica',
        riesgo_juridico: 'bajo',
        financiacion_directa: true,
        cuota_inicial_pct: 20,
        tiempo_barranquilla_min: 35,
        fuente: 'Referencia local',
        url: 'https://www.fincaraiz.com.co/venta/lotes/tubara/atlantico',
        tipo_dato: 'referencia_mercado',
        destacados: ['Escritura individual', 'A 35 min de Barranquilla'],
        alertas: ['Confirmar factibilidad escrita de acueducto'],
        descripcion: 'Dato de respaldo mientras carga el catálogo completo.'
      }
    ]
  };

  const FALLBACK_LEGAL = {
    benchmarks_colombia: {
      anio: 2026,
      smmlv_cop: 1750905,
      precio_apto_vis_baq_cop: 262635750,
      precio_apto_novis_baq_cop: 420000000,
      cuota_inicial_apto_pct: 30,
      tasa_hipotecaria_ea_pct: 14.8,
      tasa_financiacion_lote_ea_pct: 17.5,
      inflacion_anual_pct: 6.62,
      administracion_apto_mensual_cop: 445000,
      costo_construccion_m2_gris_cop: 2050000,
      costo_construccion_m2_terminada_cop: 3400000,
      gastos_escrituracion_pct: 3.4
    },
    checklist_legal: [
      {
        id: 'ctl-snr',
        categoria: 'Jurídico y Titularidad',
        prioridad: 'critica',
        titulo: 'Certificado de Tradición y Libertad (SNR)',
        por_que: 'Confirma titularidad plena y descarta embargos o falsa tradición.',
        como_verificar: 'Descárgalo con el número de matrícula inmobiliaria en certificados.supernotariado.gov.co.',
        url_oficial: 'https://certificados.supernotariado.gov.co/certificado/inicio.snr',
        alerta_roja: 'Negativa del vendedor a entregar el número de matrícula.'
      }
    ],
    portales_base: [
      { id: 'fincaraiz', nombre: 'FincaRaíz', url_atlantico: 'https://www.fincaraiz.com.co/venta/lotes/atlantico', url_barranquilla: 'https://www.fincaraiz.com.co/venta/lotes/barranquilla/atlantico', fortaleza: 'Mayor inventario en Atlántico' },
      { id: 'metrocuadrado', nombre: 'Metrocuadrado', url_atlantico: 'https://www.metrocuadrado.com/lote/venta/dep-atlantico/', url_barranquilla: 'https://www.metrocuadrado.com/lotes/venta/barranquilla/', fortaleza: 'Inmobiliarias consolidadas' },
      { id: 'mercadolibre', nombre: 'Mercado Libre Inmuebles', url_atlantico: 'https://listado.mercadolibre.com.co/inmuebles/terrenos-y-lotes/venta/atlantico/', url_barranquilla: 'https://listado.mercadolibre.com.co/inmuebles/terrenos-y-lotes/venta/atlantico/barranquilla/', fortaleza: 'Trato directo y parcelaciones económicas' },
      { id: 'properati', nombre: 'Properati', url_atlantico: 'https://www.properati.com.co/s/atlantico-colombia/campo/venta', url_barranquilla: 'https://www.properati.com.co/s/barranquilla-atlantico/campo/venta', fortaleza: 'Filtros rápidos por municipio' },
      { id: 'ciencuadras', nombre: 'Ciencuadras', url_atlantico: 'https://www.ciencuadras.com/venta/atlantico/lote', url_barranquilla: 'https://www.ciencuadras.com/venta/barranquilla/lote', fortaleza: 'Respaldo bancario e inventario verificado' }
    ]
  };

  /* ---- Helpers ---- */
  function esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function safeHttpUrl(url) {
    if (!url || typeof url !== 'string') return '';
    const trimmed = url.trim();
    try {
      const parsed = new URL(trimmed);
      return (parsed.protocol === 'https:' || parsed.protocol === 'http:') ? parsed.href : '';
    } catch (_) {
      return '';
    }
  }

  function normText(str) {
    return String(str || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '');
  }

  function formatCOP(n) {
    return new Intl.NumberFormat('es-CO', {
      style: 'currency',
      currency: 'COP',
      maximumFractionDigits: 0
    }).format(Math.round(n || 0));
  }

  function formatShortCOP(n) {
    if (!n) return '$0';
    if (n < 1e6) {
      return '$' + Math.round(n / 1e3) + 'k';
    }
    const m = n / 1e6;
    if (m >= 1000) return '$' + (m / 1000).toFixed(2).replace('.', ',') + ' mil M';
    return '$' + (m >= 100 ? Math.round(m) : Number(m.toFixed(1)).toString().replace('.', ',')) + 'M';
  }

  function distSq(lat1, lng1, lat2, lng2) {
    const dLat = (lat1 || 0) - (lat2 || 0);
    const dLng = (lng1 || 0) - (lng2 || 0);
    return dLat * dLat + dLng * dLng;
  }

  function readStorage(key, fallback) {
    try {
      const v = localStorage.getItem(key);
      return v ? JSON.parse(v) : fallback;
    } catch (_) {
      return fallback;
    }
  }

  function writeStorage(key, val) {
    try {
      localStorage.setItem(key, JSON.stringify(val));
    } catch (_) {}
  }

  function showToast(msg) {
    const el = document.getElementById('app-toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.remove('show'), 2800);
  }

  async function loadJson(windowKey, relativePath, fallback) {
    if (global[windowKey]) return global[windowKey];
    try {
      const resp = await fetch(relativePath, { cache: 'no-store' });
      if (resp.ok) return await resp.json();
    } catch (_) {}
    return fallback;
  }

  /* ---- App State ---- */
  const state = {
    activeView: 'explorer',
    baseLots: [],
    customLots: readStorage(LS_CUSTOM_LOTS, []),
    allLots: [],
    filteredLots: [],
    zones: [],
    legalData: null,
    favorites: new Set(readStorage(LS_FAVORITES, [])),
    notes: readStorage(LS_NOTES, {}),
    compareIds: [],
    selectedLotId: null,
    corridorFilter: 'all',
    filters: {
      search: '',
      maxBudgetM: 520,
      municipality: '',
      minArea: 0,
      maxM2: 0,
      maxTime: 0,
      soil: 'all',
      lowRiskOnly: false,
      financingOnly: false,
      sort: 'score'
    },
    map: null,
    simulator: null,
    checklist: null
  };

  /* ---- Zone Matching & Opportunity Scoring ---- */
  function findZoneForLot(lot) {
    if (!state.zones.length) return null;
    const lotMuni = normText(lot.municipio);
    const sameMuni = state.zones.filter((z) => normText(z.municipio) === lotMuni);
    const candidates = sameMuni.length ? sameMuni : state.zones;
    if (candidates.length === 1) return candidates[0];
    let best = candidates[0];
    let bestDist = Infinity;
    candidates.forEach((z) => {
      const d = distSq(lot.lat, lot.lng, z.lat, z.lng);
      if (d < bestDist) {
        bestDist = d;
        best = z;
      }
    });
    return best;
  }

  function enrichLot(raw) {
    const lot = Object.assign({}, raw);
    lot.area_m2 = Number(lot.area_m2) || 1;
    lot.precio_cop = Number(lot.precio_cop) || 0;
    lot.precio_m2 = Number(lot.precio_m2) || Math.round(lot.precio_cop / lot.area_m2);
    lot.servicios = Object.assign({ agua: 'no_confirmado', energia: 'no_confirmado', gas: 'no_confirmado', vias: 'no_confirmado' }, lot.servicios || {});

    const zone = findZoneForLot(lot);
    lot._zone = zone;

    // 1. Precio/m² frente a promedio de la zona (0–35 pts)
    let priceScore = 20;
    let deltaPct = 0;
    let zoneStatus = 'En línea con la zona';
    let zoneStatusCls = 'badge-neutral';
    if (zone && zone.precio_m2_promedio > 0) {
      deltaPct = ((lot.precio_m2 - zone.precio_m2_promedio) / zone.precio_m2_promedio) * 100;
      if (deltaPct <= -12) {
        zoneStatus = `Por debajo del promedio (${Math.round(deltaPct)}%)`;
        zoneStatusCls = 'badge-emerald';
        priceScore = Math.min(35, 25 + Math.min(10, Math.abs(deltaPct) / 4));
      } else if (deltaPct >= 12) {
        zoneStatus = `Por encima del promedio (+${Math.round(deltaPct)}%)`;
        zoneStatusCls = 'badge-terracotta';
        priceScore = Math.max(6, 18 - Math.min(12, deltaPct / 5));
      } else {
        zoneStatus = `En línea con la zona (${deltaPct >= 0 ? '+' : ''}${Math.round(deltaPct)}%)`;
        zoneStatusCls = 'badge-sea';
        priceScore = 22;
      }
    }
    lot._deltaPct = deltaPct;
    lot._zoneStatus = zoneStatus;
    lot._zoneStatusCls = zoneStatusCls;

    // 2. Seguridad jurídica (0–30 pts)
    const legalScore = lot.riesgo_juridico === 'bajo' ? 30 : lot.riesgo_juridico === 'medio' ? 15 : 2;

    // 3. Servicios y vías (0–25 pts)
    let svcScore = 0;
    const s = lot.servicios;
    if (s.agua === 'disponible') svcScore += 9;
    else if (s.agua === 'en_gestion' || s.agua === 'pozo_o_tanque') svcScore += 4;
    if (s.energia === 'disponible') svcScore += 8;
    else if (s.energia === 'en_gestion') svcScore += 4;
    if (s.gas === 'disponible') svcScore += 3;
    else if (s.gas === 'en_gestion') svcScore += 1;
    if (s.vias === 'pavimentada') svcScore += 5;
    else if (s.vias === 'placa_huella') svcScore += 3;
    else if (s.vias === 'destapada') svcScore += 1;

    // 4. Financiación directa (0–10 pts)
    const finScore = lot.financiacion_directa ? 10 : 3;

    lot._score = Math.round(Math.max(10, Math.min(100, priceScore + legalScore + svcScore + finScore)));
    return lot;
  }

  function rebuildAllLots() {
    const merged = [...state.baseLots, ...state.customLots.map((c) => Object.assign({ _isCustom: true }, c))];
    state.allLots = merged.map(enrichLot);
    populateMunicipalitySelects();
    applyFilters();
    renderSavedView();
    updateSavedBadge();
    if (state.checklist) state.checklist.updateLots(state.allLots);
  }

  /* ---- Navigation ---- */
  function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll('.nav-tab').forEach((btn) => {
      const isActive = btn.getAttribute('data-view') === viewName;
      btn.classList.toggle('active', isActive);
      if (isActive) {
        btn.setAttribute('aria-current', 'page');
      } else {
        btn.removeAttribute('aria-current');
      }
    });
    document.querySelectorAll('.view-panel').forEach((panel) => {
      panel.classList.toggle('active', panel.id === 'view-' + viewName);
    });
    if (viewName === 'explorer' && state.map) {
      state.map.invalidateSize();
    }
    if (viewName === 'simulador' && state.simulator) {
      state.simulator.computeAndRender();
    }
    if (viewName === 'saved') {
      renderSavedView();
    }
  }

  /* ---- Populate Selects ---- */
  function populateMunicipalitySelects() {
    const munisSet = new Set();
    state.zones.forEach((z) => { if (z.municipio) munisSet.add(z.municipio); });
    state.allLots.forEach((l) => { if (l.municipio) munisSet.add(l.municipio); });
    const munis = [...munisSet].sort((a, b) => a.localeCompare(b, 'es'));

    const filterSel = document.getElementById('filter-municipality');
    if (filterSel) {
      const prev = filterSel.value;
      filterSel.innerHTML = `<option value="">Todos los municipios (${munis.length})</option>` +
        munis.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('');
      if (munis.includes(prev)) filterSel.value = prev;
    }

    const newSel = document.getElementById('new-municipio');
    if (newSel && !newSel.options.length) {
      newSel.innerHTML = munis.map((m) => `<option value="${esc(m)}">${esc(m)}</option>`).join('');
    }

    const portalZoneSel = document.getElementById('portal-zone-select');
    if (portalZoneSel) {
      portalZoneSel.innerHTML = `<option value="__all__">Todo el Atlántico (General)</option>` +
        state.zones.map((z) => `<option value="${esc(z.id)}">${esc(z.nombre)}</option>`).join('');
    }
  }

  /* ---- Filtering & Sorting ---- */
  function applyFilters() {
    const f = state.filters;
    const q = normText(f.search.trim());
    const maxBudgetCop = f.maxBudgetM >= 520 ? Infinity : f.maxBudgetM * 1e6;

    const list = state.allLots.filter((lot) => {
      if (lot.precio_cop > maxBudgetCop) return false;
      if (f.municipality && normText(lot.municipio) !== normText(f.municipality)) return false;
      if (f.minArea > 0 && lot.area_m2 < f.minArea) return false;
      if (f.maxM2 > 0 && lot.precio_m2 > f.maxM2) return false;
      if (f.maxTime > 0 && (lot.tiempo_barranquilla_min || 999) > f.maxTime) return false;
      if (f.soil !== 'all' && lot.tipo_suelo !== f.soil) return false;
      if (f.lowRiskOnly && lot.riesgo_juridico !== 'bajo') return false;
      if (f.financingOnly && !lot.financiacion_directa) return false;
      if (q) {
        const hay = normText(`${lot.titulo} ${lot.municipio} ${lot.sector || ''} ${lot.descripcion || ''} ${lot.fuente || ''}`);
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    list.sort((a, b) => {
      switch (f.sort) {
        case 'price_asc': return a.precio_cop - b.precio_cop;
        case 'm2_asc': return a.precio_m2 - b.precio_m2;
        case 'area_desc': return b.area_m2 - a.area_m2;
        case 'time_asc': return (a.tiempo_barranquilla_min || 999) - (b.tiempo_barranquilla_min || 999);
        case 'score':
        default: return (b._score || 0) - (a._score || 0);
      }
    });

    state.filteredLots = list;
    renderLotsList();
    if (state.map) state.map.renderLots(list, state.selectedLotId);
  }

  /* ---- Render Sidebar Lot Cards ---- */
  function renderLotsList() {
    const container = document.getElementById('lots-list');
    const countEl = document.getElementById('results-count');
    if (countEl) {
      countEl.innerHTML = `<span>${state.filteredLots.length}</span> de ${state.allLots.length} terrenos`;
    }
    if (!container) return;

    if (!state.filteredLots.length) {
      container.innerHTML = `
        <div class="empty-state">
          <strong>Ningún terreno coincide con tus filtros</strong>
          <p style="font-size:12.5px;margin:6px 0 12px;">Prueba ampliar el presupuesto máximo, reducir el área mínima o limpiar los filtros activos.</p>
          <button type="button" class="btn btn-sm" id="btn-empty-reset">Restablecer filtros</button>
        </div>
      `;
      const btn = container.querySelector('#btn-empty-reset');
      if (btn) btn.addEventListener('click', resetFilters);
      return;
    }

    container.innerHTML = state.filteredLots.map((lot) => {
      const scoreCls = lot._score >= 75 ? '' : lot._score >= 55 ? ' mid' : ' low';
      const isFav = state.favorites.has(lot.id);
      const isCmp = state.compareIds.includes(lot.id);
      const isSel = lot.id === state.selectedLotId;

      const riskBadge = lot.riesgo_juridico === 'bajo'
        ? '<span class="badge badge-emerald">Jurídico bajo</span>'
        : lot.riesgo_juridico === 'alto'
          ? '<span class="badge badge-crimson">Riesgo alto</span>'
          : '<span class="badge badge-amber">Verificar papeles</span>';

      return `
        <article class="lot-card ${isSel ? 'selected' : ''}" data-lot-id="${esc(lot.id)}" role="listitem" tabindex="0">
          <div class="lot-card-top">
            <div class="lot-location">${esc(lot.municipio)} · ${esc(lot.sector || '')}</div>
            <span class="score-pill${scoreCls}" title="Puntaje de oportunidad (precio/m² vs zona, riesgo legal, servicios y financiación)">${lot._score}/100</span>
          </div>
          <h3 class="lot-title">${esc(lot.titulo)}</h3>
          <div class="lot-metrics">
            <span class="lot-price">${formatShortCOP(lot.precio_cop)}</span>
            <span class="lot-submetrics">
              <span>${lot.area_m2.toLocaleString('es-CO')} m²</span>
              <span>·</span>
              <span>${formatShortCOP(lot.precio_m2)}/m²</span>
            </span>
          </div>
          <div class="lot-tags">
            <span class="badge badge-neutral">${esc(SOIL_LABELS[lot.tipo_suelo] || lot.tipo_suelo)}</span>
            ${riskBadge}
            ${lot.financiacion_directa ? '<span class="badge badge-sea">Financiación</span>' : ''}
            ${lot.tiempo_barranquilla_min ? `<span class="badge badge-neutral">${lot.tiempo_barranquilla_min} min BAQ</span>` : ''}
            ${lot._isCustom ? '<span class="badge badge-terracotta">Propio</span>' : ''}
          </div>
          <div class="lot-card-actions">
            <span style="font-size:11px;color:var(--ink-muted);">${esc(lot._zoneStatus)}</span>
            <div class="lot-action-btns">
              <button type="button" class="mini-action ${isFav ? 'active' : ''}" data-fav-id="${esc(lot.id)}" title="Guardar en favoritos">
                ${isFav ? '★ Guardado' : '☆ Guardar'}
              </button>
              <button type="button" class="mini-action ${isCmp ? 'active' : ''}" data-cmp-id="${esc(lot.id)}" title="Comparar hasta 3 lotes">
                ${isCmp ? '✓ En comparador' : '+ Comparar'}
              </button>
            </div>
          </div>
        </article>
      `;
    }).join('');

    container.querySelectorAll('.lot-card').forEach((card) => {
      card.addEventListener('click', (e) => {
        if (e.target.closest('[data-fav-id]') || e.target.closest('[data-cmp-id]')) return;
        const id = card.getAttribute('data-lot-id');
        selectAndOpenLot(id);
      });
      card.addEventListener('keydown', (e) => {
        if (e.target !== card) return;
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectAndOpenLot(card.getAttribute('data-lot-id'));
        }
      });
    });

    container.querySelectorAll('[data-fav-id]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleFavorite(btn.getAttribute('data-fav-id'));
      });
    });

    container.querySelectorAll('[data-cmp-id]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        toggleCompare(btn.getAttribute('data-cmp-id'));
      });
    });
  }

  /* ---- Lot Detail Drawer ---- */
  function selectAndOpenLot(lotId) {
    const lot = state.allLots.find((l) => l.id === lotId);
    if (!lot) return;
    state.selectedLotId = lotId;
    renderLotsList();
    if (state.map) state.map.focusLot(lot);
    openDetailDrawer(lot);
  }

  function openDetailDrawer(lot) {
    const backdrop = document.getElementById('detail-drawer-backdrop');
    if (!backdrop || !lot) return;

    document.getElementById('drawer-lot-location').textContent = `${lot.municipio} · ${lot.sector || 'Atlántico'}`;
    document.getElementById('drawer-lot-title').textContent = lot.titulo;

    const riskBadge = lot.riesgo_juridico === 'bajo'
      ? '<span class="badge badge-emerald">● Riesgo jurídico bajo</span>'
      : lot.riesgo_juridico === 'alto'
        ? '<span class="badge badge-crimson">● Riesgo jurídico alto</span>'
        : '<span class="badge badge-amber">● Verificar documentación</span>';

    document.getElementById('drawer-lot-badges').innerHTML = `
      <span class="badge badge-neutral">${esc(SOIL_LABELS[lot.tipo_suelo] || lot.tipo_suelo)}</span>
      ${riskBadge}
      <span class="badge badge-sea">${esc(DATA_TYPE_LABELS[lot.tipo_dato] || 'Catálogo')}</span>
      <span class="badge badge-neutral">Score ${lot._score}/100</span>
    `;

    const svcCell = (label, val) => {
      const info = SERVICE_LABELS[val] || { text: val || 'Por confirmar', cls: 'badge-neutral' };
      return `<div class="service-item"><span>${esc(label)}</span><span class="badge ${info.cls}">${esc(info.text)}</span></div>`;
    };

    const zoneAvgTxt = lot._zone
      ? `Promedio en ${esc(lot._zone.nombre)}: <strong class="mono">${formatCOP(lot._zone.precio_m2_promedio)}/m²</strong> · Valorización est.: <strong class="mono" style="color:var(--accent-emerald);">+${Number(lot._zone.valorizacion_anual_pct || 0)}%/año</strong>`
      : 'Sin zona de referencia asignada.';

    const noteVal = state.notes[lot.id] || '';
    const isFav = state.favorites.has(lot.id);
    const isCmp = state.compareIds.includes(lot.id);

    document.getElementById('drawer-body').innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box">
          <div class="kpi-label">Precio total</div>
          <div class="kpi-value" style="color:var(--accent-terracotta);">${formatShortCOP(lot.precio_cop)}</div>
          <div class="kpi-sub mono">${formatCOP(lot.precio_cop)}</div>
        </div>
        <div class="kpi-box">
          <div class="kpi-label">Área y valor/m²</div>
          <div class="kpi-value">${lot.area_m2.toLocaleString('es-CO')} m²</div>
          <div class="kpi-sub mono">${formatCOP(lot.precio_m2)}/m²</div>
        </div>
        <div class="kpi-box">
          <div class="kpi-label">A Barranquilla</div>
          <div class="kpi-value">${lot.tiempo_barranquilla_min ? Number(lot.tiempo_barranquilla_min) + ' min' : 'N/D'}</div>
          <div class="kpi-sub">${lot.financiacion_directa ? `Financiación (${Number(lot.cuota_inicial_pct || 20)}% ini.)` : 'Compra de contado / banco'}</div>
        </div>
      </div>

      <div class="zone-compare-box">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:5px;">
          <span class="section-label" style="margin:0;">Comparación frente a la zona</span>
          <span class="badge ${lot._zoneStatusCls}">${esc(lot._zoneStatus)}</span>
        </div>
        <div style="font-size:12.5px;color:var(--ink-secondary);">${zoneAvgTxt}</div>
      </div>

      <div>
        <div class="section-label">Descripción</div>
        <p style="margin:0;font-size:13.5px;color:var(--ink-secondary);">${esc(lot.descripcion || 'Sin descripción adicional.')}</p>
      </div>

      <div>
        <div class="section-label">Servicios públicos y acceso vial</div>
        <div class="services-grid">
          ${svcCell('Agua potable', lot.servicios.agua)}
          ${svcCell('Energía eléctrica', lot.servicios.energia)}
          ${svcCell('Gas natural', lot.servicios.gas)}
          ${svcCell('Vías de acceso', lot.servicios.vias)}
        </div>
      </div>

      <div>
        <div class="section-label">Estatus jurídico y condiciones</div>
        <div style="padding:11px 13px;border-radius:var(--radius-sm);background:var(--bg-canvas);border:1px solid var(--border-subtle);font-size:13px;">
          <div><strong>Documentación reportada:</strong> ${esc(LEGAL_LABELS[lot.estado_juridico] || lot.estado_juridico || 'Por verificar')}</div>
          <div style="margin-top:4px;"><strong>Fuente:</strong> ${esc(lot.fuente || 'Catálogo')} · <span class="mono" style="font-size:11.5px;">${Number(lot.lat || 0).toFixed(4)}, ${Number(lot.lng || 0).toFixed(4)}</span></div>
        </div>
      </div>

      ${Array.isArray(lot.destacados) && lot.destacados.length ? `
        <div>
          <div class="section-label">Puntos destacados</div>
          <ul class="bullet-list">${lot.destacados.map((d) => `<li>${esc(d)}</li>`).join('')}</ul>
        </div>
      ` : ''}

      ${Array.isArray(lot.alertas) && lot.alertas.length ? `
        <div>
          <div class="section-label" style="color:var(--accent-crimson);">Alertas a validar antes de pagar</div>
          <ul class="bullet-list" style="color:var(--accent-crimson);">${lot.alertas.map((a) => `<li>${esc(a)}</li>`).join('')}</ul>
        </div>
      ` : ''}

      <div class="field">
        <label for="drawer-personal-note">Mis notas personales sobre este terreno (se guardan solas)</label>
        <textarea class="textarea" id="drawer-personal-note" placeholder="Escribe teléfono del asesor, fecha de visita, vecinos, estado real de la vía...">${esc(noteVal)}</textarea>
      </div>
    `;

    const noteEl = document.getElementById('drawer-personal-note');
    if (noteEl) {
      noteEl.addEventListener('input', () => {
        state.notes[lot.id] = noteEl.value;
        writeStorage(LS_NOTES, state.notes);
      });
    }

    const safeLotUrl = safeHttpUrl(lot.url);
    document.getElementById('drawer-footer').innerHTML = `
      <div style="display:flex;flex-wrap:wrap;gap:6px;">
        <button type="button" class="btn btn-sm ${isFav ? 'btn-ink' : ''}" id="drawer-btn-fav">
          ${isFav ? '★ En favoritos' : '☆ Guardar'}
        </button>
        <button type="button" class="btn btn-sm ${isCmp ? 'btn-ink' : ''}" id="drawer-btn-cmp">
          ${isCmp ? '✓ Comparando' : '+ Comparar'}
        </button>
        <button type="button" class="btn btn-sm" id="drawer-btn-legal">
          Checklist legal
        </button>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:6px;">
        <button type="button" class="btn btn-emerald btn-sm" id="drawer-btn-simulate">
          Simular este lote
        </button>
        ${safeLotUrl ? `<a class="btn btn-primary btn-sm" href="${esc(safeLotUrl)}" target="_blank" rel="noopener noreferrer">Ver fuente ↗</a>` : ''}
      </div>
    `;

    document.getElementById('drawer-btn-fav').addEventListener('click', () => {
      toggleFavorite(lot.id);
      openDetailDrawer(lot);
    });
    document.getElementById('drawer-btn-cmp').addEventListener('click', () => {
      toggleCompare(lot.id);
      openDetailDrawer(lot);
    });
    document.getElementById('drawer-btn-simulate').addEventListener('click', () => {
      closeDetailDrawer();
      switchView('simulador');
      if (state.simulator) state.simulator.preloadLot(lot, lot._zone);
      showToast('Terreno precargado en el simulador financiero');
    });
    document.getElementById('drawer-btn-legal').addEventListener('click', () => {
      closeDetailDrawer();
      switchView('legal');
      if (state.checklist) state.checklist.selectLot(lot.id);
    });

    backdrop.classList.add('open');
    backdrop.setAttribute('aria-hidden', 'false');
  }

  function closeDetailDrawer() {
    const backdrop = document.getElementById('detail-drawer-backdrop');
    if (backdrop) {
      backdrop.classList.remove('open');
      backdrop.setAttribute('aria-hidden', 'true');
    }
  }

  /* ---- Favorites & Compare ---- */
  function toggleFavorite(lotId) {
    if (state.favorites.has(lotId)) {
      state.favorites.delete(lotId);
      showToast('Eliminado de tus guardados');
    } else {
      state.favorites.add(lotId);
      showToast('Lote guardado en Mis Lotes');
    }
    writeStorage(LS_FAVORITES, [...state.favorites]);
    updateSavedBadge();
    renderLotsList();
    if (state.activeView === 'saved') renderSavedView();
  }

  function updateSavedBadge() {
    const badge = document.getElementById('saved-count-badge');
    if (!badge) return;
    const uniqueSaved = new Set([...state.favorites, ...state.customLots.map((c) => c.id)]);
    badge.textContent = uniqueSaved.size;
  }

  function toggleCompare(lotId) {
    const idx = state.compareIds.indexOf(lotId);
    if (idx >= 0) {
      state.compareIds.splice(idx, 1);
    } else {
      if (state.compareIds.length >= 3) {
        showToast('Puedes comparar máximo 3 terrenos a la vez');
        return;
      }
      state.compareIds.push(lotId);
    }
    renderCompareTray();
    renderLotsList();
  }

  function renderCompareTray() {
    const tray = document.getElementById('compare-tray');
    const lbl = document.getElementById('compare-tray-label');
    if (!tray || !lbl) return;
    if (state.compareIds.length > 0) {
      tray.classList.add('visible');
      lbl.textContent = `${state.compareIds.length} ${state.compareIds.length === 1 ? 'lote seleccionado' : 'lotes seleccionados'} (máx. 3)`;
    } else {
      tray.classList.remove('visible');
    }
  }

  function openCompareModal() {
    const lots = state.compareIds.map((id) => state.allLots.find((l) => l.id === id)).filter(Boolean);
    if (lots.length < 1) return;
    const body = document.getElementById('compare-modal-body');
    if (!body) return;

    const rows = [
      ['Municipio y sector', (l) => `${esc(l.municipio)} · ${esc(l.sector || '')}`],
      ['Precio total', (l) => `<strong class="mono">${formatCOP(l.precio_cop)}</strong>`],
      ['Área (m²)', (l) => `<span class="mono">${l.area_m2.toLocaleString('es-CO')} m²</span>`],
      ['Precio por m²', (l) => `<span class="mono">${formatCOP(l.precio_m2)}/m²</span>`],
      ['Frente a la zona', (l) => `<span class="badge ${l._zoneStatusCls}">${esc(l._zoneStatus)}</span>`],
      ['Puntaje oportunidad', (l) => `<strong class="mono">${l._score}/100</strong>`],
      ['Tiempo a Barranquilla', (l) => l.tiempo_barranquilla_min ? `${l.tiempo_barranquilla_min} min` : 'N/D'],
      ['Tipo de suelo', (l) => esc(SOIL_LABELS[l.tipo_suelo] || l.tipo_suelo)],
      ['Estado jurídico', (l) => `${esc(LEGAL_LABELS[l.estado_juridico] || l.estado_juridico)} (${esc(l.riesgo_juridico)})`],
      ['Financiación directa', (l) => l.financiacion_directa ? `Sí (${Number(l.cuota_inicial_pct || 20)}% inicial)` : 'No / Contado'],
      ['Servicios', (l) => `Agua: ${esc(l.servicios.agua)}<br>Energía: ${esc(l.servicios.energia)}<br>Gas: ${esc(l.servicios.gas)}<br>Vías: ${esc(l.servicios.vias)}`],
      ['Acción', (l) => `<button type="button" class="btn btn-emerald btn-sm" data-cmp-sim="${esc(l.id)}">Simular</button>`]
    ];

    body.innerHTML = `
      <div style="overflow-x:auto;">
        <table class="compare-table">
          <thead>
            <tr>
              <th>Criterio</th>
              ${lots.map((l) => `<th style="width:auto;text-transform:none;font-size:13.5px;color:var(--ink-primary);">${esc(l.titulo)}</th>`).join('')}
            </tr>
          </thead>
          <tbody>
            ${rows.map(([label, fn]) => `
              <tr>
                <th>${label}</th>
                ${lots.map((l) => `<td>${fn(l)}</td>`).join('')}
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    `;

    body.querySelectorAll('[data-cmp-sim]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const lot = state.allLots.find((l) => l.id === btn.getAttribute('data-cmp-sim'));
        closeCompareModal();
        switchView('simulador');
        if (lot && state.simulator) state.simulator.preloadLot(lot, lot._zone);
      });
    });

    const backdrop = document.getElementById('compare-modal-backdrop');
    backdrop.classList.add('open');
    backdrop.setAttribute('aria-hidden', 'false');
  }

  function closeCompareModal() {
    const backdrop = document.getElementById('compare-modal-backdrop');
    if (backdrop) {
      backdrop.classList.remove('open');
      backdrop.setAttribute('aria-hidden', 'true');
    }
  }

  /* ---- Multi-Portal Live Search Modal ---- */
  function openPortalsModal() {
    const backdrop = document.getElementById('portals-modal-backdrop');
    const zoneSel = document.getElementById('portal-zone-select');
    if (zoneSel && state.filters.municipality) {
      const match = state.zones.find((z) => normText(z.municipio) === normText(state.filters.municipality));
      if (match) zoneSel.value = match.id;
    }
    renderPortalsModalLinks();
    backdrop.classList.add('open');
    backdrop.setAttribute('aria-hidden', 'false');
  }

  function closePortalsModal() {
    const backdrop = document.getElementById('portals-modal-backdrop');
    if (backdrop) {
      backdrop.classList.remove('open');
      backdrop.setAttribute('aria-hidden', 'true');
    }
  }

  function renderPortalsModalLinks() {
    const zoneId = document.getElementById('portal-zone-select')?.value || '__all__';
    const budget = Number(document.getElementById('portal-budget-select')?.value || 0);
    const zone = state.zones.find((z) => z.id === zoneId);
    const portalesBase = (state.legalData && state.legalData.portales_base) || FALLBACK_LEGAL.portales_base;

    const infoEl = document.getElementById('portals-modal-info');
    if (infoEl) {
      infoEl.innerHTML = zone
        ? `Zona seleccionada: <strong>${esc(zone.nombre)}</strong> · Rango típico <span class="mono">${formatShortCOP(zone.precio_m2_min)}–${formatShortCOP(zone.precio_m2_max)}/m²</span>${budget ? ` · Presupuesto meta: <span class="mono">${formatShortCOP(budget)}</span>` : ''}.`
        : `Mostrando búsquedas departamentales en todo el <strong>Atlántico</strong>${budget ? ` (aplica filtro hasta ${formatShortCOP(budget)} dentro del portal)` : ''}.`;
    }

    const grid = document.getElementById('portals-links-grid');
    if (!grid) return;

    grid.innerHTML = portalesBase.map((p) => {
      let url = p.url_atlantico;
      if (zone && zone.portales_busqueda && zone.portales_busqueda[p.id]) {
        url = zone.portales_busqueda[p.id];
      }
      const safeUrl = safeHttpUrl(url);
      return `
        <div class="portal-link-card">
          <div>
            <strong style="font-size:14px;">${esc(p.nombre)}</strong>
            <p style="font-size:12px;color:var(--ink-secondary);margin:5px 0 0;">${esc(p.fortaleza || '')}</p>
          </div>
          ${safeUrl ? `<a class="btn btn-primary btn-sm" href="${esc(safeUrl)}" target="_blank" rel="noopener noreferrer" style="width:100%;">
            Abrir ${esc(p.nombre)} ↗
          </a>` : ''}
        </div>
      `;
    }).join('');
  }

  /* ---- View 2: Zonas del Atlántico ---- */
  function classifyCorridor(zone) {
    const txt = normText(`${zone.municipio} ${zone.corredor} ${zone.nombre}`);
    if (/barranquilla|soledad|malambo|galapa/.test(txt)) return 'metropolitana';
    if (/puerto colombia|tubara|juan de acosta|piojo|via al mar|costa/.test(txt)) return 'via-al-mar';
    if (/sabanagrande|santo tomas|palmar|oriental/.test(txt)) return 'oriental';
    return 'centro';
  }

  function renderZonesView() {
    const grid = document.getElementById('zones-grid');
    const stat = document.getElementById('zones-summary-stat');
    if (!grid) return;

    const filtered = state.zones.filter((z) => state.corridorFilter === 'all' || classifyCorridor(z) === state.corridorFilter);
    if (stat) stat.textContent = `${filtered.length} zonas analizadas · Precios en COP/m²`;

    // Escala logarítmica suave para que Barranquilla Norte ($6,5M/m²) no aplaste zonas rurales ($40k/m²)
    const logMax = Math.log10(Math.max(1000000, ...state.zones.map((z) => z.precio_m2_max || 1000000)));
    const logMin = Math.log10(25000);
    const pctPos = (v) => {
      const clamped = Math.max(25000, v || 25000);
      return Math.max(2, Math.min(98, ((Math.log10(clamped) - logMin) / (logMax - logMin)) * 100));
    };

    grid.innerHTML = filtered.map((z) => {
      const pMin = pctPos(z.precio_m2_min);
      const pAvg = pctPos(z.precio_m2_promedio);
      const pMax = pctPos(z.precio_m2_max);
      const lotCount = state.allLots.filter((l) => normText(l.municipio) === normText(z.municipio)).length;
      const ops = z.servicios_operadores || {};
      const portals = z.portales_busqueda || {};

      return `
        <article class="zone-card">
          <div class="zone-card-head">
            <div>
              <h3 class="zone-name">${esc(z.nombre)}</h3>
              <div class="zone-corridor">${esc(z.corredor || z.municipio)} · ${z.tiempo_baq_min || '—'} min a Barranquilla</div>
            </div>
            <span class="badge badge-emerald mono" style="flex-shrink:0;">+${z.valorizacion_anual_pct || 0}%/año</span>
          </div>

          <p style="margin:0;font-size:13px;color:var(--ink-secondary);">${esc(z.perfil || '')}</p>

          <div>
            <div style="display:flex;justify-content:space-between;align-items:baseline;">
              <span class="kpi-label" style="margin:0;">Rango precio / m² (escala relativa)</span>
              <span class="mono" style="font-size:13px;font-weight:700;color:var(--ink-primary);">Prom. ${formatShortCOP(z.precio_m2_promedio)}/m²</span>
            </div>
            <div class="zone-range-bar" title="Mínimo, promedio y máximo en COP/m²">
              <div class="zone-range-fill" style="left:${pMin.toFixed(1)}%;width:${Math.max(4, pMax - pMin).toFixed(1)}%;"></div>
              <div class="zone-range-avg" style="left:${pAvg.toFixed(1)}%;"></div>
            </div>
            <div class="zone-price-labels">
              <span>Mín ${formatShortCOP(z.precio_m2_min)}</span>
              <span>Máx ${formatShortCOP(z.precio_m2_max)}</span>
            </div>
          </div>

          <div class="zone-operators">
            ${ops.agua ? `<span class="badge badge-sea">Agua: ${esc(ops.agua)}</span>` : ''}
            ${ops.energia ? `<span class="badge badge-neutral">Luz: ${esc(ops.energia)}</span>` : ''}
            ${ops.gas ? `<span class="badge badge-neutral">Gas: ${esc(ops.gas)}</span>` : ''}
          </div>

          <div class="zone-lists">
            <div>
              <div class="section-label" style="color:var(--accent-emerald);margin-bottom:5px;">Ventajas</div>
              <ul class="bullet-list" style="padding-left:15px;font-size:12px;">
                ${(z.ventajas || []).slice(0, 3).map((v) => `<li>${esc(v)}</li>`).join('')}
              </ul>
            </div>
            <div>
              <div class="section-label" style="color:var(--accent-crimson);margin-bottom:5px;">Riesgos a vigilar</div>
              <ul class="bullet-list" style="padding-left:15px;font-size:12px;">
                ${(z.riesgos || []).slice(0, 3).map((r) => `<li>${esc(r)}</li>`).join('')}
              </ul>
            </div>
          </div>

          ${z.ideal_para ? `<div style="font-size:12.5px;color:var(--ink-secondary);"><strong>Ideal para:</strong> ${esc(z.ideal_para)}</div>` : ''}

          <div class="zone-portals">
            <button type="button" class="btn btn-ink btn-sm" data-filter-zone-muni="${esc(z.municipio)}">
              Ver ${lotCount} ${lotCount === 1 ? 'lote' : 'lotes'} en mapa
            </button>
            ${Object.entries(portals).slice(0, 3).map(([k, u]) => {
              const safeU = safeHttpUrl(u);
              return safeU ? `<a class="btn btn-sm" href="${esc(safeU)}" target="_blank" rel="noopener noreferrer">${esc(k)} ↗</a>` : '';
            }).join('')}
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('[data-filter-zone-muni]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const muni = btn.getAttribute('data-filter-zone-muni');
        state.filters.municipality = muni;
        const sel = document.getElementById('filter-municipality');
        if (sel) sel.value = muni;
        applyFilters();
        switchView('explorer');
        const zone = state.zones.find((z) => normText(z.municipio) === normText(muni));
        if (zone && state.map && state.map.useLeaflet && state.map.map) {
          state.map.map.flyTo([zone.lat, zone.lng], 12, { duration: 0.7 });
        }
      });
    });
  }

  /* ---- View 5: Mis Lotes / Agregar Terreno + Export/Import ---- */
  function renderSavedView() {
    const grid = document.getElementById('saved-lots-grid');
    const summary = document.getElementById('saved-summary-label');
    if (!grid) return;

    const savedLots = state.allLots.filter((l) => state.favorites.has(l.id) || l._isCustom);
    if (summary) summary.textContent = `${savedLots.length} guardados (${state.customLots.length} registrados por ti)`;

    if (!savedLots.length) {
      grid.innerHTML = `
        <div class="empty-state" style="grid-column:1 / -1;">
          <strong>Aún no has guardado terrenos</strong>
          <p style="font-size:13px;margin:6px 0 12px;">
            Marca lotes con "☆ Guardar" desde el mapa o registra un terreno nuevo usando el formulario de la derecha.
          </p>
          <button type="button" class="btn btn-primary btn-sm" id="btn-go-explorer">Explorar mapa del Atlántico</button>
        </div>
      `;
      const goBtn = grid.querySelector('#btn-go-explorer');
      if (goBtn) goBtn.addEventListener('click', () => switchView('explorer'));
      return;
    }

    grid.innerHTML = savedLots.map((lot) => {
      const note = state.notes[lot.id] || '';
      return `
        <article class="lot-card" style="cursor:default;">
          <div class="lot-card-top">
            <div class="lot-location">${esc(lot.municipio)} · ${esc(lot.sector || '')}</div>
            ${lot._isCustom ? '<span class="badge badge-terracotta">Agregado por ti</span>' : '<span class="badge badge-emerald">Favorito</span>'}
          </div>
          <h3 class="lot-title">${esc(lot.titulo)}</h3>
          <div class="lot-metrics">
            <span class="lot-price">${formatShortCOP(lot.precio_cop)}</span>
            <span class="lot-submetrics">
              <span>${lot.area_m2.toLocaleString('es-CO')} m²</span>
              <span>·</span>
              <span>${formatShortCOP(lot.precio_m2)}/m²</span>
            </span>
          </div>
          ${note ? `<p style="font-size:12px;color:var(--ink-secondary);background:var(--bg-canvas);padding:8px 10px;border-radius:var(--radius-xs);margin:0 0 10px;"><strong>Nota:</strong> ${esc(note)}</p>` : ''}
          <div style="display:flex;flex-wrap:wrap;gap:6px;">
            <button type="button" class="btn btn-sm" data-saved-open="${esc(lot.id)}">Ver ficha</button>
            <button type="button" class="btn btn-emerald btn-sm" data-saved-sim="${esc(lot.id)}">Simular</button>
            ${lot._isCustom
              ? `<button type="button" class="btn btn-ghost btn-sm" data-saved-delete="${esc(lot.id)}" style="color:var(--accent-crimson);margin-left:auto;">Eliminar</button>`
              : `<button type="button" class="btn btn-ghost btn-sm" data-saved-unfav="${esc(lot.id)}" style="margin-left:auto;">Quitar</button>`}
          </div>
        </article>
      `;
    }).join('');

    grid.querySelectorAll('[data-saved-open]').forEach((b) => {
      b.addEventListener('click', () => {
        const lot = state.allLots.find((l) => l.id === b.getAttribute('data-saved-open'));
        if (lot) openDetailDrawer(lot);
      });
    });
    grid.querySelectorAll('[data-saved-sim]').forEach((b) => {
      b.addEventListener('click', () => {
        const lot = state.allLots.find((l) => l.id === b.getAttribute('data-saved-sim'));
        switchView('simulador');
        if (lot && state.simulator) state.simulator.preloadLot(lot, lot._zone);
      });
    });
    grid.querySelectorAll('[data-saved-unfav]').forEach((b) => {
      b.addEventListener('click', () => toggleFavorite(b.getAttribute('data-saved-unfav')));
    });
    grid.querySelectorAll('[data-saved-delete]').forEach((b) => {
      b.addEventListener('click', () => {
        const id = b.getAttribute('data-saved-delete');
        state.customLots = state.customLots.filter((c) => c.id !== id);
        state.favorites.delete(id);
        writeStorage(LS_CUSTOM_LOTS, state.customLots);
        writeStorage(LS_FAVORITES, [...state.favorites]);
        rebuildAllLots();
        showToast('Terreno personalizado eliminado');
      });
    });
  }

  function handleAddLotSubmit(e) {
    e.preventDefault();
    const titulo = document.getElementById('new-titulo').value.trim();
    const municipio = document.getElementById('new-municipio').value;
    const sector = document.getElementById('new-sector').value.trim();
    const precio_cop = Number(document.getElementById('new-precio').value);
    const area_m2 = Number(document.getElementById('new-area').value);
    const tipo_suelo = document.getElementById('new-tipo-suelo').value;
    const estado_juridico = document.getElementById('new-estado-juridico').value;
    const url = document.getElementById('new-url').value.trim();
    const notas = document.getElementById('new-notas').value.trim();
    const financiacion_directa = document.getElementById('new-financiacion').checked;

    let lat = parseFloat(document.getElementById('new-lat').value);
    let lng = parseFloat(document.getElementById('new-lng').value);
    if (isNaN(lat) || isNaN(lng)) {
      const zone = state.zones.find((z) => normText(z.municipio) === normText(municipio));
      lat = zone ? zone.lat + (Math.random() - 0.5) * 0.015 : 10.92;
      lng = zone ? zone.lng + (Math.random() - 0.5) * 0.015 : -74.88;
    }

    const riesgo_juridico = (estado_juridico === 'escritura_publica' || estado_juridico === 'matricula_independiente')
      ? 'bajo'
      : estado_juridico === 'derecho_posesion' ? 'alto' : 'medio';

    const newLot = {
      id: 'user-' + Date.now(),
      titulo,
      municipio,
      sector: sector || 'Sector registrado por usuario',
      lat: Number(lat.toFixed(5)),
      lng: Number(lng.toFixed(5)),
      precio_cop,
      area_m2,
      precio_m2: Math.round(precio_cop / Math.max(1, area_m2)),
      tipo_suelo,
      servicios: { agua: 'no_confirmado', energia: 'no_confirmado', gas: 'no_confirmado', vias: 'no_confirmado' },
      estado_juridico,
      riesgo_juridico,
      financiacion_directa,
      cuota_inicial_pct: financiacion_directa ? 20 : 100,
      tiempo_barranquilla_min: (state.zones.find((z) => normText(z.municipio) === normText(municipio)) || {}).tiempo_baq_min || 35,
      fuente: 'Registro personal',
      url: url || '',
      tipo_dato: 'usuario',
      destacados: ['Agregado a tu cuaderno de campo'],
      alertas: riesgo_juridico !== 'bajo' ? ['Completar checklist legal antes de negociar'] : [],
      descripcion: notas || 'Terreno registrado manualmente por el usuario.'
    };

    state.customLots.push(newLot);
    state.favorites.add(newLot.id);
    if (notas) {
      state.notes[newLot.id] = notas;
      writeStorage(LS_NOTES, state.notes);
    }
    writeStorage(LS_CUSTOM_LOTS, state.customLots);
    writeStorage(LS_FAVORITES, [...state.favorites]);

    e.target.reset();
    rebuildAllLots();
    showToast('Terreno guardado y ubicado en el mapa');
  }

  /* ---- Export / Import JSON & CSV ---- */
  function downloadBlob(content, filename, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function exportUserLotsJSON() {
    const list = state.allLots.filter((l) => state.favorites.has(l.id) || l._isCustom).map((l) => {
      const clean = Object.assign({}, l);
      delete clean._zone;
      delete clean._zoneStatus;
      delete clean._zoneStatusCls;
      delete clean._deltaPct;
      delete clean._score;
      clean.notas_usuario = state.notes[l.id] || '';
      return clean;
    });
    downloadBlob(JSON.stringify({ exported_at: new Date().toISOString(), lotes: list }, null, 2), 'mis-lotes-atlantico.json', 'application/json');
    showToast(`Exportados ${list.length} terrenos en JSON`);
  }

  function exportUserLotsCSV() {
    const list = state.allLots.filter((l) => state.favorites.has(l.id) || l._isCustom);
    const headers = ['id', 'titulo', 'municipio', 'sector', 'lat', 'lng', 'precio_cop', 'area_m2', 'precio_m2', 'tipo_suelo', 'estado_juridico', 'riesgo_juridico', 'financiacion_directa', 'url', 'notas_usuario'];
    const csvCell = (v) => `"${String(v == null ? '' : v).replace(/"/g, '""')}"`;
    const lines = [
      headers.join(','),
      ...list.map((l) => headers.map((h) => csvCell(h === 'notas_usuario' ? (state.notes[l.id] || '') : l[h])).join(','))
    ];
    downloadBlob(lines.join('\n'), 'mis-lotes-atlantico.csv', 'text/csv;charset=utf-8');
    showToast(`Exportados ${list.length} terrenos en CSV`);
  }

  function parseCSVLine(line) {
    const result = [];
    let cur = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (inQuotes) {
        if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
        else if (ch === '"') { inQuotes = false; }
        else { cur += ch; }
      } else {
        if (ch === '"') { inQuotes = true; }
        else if (ch === ',') { result.push(cur); cur = ''; }
        else { cur += ch; }
      }
    }
    result.push(cur);
    return result;
  }

  function handleImportFile(e) {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const text = String(reader.result || '');
        let imported = [];
        if (file.name.toLowerCase().endsWith('.json')) {
          const parsed = JSON.parse(text);
          imported = Array.isArray(parsed) ? parsed : (parsed.lotes || []);
        } else {
          const lines = text.split(/\r?\n/).filter((l) => l.trim());
          if (lines.length < 2) throw new Error('CSV vacío');
          const headers = parseCSVLine(lines[0]).map((h) => h.trim());
          for (let i = 1; i < lines.length; i++) {
            const cols = parseCSVLine(lines[i]);
            const obj = {};
            headers.forEach((h, idx) => { obj[h] = cols[idx]; });
            imported.push(obj);
          }
        }

        let added = 0;
        const existingIds = new Set(state.allLots.map((l) => l.id));
        imported.forEach((raw) => {
          if (!raw.titulo || !raw.precio_cop) return;
          const id = raw.id && !existingIds.has(raw.id) ? raw.id : 'imp-' + Date.now() + '-' + added;
          existingIds.add(id);
          const precio = Number(raw.precio_cop) || 0;
          const area = Number(raw.area_m2) || 200;
          const item = {
            id,
            titulo: raw.titulo,
            municipio: raw.municipio || 'Atlántico',
            sector: raw.sector || '',
            lat: Number(raw.lat) || 10.90,
            lng: Number(raw.lng) || -74.90,
            precio_cop: precio,
            area_m2: area,
            precio_m2: Number(raw.precio_m2) || Math.round(precio / Math.max(1, area)),
            tipo_suelo: raw.tipo_suelo || 'campestre',
            servicios: raw.servicios || { agua: 'no_confirmado', energia: 'no_confirmado', gas: 'no_confirmado', vias: 'no_confirmado' },
            estado_juridico: raw.estado_juridico || 'verificar',
            riesgo_juridico: raw.riesgo_juridico || 'medio',
            financiacion_directa: String(raw.financiacion_directa) === 'true',
            fuente: raw.fuente || 'Importado',
            url: raw.url || '',
            tipo_dato: 'usuario',
            descripcion: raw.descripcion || raw.notas_usuario || ''
          };
          state.customLots.push(item);
          state.favorites.add(id);
          if (raw.notas_usuario) state.notes[id] = raw.notas_usuario;
          added++;
        });

        writeStorage(LS_CUSTOM_LOTS, state.customLots);
        writeStorage(LS_FAVORITES, [...state.favorites]);
        writeStorage(LS_NOTES, state.notes);
        rebuildAllLots();
        showToast(`Importados ${added} terrenos correctamente`);
      } catch (err) {
        showToast('Error al importar archivo: verifica el formato JSON o CSV');
      } finally {
        e.target.value = '';
      }
    };
    reader.readAsText(file);
  }

  /* ---- Reset Filters ---- */
  function resetFilters() {
    state.filters = {
      search: '', maxBudgetM: 520, municipality: '', minArea: 0,
      maxM2: 0, maxTime: 0, soil: 'all', lowRiskOnly: false, financingOnly: false, sort: 'score'
    };
    document.getElementById('filter-search').value = '';
    document.getElementById('filter-max-budget').value = 520;
    document.getElementById('filter-budget-label').textContent = 'Sin límite';
    document.getElementById('filter-municipality').value = '';
    document.getElementById('filter-min-area').value = '0';
    document.getElementById('filter-max-m2').value = '0';
    document.getElementById('filter-max-time').value = '0';
    document.getElementById('filter-low-risk').checked = false;
    document.getElementById('filter-financing').checked = false;
    document.getElementById('filter-sort').value = 'score';
    document.querySelectorAll('#soil-chips .chip').forEach((c) => c.classList.toggle('active', c.getAttribute('data-soil') === 'all'));
    applyFilters();
  }

  /* ---- Wire DOM Events ---- */
  function bindUIEvents() {
    // Tabs
    document.querySelectorAll('.nav-tab').forEach((btn) => {
      btn.addEventListener('click', () => switchView(btn.getAttribute('data-view')));
    });

    document.getElementById('btn-quick-add')?.addEventListener('click', () => {
      switchView('saved');
      document.getElementById('new-titulo')?.focus();
    });

    // Filters
    document.getElementById('btn-toggle-filters')?.addEventListener('click', (e) => {
      const box = document.getElementById('filters-collapsible');
      const collapsed = box.classList.toggle('collapsed');
      e.currentTarget.setAttribute('aria-expanded', String(!collapsed));
    });

    document.getElementById('filter-search')?.addEventListener('input', (e) => {
      state.filters.search = e.target.value;
      applyFilters();
    });

    document.getElementById('filter-max-budget')?.addEventListener('input', (e) => {
      const val = Number(e.target.value);
      state.filters.maxBudgetM = val;
      document.getElementById('filter-budget-label').textContent = val >= 520 ? 'Sin límite' : `Hasta $${val}M`;
      applyFilters();
    });

    document.getElementById('filter-municipality')?.addEventListener('change', (e) => {
      state.filters.municipality = e.target.value;
      applyFilters();
    });
    document.getElementById('filter-min-area')?.addEventListener('change', (e) => {
      state.filters.minArea = Number(e.target.value) || 0;
      applyFilters();
    });
    document.getElementById('filter-max-m2')?.addEventListener('change', (e) => {
      state.filters.maxM2 = Number(e.target.value) || 0;
      applyFilters();
    });
    document.getElementById('filter-max-time')?.addEventListener('change', (e) => {
      state.filters.maxTime = Number(e.target.value) || 0;
      applyFilters();
    });
    document.getElementById('filter-low-risk')?.addEventListener('change', (e) => {
      state.filters.lowRiskOnly = e.target.checked;
      applyFilters();
    });
    document.getElementById('filter-financing')?.addEventListener('change', (e) => {
      state.filters.financingOnly = e.target.checked;
      applyFilters();
    });
    document.getElementById('filter-sort')?.addEventListener('change', (e) => {
      state.filters.sort = e.target.value;
      applyFilters();
    });
    document.getElementById('btn-reset-filters')?.addEventListener('click', resetFilters);

    document.querySelectorAll('#soil-chips .chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        document.querySelectorAll('#soil-chips .chip').forEach((c) => c.classList.remove('active'));
        chip.classList.add('active');
        state.filters.soil = chip.getAttribute('data-soil');
        applyFilters();
      });
    });

    // Map Controls
    document.querySelectorAll('[data-focus]').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('[data-focus]').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        if (state.map) state.map.setFocus(btn.getAttribute('data-focus'));
      });
    });

    document.getElementById('btn-toggle-zones')?.addEventListener('click', (e) => {
      if (!state.map) return;
      const visible = state.map.toggleZones();
      e.currentTarget.classList.toggle('active', visible);
    });

    document.getElementById('btn-toggle-basemap')?.addEventListener('click', (e) => {
      if (!state.map) return;
      e.currentTarget.textContent = state.map.cycleBasemap();
    });

    // Corridor filters in Zones View
    document.querySelectorAll('#corridor-filters .chip').forEach((chip) => {
      chip.addEventListener('click', () => {
        document.querySelectorAll('#corridor-filters .chip').forEach((c) => c.classList.remove('active'));
        chip.classList.add('active');
        state.corridorFilter = chip.getAttribute('data-corridor');
        renderZonesView();
      });
    });

    // Drawer & Modals
    document.getElementById('btn-close-drawer')?.addEventListener('click', closeDetailDrawer);
    document.getElementById('detail-drawer-backdrop')?.addEventListener('click', (e) => {
      if (e.target === e.currentTarget) closeDetailDrawer();
    });

    document.getElementById('btn-open-compare')?.addEventListener('click', openCompareModal);
    document.getElementById('btn-clear-compare')?.addEventListener('click', () => {
      state.compareIds = [];
      renderCompareTray();
      renderLotsList();
    });
    document.getElementById('btn-close-compare')?.addEventListener('click', closeCompareModal);
    document.getElementById('compare-modal-backdrop')?.addEventListener('click', (e) => {
      if (e.target === e.currentTarget) closeCompareModal();
    });

    document.getElementById('btn-open-portals')?.addEventListener('click', openPortalsModal);
    document.getElementById('btn-close-portals')?.addEventListener('click', closePortalsModal);
    document.getElementById('portals-modal-backdrop')?.addEventListener('click', (e) => {
      if (e.target === e.currentTarget) closePortalsModal();
    });
    document.getElementById('portal-zone-select')?.addEventListener('change', renderPortalsModalLinks);
    document.getElementById('portal-budget-select')?.addEventListener('change', renderPortalsModalLinks);

    // Add Lot Form & Pick-on-Map
    document.getElementById('add-lot-form')?.addEventListener('submit', handleAddLotSubmit);
    document.getElementById('btn-pick-on-map')?.addEventListener('click', () => {
      switchView('explorer');
      document.getElementById('pick-mode-banner')?.classList.add('active');
      if (state.map) state.map.setPickMode(true);
    });
    document.getElementById('btn-cancel-pick')?.addEventListener('click', () => {
      document.getElementById('pick-mode-banner')?.classList.remove('active');
      if (state.map) state.map.setPickMode(false);
      switchView('saved');
    });

    // Export / Import
    document.getElementById('btn-export-json')?.addEventListener('click', exportUserLotsJSON);
    document.getElementById('btn-export-csv')?.addEventListener('click', exportUserLotsCSV);
    document.getElementById('input-import-file')?.addEventListener('change', handleImportFile);

    // Escape key closes overlays
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        closeDetailDrawer();
        closeCompareModal();
        closePortalsModal();
      }
    });
  }

  /* ---- Bootstrap ---- */
  async function bootstrap() {
    bindUIEvents();

    const [lotesData, zonasData, legalData] = await Promise.all([
      loadJson('__LOTES_DATA__', '../data/lotes.json', FALLBACK_LOTES),
      loadJson('__ZONAS_DATA__', '../data/zonas.json', FALLBACK_ZONAS),
      loadJson('__LEGAL_DATA__', '../data/legal_financial.json', FALLBACK_LEGAL)
    ]);

    state.zones = Array.isArray(zonasData.zonas) ? zonasData.zonas : [];
    state.baseLots = Array.isArray(lotesData.lotes) ? lotesData.lotes : [];
    state.legalData = legalData || FALLBACK_LEGAL;

    state.map = new global.AtlanticoMap('map-canvas', {
      onLotMarkerClick: (lotId) => {
        state.selectedLotId = lotId;
        renderLotsList();
      },
      onOpenDetail: (lotId) => {
        const lot = state.allLots.find((l) => l.id === lotId);
        if (lot) openDetailDrawer(lot);
      },
      onZoneClick: (zone) => {
        state.filters.municipality = zone.municipio;
        const sel = document.getElementById('filter-municipality');
        if (sel) sel.value = zone.municipio;
        applyFilters();
        showToast(`Filtrado por ${zone.municipio}`);
      },
      onPickCoords: (lat, lng) => {
        document.getElementById('new-lat').value = lat;
        document.getElementById('new-lng').value = lng;
        document.getElementById('pick-mode-banner')?.classList.remove('active');
        if (state.map) state.map.setPickMode(false);
        switchView('saved');
        showToast(`Coordenadas capturadas: ${lat}, ${lng}`);
      }
    });

    state.map.renderZones(state.zones);

    state.simulator = new global.LandVsAptSimulator(state.legalData.benchmarks_colombia);
    state.simulator.init(state.legalData.benchmarks_colombia);

    state.checklist = new global.LegalChecklistController();
    rebuildAllLots();
    state.checklist.init(state.legalData.checklist_legal || [], state.allLots);
    renderZonesView();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bootstrap);
  } else {
    bootstrap();
  }
})(window);
