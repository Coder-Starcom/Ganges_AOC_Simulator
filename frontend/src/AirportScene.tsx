import { useEffect, useRef, useState } from "react";
import { Application, Container, Graphics, Text, type TextStyleFontWeight } from "pixi.js";
import type { GameSnapshot } from "./types";

interface Props {
  snapshot: GameSnapshot;
  selectedFacilityId: string | null;
  selectedType: string | null;
  onSelect: (facilityType: string, facilityId: string | null) => void;
}

const COLORS = {
  floor: 0x101a2b,
  panel: 0x18263c,
  panelEdge: 0x2c405e,
  accent: 0x35c2a0,
  gate: 0x4f8cff,
  gateBusy: 0x35c2a0,
  passenger: 0xf0b45c,
  boarded: 0x6ee7b7,
  text: 0xe6edf7,
  muted: 0x93a4bd,
  selected: 0xffd166,
  danger: 0xff7a7a,
};

function text(
  value: string,
  x: number,
  y: number,
  size = 13,
  color = COLORS.text,
  weight: TextStyleFontWeight = "400",
): Text {
  const node = new Text({
    text: value,
    style: {
      fontFamily: "Inter, system-ui, sans-serif",
      fontSize: size,
      fill: color,
      fontWeight: weight,
    },
  });
  node.x = x;
  node.y = y;
  return node;
}

function panel(g: Graphics, x: number, y: number, w: number, h: number, color = COLORS.panel) {
  g.roundRect(x, y, w, h, 12)
    .fill({ color, alpha: 0.75 })
    .stroke({ width: 1, color: COLORS.panelEdge });
}

function dots(
  container: Container,
  count: number,
  x: number,
  y: number,
  w: number,
  h: number,
  color: number,
  max = 90,
) {
  const shown = Math.min(count, max);
  const columns = Math.max(1, Math.floor(w / 12));
  for (let i = 0; i < shown; i += 1) {
    const dot = new Graphics();
    dot.circle(x + (i % columns) * 12 + 4, y + Math.floor(i / columns) * 12 + 4, 4).fill(color);
    container.addChild(dot);
  }
  if (count > shown) {
    container.addChild(text(`+${count - shown}`, x + w - 34, y + h - 16, 10, color));
  }
}

