import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import {
  aircraftActive,
  aircraftStatus,
  facilityRuntime,
  groupSamples,
  PHASE_LABEL,
  sampleAgents,
  seriesAt,
  type AgentGroup,
} from "../lib/twin";
import type { TwinPayload } from "../types";

export interface TwinLayers {
  routes: boolean;
  queues: boolean;
  utilisation: boolean;
  congestion: boolean;
  flights: boolean;
}

export type TwinSelection =
  | { kind: "facility"; id: string }
  | { kind: "aircraft"; id: string }
  | { kind: "group"; key: string; ids: string[]; count: number }
  | null;

interface Props {
  twin: TwinPayload;
  clock: React.MutableRefObject<number>;
  aggregation: number;
  layers: TwinLayers;
  roofVisible: boolean;
  selection: TwinSelection;
  onSelect: (selection: TwinSelection) => void;
  focusId: string | null;
  focusToken: number;
  resetToken: number;
}

const PHASE_COLOR: Record<number, number> = {
  0: 0x7dd3fc,
  1: 0xfbbf24,
  2: 0x38bdf8,
  3: 0x86efac,
  4: 0xa5b4fc,
  5: 0xf87171,
};

const TERMINAL_FLOOR = 0x95a2ae;
const BUILDING = 0x2b3540;
const GLASS = 0x8fb8cc;

function makeLabel(text: string, accent = "#9fb3c8"): THREE.Sprite {
  const canvas = document.createElement("canvas");
  canvas.width = 320;
  canvas.height = 80;
  const context = canvas.getContext("2d")!;
  context.fillStyle = "rgba(7, 13, 20, 0.82)";
  context.beginPath();
  context.roundRect(4, 4, 312, 72, 12);
  context.fill();
  context.strokeStyle = "rgba(145, 175, 199, 0.35)";
  context.stroke();
  context.fillStyle = accent;
  context.font = "600 30px ui-sans-serif, system-ui, sans-serif";
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(text, 160, 42);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.SpriteMaterial({
    map: texture,
    transparent: true,
    depthWrite: false,
  });
  const sprite = new THREE.Sprite(material);
  sprite.scale.set(16, 4, 1);
  return sprite;
}

function box(
  width: number,
  height: number,
  depth: number,
  x: number,
  y: number,
  z: number,
  material: THREE.Material,
): THREE.Mesh {
  const mesh = new THREE.Mesh(
    new THREE.BoxGeometry(width, height, depth),
    material,
  );
  mesh.position.set(x, y, z);
  return mesh;
}

function aircraftModel(destination: string): THREE.Group {
  const group = new THREE.Group();
  const bodyMaterial = new THREE.MeshStandardMaterial({
    color: 0xe7edf3,
    roughness: 0.42,
    metalness: 0.35,
  });
  const accent = new THREE.MeshStandardMaterial({
    color: 0x38bdf8,
    roughness: 0.4,
    metalness: 0.2,
  });
  const dark = new THREE.MeshStandardMaterial({
    color: 0x27313b,
    roughness: 0.6,
    metalness: 0.35,
  });

  const fuselage = new THREE.Mesh(
    new THREE.CylinderGeometry(2.3, 2.3, 32, 14),
    bodyMaterial,
  );
  fuselage.rotation.x = Math.PI / 2;
  fuselage.position.y = 3.4;
  fuselage.castShadow = true;
  group.add(fuselage);

  const nose = new THREE.Mesh(new THREE.SphereGeometry(2.3, 14, 10), bodyMaterial);
  nose.position.set(0, 3.4, -16);
  nose.scale.z = 1.5;
  group.add(nose);

  const tailCone = new THREE.Mesh(
    new THREE.ConeGeometry(2.3, 5, 14),
    bodyMaterial,
  );
  tailCone.rotation.x = -Math.PI / 2;
  tailCone.position.set(0, 3.4, 18.2);
  group.add(tailCone);

  const wing = new THREE.Mesh(new THREE.BoxGeometry(38, 0.55, 6.4), bodyMaterial);
  wing.position.set(0, 3.2, 1.2);
  wing.castShadow = true;
  group.add(wing);

  const wingAccent = new THREE.Mesh(new THREE.BoxGeometry(38, 0.2, 1.1), accent);
  wingAccent.position.set(0, 3.5, 1.2);
  group.add(wingAccent);

  const stabiliser = new THREE.Mesh(
    new THREE.BoxGeometry(14, 0.4, 3.4),
    bodyMaterial,
  );
  stabiliser.position.set(0, 3.5, 16.2);
  group.add(stabiliser);

  const fin = new THREE.Mesh(new THREE.BoxGeometry(0.5, 6.2, 4.4), accent);
  fin.position.set(0, 6.6, 15.6);
  group.add(fin);

  for (const side of [-1, 1]) {
    const engine = new THREE.Mesh(
      new THREE.CylinderGeometry(1.35, 1.35, 4.4, 12),
      dark,
    );
    engine.rotation.x = Math.PI / 2;
    engine.position.set(side * 11.5, 1.9, 2.6);
    group.add(engine);
  }

  const label = makeLabel(destination, "#dbeafe");
  label.position.set(0, 11.5, 0);
  label.scale.set(11, 2.8, 1);
  group.add(label);
  return group;
}

