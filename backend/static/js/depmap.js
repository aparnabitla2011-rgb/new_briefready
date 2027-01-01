/* Advanced Interactive Dependency Map for Module 7
   Supports drag-to-reposition nodes, zoom/reset, critical-path highlight,
   blockers-only filter, ripple-chain tracing, and hover tooltips. */

const DepMap = {
  positions: {},
  scale: 1,
  onlyBlockers: false,
  showCritical: false,

  render(container, findings, edges, selectedId, onSelect) {
    const stageOrder = ["Quotation", "Design", "Development", "Launch"];
    const colW = 248;
    const nodeW = 200;
    const nodeH = 66;
    const padX = 28;
    const padY = 58;
    const gapY = 24;

    const visibleFindings = DepMap.onlyBlockers
      ? findings.filter((f) => f.priority === "Blocker" || f.classification === "Missing" || f.classification === "Unclear")
      : findings;
    const visIds = new Set(visibleFindings.map((f) => f.id));

    const grouped = {};
    stageOrder.forEach((s) => (grouped[s] = []));
    visibleFindings.forEach((f) => {
      const s = stageOrder.includes(f.stage) ? f.stage : "Quotation";
      grouped[s].push(f);
    });

    const maxRows = Math.max(1, ...stageOrder.map((s) => grouped[s].length));
    const vbW = padX * 2 + stageOrder.length * colW;
    const vbH = Math.max(420, padY + maxRows * (nodeH + gapY) + 40);

    // Initialize positions if missing
    stageOrder.forEach((s, ci) => {
      grouped[s].forEach((f, ri) => {
        if (!DepMap.positions[f.id]) {
          DepMap.positions[f.id] = {
            x: padX + ci * colW,
            y: padY + ri * (nodeH + gapY),
          };
        }
      });
    });

    const fMap = Object.fromEntries(findings.map((f) => [f.id, f]));
    const activeEdges = edges.filter((e) => visIds.has(e.source_finding_id) && visIds.has(e.target_finding_id));

    // Trace full ripple chain (upstream + downstream) from selected node
    const rippleNodes = new Set();
    const rippleEdges = new Set();
    if (selectedId && visIds.has(selectedId)) {
      rippleNodes.add(selectedId);
      // Downstream BFS
      const qDown = [selectedId];
      while (qDown.length) {
        const cur = qDown.shift();
        activeEdges.forEach((e) => {
          if (e.source_finding_id === cur) {
            rippleEdges.add(e.id);
            if (!rippleNodes.has(e.target_finding_id)) {
              rippleNodes.add(e.target_finding_id);
              qDown.push(e.target_finding_id);
            }
          }
        });
      }
      // Upstream BFS
      const qUp = [selectedId];
      while (qUp.length) {
        const cur = qUp.shift();
        activeEdges.forEach((e) => {
          if (e.target_finding_id === cur) {
            rippleEdges.add(e.id);
            if (!rippleNodes.has(e.source_finding_id)) {
              rippleNodes.add(e.source_finding_id);
              qUp.push(e.source_finding_id);
            }
          }
        });
      }
    }

    // Critical path: edges originating from unresolved Blocker nodes
    const criticalEdgeIds = new Set(
      activeEdges
        .filter((e) => {
          const sf = fMap[e.source_finding_id];
          return sf && sf.priority === "Blocker" && (sf.classification === "Missing" || sf.classification === "Unclear");
        })
        .map((e) => e.id)
    );

    const colors = {
      Confirmed: { fill: "#edf5f0", stroke: "#1b5e3a", text: "#1b5e3a" },
      Unclear: { fill: "#fbf5e8", stroke: "#b47816", text: "#8a5a10" },
      Missing: { fill: "#faeeec", stroke: "#9b2c2c", text: "#9b2c2c" },
      Inferred: { fill: "#f2f1f7", stroke: "#5a4f8a", text: "#4c4373" },
    };

    const swimlanes = stageOrder
      .map((s, ci) => {
        const lx = padX + ci * colW - 8;
        const cx = padX + ci * colW + nodeW / 2;
        return `
          <rect x="${lx}" y="8" width="${nodeW + 16}" height="${vbH - 16}" rx="10" fill="${ci % 2 === 0 ? "#f5f3ee" : "#faf9f6"}" stroke="#e5e2dc" stroke-dasharray="4 4" />
          <text x="${cx}" y="30" text-anchor="middle" font-size="11" font-weight="700" fill="#57534e" letter-spacing="0.06em">${UI.esc(s.toUpperCase())}</text>
        `;
      })
      .join("");

    const arrowSvg = activeEdges
      .map((e) => {
        const s = DepMap.positions[e.source_finding_id];
        const t = DepMap.positions[e.target_finding_id];
        if (!s || !t) return "";
        const isRipple = rippleEdges.has(e.id);
        const isCrit = DepMap.showCritical && criticalEdgeIds.has(e.id);

        let x1 = s.x + nodeW, y1 = s.y + nodeH / 2, x2 = t.x, y2 = t.y + nodeH / 2;
        if (Math.abs(s.x - t.x) < 20) {
          x1 = s.x + nodeW / 2; y1 = s.y + nodeH;
          x2 = t.x + nodeW / 2; y2 = t.y;
          if (s.y > t.y) { y1 = s.y; y2 = t.y + nodeH; }
        } else if (s.x > t.x) {
          x1 = s.x; x2 = t.x + nodeW;
        }
        const cx = (x1 + x2) / 2;
        const stroke = isCrit ? "#9b2c2c" : (isRipple ? "#134e4a" : "#a8a29e");
        const sw = (isCrit || isRipple) ? 2.4 : 1.3;
        const marker = isCrit ? "arrowCrit" : (isRipple ? "arrowHot" : "arrow");
        const op = selectedId ? (isRipple ? 1 : 0.18) : (DepMap.showCritical ? (isCrit ? 1 : 0.22) : 0.78);
        return `<path data-edge-id="${e.id}" d="M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}" fill="none" stroke="${stroke}" stroke-width="${sw}" opacity="${op}" marker-end="url(#${marker})" />`;
      })
      .join("");

    const nodesSvg = visibleFindings
      .map((f) => {
        const pos = DepMap.positions[f.id];
        const c = colors[f.classification] || colors.Unclear;
        const isSel = selectedId === f.id;
        const inRipple = rippleNodes.has(f.id);
        const op = selectedId ? (inRipple ? 1 : 0.3) : 1;
        const shortTitle = f.title.length > 26 ? f.title.slice(0, 25) + "…" : f.title;
        return `
          <g class="dep-node" data-node-id="${f.id}" transform="translate(${pos.x}, ${pos.y})" opacity="${op}">
            <rect width="${nodeW}" height="${nodeH}" rx="8"
              fill="${isSel ? "#f0f5f4" : c.fill}"
              stroke="${isSel ? "#134e4a" : c.stroke}"
              stroke-width="${isSel ? 2.5 : 1.4}" />
            <text x="12" y="23" font-size="11.5" font-weight="700" fill="#1c1917">${UI.esc(shortTitle)}</text>
            <text x="12" y="41" font-size="10" font-weight="700" fill="${c.text}">${UI.esc(f.classification.toUpperCase())}${f.priority === "Blocker" ? " · BLOCKER" : ""}</text>
            <text x="12" y="55" font-size="9.5" fill="#78716c">${UI.esc(f.dimension.split(" ")[0])} · drag to move</text>
          </g>
        `;
      })
      .join("");

    container.innerHTML = `
      <svg id="depSvgCanvas" viewBox="0 0 ${vbW} ${vbH}" style="width:${Math.round(100 * DepMap.scale)}%; height:100%; min-width:${Math.round(780 * DepMap.scale)}px; display:block;">
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 Z" fill="#a8a29e" />
          </marker>
          <marker id="arrowHot" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 Z" fill="#134e4a" />
          </marker>
          <marker id="arrowCrit" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
            <path d="M0,0 L8,4 L0,8 Z" fill="#9b2c2c" />
          </marker>
        </defs>
        ${swimlanes}
        ${arrowSvg}
        ${nodesSvg}
      </svg>
      <div class="dep-tooltip" id="depTooltip"></div>
    `;

    const svg = container.querySelector("#depSvgCanvas");
    const tooltip = container.querySelector("#depTooltip");

    // Drag-and-drop nodes + click-to-select ripple chain
    let dragState = null;

    container.querySelectorAll(".dep-node").forEach((el) => {
      const id = Number(el.getAttribute("data-node-id"));
      const f = fMap[id];

      el.addEventListener("mouseenter", (ev) => {
        if (!f || dragState) return;
        const waitCount = activeEdges.filter((e) => e.target_finding_id === id).length;
        const blocksCount = activeEdges.filter((e) => e.source_finding_id === id).length;
        tooltip.innerHTML = `<strong>${UI.esc(f.title)}</strong><br/>${UI.esc(f.classification)} · ${UI.esc(f.priority)}<br/>Waits on: ${waitCount} · Impacts: ${blocksCount}`;
        tooltip.style.display = "block";
        const rect = container.getBoundingClientRect();
        tooltip.style.left = `${Math.min(rect.width - 250, ev.clientX - rect.left + 12)}px`;
        tooltip.style.top = `${Math.max(8, ev.clientY - rect.top - 10)}px`;
      });
      el.addEventListener("mouseleave", () => {
        tooltip.style.display = "none";
      });

      el.addEventListener("pointerdown", (ev) => {
        if (ev.button !== 0) return;
        ev.preventDefault();
        const pt = svg.createSVGPoint();
        pt.x = ev.clientX;
        pt.y = ev.clientY;
        const svgPt = pt.matrixTransform(svg.getScreenCTM().inverse());
        dragState = {
          id,
          startX: svgPt.x,
          startY: svgPt.y,
          origX: DepMap.positions[id].x,
          origY: DepMap.positions[id].y,
          moved: false,
        };
        el.setPointerCapture(ev.pointerId);
      });

      el.addEventListener("pointermove", (ev) => {
        if (!dragState || dragState.id !== id) return;
        const pt = svg.createSVGPoint();
        pt.x = ev.clientX;
        pt.y = ev.clientY;
        const svgPt = pt.matrixTransform(svg.getScreenCTM().inverse());
        const dx = svgPt.x - dragState.startX;
        const dy = svgPt.y - dragState.startY;
        if (Math.abs(dx) > 4 || Math.abs(dy) > 4) dragState.moved = true;
        DepMap.positions[id] = {
          x: Math.max(8, Math.min(vbW - nodeW - 8, dragState.origX + dx)),
          y: Math.max(38, Math.min(vbH - nodeH - 8, dragState.origY + dy)),
        };
        el.setAttribute("transform", `translate(${DepMap.positions[id].x}, ${DepMap.positions[id].y})`);
      });

      el.addEventListener("pointerup", () => {
        if (!dragState || dragState.id !== id) return;
        const wasMoved = dragState.moved;
        dragState = null;
        if (wasMoved) {
          DepMap.render(container, findings, edges, selectedId, onSelect);
        } else if (onSelect) {
          onSelect(id === selectedId ? null : id);
        }
      });
    });
  },

  resetLayout() {
    DepMap.positions = {};
    DepMap.scale = 1;
  },
};
