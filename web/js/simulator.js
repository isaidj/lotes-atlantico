/* ==========================================================================
   Lotes Atlántico — Simulador Financiero: Terreno Hoy vs. Apartamento (Colombia)
   Gráfico SVG interactivo a 10 años + cálculos reales en COP (tasas EA)
   ========================================================================== */

(function (global) {
  'use strict';

  function formatCOP(val) {
    const abs = Math.abs(val || 0);
    const sign = val < 0 ? '-' : '';
    if (abs >= 1e9) {
      return sign + '$' + (abs / 1e9).toFixed(2).replace('.', ',') + ' mil M';
    }
    if (abs >= 1e6) {
      const m = abs / 1e6;
      return sign + '$' + (m >= 100 ? Math.round(m) : m.toFixed(1).replace('.', ',')) + 'M';
    }
    return sign + new Intl.NumberFormat('es-CO', {
      style: 'currency',
      currency: 'COP',
      maximumFractionDigits: 0
    }).format(abs);
  }

  function formatFullCOP(val) {
    return new Intl.NumberFormat('es-CO', {
      style: 'currency',
      currency: 'COP',
      maximumFractionDigits: 0
    }).format(Math.round(val || 0));
  }

  function eaToMonthly(eaPct) {
    return Math.pow(1 + Math.max(0, eaPct) / 100, 1 / 12) - 1;
  }

  function monthlyPayment(principal, monthlyRate, months) {
    if (principal <= 0 || months <= 0) return 0;
    if (monthlyRate <= 0) return principal / months;
    const f = Math.pow(1 + monthlyRate, months);
    return (principal * monthlyRate * f) / (f - 1);
  }

  class LandVsAptSimulator {
    constructor(benchmarks) {
      this.benchmarks = Object.assign({
        precio_apto_vis_baq_cop: 213525000,
        precio_apto_novis_baq_cop: 340000000,
        cuota_inicial_apto_pct: 30,
        tasa_hipotecaria_ea_pct: 11.5,
        tasa_financiacion_lote_ea_pct: 14.0,
        inflacion_anual_pct: 5.2,
        administracion_apto_mensual_cop: 320000,
        costo_construccion_m2_gris_cop: 1650000,
        costo_construccion_m2_terminada_cop: 2800000,
        gastos_escrituracion_pct: 3.0
      }, benchmarks || {});

      this.selectedYear = 10;
      this.preloadedLot = null;
      this.lastResult = null;
      this._bound = false;
    }

    init(benchmarks) {
      if (benchmarks) {
        this.benchmarks = Object.assign(this.benchmarks, benchmarks);
      }
      this._applyBenchmarksToControls();
      this._renderPresets();
      if (!this._bound) {
        this._bindEvents();
        this._bound = true;
      }
      this.computeAndRender();
    }

    _applyBenchmarksToControls() {
      const b = this.benchmarks;
      const setVal = (id, v) => {
        const el = document.getElementById(id);
        if (el && v != null) el.value = v;
      };
      setVal('sim-apt-price', Math.round((b.precio_apto_vis_baq_cop || 215000000) / 1e6));
      setVal('sim-apt-down-pct', b.cuota_inicial_apto_pct || 30);
      setVal('sim-apt-rate', b.tasa_hipotecaria_ea_pct || 11.5);
      setVal('sim-lot-rate', b.tasa_financiacion_lote_ea_pct || 14.0);

      const buildSelect = document.getElementById('sim-build-cost');
      if (buildSelect) {
        const gris = b.costo_construccion_m2_gris_cop || 1650000;
        const term = b.costo_construccion_m2_terminada_cop || 2800000;
        const mid = Math.round((gris + term) / 2 / 50000) * 50000;
        buildSelect.innerHTML = `
          <option value="${gris}">Obra gris (${formatCOP(gris)}/m²)</option>
          <option value="${mid}" selected>Progresiva media (${formatCOP(mid)}/m²)</option>
          <option value="${term}">Terminada (${formatCOP(term)}/m²)</option>
        `;
      }
    }

    _renderPresets() {
      const wrap = document.getElementById('sim-presets');
      if (!wrap) return;
      const visM = Math.round((this.benchmarks.precio_apto_vis_baq_cop || 215000000) / 1e6);
      const novisM = Math.round((this.benchmarks.precio_apto_novis_baq_cop || 340000000) / 1e6);

      const presets = [
        {
          id: 'accesible',
          label: `Lote Accesible ($55M) vs. Apto VIS ($${visM}M)`,
          values: { initial: 20, monthly: 1500000, lotPrice: 55, lotArea: 300, lotApp: 9.5, lotYears: 3, buildArea: 65, aptPrice: visM }
        },
        {
          id: 'medio',
          label: `Lote Expansión ($95M) vs. Apto VIS ($${visM}M)`,
          values: { initial: 30, monthly: 2000000, lotPrice: 95, lotArea: 400, lotApp: 11.0, lotYears: 3, buildArea: 80, aptPrice: visM }
        },
        {
          id: 'via-mar',
          label: `Lote Vía al Mar ($150M) vs. Apto No VIS ($${novisM}M)`,
          values: { initial: 45, monthly: 3000000, lotPrice: 150, lotArea: 500, lotApp: 12.0, lotYears: 4, buildArea: 110, aptPrice: novisM }
        }
      ];

      wrap.innerHTML = presets.map((p, idx) => `
        <button type="button" class="chip ${idx === 0 ? 'active' : ''}" data-preset="${p.id}">
          ${p.label}
        </button>
      `).join('');

      wrap.querySelectorAll('[data-preset]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const found = presets.find((p) => p.id === btn.getAttribute('data-preset'));
          if (!found) return;
          wrap.querySelectorAll('.chip').forEach((c) => c.classList.remove('active'));
          btn.classList.add('active');
          this.preloadedLot = null;
          const lotSlider = document.getElementById('sim-lot-price');
          if (lotSlider) lotSlider.max = '350';
          this._updatePreloadedBanner();
          this._applyValues(found.values);
          this.computeAndRender();
        });
      });
    }

    _esc(str) {
      return String(str == null ? '' : str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    _applyValues(v) {
      const set = (id, val) => {
        const el = document.getElementById(id);
        if (el && val !== undefined) el.value = val;
      };
      set('sim-initial-savings', v.initial);
      set('sim-monthly-savings', v.monthly);
      set('sim-lot-price', v.lotPrice);
      set('sim-lot-area', v.lotArea);
      set('sim-lot-appreciation', v.lotApp);
      set('sim-lot-finance-years', v.lotYears);
      set('sim-build-area', v.buildArea);
      set('sim-apt-price', v.aptPrice);
    }

    preloadLot(lot, zone) {
      if (!lot) return;
      this.preloadedLot = lot;
      document.querySelectorAll('#sim-presets .chip').forEach((c) => c.classList.remove('active'));

      const lotMillions = Math.max(20, Math.round((lot.precio_cop || 75000000) / 1e6));
      const lotSlider = document.getElementById('sim-lot-price');
      if (lotSlider) {
        lotSlider.max = String(Math.max(350, Math.ceil(lotMillions / 50) * 50));
      }
      const zoneApp = (zone && zone.valorizacion_anual_pct) ? zone.valorizacion_anual_pct : 10;
      const suggestedInitial = Math.max(15, Math.min(150, Math.round(lotMillions * ((lot.cuota_inicial_pct || 25) / 100))));

      this._applyValues({
        initial: suggestedInitial,
        lotPrice: lotMillions,
        lotArea: lot.area_m2 || 300,
        lotApp: zoneApp,
        lotYears: lot.financiacion_directa ? 3 : 2
      });
      this._updatePreloadedBanner();
      this.computeAndRender();
    }

    _updatePreloadedBanner() {
      const banner = document.getElementById('sim-preloaded-banner');
      if (!banner) return;
      if (this.preloadedLot) {
        banner.style.display = 'block';
        banner.innerHTML = `
          <span class="badge badge-emerald" style="padding:6px 11px;font-size:12px;">
            Simulando lote: ${this._esc(this.preloadedLot.titulo)} (${this._esc(this.preloadedLot.municipio)})
          </span>
        `;
      } else {
        banner.style.display = 'none';
        banner.innerHTML = '';
      }
    }

    _bindEvents() {
      const ids = [
        'sim-initial-savings', 'sim-monthly-savings', 'sim-lot-price', 'sim-lot-area',
        'sim-lot-appreciation', 'sim-lot-finance-years', 'sim-lot-rate', 'sim-build-area',
        'sim-build-cost', 'sim-apt-price', 'sim-apt-down-pct', 'sim-apt-rate',
        'sim-apt-appreciation', 'sim-savings-yield'
      ];
      ids.forEach((id) => {
        const el = document.getElementById(id);
        if (el) {
          el.addEventListener('input', () => this.computeAndRender());
          el.addEventListener('change', () => this.computeAndRender());
        }
      });
    }

    _readInputs() {
      const num = (id, fallback, minVal, maxVal) => {
        const el = document.getElementById(id);
        let v = el ? parseFloat(el.value) : NaN;
        if (!Number.isFinite(v)) v = fallback;
        if (minVal !== undefined) v = Math.max(minVal, v);
        if (maxVal !== undefined) v = Math.min(maxVal, v);
        return v;
      };
      const initialSavings = num('sim-initial-savings', 25, 0, 5000) * 1e6;
      const monthlySavings = num('sim-monthly-savings', 1800000, 0, 100000000);
      const lotPrice = num('sim-lot-price', 75, 1, 5000) * 1e6;
      const lotArea = num('sim-lot-area', 300, 1, 500000);
      const lotApp = num('sim-lot-appreciation', 10, -20, 50);
      const lotFinanceYears = num('sim-lot-finance-years', 3, 0, 30);
      const lotRate = num('sim-lot-rate', 14, 0, 100);
      const buildArea = num('sim-build-area', 75, 0, 2000);
      const buildCostM2 = num('sim-build-cost', 2200000, 0, 20000000);
      const aptPrice = num('sim-apt-price', 220, 10, 5000) * 1e6;
      const aptDownPct = num('sim-apt-down-pct', 30, 0, 100);
      const aptRate = num('sim-apt-rate', 11.5, 0, 100);
      const aptApp = num('sim-apt-appreciation', 6.5, -20, 50);
      const savingsYield = num('sim-savings-yield', 8.5, 0, 100);

      // Actualizar etiquetas visibles
      const setTxt = (id, txt) => {
        const el = document.getElementById(id);
        if (el) el.textContent = txt;
      };
      setTxt('lbl-initial-savings', formatCOP(initialSavings));
      setTxt('lbl-monthly-savings', formatCOP(monthlySavings) + ' / mes');
      setTxt('lbl-lot-price', formatCOP(lotPrice));
      setTxt('lbl-apt-price', formatCOP(aptPrice));

      return {
        initialSavings, monthlySavings, lotPrice, lotArea, lotApp,
        lotFinanceYears, lotRate, buildArea, buildCostM2,
        aptPrice, aptDownPct, aptRate, aptApp, savingsYield
      };
    }

    simulate(inp) {
      const monthsTotal = 120; // 10 años
      const closingPctBuyer = this.benchmarks.gastos_escrituracion_comprador_sin_hipoteca_pct
        ? this.benchmarks.gastos_escrituracion_comprador_sin_hipoteca_pct / 100
        : Math.min(0.03, ((this.benchmarks.gastos_escrituracion_pct || 3.4) * 0.62) / 100);
      const adminBase = this.benchmarks.administracion_apto_mensual_cop || 445000;
      const inflMonthly = eaToMonthly(this.benchmarks.inflacion_anual_pct || 6.62);
      const yieldMonthly = eaToMonthly(inp.savingsYield);

      // --- CAMINO A: TERRENO HOY + CONSTRUCCIÓN PROGRESIVA ---
      const lotClosingCost = inp.lotPrice * closingPctBuyer;
      const rLotM = eaToMonthly(inp.lotRate);
      const rLotAppM = eaToMonthly(inp.lotApp);
      const rBuildAppM = eaToMonthly(inp.aptApp);
      const lotLoanMonths = inp.lotFinanceYears * 12;

      let landValue = inp.lotPrice;
      let builtValue = 0;
      let builtInvested = 0;
      const totalBuildBudget = inp.buildArea * inp.buildCostM2;
      let landCash = 0;
      let landDebt = 0;
      let lotPayment = 0;
      let landInterestPaid = 0;
      let buildStartMonth = null;
      let lotPaidOffMonth = 0;

      if (inp.initialSavings >= inp.lotPrice + lotClosingCost) {
        landCash = inp.initialSavings - inp.lotPrice - lotClosingCost;
        landDebt = 0;
        lotPaidOffMonth = 0;
      } else {
        const downPaid = Math.max(0, inp.initialSavings - lotClosingCost);
        landDebt = Math.max(0, inp.lotPrice - downPaid);
        const effMonths = lotLoanMonths > 0 ? lotLoanMonths : 24;
        lotPayment = monthlyPayment(landDebt, rLotM, effMonths);
        lotPaidOffMonth = effMonths;
      }

      // --- CAMINO B: AHORRO PARA CUOTA INICIAL + APARTAMENTO ---
      const rAptAppM = eaToMonthly(inp.aptApp);
      const rAptM = eaToMonthly(inp.aptRate);
      const mortgageMonths = 180; // 15 años estándar Colombia

      let aptCurrentPrice = inp.aptPrice;
      let aptCash = inp.initialSavings;
      let aptOwned = false;
      let aptBoughtMonth = null;
      let aptValue = 0;
      let aptDebt = 0;
      let aptPayment = 0;
      let aptInterestPaid = 0;
      let aptAdminNow = adminBase;
      let aptClosingPaid = 0;

      const timeline = [];
      const pushSnapshot = (year) => {
        const nwA = landValue + builtValue + landCash - landDebt;
        const nwB = (aptOwned ? aptValue : 0) + aptCash - aptDebt;
        timeline.push({
          year,
          netWorthA: nwA,
          netWorthB: nwB,
          landValue,
          builtValue,
          landCash,
          landDebt,
          aptOwned,
          aptValue: aptOwned ? aptValue : 0,
          aptCash,
          aptDebt,
          aptTargetPrice: aptCurrentPrice
        });
      };

      pushSnapshot(0);

      for (let m = 1; m <= monthsTotal; m++) {
        aptAdminNow *= (1 + inflMonthly);

        // --- Paso mensual Camino A ---
        landValue *= (1 + rLotAppM);
        builtValue *= (1 + rBuildAppM);
        landCash *= (1 + yieldMonthly);

        const predialMensual = (landValue + builtValue) * 0.006 / 12; // ~0.6% anual predial + cuidado
        let availableA = inp.monthlySavings - predialMensual;

        if (landDebt > 1) {
          const interest = landDebt * rLotM;
          landInterestPaid += interest;
          const principalPay = Math.min(landDebt, Math.max(0, lotPayment - interest));
          landDebt -= principalPay;
          availableA -= (interest + principalPay);
          if (landDebt <= 1) {
            landDebt = 0;
            lotPaidOffMonth = m;
          }
        }

        landCash += availableA;

        // Inversión progresiva en obra una vez se acumula capital suficiente (etapas de $15M o cuando el lote está libre)
        if (totalBuildBudget > 0 && builtInvested < totalBuildBudget) {
          const remainingBuild = totalBuildBudget - builtInvested;
          const minTranche = Math.min(15000000, remainingBuild);
          if (landDebt <= 0 && landCash >= minTranche) {
            const spend = Math.min(landCash, remainingBuild);
            landCash -= spend;
            builtInvested += spend;
            // Valor en mercado de la obra construida (conservador: 1.05x sobre costo directo)
            builtValue += spend * 1.05;
            if (buildStartMonth === null) buildStartMonth = m;
          }
        }

        // --- Paso mensual Camino B ---
        aptCurrentPrice *= (1 + rAptAppM);

        if (!aptOwned) {
          aptCash = aptCash * (1 + yieldMonthly) + inp.monthlySavings;
          const requiredDown = aptCurrentPrice * (inp.aptDownPct / 100);
          const requiredClosing = aptCurrentPrice * closingPctBuyer;
          if (aptCash >= requiredDown + requiredClosing) {
            aptOwned = true;
            aptBoughtMonth = m;
            aptClosingPaid = requiredClosing;
            aptValue = aptCurrentPrice;
            aptDebt = aptCurrentPrice - requiredDown;
            aptCash -= (requiredDown + requiredClosing);
            aptPayment = monthlyPayment(aptDebt, rAptM, mortgageMonths);
          }
        } else {
          aptValue *= (1 + rAptAppM);
          aptCash *= (1 + yieldMonthly);
          let availableB = inp.monthlySavings - aptAdminNow;
          if (aptDebt > 1) {
            const interest = aptDebt * rAptM;
            aptInterestPaid += interest;
            const principalPay = Math.min(aptDebt, Math.max(0, aptPayment - interest));
            aptDebt -= principalPay;
            availableB -= (interest + principalPay);
            if (aptDebt < 1) aptDebt = 0;
          }
          aptCash += availableB;
        }

        if (m % 12 === 0) {
          pushSnapshot(m / 12);
        }
      }

      return {
        inputs: inp,
        timeline,
        lotPayment,
        aptPayment,
        lotClosingCost,
        aptClosingPaid,
        landInterestPaid,
        aptInterestPaid,
        lotPaidOffMonth,
        buildStartMonth,
        aptBoughtMonth,
        totalBuildBudget,
        builtInvested
      };
    }

    computeAndRender() {
      const inp = this._readInputs();
      const res = this.simulate(inp);
      this.lastResult = res;
      this._renderKPIs(res);
      this._renderSVGChart(res);
      this._renderYearDetail(res, this.selectedYear);
      this._renderVerdict(res);
    }

    _renderKPIs(res) {
      const grid = document.getElementById('sim-kpis');
      if (!grid) return;
      const y5 = res.timeline[5];
      const y10 = res.timeline[10];
      const aptYearsTxt = res.aptBoughtMonth !== null
        ? (res.aptBoughtMonth / 12).toFixed(1).replace('.', ',') + ' años'
        : '> 10 años';
      const diff10 = y10.netWorthA - y10.netWorthB;

      grid.innerHTML = `
        <div class="sim-kpi-card highlight-emerald">
          <div class="kpi-label">Patrimonio Terreno · Año 10</div>
          <div class="kpi-value" style="color:var(--accent-emerald);">${formatCOP(y10.netWorthA)}</div>
          <div class="kpi-sub">Año 5: ${formatCOP(y5.netWorthA)}</div>
        </div>
        <div class="sim-kpi-card highlight-terracotta">
          <div class="kpi-label">Patrimonio Apto · Año 10</div>
          <div class="kpi-value" style="color:var(--accent-terracotta);">${formatCOP(y10.netWorthB)}</div>
          <div class="kpi-sub">Año 5: ${formatCOP(y5.netWorthB)}</div>
        </div>
        <div class="sim-kpi-card">
          <div class="kpi-label">Tiempo para ser propietario</div>
          <div class="kpi-value">Hoy vs. ${aptYearsTxt}</div>
          <div class="kpi-sub">${res.aptBoughtMonth !== null ? 'Cuota inicial completada en mes ' + res.aptBoughtMonth : 'La cuota inicial crece más rápido que el ahorro'}</div>
        </div>
        <div class="sim-kpi-card">
          <div class="kpi-label">Ventaja neta a 10 años</div>
          <div class="kpi-value" style="color:${diff10 >= 0 ? 'var(--accent-emerald)' : 'var(--accent-terracotta)'};">
            ${diff10 >= 0 ? '+' : ''}${formatCOP(diff10)}
          </div>
          <div class="kpi-sub">${diff10 >= 0 ? 'A favor del Camino A (Terreno)' : 'A favor del Camino B (Apto)'}</div>
        </div>
      `;
    }

    _renderSVGChart(res) {
      const wrap = document.getElementById('sim-chart-container');
      if (!wrap) return;

      const W = 740;
      const H = 310;
      const pad = { top: 28, right: 26, bottom: 38, left: 68 };
      const plotW = W - pad.left - pad.right;
      const plotH = H - pad.top - pad.bottom;

      const allVals = res.timeline.flatMap((d) => [d.netWorthA, d.netWorthB, 0]);
      const minVal = Math.min(0, Math.min(...allVals));
      const maxVal = Math.max(50e6, Math.max(...allVals) * 1.12);

      const xScale = (yr) => pad.left + (yr / 10) * plotW;
      const yScale = (val) => pad.top + plotH - ((val - minVal) / (maxVal - minVal)) * plotH;

      // Grid horizontal
      const ticks = 5;
      let gridSvg = '';
      for (let i = 0; i <= ticks; i++) {
        const val = minVal + ((maxVal - minVal) / ticks) * i;
        const y = yScale(val);
        gridSvg += `
          <line x1="${pad.left}" y1="${y.toFixed(1)}" x2="${W - pad.right}" y2="${y.toFixed(1)}"
            stroke="rgba(19,38,47,0.09)" stroke-dasharray="${i === 0 ? 'none' : '3 4'}" />
          <text x="${pad.left - 10}" y="${(y + 4).toFixed(1)}" text-anchor="end"
            font-size="11" fill="#6E8089" font-family="JetBrains Mono, monospace">${formatCOP(val)}</text>
        `;
      }

      // Eje X años
      let xAxisSvg = '';
      res.timeline.forEach((d) => {
        const x = xScale(d.year);
        xAxisSvg += `
          <text x="${x.toFixed(1)}" y="${H - 12}" text-anchor="middle"
            font-size="11" font-weight="${d.year === this.selectedYear ? '700' : '500'}"
            fill="${d.year === this.selectedYear ? '#13262F' : '#6E8089'}"
            font-family="JetBrains Mono, monospace">Año ${d.year}</text>
        `;
      });

      const pathA = res.timeline.map((d, i) => `${i === 0 ? 'M' : 'L'}${xScale(d.year).toFixed(1)},${yScale(d.netWorthA).toFixed(1)}`).join(' ');
      const pathB = res.timeline.map((d, i) => `${i === 0 ? 'M' : 'L'}${xScale(d.year).toFixed(1)},${yScale(d.netWorthB).toFixed(1)}`).join(' ');

      const areaA = `${pathA} L${xScale(10).toFixed(1)},${yScale(0).toFixed(1)} L${xScale(0).toFixed(1)},${yScale(0).toFixed(1)} Z`;

      // Hitos
      let milestonesSvg = '';
      if (res.buildStartMonth !== null && res.buildStartMonth <= 120) {
        const yr = res.buildStartMonth / 12;
        const mx = xScale(yr);
        milestonesSvg += `
          <line x1="${mx.toFixed(1)}" y1="${pad.top}" x2="${mx.toFixed(1)}" y2="${H - pad.bottom}"
            stroke="#1B7A5E" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.65" />
          <text x="${Math.min(W - 85, mx + 4).toFixed(1)}" y="${pad.top + 12}" font-size="10.5" font-weight="700"
            fill="#1B7A5E" font-family="Plus Jakarta Sans, sans-serif">Inicia obra (Año ${yr.toFixed(1)})</text>
        `;
      }
      if (res.aptBoughtMonth !== null && res.aptBoughtMonth <= 120) {
        const yr = res.aptBoughtMonth / 12;
        const mx = xScale(yr);
        milestonesSvg += `
          <line x1="${mx.toFixed(1)}" y1="${pad.top}" x2="${mx.toFixed(1)}" y2="${H - pad.bottom}"
            stroke="#C4552D" stroke-width="1.2" stroke-dasharray="4 3" opacity="0.65" />
          <text x="${Math.min(W - 95, mx + 4).toFixed(1)}" y="${pad.top + 26}" font-size="10.5" font-weight="700"
            fill="#C4552D" font-family="Plus Jakarta Sans, sans-serif">Compra apto (Año ${yr.toFixed(1)})</text>
        `;
      }

      // Puntos interactivos
      let pointsSvg = '';
      res.timeline.forEach((d) => {
        const x = xScale(d.year);
        const yA = yScale(d.netWorthA);
        const yB = yScale(d.netWorthB);
        const sel = d.year === this.selectedYear;
        pointsSvg += `
          <g class="sim-year-col" data-year="${d.year}" style="cursor:pointer;">
            <rect x="${(x - plotW / 22).toFixed(1)}" y="${pad.top}" width="${(plotW / 11).toFixed(1)}" height="${plotH}" fill="transparent" />
            ${sel ? `<line x1="${x.toFixed(1)}" y1="${pad.top}" x2="${x.toFixed(1)}" y2="${H - pad.bottom}" stroke="#13262F" stroke-width="1" opacity="0.22" />` : ''}
            <circle cx="${x.toFixed(1)}" cy="${yA.toFixed(1)}" r="${sel ? 6 : 4}" fill="#1B7A5E" stroke="#FFFDF9" stroke-width="2" />
            <circle cx="${x.toFixed(1)}" cy="${yB.toFixed(1)}" r="${sel ? 6 : 4}" fill="#C4552D" stroke="#FFFDF9" stroke-width="2" />
          </g>
        `;
      });

      wrap.innerHTML = `
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;" role="img" aria-label="Comparación de patrimonio neto a 10 años">
          <defs>
            <linearGradient id="gradEmerald" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#1B7A5E" stop-opacity="0.18"/>
              <stop offset="100%" stop-color="#1B7A5E" stop-opacity="0.01"/>
            </linearGradient>
          </defs>
          ${gridSvg}
          ${xAxisSvg}
          ${milestonesSvg}
          <path d="${areaA}" fill="url(#gradEmerald)" />
          <path d="${pathA}" fill="none" stroke="#1B7A5E" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
          <path d="${pathB}" fill="none" stroke="#C4552D" stroke-width="2.6" stroke-dasharray="6 3" stroke-linecap="round" stroke-linejoin="round" />
          ${pointsSvg}
        </svg>
      `;

      wrap.querySelectorAll('.sim-year-col').forEach((col) => {
        const activate = () => {
          const yr = parseInt(col.getAttribute('data-year'), 10);
          if (!isNaN(yr) && yr !== this.selectedYear) {
            this.selectedYear = yr;
            this._renderSVGChart(res);
            this._renderYearDetail(res, yr);
          }
        };
        col.addEventListener('mouseenter', activate);
        col.addEventListener('click', activate);
      });
    }

    _renderYearDetail(res, year) {
      const box = document.getElementById('sim-year-detail');
      if (!box) return;
      const snap = res.timeline[year] || res.timeline[10];
      box.innerHTML = `
        <div>
          <div class="kpi-label">Corte seleccionado</div>
          <div class="mono" style="font-weight:700;font-size:14px;">Año ${snap.year}</div>
          <div style="font-size:11.5px;color:var(--ink-muted);">Diferencia: <strong class="mono">${formatCOP(snap.netWorthA - snap.netWorthB)}</strong></div>
        </div>
        <div>
          <div class="kpi-label" style="color:var(--accent-emerald);">Camino A · Terreno + Obra</div>
          <div class="mono" style="font-weight:700;">${formatFullCOP(snap.netWorthA)}</div>
          <div style="font-size:11.5px;color:var(--ink-secondary);">
            Tierra: ${formatCOP(snap.landValue)} · Obra: ${formatCOP(snap.builtValue)} · Deuda: ${formatCOP(snap.landDebt)}
          </div>
        </div>
        <div>
          <div class="kpi-label" style="color:var(--accent-terracotta);">Camino B · Ahorro + Apto</div>
          <div class="mono" style="font-weight:700;">${formatFullCOP(snap.netWorthB)}</div>
          <div style="font-size:11.5px;color:var(--ink-secondary);">
            ${snap.aptOwned
              ? `Apto: ${formatCOP(snap.aptValue)} · Hipoteca: ${formatCOP(snap.aptDebt)}`
              : `Aún ahorrando · Caja: ${formatCOP(snap.aptCash)} (meta cuota: ${formatCOP(snap.aptTargetPrice * (res.inputs.aptDownPct / 100))})`}
          </div>
        </div>
      `;
    }

    _renderVerdict(res) {
      const box = document.getElementById('sim-verdict');
      if (!box) return;
      const y10 = res.timeline[10];
      const favorLand = y10.netWorthA >= y10.netWorthB;
      box.className = 'verdict-box' + (favorLand ? '' : ' favor-apto');

      const lotQuotaTxt = res.lotPayment > 0 ? `${formatFullCOP(res.lotPayment)}/mes` : 'Sin deuda (contado)';
      const aptQuotaTxt = res.aptPayment > 0 ? `${formatFullCOP(res.aptPayment)}/mes` : 'No alcanza cuota inicial en 10 años';

      const headline = favorLand
        ? `Comprar el terreno hoy supera al camino del apartamento por ${formatCOP(y10.netWorthA - y10.netWorthB)} al año 10.`
        : `En este escenario el apartamento termina ${formatCOP(y10.netWorthB - y10.netWorthA)} arriba al año 10, pero exige esperar más para ser dueño.`;

      box.innerHTML = `
        <div class="page-eyebrow" style="color:${favorLand ? 'var(--accent-emerald)' : 'var(--accent-terracotta)'};">Veredicto transparente</div>
        <h3 style="font-size:1.15rem;margin-bottom:8px;">${headline}</h3>
        <p style="font-size:13px;color:var(--ink-secondary);margin:0 0 12px;">
          Con el <strong>Camino A</strong> adquieres tierra propia desde el mes 0 (cuota del lote: <span class="mono">${lotQuotaTxt}</span>, intereses totales estimados: <span class="mono">${formatCOP(res.landInterestPaid)}</span>) y la valorización del Atlántico trabaja a tu favor mientras construyes por etapas.
          Con el <strong>Camino B</strong> ${res.aptBoughtMonth !== null
            ? `necesitas <strong>${(res.aptBoughtMonth / 12).toFixed(1).replace('.', ',')} años</strong> solo para reunir la cuota inicial (que además sube cada año con el precio del inmueble) y luego asumes una hipoteca estimada de <span class="mono">${aptQuotaTxt}</span> más administración mensual.`
            : `tu ahorro mensual no logra alcanzar la cuota inicial en 10 años porque el apartamento se encarece al mismo tiempo que ahorras.`}
        </p>
        <div class="section-label">Costos reales y riesgos que no puedes ignorar en un terreno</div>
        <div class="hidden-costs-grid">
          <div class="hidden-cost-item">
            <strong>Escrituración y registro (~3%):</strong><br>
            Reserva aprox. <span class="mono">${formatCOP(res.lotClosingCost)}</span> para notaría, registro ORIP y boleta fiscal al comprar el lote.
          </div>
          <div class="hidden-cost-item">
            <strong>Acometidas y cerramiento:</strong><br>
            Conexión de agua (Triple A/acueducto), energía (Air-e), cerca perimetral y mantenimiento del lote (limpieza de maleza).
          </div>
          <div class="hidden-cost-item">
            <strong>Liquidez y tiempo de obra:</strong><br>
            Un lote tarda más en venderse que un apartamento en Barranquilla y construir por etapas requiere supervisión técnica y licencia de construcción.
          </div>
        </div>
      `;
    }
  }

  global.LandVsAptSimulator = LandVsAptSimulator;
})(window);
