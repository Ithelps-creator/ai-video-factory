"use strict";
const fs = require("node:fs");
const engine = require("./scene_engine.js");

const shapes = {g: "group", r: "rect", e: "ellipse", p: "polygon", l: "line"};
const properties = {x: "x", y: "y", a: "rotation", sx: "sx", sy: "sy", o: "opacity"};
const easing = {l: "linear", s: "smooth", h: "hold", easeInOut: "smooth", "ease-in-out": "smooth"};

function need(condition, reason) {
  if (!condition) throw new Error(reason);
}

function paint(value) {
  if (typeof value === "string" && /^#[\da-f]{3,4}$/i.test(value)) {
    return "#" + [...value.slice(1)].map(c => c.repeat(2)).join("");
  }
  if (value && typeof value === "object" && Array.isArray(value.stops)) {
    return {...value, stops: value.stops.map(stop => Array.isArray(stop)
      ? [stop[0], paint(stop[1])] : [stop?.offset, paint(stop?.color)])};
  }
  return value;
}

function unpack(raw, objects) {
  need(raw && typeof raw === "object" && Object.keys(raw).every(k =>
    ["id","use","kind","geom","color","edge","sw","at","parent","keys"].includes(k)), "Unsupported scene node property");
  const {id, use, kind, geom, color, edge, sw, at, parent, keys} = raw;
  need(!use || Object.hasOwn(objects, use), `Unknown object definition ${use}`);
  const definition = use ? objects[use] : {};
  const type = shapes[kind ?? definition.kind];
  need(type, `Unsupported shape on ${id}`);
  const geometry = geom ?? definition.geom;
  const n = {id, kind: type};
  if (parent != null) n.parent = parent;
  if (at != null) {
    need(Array.isArray(at) && at.length >= 2 && at.length <= 5 && at.every(Number.isFinite),
      `Invalid position for ${id}`);
    n.transform = Object.fromEntries(at.map((x, i) => [["x", "y", "rotation", "sx", "sy"][i], x]));
  }
  if (type === "rect" || type === "ellipse") {
    need(Array.isArray(geometry) && geometry.length === 2 && geometry.every(Number.isFinite),
      `${id}: needs both width and height or both radii`);
    const fields = type === "rect" ? ["w", "h"] : ["rx", "ry"];
    fields.forEach((field, i) => n[field] = geometry[i]);
  } else if (type === "polygon" || type === "line") {
    need(Array.isArray(geometry) && geometry.length >= (type === "polygon" ? 6 : 4)
      && geometry.length % 2 === 0 && geometry.every(Number.isFinite), `${id}: malformed points`);
    n.points = Array.from({length: geometry.length / 2}, (_, i) => geometry.slice(2*i, 2*i+2));
  }
  for (const [field, value] of [
    ["fill", paint(color ?? definition.color)], ["stroke", paint(edge ?? definition.edge)], ["width", sw ?? definition.sw],
  ]) if (value != null) n[field] = value;
  if (keys != null) {
    need(keys && !Array.isArray(keys) && typeof keys === "object", `${id}: invalid keyframe tracks`);
    n.tracks = Object.fromEntries(Object.entries(keys).map(([key, track]) => {
      need(Object.hasOwn(properties, key) && Array.isArray(track), `${id}: invalid track ${key}`);
      return [properties[key], track.map(k => {
        need(Array.isArray(k) && (k.length === 2 || k.length === 3), `${id}: malformed keyframe`);
        return {at: k[0], value: k[1], ...(k[2] == null ? {} : {ease: (typeof k[2] === "number" ? ["linear","smooth","hold"][k[2]] ?? "invalid" : easing[k[2]] ?? k[2])})};
      })];
    }));
  }
  return n;
}

function subjectOwner(scene, node, nodes) {
  for (let current = node; current; current = nodes.get(current.parent)) {
    if (scene.subjects.includes(current.id)) return current.id;
  }
}

