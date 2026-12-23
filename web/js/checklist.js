/* ==========================================================================
   Lotes Atlántico — Checklist Legal Interactivo & Detector de Alertas Rojas
   Persistencia por lote en localStorage
   ========================================================================== */

(function (global) {
  'use strict';

  const STORAGE_KEY = 'lotes_atlantico_checklist_v1';

  const RED_FLAG_RULES = [
    {
      pattern: /carta[\s-]?venta|documento\s+privado|compraventa\s+privada|sin\s+escritura/i,
      severity: 'alta',
      title: 'Carta-venta o documento privado sin escritura',
      advice: 'En Colombia una carta-venta NO transfiere el dominio de un inmueble. Exige escritura pública registrada en la Oficina de Registro de Instrumentos Públicos (ORIP).'
    },
    {
      pattern: /sana\s+posesi[oó]n|derechos?\s+de\s+posesi[oó]n|solo\s+posesi[oó]n|poseedor/i,
      severity: 'alta',
      title: 'Venta de derechos de posesión',
      advice: 'Comprar posesión no te da folio de matrícula inmobiliaria ni te protege frente a propietarios inscritos o herederos. No es sujeto de crédito hipotecario.'
    },
    {
      pattern: /falsa\s+tradici[oó]n|derechos?\s+herenciales|sucesi[oó]n\s+(il[ií]quida|en\s+tr[aá]mite|sin\s+liquidar)|gananciales/i,
      severity: 'alta',
      title: 'Falsa tradición o sucesión sin liquidar',
      advice: 'Verifica el Certificado de Tradición y Libertad (SNR). Si figura falsa tradición o sucesión pendiente, necesitarías procesos judiciales costosos para sanear el título.'
    },
    {
      pattern: /proindiviso|cuota\s+parte|derecho\s+de\s+cuota|sin\s+desenglobe|desenglobe\s+en\s+tr[aá]mite|loteo\s+sin\s+licencia/i,
      severity: 'media',
      title: 'Proindiviso o sin desenglobe / matrícula independiente',
      advice: 'Confirmar licencia de parcelación/subdivisión vigente en Curaduría o Planeación Municipal y verificar cuándo se entrega folio de matrícula individual.'
    },
    {
      pattern: /embargo|hipoteca\s+abierta|demanda|litigio|medida\s+cautelar|patrimonio\s+de\s+familia/i,
      severity: 'alta',
      title: 'Posible gravamen o limitación de dominio',
      advice: 'Pide un Certificado de Tradición y Libertad actualizado (menos de 30 días) para confirmar que el predio está libre de embargos, hipotecas o demandas.'
    },
    {
      pattern: /arroyo|zona\s+inundable|ronda\s+h[ií]drica|sin\s+servicios|agua\s+por\s+carro\s*tanque/i,
      severity: 'media',
      title: 'Riesgo técnico / ambiental o servicios no resueltos',
      advice: 'Verifica rondas hídricas con la C.R.A. y pide carta de factibilidad escrita a Triple A / Aguas de Malambo / Air-e antes de firmar promesa.'
    }
  ];

  class LegalChecklistController {
    constructor() {
      this.items = [];
      this.lots = [];
      this.activeLotId = 'general';
      this.state = this._loadState();
      this._bound = false;
    }

    init(checklistItems, lots) {
      this.items = Array.isArray(checklistItems) ? checklistItems : [];
      this.lots = Array.isArray(lots) ? lots : [];
      this._populateLotSelector();
      if (!this._bound) {
        this._bindEvents();
        this._bound = true;
      }
      this.render();
      this._analyzeRedFlags('');
    }

    updateLots(lots) {
      this.lots = Array.isArray(lots) ? lots : [];
      this._populateLotSelector();
    }

    selectLot(lotId) {
      this.activeLotId = lotId || 'general';
      const sel = document.getElementById('checklist-lot-select');
      if (sel) sel.value = this.activeLotId;
      this.render();
    }

    _loadState() {
      try {
        const raw = localStorage.getItem(STORAGE_KEY);
        return raw ? JSON.parse(raw) : {};
      } catch (_) {
        return {};
      }
    }

    _saveState() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(this.state));
      } catch (_) {}
    }

    _populateLotSelector() {
      const sel = document.getElementById('checklist-lot-select');
      if (!sel) return;
      const options = [`<option value="general">Guía general del comprador</option>`];
      this.lots.forEach((lot) => {
        options.push(`<option value="${this._esc(lot.id)}">${this._esc(lot.municipio)} · ${this._esc(lot.titulo)}</option>`);
      });
      sel.innerHTML = options.join('');
      if ([...sel.options].some((o) => o.value === this.activeLotId)) {
        sel.value = this.activeLotId;
      } else {
        this.activeLotId = 'general';
        sel.value = 'general';
      }
    }

    _bindEvents() {
      const sel = document.getElementById('checklist-lot-select');
      if (sel) {
        sel.addEventListener('change', () => {
          this.activeLotId = sel.value || 'general';
          this.render();
        });
      }

      const resetBtn = document.getElementById('btn-reset-checklist');
      if (resetBtn) {
        resetBtn.addEventListener('click', () => {
          delete this.state[this.activeLotId];
          this._saveState();
          this.render();
        });
      }

      const rfInput = document.getElementById('redflag-input');
      if (rfInput) {
        rfInput.addEventListener('input', () => {
          this._analyzeRedFlags(rfInput.value);
        });
      }
    }

    render() {
      const list = document.getElementById('checklist-list');
      if (!list) return;

      const checkedMap = this.state[this.activeLotId] || {};
      const total = this.items.length || 1;
      const doneCount = this.items.filter((it) => !!checkedMap[it.id]).length;
      const pct = Math.round((doneCount / total) * 100);

      const pctEl = document.getElementById('checklist-progress-pct');
      const barEl = document.getElementById('checklist-progress-bar');
      const titleEl = document.getElementById('checklist-progress-title');
      if (pctEl) pctEl.textContent = `${doneCount}/${this.items.length} (${pct}%)`;
      if (barEl) barEl.style.width = `${pct}%`;
      if (titleEl) {
        const currentLot = this.lots.find((l) => l.id === this.activeLotId);
        titleEl.textContent = currentLot
          ? `Verificación de: ${currentLot.titulo}`
          : 'Progreso de verificación general';
      }

      list.innerHTML = this.items.map((item) => {
        const isDone = !!checkedMap[item.id];
        const prio = (item.prioridad || 'alta').toLowerCase();
        const prioBadge = prio === 'critica'
          ? '<span class="badge badge-crimson">Crítica</span>'
          : prio === 'alta'
            ? '<span class="badge badge-amber">Alta</span>'
            : '<span class="badge badge-sea">Recomendada</span>';

        const safeUrl = this._safeHttpUrl(item.url_oficial);
        const urlBtn = safeUrl
          ? `<a class="btn btn-sm" href="${this._esc(safeUrl)}" target="_blank" rel="noopener noreferrer">Abrir entidad oficial ↗</a>`
          : '';

        return `
          <article class="check-card ${isDone ? 'done' : ''}">
            <input type="checkbox" id="chk-${this._esc(item.id)}" data-check-id="${this._esc(item.id)}" ${isDone ? 'checked' : ''} aria-label="Marcar ${this._esc(item.titulo)}">
            <div style="flex:1;min-width:0;">
              <div style="display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-bottom:5px;">
                ${prioBadge}
                <span class="badge badge-neutral">${this._esc(item.categoria || 'Debida diligencia')}</span>
              </div>
              <label for="chk-${this._esc(item.id)}" style="font-weight:700;font-size:14.5px;color:var(--ink-primary);cursor:pointer;display:block;margin-bottom:6px;">
                ${this._esc(item.titulo)}
              </label>
              <p style="margin:0 0 6px;font-size:13px;color:var(--ink-secondary);">
                <strong>Por qué importa:</strong> ${this._esc(item.por_que)}
              </p>
              <p style="margin:0 0 8px;font-size:13px;color:var(--ink-secondary);">
                <strong>Cómo verificar:</strong> ${this._esc(item.como_verificar)}
              </p>
              ${item.alerta_roja ? `
                <div style="padding:8px 10px;border-radius:var(--radius-xs);background:var(--accent-crimson-soft);color:var(--accent-crimson);font-size:12.5px;margin-bottom:9px;">
                  <strong>Alerta roja:</strong> ${this._esc(item.alerta_roja)}
                </div>
              ` : ''}
              ${urlBtn}
            </div>
          </article>
        `;
      }).join('');

      list.querySelectorAll('[data-check-id]').forEach((cb) => {
        cb.addEventListener('change', () => {
          const id = cb.getAttribute('data-check-id');
          if (!this.state[this.activeLotId]) this.state[this.activeLotId] = {};
          this.state[this.activeLotId][id] = cb.checked;
          this._saveState();
          this.render();
        });
      });
    }

    _analyzeRedFlags(text) {
      const container = document.getElementById('redflag-results');
      if (!container) return;
      const trimmed = (text || '').trim();
      if (!trimmed) {
        container.innerHTML = `<div style="font-size:12px;color:var(--ink-muted);">Sin texto para analizar. Pega una descripción de anuncio para revisar alertas automáticas.</div>`;
        return;
      }

      const hits = RED_FLAG_RULES.filter((r) => r.pattern.test(trimmed));
      if (hits.length === 0) {
        container.innerHTML = `
          <div class="badge badge-emerald" style="display:block;padding:10px 12px;font-size:12.5px;">
            No se detectaron palabras de alerta roja obvias en el texto. Igual verifica siempre el Certificado de Tradición y Libertad (SNR) antes de pagar arras.
          </div>
        `;
        return;
      }

      container.innerHTML = hits.map((h) => `
        <div style="padding:10px 12px;border-radius:var(--radius-sm);background:${h.severity === 'alta' ? 'var(--accent-crimson-soft)' : 'var(--accent-amber-soft)'};border:1px solid ${h.severity === 'alta' ? 'var(--accent-crimson-border)' : 'var(--accent-amber-border)'};margin-bottom:8px;font-size:12.5px;">
          <strong style="color:${h.severity === 'alta' ? 'var(--accent-crimson)' : '#966310'};display:block;margin-bottom:3px;">
            ⚠ ${this._esc(h.title)}
          </strong>
          <span style="color:var(--ink-primary);">${this._esc(h.advice)}</span>
        </div>
      `).join('');
    }

    _safeHttpUrl(url) {
      if (!url || typeof url !== 'string') return '';
      const trimmed = url.trim();
      try {
        const parsed = new URL(trimmed);
        return (parsed.protocol === 'https:' || parsed.protocol === 'http:') ? parsed.href : '';
      } catch (_) {
        return '';
      }
    }

    _esc(str) {
      return String(str == null ? '' : str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }
  }

  global.LegalChecklistController = LegalChecklistController;
})(window);
