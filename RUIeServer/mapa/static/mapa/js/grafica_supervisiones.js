(function () {
  const DEFAULT_API_URL = '/mapa/api/grafica-datos';
  const YEAR_COLORS = [
    '#13322B',
    '#611232',
    '#1e3a8a',
    '#0f766e',
    '#334155',
    '#92400e',
    '#4c1d95'
  ];
  const COLOR_AVANCE = '#facc15';
  const COLOR_PENDIENTE = '#3b82f6';
  const COLOR_HEADER_BG = '#374151';

  const MESES = [
    'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
    'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'
  ];

  let lastData = null;
  let lastSubtitle = '';
  let isFallbackFullscreen = false;

  function pad2(n) {
    return String(n).padStart(2, '0');
  }

  function formatIsoDateEs(isoDate) {
    if (!isoDate || typeof isoDate !== 'string') return '-';
    const parts = isoDate.split('T')[0].split('-');
    if (parts.length !== 3) return isoDate;
    const year = parseInt(parts[0], 10);
    const month = parseInt(parts[1], 10) - 1;
    const day = parseInt(parts[2], 10);
    if (isNaN(year) || isNaN(month) || isNaN(day) || month < 0 || month > 11) {
      return isoDate;
    }
    return `${pad2(day)} de ${MESES[month]} de ${year}`;
  }

  function buildSubtitle(primeraVisita) {
    const now = new Date();
    const inicio = formatIsoDateEs(primeraVisita);
    const fin = `${pad2(now.getDate())} de ${MESES[now.getMonth()]} de ${now.getFullYear()} a las ${pad2(now.getHours())}:${pad2(now.getMinutes())} hrs`;
    return `${inicio} al ${fin}`;
  }

  function escapeXml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&apos;');
  }

  function hexToRgb(hex) {
    const clean = hex.replace('#', '');
    const num = parseInt(clean, 16);
    return [(num >> 16) & 255, (num >> 8) & 255, num & 255];
  }

  function computeNiceScale(maxVal) {
    const safeMax = Math.max(1, Number(maxVal) || 0);
    const desiredTicks = 5;
    const roughStep = safeMax / desiredTicks;
    const mag = Math.pow(10, Math.floor(Math.log10(roughStep)));
    const norm = roughStep / mag;
    let niceNorm;
    if (norm <= 1) niceNorm = 1;
    else if (norm <= 2) niceNorm = 2;
    else if (norm <= 2.5) niceNorm = 2.5;
    else if (norm <= 5) niceNorm = 5;
    else niceNorm = 10;

    const step = Math.max(1, Math.ceil(niceNorm * mag));
    const maxTick = Math.ceil(safeMax / step) * step;
    const ticks = [];
    for (let v = 0; v <= maxTick; v += step) {
      ticks.push(v);
    }
    return { maxTick, step, ticks };
  }

  function sortAreas(areas) {
    return [...(areas || [])].sort((a, b) => {
      const pctDiff = (Number(b.porcentaje) || 0) - (Number(a.porcentaje) || 0);
      if (pctDiff !== 0) return pctDiff;
      const acDiff = (Number(b.acuerdos) || 0) - (Number(a.acuerdos) || 0);
      if (acDiff !== 0) return acDiff;
      return String(a.area || '').localeCompare(String(b.area || ''), 'es', { sensitivity: 'base' });
    });
  }

  function renderYearCards(resumenAnios) {
    const container = document.getElementById('supGraficaYearCards');
    if (!container) return;
    container.innerHTML = '';

    (resumenAnios || []).forEach((item, idx) => {
      const bg = YEAR_COLORS[idx % YEAR_COLORS.length];
      const card = document.createElement('div');
      card.className = 'rounded-xl px-4 py-2.5 text-white shadow-sm flex flex-col justify-center min-w-[140px] text-xs leading-snug';
      card.style.backgroundColor = bg;
      card.innerHTML = `
        <div class="font-extrabold">Año: ${escapeXml(item.year)}</div>
        <div class="font-semibold">Visitas: ${escapeXml(item.visitas)}</div>
        <div class="font-semibold">Acuerdos: ${escapeXml(item.acuerdos)}</div>
        <div class="font-extrabold">Avance: ${escapeXml(item.avance)}%</div>
      `;
      container.appendChild(card);
    });
  }

  function renderSvgChart(areas) {
    const wrapper = document.getElementById('supGraficaSvgWrapper');
    if (!wrapper) return;

    const sorted = sortAreas(areas);
    if (sorted.length === 0) {
      wrapper.innerHTML = '<div class="py-10 text-center text-sm text-gray-500 font-semibold">Sin datos de áreas para graficar.</div>';
      return;
    }

    const labelColWidth = 118;
    const rightPad = 24;
    const topPad = 32;
    const chartHeight = 270;
    const minColWidth = 30;
    const colWidth = Math.max(minColWidth, Math.floor((1120 - labelColWidth - rightPad) / sorted.length));
    const plotWidth = colWidth * sorted.length;
    const totalWidth = labelColWidth + plotWidth + rightPad;

    const areaHeaderHeight = 135;
    const dataRowHeight = 24;
    const tableRows = [
      { label: '% de Avance', getter: (d) => `${Math.round(Number(d.porcentaje) || 0)}%` },
      { label: '# Pendientes', getter: (d) => String(d.pendientes ?? 0) },
      { label: '# Atendidos', getter: (d) => String(d.atendidos ?? 0) },
      { label: '# Acuerdos', getter: (d) => String(d.acuerdos ?? 0) },
      { label: '# de Visitas', getter: (d) => String(d.visitas ?? 0) }
    ];
    const tableHeight = areaHeaderHeight + tableRows.length * dataRowHeight;
    const totalHeight = topPad + chartHeight + tableHeight + 12;

    const maxAcuerdos = Math.max(...sorted.map((d) => Number(d.acuerdos) || 0), 1);
    const { maxTick, ticks } = computeNiceScale(maxAcuerdos);

    const chartBottomY = topPad + chartHeight;
    const barPad = Math.max(4, Math.floor(colWidth * 0.18));
    const barWidth = Math.max(10, colWidth - barPad * 2);

    const svgParts = [];
    svgParts.push(
      `<svg id="supGraficaSvg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${totalWidth} ${totalHeight}" width="100%" preserveAspectRatio="xMidYMid meet" style="display:block; background:#ffffff; font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;">`
    );

    // Fondo blanco explícito (útil para exportación a PNG/PDF)
    svgParts.push(`<rect x="0" y="0" width="${totalWidth}" height="${totalHeight}" fill="#ffffff" />`);

    // Etiqueta del Eje Y
    const yAxisLabelX = 16;
    const yAxisLabelY = topPad + chartHeight / 2;
    svgParts.push(
      `<text x="${yAxisLabelX}" y="${yAxisLabelY}" transform="rotate(-90 ${yAxisLabelX} ${yAxisLabelY})" text-anchor="middle" font-size="11" font-weight="700" fill="#374151">Número de Acuerdos</text>`
    );

    // Líneas guía horizontales y ticks del Eje Y
    ticks.forEach((t) => {
      const y = chartBottomY - (t / maxTick) * chartHeight;
      svgParts.push(
        `<line x1="${labelColWidth}" y1="${y.toFixed(2)}" x2="${labelColWidth + plotWidth}" y2="${y.toFixed(2)}" stroke="${t === 0 ? '#9ca3af' : '#e5e7eb'}" stroke-width="${t === 0 ? '1.2' : '1'}" />`
      );
      svgParts.push(
        `<text x="${labelColWidth - 8}" y="${(y + 4).toFixed(2)}" text-anchor="end" font-size="10" font-weight="600" fill="#4b5563">${t}</text>`
      );
    });

    // Línea vertical del Eje Y
    svgParts.push(
      `<line x1="${labelColWidth}" y1="${topPad}" x2="${labelColWidth}" y2="${chartBottomY}" stroke="#9ca3af" stroke-width="1.2" />`
    );

    // Barras bicolores
    sorted.forEach((d, idx) => {
      const colX = labelColWidth + idx * colWidth;
      const barX = colX + barPad;
      const acuerdos = Number(d.acuerdos) || 0;
      const pctExact = Math.max(0, Math.min(100, Number(d.porcentaje_exacto ?? d.porcentaje) || 0));
      const pctRound = Math.round(Number(d.porcentaje) || 0);

      const totalBarH = (acuerdos / maxTick) * chartHeight;
      const yellowH = totalBarH * (pctExact / 100);
      const blueH = Math.max(0, totalBarH - yellowH);

      const barTopY = chartBottomY - totalBarH;
      const yellowY = chartBottomY - yellowH;

      svgParts.push(
        `<g class="sup-bar-group" data-idx="${idx}" style="cursor:pointer;">`
      );
      // Zona interactiva completa de la columna en el área de gráfica
      svgParts.push(
        `<rect x="${colX}" y="${topPad}" width="${colWidth}" height="${chartHeight}" fill="transparent" />`
      );

      if (blueH > 0) {
        svgParts.push(
          `<rect x="${barX}" y="${barTopY.toFixed(2)}" width="${barWidth}" height="${blueH.toFixed(2)}" fill="${COLOR_PENDIENTE}" />`
        );
      }
      if (yellowH > 0) {
        svgParts.push(
          `<rect x="${barX}" y="${yellowY.toFixed(2)}" width="${barWidth}" height="${yellowH.toFixed(2)}" fill="${COLOR_AVANCE}" />`
        );
      }

      // Porcentaje redondeado encima de la barra
      svgParts.push(
        `<text x="${(colX + colWidth / 2).toFixed(2)}" y="${Math.max(14, barTopY - 5).toFixed(2)}" text-anchor="middle" font-size="9.5" font-weight="800" fill="#111827">${pctRound}%</text>`
      );
      svgParts.push(`</g>`);
    });

    // Tabla alineada debajo del Eje X
    const tableTopY = chartBottomY;

    // Fila de encabezado de Áreas (fondo #374151, texto blanco vertical -90°)
    svgParts.push(
      `<rect x="0" y="${tableTopY}" width="${labelColWidth + plotWidth}" height="${areaHeaderHeight}" fill="${COLOR_HEADER_BG}" />`
    );
    svgParts.push(
      `<rect x="0" y="${tableTopY}" width="${labelColWidth}" height="${areaHeaderHeight}" fill="${COLOR_HEADER_BG}" stroke="#4b5563" stroke-width="0.8" />`
    );
    svgParts.push(
      `<text x="${labelColWidth / 2}" y="${tableTopY + areaHeaderHeight / 2 + 4}" text-anchor="middle" font-size="11" font-weight="700" fill="#ffffff">Área</text>`
    );

    sorted.forEach((d, idx) => {
      const colX = labelColWidth + idx * colWidth;
      const cx = colX + colWidth / 2;
      const cy = tableTopY + areaHeaderHeight - 8;
      svgParts.push(
        `<rect x="${colX}" y="${tableTopY}" width="${colWidth}" height="${areaHeaderHeight}" fill="none" stroke="#4b5563" stroke-width="0.8" />`
      );
      svgParts.push(
        `<text x="${cx.toFixed(2)}" y="${cy.toFixed(2)}" transform="rotate(-90 ${cx.toFixed(2)} ${cy.toFixed(2)})" text-anchor="start" dominant-baseline="central" font-size="10" font-weight="600" fill="#ffffff">${escapeXml(d.area)}</text>`
      );
    });

    // 5 filas de datos
    tableRows.forEach((row, rIdx) => {
      const rowY = tableTopY + areaHeaderHeight + rIdx * dataRowHeight;
      const rowBg = rIdx % 2 === 0 ? '#f9fafb' : '#ffffff';

      // Celda de etiqueta izquierda
      svgParts.push(
        `<rect x="0" y="${rowY}" width="${labelColWidth}" height="${dataRowHeight}" fill="${rowBg}" stroke="#d1d5db" stroke-width="0.8" />`
      );
      svgParts.push(
        `<text x="8" y="${rowY + dataRowHeight / 2 + 3.5}" text-anchor="start" font-size="10" font-weight="700" fill="#1f2937">${escapeXml(row.label)}</text>`
      );

      // Celdas por columna
      sorted.forEach((d, cIdx) => {
        const colX = labelColWidth + cIdx * colWidth;
        svgParts.push(
          `<rect x="${colX}" y="${rowY}" width="${colWidth}" height="${dataRowHeight}" fill="${rowBg}" stroke="#d1d5db" stroke-width="0.8" />`
        );
        svgParts.push(
          `<text x="${(colX + colWidth / 2).toFixed(2)}" y="${rowY + dataRowHeight / 2 + 3.5}" text-anchor="middle" font-size="9.5" font-weight="${rIdx === 0 ? '700' : '600'}" fill="#111827">${escapeXml(row.getter(d))}</text>`
        );
      });
    });

    svgParts.push('</svg>');
    wrapper.innerHTML = svgParts.join('');

    // Enlazar eventos del tooltip interactivo
    const section = document.getElementById('supervisionGraficaSection');
    const tooltip = document.getElementById('supGraficaTooltip');
    if (!section || !tooltip) return;

    const groups = wrapper.querySelectorAll('.sup-bar-group');
    groups.forEach((g) => {
      const idx = parseInt(g.getAttribute('data-idx'), 10);
      const item = sorted[idx];
      if (!item) return;

      g.addEventListener('mouseenter', (e) => {
        tooltip.innerHTML = [
          `<div># de Pendientes: <strong>${escapeXml(item.pendientes)}</strong></div>`,
          `<div># de atendidos: <strong>${escapeXml(item.atendidos)}</strong></div>`,
          `<div># Acuerdos: <strong>${escapeXml(item.acuerdos)}</strong></div>`,
          `<div># de Visitas: <strong>${escapeXml(item.visitas)}</strong></div>`
        ].join('');
        tooltip.classList.remove('hidden');
        positionTooltip(e, section, tooltip);
      });

      g.addEventListener('mousemove', (e) => {
        positionTooltip(e, section, tooltip);
      });

      g.addEventListener('mouseleave', () => {
        tooltip.classList.add('hidden');
      });
    });
  }

  function positionTooltip(event, container, tooltip) {
    const rect = container.getBoundingClientRect();
    const tipRect = tooltip.getBoundingClientRect();
    let left = event.clientX - rect.left + 14;
    let top = event.clientY - rect.top - tipRect.height - 10;

    if (left + tipRect.width > rect.width - 10) {
      left = event.clientX - rect.left - tipRect.width - 14;
    }
    if (left < 8) left = 8;
    if (top < 8) {
      top = event.clientY - rect.top + 16;
    }
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  }

  function updateFullscreenUI(isFull) {
    const btnText = document.getElementById('supGraficaFsText');
    const section = document.getElementById('supervisionGraficaSection');
    const svg = document.getElementById('supGraficaSvg');

    if (btnText) {
      btnText.textContent = isFull ? 'Salir de pantalla completa' : 'Pantalla completa';
    }
    if (section) {
      if (isFull) {
        section.classList.add('sup-grafica-is-fullscreen');
      } else {
        section.classList.remove('sup-grafica-is-fullscreen');
      }
    }
    if (svg) {
      svg.style.maxHeight = isFull ? 'calc(100vh - 210px)' : '';
    }
  }

  window.toggleSupervisionGraficaFullscreen = function () {
    const section = document.getElementById('supervisionGraficaSection');
    if (!section) return;

    const fsElem = document.fullscreenElement || document.webkitFullscreenElement;
    if (fsElem === section) {
      if (document.exitFullscreen) document.exitFullscreen();
      else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
      return;
    }

    if (isFallbackFullscreen) {
      isFallbackFullscreen = false;
      section.classList.remove('fixed', 'inset-0', 'z-[20000]', 'rounded-none', 'h-screen', 'w-screen');
      updateFullscreenUI(false);
      return;
    }

    if (section.requestFullscreen) {
      section.requestFullscreen().catch(() => {
        enableFallbackFullscreen(section);
      });
    } else if (section.webkitRequestFullscreen) {
      section.webkitRequestFullscreen();
    } else {
      enableFallbackFullscreen(section);
    }
  };

  function enableFallbackFullscreen(section) {
    isFallbackFullscreen = true;
    section.classList.add('fixed', 'inset-0', 'z-[20000]', 'rounded-none', 'h-screen', 'w-screen');
    updateFullscreenUI(true);
  }

  document.addEventListener('fullscreenchange', () => {
    const section = document.getElementById('supervisionGraficaSection');
    updateFullscreenUI(document.fullscreenElement === section);
  });
  document.addEventListener('webkitfullscreenchange', () => {
    const section = document.getElementById('supervisionGraficaSection');
    updateFullscreenUI(document.webkitFullscreenElement === section);
  });

  function svgToPngDataUrl(svgEl, scale) {
    return new Promise((resolve, reject) => {
      const vb = svgEl.viewBox.baseVal;
      const width = vb && vb.width ? vb.width : svgEl.getBoundingClientRect().width || 1100;
      const height = vb && vb.height ? vb.height : svgEl.getBoundingClientRect().height || 550;

      const clone = svgEl.cloneNode(true);
      clone.setAttribute('width', width);
      clone.setAttribute('height', height);

      const serializer = new XMLSerializer();
      const svgString = serializer.serializeToString(clone);
      const blob = new Blob([svgString], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(blob);

      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        canvas.width = Math.round(width * scale);
        canvas.height = Math.round(height * scale);
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.scale(scale, scale);
        ctx.drawImage(img, 0, 0, width, height);
        URL.revokeObjectURL(url);
        resolve({ dataUrl: canvas.toDataURL('image/png'), width, height });
      };
      img.onerror = (err) => {
        URL.revokeObjectURL(url);
        reject(err);
      };
      img.src = url;
    });
  }

  window.downloadSupervisionGraficaPdf = async function () {
    if (!lastData) return;
    if (!window.jspdf || !window.jspdf.jsPDF) {
      alert('No se encontró la librería local jsPDF.');
      return;
    }
    const svgEl = document.getElementById('supGraficaSvg');
    if (!svgEl) return;

    const btn = document.getElementById('supGraficaPdfBtn');
    const prevText = btn ? btn.innerText : '';
    if (btn) {
      btn.disabled = true;
      btn.innerText = 'Generando PDF...';
    }

    try {
      const { jsPDF } = window.jspdf;
      const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'letter' });
      const pageW = doc.internal.pageSize.getWidth();   // 279.4 mm
      const pageH = doc.internal.pageSize.getHeight();  // 215.9 mm
      const margin = 10;

      // 1. Título en dos líneas (salto antes de "Supervisión")
      doc.setTextColor(17, 24, 39);
      doc.setFont('helvetica', 'bold');
      doc.setFontSize(13);
      doc.text('Seguimiento a Instrucciones derivadas de las Visitas de', margin, 14);
      doc.text('Supervisión a las Oficinas de Representación', margin, 20);

      // Subtítulo con rango de fechas
      doc.setFont('helvetica', 'normal');
      doc.setFontSize(8.5);
      doc.setTextColor(75, 85, 99);
      doc.text(lastSubtitle, margin, 25.5);

      // Leyenda de colores a la derecha
      const legendX = pageW - margin - 52;
      doc.setFillColor(...hexToRgb(COLOR_AVANCE));
      doc.rect(legendX, 11, 4, 4, 'F');
      doc.setFont('helvetica', 'bold');
      doc.setFontSize(8.5);
      doc.setTextColor(31, 41, 55);
      doc.text('% Avance (Atendidos)', legendX + 6, 14.2);

      doc.setFillColor(...hexToRgb(COLOR_PENDIENTE));
      doc.rect(legendX, 17.5, 4, 4, 'F');
      doc.text('% Pendiente', legendX + 6, 20.7);

      // 2. Cuadros de resumen por año
      const resumen = lastData.resumen_anios || [];
      let cursorY = 30;
      if (resumen.length > 0) {
        const gap = 3;
        const maxCardW = 42;
        const availW = pageW - margin * 2;
        const cardW = Math.min(maxCardW, (availW - gap * (resumen.length - 1)) / resumen.length);
        const totalCardsW = cardW * resumen.length + gap * (resumen.length - 1);
        const startX = (pageW - totalCardsW) / 2;
        const cardH = 19;

        resumen.forEach((item, idx) => {
          const x = startX + idx * (cardW + gap);
          const rgb = hexToRgb(YEAR_COLORS[idx % YEAR_COLORS.length]);
          doc.setFillColor(rgb[0], rgb[1], rgb[2]);
          doc.roundedRect(x, cursorY, cardW, cardH, 2, 2, 'F');

          doc.setTextColor(255, 255, 255);
          doc.setFont('helvetica', 'bold');
          doc.setFontSize(8);
          doc.text(`Año: ${item.year}`, x + 2.5, cursorY + 4.5);
          doc.setFont('helvetica', 'normal');
          doc.text(`Visitas: ${item.visitas}`, x + 2.5, cursorY + 8.8);
          doc.text(`Acuerdos: ${item.acuerdos}`, x + 2.5, cursorY + 13.1);
          doc.setFont('helvetica', 'bold');
          doc.text(`Avance: ${item.avance}%`, x + 2.5, cursorY + 17.4);
        });
        cursorY += cardH + 4;
      }

      // 3. SVG convertido a PNG (scale = 2.5) centrado en el espacio restante
      const { dataUrl, width, height } = await svgToPngDataUrl(svgEl, 2.5);
      const availW = pageW - margin * 2;
      const availH = pageH - cursorY - margin;
      const ratio = Math.min(availW / width, availH / height);
      const imgW = width * ratio;
      const imgH = height * ratio;
      const imgX = margin + (availW - imgW) / 2;
      const imgY = cursorY + (availH - imgH) / 2;

      doc.addImage(dataUrl, 'PNG', imgX, imgY, imgW, imgH);
      doc.save('Seguimiento_Visitas_Supervision.pdf');
    } catch (err) {
      console.error('Error al generar PDF:', err);
      alert('No se pudo generar el PDF de la gráfica.');
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerText = prevText || 'Descargar PDF';
      }
    }
  };

  window.loadSupervisionGrafica = async function () {
    const section = document.getElementById('supervisionGraficaSection');
    const loadingEl = document.getElementById('supGraficaLoading');
    const errorEl = document.getElementById('supGraficaError');
    const contentEl = document.getElementById('supGraficaContent');
    const subtitleEl = document.getElementById('supGraficaSubtitle');

    if (!section) return;
    section.classList.remove('hidden');

    if (loadingEl) loadingEl.classList.remove('hidden');
    if (errorEl) errorEl.classList.add('hidden');
    if (contentEl) contentEl.classList.add('hidden');

    try {
      const apiUrl = (section && section.dataset && section.dataset.apiUrl) ? section.dataset.apiUrl : DEFAULT_API_URL;
      const response = await fetch(apiUrl);
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const data = await response.json();
      lastData = data;
      lastSubtitle = buildSubtitle(data.primera_visita);

      if (subtitleEl) subtitleEl.textContent = lastSubtitle;
      renderYearCards(data.resumen_anios);
      renderSvgChart(data.areas);

      if (loadingEl) loadingEl.classList.add('hidden');
      if (contentEl) contentEl.classList.remove('hidden');
    } catch (err) {
      console.error('Error cargando gráfica de supervisiones:', err);
      if (loadingEl) loadingEl.classList.add('hidden');
      if (errorEl) {
        errorEl.textContent = `No se pudieron cargar los datos de la gráfica (${err.message}).`;
        errorEl.classList.remove('hidden');
      }
    }
  };

  window.hideSupervisionGrafica = function () {
    const section = document.getElementById('supervisionGraficaSection');
    if (section) section.classList.add('hidden');
  };
})();