function draw(
  app: Application,
  snapshot: GameSnapshot,
  selectedFacilityId: string | null,
  selectedType: string | null,
  onSelect: Props["onSelect"],
) {
  const root = new Container();
  app.stage.removeChildren();
  app.stage.addChild(root);

  const W = app.screen.width;
  const H = app.screen.height;
  const leftW = Math.max(240, W * 0.3);
  const centerW = Math.max(190, W * 0.26);
  const gap = 12;
  const top = 54;
  const bodyH = Math.max(300, H - top - 16);

  root.addChild(text(snapshot.scenario.airport_name, 18, 14, 18, COLORS.text, "600"));
  root.addChild(
    text(
      `${snapshot.scenario.airport_code} · terminal map · backend state, ${snapshot.status}`,
      18,
      38,
      12,
      COLORS.muted,
    ),
  );

  const floor = new Graphics();
  floor.roundRect(12, top - 8, W - 24, H - top + 2, 16).fill(COLORS.floor);
  root.addChild(floor);

  // --- check-in -----------------------------------------------------------
  const checkX = 20;
  const checkW = leftW - 8;
  const checkG = new Graphics();
  panel(checkG, checkX, top, checkW, bodyH);
  root.addChild(checkG);
  root.addChild(
    text(
      "Check-in hall",
      checkX + 12,
      top + 10,
      14,
      selectedType === "check_in_counter" ? COLORS.selected : COLORS.text,
      "600",
    ),
  );
  const checkRow = snapshot.facilities.find((f) => f.facility_type === "check_in_counter");
  const checkUtil =
    snapshot.metrics?.flow.facilities.check_in_counter?.utilisation ?? null;
  root.addChild(
    text(
      `${checkRow?.units ?? 0} counters · ${checkRow?.capacity ?? 0}/h${
        checkUtil !== null ? ` · ${(checkUtil * 100).toFixed(0)}% busy` : ""
      }`,
      checkX + 12,
      top + 30,
      11,
      COLORS.muted,
    ),
  );

  const unitW = Math.min(58, (checkW - 60) / 4);
  const unitH = 46;
  (checkRow?.facility_ids ?? []).forEach((id, index) => {
    const col = index % 4;
    const row = Math.floor(index / 4);
    const x = checkX + 14 + col * (unitW + 8);
    const y = top + 52 + row * (unitH + 10);
    if (y + unitH > top + bodyH - 110) return;
    const selected = selectedFacilityId === id;
    const unit = new Graphics();
    unit
      .roundRect(x, y, unitW, unitH, 7)
      .fill({ color: selected ? 0x3d3521 : 0x22344e })
      .stroke({ width: selected ? 2 : 1, color: selected ? COLORS.selected : 0x35507a });
    unit.eventMode = "static";
    unit.cursor = "pointer";
    unit.on("pointertap", () => onSelect("check_in_counter", id));
    root.addChild(unit);
    root.addChild(text("CI", x + 8, y + 7, 11, COLORS.accent, "600"));
    root.addChild(text(id.slice(-2), x + 8, y + 24, 10, COLORS.muted));
  });

  // --- security -----------------------------------------------------------
  const secX = 20 + leftW;
  const secW = centerW;
  const secY = top + 26;
  const secH = Math.max(150, bodyH * 0.42);
  const secG = new Graphics();
  panel(secG, secX, secY, secW, secH);
  root.addChild(secG);
  root.addChild(
    text(
      "Security",
      secX + 12,
      secY + 10,
      14,
      selectedType === "security_lane" ? COLORS.selected : COLORS.text,
      "600",
    ),
  );
  const security = snapshot.facilities.find((f) => f.facility_type === "security_lane");
  const secUtil = snapshot.metrics?.flow.facilities.security_lane?.utilisation ?? null;
  root.addChild(
    text(
      `${security?.units ?? 0} lanes · ${security?.capacity ?? 0}/h${
        secUtil !== null ? ` · ${(secUtil * 100).toFixed(0)}% busy` : ""
      }`,
      secX + 12,
      secY + 30,
      11,
      COLORS.muted,
    ),
  );
  const laneW = Math.min(70, (secW - 40) / 2);
  (security?.facility_ids ?? []).forEach((id, index) => {
    const x = secX + 14 + index * (laneW + 10);
    const y = secY + 54;
    const selected = selectedFacilityId === id;
    const lane = new Graphics();
    lane
      .roundRect(x, y, laneW, 64, 7)
      .fill({ color: selected ? 0x3d3521 : 0x22344e })
      .stroke({ width: selected ? 2 : 1, color: selected ? COLORS.selected : 0x35507a });
    lane.eventMode = "static";
    lane.cursor = "pointer";
    lane.on("pointertap", () => onSelect("security_lane", id));
    root.addChild(lane);
    root.addChild(text("SEC", x + 8, y + 8, 11, COLORS.accent, "600"));
    root.addChild(text(id.slice(-2), x + 8, y + 26, 10, COLORS.muted));
  });
  const secPassengers = Math.max(0, snapshot.playback.arrived - snapshot.playback.post_security);
  dots(root, secPassengers, secX + 14, secY + secH - 52, secW - 28, 42, COLORS.passenger);

  // --- waiting area -------------------------------------------------------
  const waitY = secY + secH + gap;
  const waitH = Math.max(110, top + bodyH - waitY);
  const waitG = new Graphics();
  panel(waitG, secX, waitY, secW, waitH);
  root.addChild(waitG);
  root.addChild(text("Post-security waiting area", secX + 12, waitY + 10, 13, COLORS.text, "600"));
  const area = snapshot.metrics?.flow.waiting_area;
  const waiting = Math.max(0, snapshot.playback.post_security - snapshot.playback.boarded);
  root.addChild(
    text(
      area
        ? `${waiting} waiting · cap ${area.capacity} · max ${area.max_occupancy}`
        : `${waiting} waiting · capacity from simulation`,
      secX + 12,
      waitY + 28,
      11,
      COLORS.muted,
    ),
  );
  dots(root, waiting, secX + 14, waitY + 46, secW - 28, waitH - 52, COLORS.passenger);

  // --- gates --------------------------------------------------------------
  const gateX = secX + secW + gap;
  const gateW = W - gateX - 20;
  const gateG = new Graphics();
  panel(gateG, gateX, top, gateW, bodyH);
  root.addChild(gateG);
  root.addChild(
    text(
      "Gates",
      gateX + 12,
      top + 10,
      14,
      selectedType === "gate" ? COLORS.selected : COLORS.text,
      "600",
    ),
  );
  const gates = snapshot.facilities.find((f) => f.facility_type === "gate");
  const gateSummary = snapshot.metrics?.flights.gates;
  root.addChild(
    text(
      gateSummary
        ? `${gateSummary.allocated_flights} flights gated · ${gateSummary.unallocated_flights.length} unallocated · ${gateSummary.conflict_count} conflicts`
        : `${gates?.units ?? 0} gates · run the simulation to allocate`,
      gateX + 12,
      top + 30,
      11,
      COLORS.muted,
    ),
  );
  const gateUnit = Math.min(74, (gateW - 32) / 2);
  (gates?.facility_ids ?? []).forEach((id, index) => {
    const col = index % 2;
    const row = Math.floor(index / 2);
    const x = gateX + 14 + col * (gateUnit + 8);
    const y = top + 54 + row * (gateUnit + 10);
    if (y + gateUnit > top + bodyH - 140) return;
    const selected = selectedFacilityId === id;
    const allocated =
      gateSummary && index < gateSummary.allocated_flights ? true : false;
    const gate = new Graphics();
    gate
      .roundRect(x, y, gateUnit, gateUnit - 12, 8)
      .fill({ color: selected ? 0x3d3521 : allocated ? 0x1d3b35 : 0x22344e })
      .stroke({
        width: selected ? 2 : 1,
        color: selected ? COLORS.selected : allocated ? COLORS.gateBusy : 0x35507a,
      });
    gate.eventMode = "static";
    gate.cursor = "pointer";
    gate.on("pointertap", () => onSelect("gate", id));
    root.addChild(gate);
    root.addChild(text(id, x + 6, y + 8, 10, allocated ? COLORS.gateBusy : COLORS.muted));
  });
  dots(
    root,
    snapshot.playback.boarded,
    gateX + 14,
    top + bodyH - 116,
    gateW - 28,
    78,
    COLORS.boarded,
  );
  root.addChild(
    text(`${snapshot.playback.boarded} boarded`, gateX + 14, top + bodyH - 30, 12, COLORS.boarded, "600"),
  );

  // --- flow legend --------------------------------------------------------
  const legendY = top + bodyH - 26;
  root.addChild(text(`● ${secPassengers} in processing`, checkX + 12, legendY, 11, COLORS.passenger));
  root.addChild(
    text(`${snapshot.playback.arrived} arrived`, checkX + 150, legendY, 11, COLORS.muted),
  );
}

export function AirportScene({ snapshot, selectedFacilityId, selectedType, onSelect }: Props) {
  const hostRef = useRef<HTMLDivElement>(null);
  const appRef = useRef<Application | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let disposed = false;
    const app = new Application();
    app
      .init({
        backgroundAlpha: 0,
        antialias: true,
        resizeTo: host,
        resolution: Math.min(window.devicePixelRatio || 1, 2),
        autoDensity: true,
      })
      .then(() => {
        if (disposed) {
          app.destroy(true);
          return;
        }
        host.appendChild(app.canvas);
        appRef.current = app;
        setReady(true);
      })
      .catch((error: unknown) => {
        console.error("PixiJS initialisation failed", error);
      });
    return () => {
      disposed = true;
      appRef.current = null;
      app.destroy(true, { children: true });
    };
  }, []);

  useEffect(() => {
    if (!ready || !appRef.current) return;
    draw(appRef.current, snapshot, selectedFacilityId, selectedType, onSelect);
  }, [ready, snapshot, selectedFacilityId, selectedType, onSelect]);

  return <div className="scene" ref={hostRef} aria-label="Airport terminal map" />;
}