function evaluated(scene, progress) {
  const state = engine.state(scene, progress);
  for (const {id, driver, axis, rail, length, side} of scene.constraints ?? []) {
    const point = engine.anchor(state, {point: [0,0], ...driver});
    const along = axis === "x" ? 0 : 1, across = 1-along;
    const remaining = length*length - (point[across]-rail)**2;
    need(remaining >= 0, `Rod to ${id} cannot reach its rail at progress ${progress.toFixed(3)}`);
    const position = [];
    position[along] = point[along] + side*Math.sqrt(remaining);
    position[across] = rail;
    const root = state.get(id);
    const offset = position.map((value, index) => value-root.m[index+4]);
    const family = new Set([id]);
    for (const node of scene.nodes) {
      if (family.has(node.parent)) family.add(node.id);
    }
    for (const member of family) {
      const matrix = state.get(member).m;
      matrix[4] += offset[0];
      matrix[5] += offset[1];
    }
  }
  return state;
}

function compile(input) {
  need(input && typeof input === "object" && !Array.isArray(input), "Expected a scene object");
  const raw = JSON.parse(JSON.stringify(input));
  const {subjects, cue, index, version, name, duration, background} = raw;
  need(version === 1 || version === 2, "Unsupported scene version");
  need(Object.keys(raw).every(k => ["subjects","cue","index","version","name","duration","background",
    "nodes","objects","links","constraints","carry"].includes(k)), "Unsupported scene property");
  need(Array.isArray(raw.nodes) && raw.nodes.length <= 65, "Expected up to 65 objects");
  need(cue == null || typeof cue === "string" && /^[\p{L}\p{N} ’'-]{1,64}$/u.test(cue), "Invalid narration cue");
  const objects = Object.create(null);
  need(raw.objects == null || Array.isArray(raw.objects), "Expected reusable object definitions");
  for (const definition of raw.objects ?? []) {
    need(definition && /^[\w-]{1,40}$/.test(definition.id) && !Object.hasOwn(objects, definition.id),
      "Invalid object definition");
    objects[definition.id] = definition;
  }
  need(Object.keys(objects).length <= 20, "Too many object definitions");
  const nodes = version === 2 ? raw.nodes.map(n => unpack(n, objects)) : raw.nodes.map(n => {
    if (n.kind === "rect" && n.height !== undefined) {
      need(n.h === undefined || n.h === n.height, `${n.id}: conflicting height`);
      n.h = n.height;
      delete n.height;
    }
    for (const f of ["fill", "stroke"]) if (n[f] !== undefined) n[f] = paint(n[f]);
    for (const tr of Object.values(n.tracks ?? {})) {
      if (Array.isArray(tr)) for (const frame of tr) if (frame?.ease) frame.ease = easing[frame.ease] ?? frame.ease;
    }
    return n;
  });
  const scene = engine.validate({version: 1, name, duration, background: paint(background), nodes,
    links: (raw.links ?? []).map(link => ({...link, from: {point: [0,0], ...link.from},
      to: {point: [0,0], ...link.to}}))});
  const byId = new Map(nodes.map(n => [n.id, n]));
  const marked = subjects ?? (version === 1 ? nodes.filter(n => n.tracks).map(n => n.id) : []);
  need(Array.isArray(marked) && marked.length > 0 && marked.length <= 12 && new Set(marked).size === marked.length
    && marked.every(id => byId.has(id)), "Expected focal subject object IDs");
  Object.assign(scene, {subjects: marked, cue: cue ?? ""});
  if (index != null) scene.index = index;
  scene.carry = raw.carry ?? [];
  need(Array.isArray(scene.carry) && scene.carry.every(id => byId.has(id)), "Invalid continuity IDs");
  scene.constraints = raw.constraints ?? [];
  need(Array.isArray(scene.constraints) && scene.constraints.length <= 6, "Invalid mechanism constraints");
  const roots = new Set();
  for (const item of scene.constraints) {
    const {id, driver, axis, rail, length, side} = item ?? {};
    const target = byId.get(id);
    let driverRoot = byId.get(driver?.id);
    while (driverRoot?.parent) driverRoot = byId.get(driverRoot.parent);
    need(target && !target.parent && driverRoot && driverRoot.id !== id
      && !roots.has(id) && ["x","y"].includes(axis) && [-1,1].includes(side)
      && Number.isFinite(rail) && Math.abs(rail) <= 4000 && Number.isFinite(length) && length >= 1 && length <= 3000
      && (driver.point == null || Array.isArray(driver.point) && driver.point.length === 2
        && driver.point.every(x => Number.isFinite(x) && Math.abs(x) <= 4000)), "Invalid anchored rod constraint");
    roots.add(id);
  }
  for (const {driver} of scene.constraints) {
    let driverRoot = byId.get(driver.id);
    while (driverRoot.parent) driverRoot = byId.get(driverRoot.parent);
    need(!roots.has(driverRoot.id), "A constrained rod cannot be driven by another constrained root");
  }
  const clocks = new Set([0,.125,.25,.375,.5,.625,.75,.875,1]);
  for (const n of nodes) for (const track of Object.values(n.tracks ?? {})) {
    track.forEach((k, i) => {clocks.add(k.at); if (i) clocks.add((track[i-1].at + k.at) / 2);});
  }
  const samples = [...clocks].slice(0,256).map(t => evaluated(scene,t));
  const owners = Object.fromEntries(nodes.map(node => [node.id, subjectOwner(scene,node,byId) ?? null]));
  const active = new Set();
  for (const n of nodes) {
    const owner = owners[n.id];
    if (!owner || ["group","text"].includes(n.kind) || !(n.fill || n.stroke)) continue;
    const visible = samples.map(frame => frame.get(n.id)).filter(state => state.opacity > .1);
    if (visible.length >= 2 && visible.some(s => s.m.some((x,i) => Math.abs(x-visible[0].m[i]) > .02))) {
      active.add(owner);
    }
  }
  need(active.size, "No painted focal subject has geometric movement");
  return {...scene, owners, active: [...active]};
}

function compileBook(scenes) {
  const book = scenes.map(compile);
  for (const [i, scene] of book.entries()) {
    if (!scene.carry.length) continue;
    need(i > 0, "First scene cannot carry a prior object");
    const previous = book[i-1];
    const priorState = evaluated(previous, 1), nextState = evaluated(scene, 0);
    for (const id of scene.carry) {
      const family = nodes => {
        const ids = new Set([id]);
        for (const node of nodes) if (ids.has(node.parent)) ids.add(node.id);
        return new Map(nodes.filter(node => ids.has(node.id)).map(node => [node.id, node]));
      };
      const before = family(previous.nodes), now = family(scene.nodes);
      const style = node => [node.kind, node.w, node.h, node.rx, node.ry, node.points, node.fill,
        node.stroke, node.width];
      need(before.has(id) && before.size === now.size && [...before].every(([member, node]) =>
        now.has(member) && JSON.stringify(style(node)) === JSON.stringify(style(now.get(member)))
        && priorState.get(member).m.every((x,j) => Math.abs(x-nextState.get(member).m[j]) < .1)
        && Math.abs(priorState.get(member).opacity-nextState.get(member).opacity) < .02),
      `Discontinuous geometry, position, or paint for ${id}`);
    }
  }
  return book;
}

function states(scene, clocks) {
  return clocks.map(progress => Object.fromEntries(evaluated(scene, progress)));
}

module.exports = {compile, compileBook, states};

if (require.main === module) {
  try {
    const input = JSON.parse(fs.readFileSync(0, "utf8"));
    const result = input.clocks
      ? states(input.scene, input.clocks)
      : compileBook(input.scenes);
    process.stdout.write(JSON.stringify(result));
  } catch (error) {
    console.error(error.message);
    process.exitCode = 2;
  }
}
