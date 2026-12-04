#!/usr/bin/env node
import { readFile, mkdir, mkdtemp, rename, rm, stat } from 'node:fs/promises';
import { createWriteStream, createReadStream } from 'node:fs';
import { pipeline } from 'node:stream/promises';
import { Readable, Transform } from 'node:stream';
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { homedir } from 'node:os';
import { join, basename } from 'node:path';

const manifest = JSON.parse(await readFile(new URL('./release.json', import.meta.url), 'utf8'));
const win = process.platform === 'win32';
const exe = name => name + (win ? '.exe' : '');
const base = process.env.NINFER_RTX4090_HOME || join(homedir(), '.cache', 'ninfer-rtx4090');
const args = process.argv.slice(2);
const invoked = basename(process.argv[1] || '').replace(/\.(cmd|exe|mjs)$/, '');
const commands = {serve:'ninfer-serve', benchmark:'ninfer_bench', calibrate:'ninfer-calibrate', perplexity:'ninfer-perplexity'};
function cuda() {
  const explicit = process.env.NINFER_CUDA_VARIANT;
  if (explicit && !['12.9','13.4'].includes(explicit)) throw Error('NINFER_CUDA_VARIANT must be 12.9 or 13.4');
  const smi = spawnSync('nvidia-smi', [], {encoding:'utf8'});
  const major = Number(smi.stdout?.match(/CUDA Version:\s*(\d+)/)?.[1] || 0);
  return explicit || (major >= 13 ? '13.4' : '12.9');
}
const exists = async p => !!(await stat(p).catch(()=>null));
async function fetchFile(part, dest) {
  const url = new URL(part.url);
  if (url.origin !== 'https://github.com' || !url.pathname.startsWith('/spk-c/ninfer-all-rtx4090/releases/download/')) throw Error('Unexpected release URL');
  const response = await fetch(url);
  if (!response.ok || !response.body) throw Error('Download failed: '+response.status);
  const hash = createHash('sha256'); let size=0;
  await pipeline(Readable.fromWeb(response.body), new Transform({transform(chunk,_,cb){hash.update(chunk);size+=chunk.length;cb(null,chunk)}}), createWriteStream(dest,{flags:'wx'}));
  if (hash.digest('hex') !== part.sha256 || size !== part.size) throw Error('Checksum or size mismatch: '+part.name);
}
async function setup(variant) {
  if (!['win32','linux'].includes(process.platform) || process.arch !== 'x64') throw Error('Only Windows/Linux x64 supported');
  const asset = manifest.variants[(win?'windows':'linux')+'-'+variant];
  if (!asset) throw Error('Missing native build');
  const final = join(base,manifest.version,(win?'windows':'linux')+'-'+variant);
  if (await exists(join(final,exe('ninfer')))) return final;
  await mkdir(join(base,manifest.version),{recursive:true});
  const tmp = await mkdtemp(join(base,manifest.version,'.stage-'));
  try {
    const archive=join(tmp,win?'native.zip':'native.tar.gz');
    let first=true;
    for (const part of asset.parts) {
      if (basename(part.name)!==part.name) throw Error('Invalid asset name');
      const p=join(tmp,part.name);
      await fetchFile(part,p);
      await pipeline(createReadStream(p),createWriteStream(archive,{flags:first?'wx':'a'}));
      first=false; await rm(p);
    }
    const out=join(tmp,'out'); await mkdir(out);
    const result=spawnSync('tar',['-xf',archive,'-C',out],{stdio:'inherit'});
    if (result.status!==0) throw Error('Archive extraction failed; tar is required');
    const root=join(out,asset.root);
    if (!await exists(join(root,exe('ninfer-serve')))) throw Error('Unexpected archive layout');
    try { await rename(root,final); } catch(e) { if (!await exists(join(final,exe('ninfer')))) throw e; }
    return final;
  } finally { await rm(tmp,{recursive:true,force:true}); }
}
try {
  const variant=cuda();
  if (args[0]==='doctor') {
    console.log('NInfer package '+manifest.version+'; CUDA '+variant+'; '+process.platform+'/'+process.arch);
    const r=spawnSync('nvidia-smi',{stdio:'inherit'}); process.exitCode=r.status??1;
  } else if (['setup','update'].includes(args[0])) {
    if(args[0]==='update') console.log('Upgrade the npm package to select a newer release: npm install -g ninfer-rtx4090@latest');
    console.log(await setup(variant));
  } else if (args[0]==='--package-version') console.log(manifest.version);
  else {
    const root=await setup(variant);
    const cmd=invoked==='ninfer-serve'?'ninfer-serve':(commands[args[0]] || 'ninfer');
    if (invoked!=='ninfer-serve' && commands[args[0]]) args.shift();
    const result=spawnSync(join(root,exe(cmd)),args,{stdio:'inherit'});
    if(result.error) throw result.error;
    process.exitCode=result.status??1;
  }
} catch(e) { console.error('NInfer: '+e.message); process.exitCode=1; }
