// Adds the terrain extension (TERRAIN_EXT) and the trail network (TRAILS > TRAIL_<id>, TRAIL_HUBS) to the campus GLB.
// usage: node add_to_glb.mjs in.glb geom.json geom.bin out.glb   (geometry comes from build_geometry.py)
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { draco } from '@gltf-transform/functions';
import draco3d from 'draco3dgltf';
import fs from 'fs';
const [,, inGlb, geomJson, geomBin, outGlb] = process.argv;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({
  'draco3d.decoder': await draco3d.createDecoderModule(), 'draco3d.encoder': await draco3d.createEncoderModule() });
const doc = await io.read(inGlb);
const root = doc.getRoot(), buf = root.listBuffers()[0], scene = root.listScenes()[0];
// re-running replaces earlier output
for (const n of root.listNodes()) if (/^(TERRAIN_EXT|TRAILS|TRAIL_)/.test(n.getName())) { const m = n.getMesh(); n.dispose(); if (m) m.dispose(); }
for (const m of root.listMaterials()) if (/^trail /.test(m.getName())) m.dispose();
const G = JSON.parse(fs.readFileSync(geomJson)), B = fs.readFileSync(geomBin);
const f32 = ([o, n]) => new Float32Array(B.buffer.slice(B.byteOffset + o, B.byteOffset + o + n*4));
const u32 = ([o, n]) => new Uint32Array(B.buffer.slice(B.byteOffset + o, B.byteOffset + o + n*4));
const acc = (arr, type) => doc.createAccessor().setType(type).setArray(arr).setBuffer(buf);
const mat = (name, hex) => { const c = [1,3,5].map(i => Math.pow(parseInt(hex.slice(i,i+2),16)/255, 2.2));
  return doc.createMaterial(name).setBaseColorFactor([...c,1]).setMetallicFactor(0).setRoughnessFactor(1).setDoubleSided(true); };
// terrain extension: same material as the existing terrain so the two read as one surface
const land = root.listMaterials().find(m => m.getName() === 'LAND');
const ext = doc.createPrimitive().setAttribute('POSITION', acc(f32(G.ext.pos), 'VEC3')).setAttribute('NORMAL', acc(f32(G.ext.nor), 'VEC3'))
  .setIndices(acc(u32(G.ext.idx), 'SCALAR')).setMaterial(land);
scene.addChild(doc.createNode('TERRAIN_EXT').setMesh(doc.createMesh('TERRAIN_EXT').addPrimitive(ext)));
// trails: colour = difficulty, lighter tint = Phase 2
const COL = { path: ['#8C6E4F', '#BBA890'], green: ['#3F8F3A', '#97C293'], greenhike: ['#3F8F3A', '#97C293'],
  blue: ['#1C6FB8', '#8BB4DA'], bluedh: ['#1C6FB8', '#8BB4DA'], blackdh: ['#1E1E1E', '#7E7E7E'] };
const mats = { 'trail hub': mat('trail hub', '#FFFFFF'), 'trail hub rim': mat('trail hub rim', '#25282A') };
for (const [k, [p1, p2]] of Object.entries(COL)) { mats[`trail ${k} p1`] = mat(`trail ${k} p1`, p1); mats[`trail ${k} p2`] = mat(`trail ${k} p2`, p2); }
const trails = doc.createNode('TRAILS'); scene.addChild(trails);
for (const m of G.meshes) {
  const prim = doc.createPrimitive().setAttribute('POSITION', acc(f32(m.pos), 'VEC3')).setAttribute('NORMAL', acc(f32(m.nor), 'VEC3')).setMaterial(mats[m.material]);
  trails.addChild(doc.createNode(m.name).setMesh(doc.createMesh(m.name).addPrimitive(prim)));
}
for (const m of Object.values(mats)) if (!m.listParents().some(p => p.propertyType === 'Primitive')) m.dispose();
await doc.transform(draco({ method: 'edgebreaker', quantizePosition: 16 }));
await io.write(outGlb, doc);
console.log('wrote', outGlb, fs.statSync(outGlb).size);