function disposeObject(object: THREE.Object3D) {
  object.traverse((child) => {
    const mesh = child as THREE.Mesh;
    if (mesh.geometry) mesh.geometry.dispose();
    const material = mesh.material as THREE.Material | THREE.Material[] | undefined;
    if (Array.isArray(material)) material.forEach((row) => row.dispose());
    else material?.dispose();
    const sprite = child as THREE.Sprite;
    if (sprite.material?.map) sprite.material.map.dispose();
  });
}

export default function TwinViewport({
  twin,
  clock,
  aggregation,
  layers,
  roofVisible,
  selection,
  onSelect,
  focusId,
  focusToken,
  resetToken,
}: Props) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const sceneRef = useRef<{
    renderer: THREE.WebGLRenderer;
    scene: THREE.Scene;
    camera: THREE.PerspectiveCamera;
    controls: OrbitControls;
    world: THREE.Group;
    roof: THREE.Object3D | null;
    routes: THREE.Object3D | null;
    queueMarkers: THREE.Object3D[];
    facilityMeshes: { id: string; type: string; object: THREE.Object3D }[];
    aircraftGroup: THREE.Group;
    aircraftById: Map<string, THREE.Group>;
    agentBody: THREE.InstancedMesh | null;
    agentHead: THREE.InstancedMesh | null;
    selectRing: THREE.Mesh;
    groups: AgentGroup[];
    cameraGoal: { position: THREE.Vector3; target: THREE.Vector3 } | null;
    lastAgents: number;
  } | null>(null);
  const [webglError, setWebglError] = useState<string | null>(null);
  const selectionRef = useRef(selection);
  const groupsRef = useRef<AgentGroup[]>([]);
  const onSelectRef = useRef(onSelect);
  const twinRef = useRef(twin);
  const aggregationRef = useRef(aggregation);
  const layersRef = useRef(layers);
  selectionRef.current = selection;
  onSelectRef.current = onSelect;
  twinRef.current = twin;
  aggregationRef.current = aggregation;
  layersRef.current = layers;

  // Initialise renderer once; props are read through refs inside the loop.
  useEffect(() => {
    const mount = mountRef.current;
    if (!mount) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch {
      setWebglError("WebGL is unavailable in this browser or environment.");
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(mount.clientWidth, mount.clientHeight);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    mount.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x080e15);
    scene.fog = new THREE.Fog(0x080e15, 280, 520);

    const camera = new THREE.PerspectiveCamera(
      40,
      Math.max(1, mount.clientWidth / mount.clientHeight),
      0.5,
      1200,
    );
    camera.position.set(108, 86, 132);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 2, 16);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.minDistance = 32;
    controls.maxDistance = 430;
    controls.maxPolarAngle = Math.PI * 0.47;
    controls.screenSpacePanning = false;
    controls.update();

    const sky = new THREE.HemisphereLight(0xbfd9f2, 0x0a1018, 1.35);
    scene.add(sky);
    const sun = new THREE.DirectionalLight(0xfff4e6, 2.3);
    sun.position.set(110, 165, 70);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.camera.left = -180;
    sun.shadow.camera.right = 180;
    sun.shadow.camera.top = 180;
    sun.shadow.camera.bottom = -180;
    sun.shadow.camera.near = 20;
    sun.shadow.camera.far = 460;
    sun.shadow.bias = -0.0004;
    scene.add(sun);
    const fill = new THREE.DirectionalLight(0x8ab4d8, 0.55);
    fill.position.set(-120, 70, -90);
    scene.add(fill);

    const world = new THREE.Group();
    scene.add(world);

    const selectRing = new THREE.Mesh(
      new THREE.RingGeometry(3.6, 4.4, 40),
      new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.9,
      }),
    );
    selectRing.rotation.x = -Math.PI / 2;
    selectRing.visible = false;
    scene.add(selectRing);

    sceneRef.current = {
      renderer,
      scene,
      camera,
      controls,
      world,
      roof: null,
      routes: null,
      queueMarkers: [],
      facilityMeshes: [],
      aircraftGroup: new THREE.Group(),
      aircraftById: new Map(),
      agentBody: null,
      agentHead: null,
      selectRing,
      groups: [],
      cameraGoal: null,
      lastAgents: 0,
    };
    scene.add(sceneRef.current.aircraftGroup);

    const resize = () => {
      if (!mount) return;
      const width = mount.clientWidth;
      const height = mount.clientHeight;
      renderer.setSize(width, height);
      camera.aspect = Math.max(1, width / Math.max(1, height));
      camera.updateProjectionMatrix();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(mount);

    let frame = 0;
    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    let downX = 0;
    let downY = 0;

    const pick = (event: PointerEvent) => {
      const engine = sceneRef.current;
      if (!engine) return;
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, engine.camera);
      const targets: THREE.Object3D[] = [
        ...engine.facilityMeshes.map((row) => row.object),
        engine.aircraftGroup,
      ];
      if (engine.agentBody) targets.push(engine.agentBody);
      const hits = raycaster.intersectObjects(targets, true);
      for (const hit of hits) {
        let node: THREE.Object3D | null = hit.object;
        while (node) {
          if (node.userData.facilityId) {
            onSelectRef.current({ kind: "facility", id: node.userData.facilityId });
            return;
          }
          if (node.userData.flightId) {
            onSelectRef.current({ kind: "aircraft", id: node.userData.flightId });
            return;
          }
          node = node.parent;
        }
        if (hit.object === engine.agentBody && hit.instanceId !== undefined) {
          const group = groupsRef.current[hit.instanceId];
          if (group) {
            onSelectRef.current({
              kind: "group",
              key: group.key,
              ids: group.members.map((row) => row.agent.id),
              count: group.count,
            });
          }
          return;
        }
      }
      onSelectRef.current(null);
    };

    const handleDown = (event: PointerEvent) => {
      downX = event.clientX;
      downY = event.clientY;
    };
    const handleUp = (event: PointerEvent) => {
      if (Math.abs(event.clientX - downX) + Math.abs(event.clientY - downY) < 6) {
        pick(event);
      }
    };
    renderer.domElement.addEventListener("pointerdown", handleDown);
    renderer.domElement.addEventListener("pointerup", handleUp);

    let lastAgentUpdate = 0;
    const animate = (now: number) => {
      frame = requestAnimationFrame(animate);
      const engine = sceneRef.current;
      if (!engine) return;
      const minute = clock.current;
      const liveTwin = twinRef.current;
      const liveLayers = layersRef.current;

      if (now - lastAgentUpdate > 55) {
        lastAgentUpdate = now;
        const groups = groupSamples(
          sampleAgents(liveTwin, minute),
          aggregationRef.current,
        );
        groupsRef.current = groups;
        engine.groups = groups;
        const body = engine.agentBody;
        const head = engine.agentHead;
        if (body && head) {
          body.count = groups.length;
          head.count = groups.length;
          const matrix = new THREE.Matrix4();
          const color = new THREE.Color();
          for (let index = 0; index < groups.length; index += 1) {
            const group = groups[index];
            const walking = group.phase === 0 || group.phase === 4;
            const bob = walking ? Math.sin(now * 0.004 + index) * 0.04 : 0;
            matrix.makeTranslation(group.x, 1.02 + bob, group.z);
            body.setMatrixAt(index, matrix);
            matrix.makeTranslation(group.x, 1.9 + bob, group.z);
            head.setMatrixAt(index, matrix);
            color.setHex(PHASE_COLOR[group.phase] ?? 0x8ea3b8);
            body.setColorAt(index, color);
          }
          body.instanceMatrix.needsUpdate = true;
          head.instanceMatrix.needsUpdate = true;
          if (body.instanceColor) body.instanceColor.needsUpdate = true;
        }
      }

      // Queue markers refresh twice a second.
      if (now - engine.lastAgents > 480) {
        engine.lastAgents = now;
        for (const marker of engine.queueMarkers) {
          const kind = marker.userData.queueKind as string;
          const key =
            kind === "check_in_counter" ? "check_in_queue" : "security_queue";
          const value = seriesAt(liveTwin, key, minute) ?? 0;
          marker.visible = liveLayers.queues;
          const material = (marker as THREE.Mesh)
            .material as THREE.MeshBasicMaterial;
          material.opacity = Math.min(0.36, 0.06 + value * 0.0022);
          material.color.setHex(
            value > 60 ? 0xf87171 : value > 24 ? 0xfbbf24 : 0x38bdf8,
          );
        }
        // Congestion overlay reacts to real queue length.
        for (const facility of engine.facilityMeshes) {
          if (facility.type === "gate" || facility.type === "waiting_area") continue;
          const runtime = facilityRuntime(liveTwin, facility.id, minute);
          if (!runtime) continue;
          const object = facility.object as THREE.Mesh;
          const material = object.material as THREE.MeshStandardMaterial;
          if (material.emissive) {
            material.emissive.setHex(
              liveLayers.utilisation && runtime.severity === "critical"
                ? 0x7f1d1d
                : liveLayers.utilisation && runtime.severity === "warn"
                  ? 0x7c5412
                  : 0x000000,
            );
          }
        }
      }

      // Aircraft visibility from gate allocations.
      for (const aircraft of liveTwin.aircraft) {
        const model = engine.aircraftById.get(aircraft.flight_id);
        if (!model) continue;
        model.visible =
          liveLayers.flights && aircraftActive(aircraft, minute);
        model.userData.status = aircraftStatus(aircraft, minute);
      }

      const goal = engine.cameraGoal;
      if (goal) {
        engine.camera.position.lerp(goal.position, 0.09);
        engine.controls.target.lerp(goal.target, 0.09);
        if (engine.camera.position.distanceTo(goal.position) < 0.6) {
          engine.cameraGoal = null;
        }
      }
      engine.controls.update();

      const selected = selectionRef.current;
      if (selected?.kind === "facility") {
        const placement = liveTwin.layout.facilities.find(
          (row) => row.facility_id === selected.id,
        );
        if (placement) {
          engine.selectRing.visible = true;
          engine.selectRing.position.set(
            placement.position[0],
            0.2,
            placement.position[2],
          );
        }
      } else if (selected?.kind === "group") {
        const group = engine.groups.find((row) => row.key === selected.key);
        if (group) {
          engine.selectRing.visible = true;
          engine.selectRing.position.set(group.x, 0.2, group.z);
        }
      } else if (selected?.kind === "aircraft") {
        const aircraft = liveTwin.aircraft.find(
          (row) => row.flight_id === selected.id,
        );
        if (aircraft) {
          engine.selectRing.visible = true;
          engine.selectRing.position.set(
            aircraft.stand[0],
            0.2,
            aircraft.stand[2],
          );
        }
      } else {
        engine.selectRing.visible = false;
      }

      renderer.render(scene, camera);
    };
    frame = requestAnimationFrame(animate);

    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      renderer.domElement.removeEventListener("pointerdown", handleDown);
      renderer.domElement.removeEventListener("pointerup", handleUp);
      controls.dispose();
      disposeObject(scene);
      renderer.dispose();
      mount.removeChild(renderer.domElement);
      sceneRef.current = null;
    };
  }, [clock]);

  // Build the airport geometry for this run.
  useEffect(() => {
    const engine = sceneRef.current;
    if (!engine) return;
    const { world } = engine;
    for (const child of [...world.children]) {
      world.remove(child);
      disposeObject(child);
    }
    for (const child of [...engine.aircraftGroup.children]) {
      engine.aircraftGroup.remove(child);
      disposeObject(child);
    }
    engine.facilityMeshes = [];
    engine.queueMarkers = [];
    engine.aircraftById.clear();

    const terminal = twin.layout.site.terminal;
    const groundMaterial = new THREE.MeshStandardMaterial({
      color: 0x101820,
      roughness: 0.95,
      metalness: 0.05,
    });
    const apronMaterial = new THREE.MeshStandardMaterial({
      color: 0x1b232b,
      roughness: 0.9,
    });
    const floorMaterial = new THREE.MeshStandardMaterial({
      color: TERMINAL_FLOOR,
      roughness: 0.72,
      metalness: 0.05,
    });
    const structureMaterial = new THREE.MeshStandardMaterial({
      color: BUILDING,
      roughness: 0.55,
      metalness: 0.25,
    });
    const glassMaterial = new THREE.MeshPhysicalMaterial({
      color: GLASS,
      transparent: true,
      opacity: 0.22,
      roughness: 0.12,
      metalness: 0.1,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const deskMaterial = new THREE.MeshStandardMaterial({
      color: 0xdbe3ea,
      roughness: 0.5,
      metalness: 0.15,
    });
    const accentMaterial = new THREE.MeshStandardMaterial({
      color: 0x38bdf8,
      emissive: 0x0b3a4f,
      roughness: 0.35,
      metalness: 0.4,
    });

    const ground = box(340, 0.5, 340, 0, -0.26, 0, groundMaterial);
    ground.receiveShadow = true;
    world.add(ground);

    const apron = box(
      178,
      0.16,
      twin.layout.site.apron.max_z - twin.layout.site.apron.min_z,
      0,
      0.02,
      83,
      apronMaterial,
    );
    apron.receiveShadow = true;
    world.add(apron);

    const width = terminal.max_x - terminal.min_x;
    const depth = terminal.max_z - terminal.min_z;
    const centreZ = (terminal.min_z + terminal.max_z) / 2;
    const floor = box(width, 0.5, depth, 0, 0.02, centreZ, floorMaterial);
    floor.receiveShadow = true;
    world.add(floor);

    // Glass envelope and mullions.
    const wallHeight = terminal.height;
    const walls = [
      box(width, wallHeight, 0.35, 0, wallHeight / 2, terminal.min_z, glassMaterial),
      box(width, wallHeight, 0.35, 0, wallHeight / 2, terminal.max_z, glassMaterial),
      box(0.35, wallHeight, depth, terminal.min_x, wallHeight / 2, centreZ, glassMaterial),
      box(0.35, wallHeight, depth, terminal.max_x, wallHeight / 2, centreZ, glassMaterial),
    ];
    walls.forEach((wall) => world.add(wall));
    for (let x = terminal.min_x; x <= terminal.max_x; x += 12) {
      for (const z of [terminal.min_z, terminal.max_z]) {
        world.add(
          box(0.4, wallHeight, 0.4, x, wallHeight / 2, z, structureMaterial),
        );
      }
    }
    for (let z = terminal.min_z; z <= terminal.max_z; z += 14) {
      for (const x of [terminal.min_x, terminal.max_x]) {
        world.add(
          box(0.4, wallHeight, 0.4, x, wallHeight / 2, z, structureMaterial),
        );
      }
    }

    const roof = box(
      width + 2,
      0.7,
      depth + 2,
      0,
      wallHeight + 0.35,
      centreZ,
      structureMaterial,
    );
    roof.castShadow = true;
    world.add(roof);
    engine.roof = roof;
    roof.visible = roofVisible;

    // Entrance canopy and landside kerb.
    world.add(
      box(28, 0.5, 12, 0, 6.2, terminal.min_z - 5, structureMaterial),
    );
    for (const x of [-12, 12]) {
      world.add(box(0.8, 6.2, 0.8, x, 3.1, terminal.min_z - 10, structureMaterial));
    }
    world.add(box(150, 0.08, 10, 0, 0.04, terminal.min_z - 12, apronMaterial));
    world.add(box(160, 0.22, 20, 0, 0.1, 65, floorMaterial));

    // Structural rhythm: interior columns and a perimeter roof beam.
    for (let x = terminal.min_x + 16; x < terminal.max_x; x += 24) {
      for (let z = terminal.min_z + 16; z < terminal.max_z; z += 22) {
        world.add(box(0.55, wallHeight, 0.55, x, wallHeight / 2, z, structureMaterial));
      }
    }
    for (const z of [terminal.min_z, terminal.max_z]) {
      world.add(box(width + 2, 0.5, 0.7, 0, wallHeight - 0.2, z, structureMaterial));
    }
    for (const x of [terminal.min_x, terminal.max_x]) {
      world.add(box(0.7, 0.5, depth + 2, x, wallHeight - 0.2, centreZ, structureMaterial));
    }

    for (const entry of Object.entries(twin.layout.queue_zones)) {
      const [kind, zone] = entry;
      if (kind === "blocked_upstream") continue;
      const queueWidth = zone.columns * zone.column_spacing + 1.2;
      const queueDepth = Math.min(17, (zone.max_slots / zone.columns) * zone.row_spacing);
      const rail = new THREE.MeshStandardMaterial({
        color: 0x4c6074,
        roughness: 0.5,
        metalness: 0.5,
      });
      for (const side of [-1, 1]) {
        world.add(
          box(
            0.12,
            0.9,
            queueDepth,
            zone.centre_x + side * queueWidth * 0.5,
            0.5,
            zone.origin_z - queueDepth * 0.5,
            rail,
          ),
        );
      }
    }

    const entranceDoors = box(24, 8, 0.35, 0, 4, terminal.min_z + 0.1, glassMaterial);
    world.add(entranceDoors);
    const zoneLabels: [string, number, number][] = [
      ["CHECK-IN", 0, -40],
      ["SECURITY", 0, -6],
      ["WAITING AREA", 0, 22],
      ["GATES", 0, 56],
    ];
    for (const [text, x, z] of zoneLabels) {
      const label = makeLabel(text);
      label.position.set(x, 15.5, z);
      label.scale.set(22, 5.5, 1);
      world.add(label);
    }

    // Facilities from the engine inventory.
    for (const placement of twin.layout.facilities) {
      const group = new THREE.Group();
      group.position.set(...placement.position);
      group.userData.facilityId = placement.facility_id;
      let clickable: THREE.Object3D = group;

      if (placement.facility_type === "check_in_counter") {
        const desk = box(3.2, 1.15, 1.4, 0, 0.6, 0, deskMaterial);
        desk.castShadow = true;
        group.add(desk);
        group.add(box(2.8, 2.1, 0.28, 0, 1.7, 1.05, structureMaterial));
        group.add(box(0.9, 0.55, 0.1, 0, 1.5, 0.92, accentMaterial));
        clickable = desk;
      } else if (placement.facility_type === "security_lane") {
        const machine = box(3.6, 2.4, 2.2, 0, 1.2, 0, structureMaterial);
        machine.castShadow = true;
        group.add(machine);
        group.add(box(2.2, 0.8, 0.9, -2.2, 0.4, 0, deskMaterial));
        group.add(box(0.9, 0.9, 0.9, 2.4, 0.45, 0, accentMaterial));
        clickable = machine;
      } else if (placement.facility_type === "waiting_area") {
        for (let row = 0; row < 5; row += 1) {
          for (let column = 0; column < 4; column += 1) {
            const bench = box(5.4, 0.55, 1.1, -8 + column * 5.6, 0.5, -7 + row * 3.4,
              structureMaterial,
            );
            group.add(bench);
          }
        }
        const areaFloor = box(
          26,
          0.05,
          20,
          0,
          0.12,
          0,
          new THREE.MeshBasicMaterial({
            color: 0x38bdf8,
            transparent: true,
            opacity: 0.09,
          }),
        );
        group.add(areaFloor);
        clickable = group;
      } else if (placement.facility_type === "gate") {
        const podium = box(4.2, 1.2, 1.5, 0, 0.6, -1.5, deskMaterial);
        podium.castShadow = true;
        group.add(podium);
        group.add(box(3.4, 2.4, 0.3, 0, 2.1, 0.2, structureMaterial));
        const bridge = box(3.4, 3.2, 12, 0, 3.6, 6.4, glassMaterial);
        group.add(bridge);
        group.add(box(3.8, 0.5, 12, 0, 5.3, 6.4, structureMaterial));
        const sign = makeLabel(placement.facility_id, "#7dd3fc");
        sign.position.set(0, 9.4, -1.4);
        sign.scale.set(10, 2.6, 1);
        group.add(sign);
        clickable = podium;
        // Stand markings only where a gate exists.
        world.add(
          box(28, 0.03, 0.35, placement.position[0], 0.12, 74, accentMaterial),
        );
      }
            world.add(group);
      if (clickable !== group) {
        // Independent material so utilisation highlighting is per facility.
        const clickableMesh = clickable as THREE.Mesh;
        clickableMesh.material = (
          clickableMesh.material as THREE.Material
        ).clone();
      }
      engine.facilityMeshes.push({
        id: placement.facility_id,
        type: placement.facility_type,
        object: clickable,
      });
      clickable.userData.facilityId = placement.facility_id;
    }

    // Queue zones (data-driven floor patches, no invented infrastructure).
    for (const [kind, zone] of Object.entries(twin.layout.queue_zones)) {
      if (kind === "blocked_upstream") continue;
      const width = zone.columns * zone.column_spacing + 1.5;
      const depth = Math.max(4, (zone.max_slots / zone.columns) * zone.row_spacing);
      const marker = box(
        width,
        0.06,
        Math.min(18, depth),
        zone.centre_x,
        0.12,
        zone.origin_z - Math.min(18, depth) / 2,
        new THREE.MeshBasicMaterial({
          color: 0x38bdf8,
          transparent: true,
          opacity: 0.1,
        }),
      );
      marker.userData.queueKind = kind;
      marker.renderOrder = 2;
      world.add(marker);
      engine.queueMarkers.push(marker);
    }

    // Walkway overlay.
    const routePoints: THREE.Vector3[] = [];
    for (const walkway of Object.values(twin.layout.walkways)) {
      for (let index = 0; index < walkway.points.length - 1; index += 1) {
        const start = walkway.points[index];
        const end = walkway.points[index + 1];
        routePoints.push(
          new THREE.Vector3(start[0], 0.2, start[2]),
          new THREE.Vector3(end[0], 0.2, end[2]),
        );
      }
    }
    const routeGeometry = new THREE.BufferGeometry().setFromPoints(routePoints);
    const routes = new THREE.LineSegments(
      routeGeometry,
      new THREE.LineBasicMaterial({
        color: 0x38bdf8,
        transparent: true,
        opacity: 0.5,
      }),
    );
    routes.visible = layers.routes;
    world.add(routes);
    engine.routes = routes;

    // Aircraft from gate allocations.
    for (const aircraft of twin.aircraft) {
      const model = aircraftModel(aircraft.destination);
      model.position.set(...aircraft.stand);
      model.userData.flightId = aircraft.flight_id;
      model.rotation.y = Math.PI;
      model.scale.setScalar(0.62);
      model.visible = layers.flights && aircraftActive(aircraft, clock.current);
      engine.aircraftGroup.add(model);
      engine.aircraftById.set(aircraft.flight_id, model);
    }

    // Passenger instancing.
    const maxAgents = Math.max(1, twin.agents.length);
    const bodyGeometry = new THREE.CapsuleGeometry(0.52, 0.95, 3, 6);
    const bodyMaterial = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      roughness: 0.6,
    });
    const body = new THREE.InstancedMesh(bodyGeometry, bodyMaterial, maxAgents);
    body.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    body.frustumCulled = false;
    body.castShadow = false;
    for (let index = 0; index < maxAgents; index += 1) {
      body.setColorAt(index, new THREE.Color(PHASE_COLOR[0]));
    }
    world.add(body);
    const headGeometry = new THREE.SphereGeometry(0.32, 7, 5);
    const headMaterial = new THREE.MeshStandardMaterial({
      color: 0xe8c9a6,
      roughness: 0.8,
    });
    const head = new THREE.InstancedMesh(headGeometry, headMaterial, maxAgents);
    head.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    head.frustumCulled = false;
    world.add(head);
    engine.agentBody = body;
    engine.agentHead = head;

    // Force an immediate agent refresh.
    engine.lastAgents = 0;
    return () => {
      body.geometry.dispose();
      head.geometry.dispose();
    };
  }, [twin]);

  useEffect(() => {
    const engine = sceneRef.current;
    if (!engine) return;
    if (engine.roof) engine.roof.visible = roofVisible;
  }, [roofVisible]);

  useEffect(() => {
    const engine = sceneRef.current;
    if (!engine) return;
    if (engine.routes) engine.routes.visible = layers.routes;
    for (const marker of engine.queueMarkers) marker.visible = layers.queues;
    if (!layers.flights) {
      for (const aircraft of engine.aircraftById.values()) aircraft.visible = false;
    }
  }, [layers]);

  useEffect(() => {
    const engine = sceneRef.current;
    if (!engine) return;
    const placement = focusId
      ? twin.layout.facilities.find((row) => row.facility_id === focusId)
      : null;
    if (placement) {
      const target = new THREE.Vector3(
        placement.position[0],
        2,
        placement.position[2],
      );
      engine.cameraGoal = {
        target,
        position: new THREE.Vector3(
          placement.position[0] + 52,
          44,
          placement.position[2] + 58,
        ),
      };
    }
  }, [focusId, focusToken, twin]);

  useEffect(() => {
    const engine = sceneRef.current;
    if (!engine) return;
    engine.cameraGoal = {
      target: new THREE.Vector3(0, 2, 16),
      position: new THREE.Vector3(108, 86, 132),
    };
  }, [resetToken]);

  return (
    <div className="twin-viewport" ref={mountRef}>
      {webglError ? (
        <div className="twin-fallback">
          <strong>3D view unavailable</strong>
          <span>{webglError}</span>
        </div>
      ) : null}
      <div className="twin-hud">
        <span className="mono">
          {twin.meta.airport_code} · {twin.layout.units} · schematic
        </span>
        <span>
          Drag to orbit · scroll to zoom · right-drag to pan · click to inspect
        </span>
      </div>
      <div className="twin-legend" aria-label="Passenger phase legend">
        {[3, 1, 2, 0, 5].map((phase) => (
          <span key={phase}>
            <i style={{ background: `#${PHASE_COLOR[phase].toString(16)}` }} />
            {PHASE_LABEL[phase]}
          </span>
        ))}
      </div>
    </div>
  );
}
