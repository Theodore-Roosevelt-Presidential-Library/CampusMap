import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import draco3d from 'draco3dgltf';
import fs from 'fs';
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({'draco3d.decoder': await draco3d.createDecoderModule(),'draco3d.encoder': await draco3d.createEncoderModule()});
const doc = await io.read(process.argv[2]);
const out=[]; const bufs=[]; let off=0;
function mul(m,p){return [m[0]*p[0]+m[4]*p[1]+m[8]*p[2]+m[12], m[1]*p[0]+m[5]*p[1]+m[9]*p[2]+m[13], m[2]*p[0]+m[6]*p[1]+m[10]*p[2]+m[14]];}
for(const node of doc.getRoot().listNodes()){
  const mesh=node.getMesh(); if(!mesh) continue;
  const inst=node.getExtension('EXT_mesh_gpu_instancing');
  const m=node.getWorldMatrix();
  let pi=0;
  for(const prim of mesh.listPrimitives()){
    const pos=prim.getAttribute('POSITION'); const idx=prim.getIndices();
    const n=pos.getCount(); const f=new Float32Array(n*3); const p=[0,0,0];
    for(let i=0;i<n;i++){pos.getElement(i,p); const w=mul(m,p); f[i*3]=w[0];f[i*3+1]=w[1];f[i*3+2]=w[2];}
    const ia= idx? Uint32Array.from(idx.getArray()) : Uint32Array.from({length:n},(_, i)=>i);
    out.push({node:node.getName(),parent:node.getParentNode()?.getName()||null,mesh:mesh.getName(),prim:pi++,material:prim.getMaterial()?.getName(),instanced:!!inst,nv:n,ni:ia.length,voff:off,ioff:off+f.byteLength,mode:prim.getMode()});
    bufs.push(Buffer.from(f.buffer),Buffer.from(ia.buffer)); off+=f.byteLength+ia.byteLength;
  }
}
fs.writeFileSync('dump.bin',Buffer.concat(bufs)); fs.writeFileSync('dump.json',JSON.stringify(out));
const mats=doc.getRoot().listMaterials().map(m=>({name:m.getName(),color:m.getBaseColorFactor(),rough:m.getRoughnessFactor(),metal:m.getMetallicFactor(),tex:!!m.getBaseColorTexture(),ds:m.getDoubleSided()}));
console.log(JSON.stringify(mats));
console.log(out.length,'prims');
