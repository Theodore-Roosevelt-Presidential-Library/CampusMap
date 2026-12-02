// Thin the two terrain meshes, which were most of the triangles in the model: node simplify_terrain.mjs in.glb out.glb 0.25 0.0004
// Needs: npm i @gltf-transform/core @gltf-transform/extensions @gltf-transform/functions meshoptimizer draco3dgltf
// Run once on a fresh export of the model; running it again on its own output thins the terrain further.
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { weld, simplifyPrimitive, draco, prune } from '@gltf-transform/functions';
import { MeshoptSimplifier } from 'meshoptimizer';
import draco3d from 'draco3dgltf';
const [,, src, dst, ratio, error] = process.argv;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'draco3d.decoder': await draco3d.createDecoderModule(), 'draco3d.encoder': await draco3d.createEncoderModule() });
const doc = await io.read(src); await MeshoptSimplifier.ready;
const TARGETS = { 'L A N D': [+ratio, +error], 'TERRAIN_EXT': [0.5, +error] };
const used = doc.getRoot().listExtensionsUsed().map(e => e.extensionName); console.log('ext', used);
for (const node of doc.getRoot().listNodes()) {
  const t = TARGETS[node.getName()]; const mesh = node.getMesh(); if (!t || !mesh) continue;
  for (const prim of mesh.listPrimitives()) {
    const before = prim.getIndices() ? prim.getIndices().getCount() / 3 : prim.getAttribute('POSITION').getCount() / 3;
    console.log(node.getName(), 'attrs', prim.listSemantics(), 'verts', prim.getAttribute('POSITION').getCount());
    simplifyPrimitive(prim, { simplifier: MeshoptSimplifier, ratio: t[0], error: t[1], lockBorder: true });
    console.log('  tris', before, '->', prim.getIndices().getCount() / 3, 'verts', prim.getAttribute('POSITION').getCount());
  }
}
await doc.transform(prune());
await io.write(dst, doc);
