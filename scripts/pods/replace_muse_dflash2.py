"""Replace only the Muse DFlash2 component with HauhauCS GGUF weights."""
import argparse
from pathlib import Path
from copy import deepcopy
import hashlib,json,time
import numpy as np
from tools.artifact.reader import Artifact
from tools.artifact.writer import ArtifactWriter
from tools.artifact.schema import TensorSpec
from tools.convert.sources.gguf import GGUFFile,BLOCK_FORMATS,TYPE_F32
from tools.convert.muse_glimmer import gguf_matrix
from scripts.pods.attach_dflash2 import source_name
from scripts.pods.attach_mtp import spec
def bf16_words(v):
 x=np.asarray(v,dtype="<f4")
 if not np.isfinite(x).all(): raise ValueError("nonfinite weight")
 u=x.view("<u4")
 return ((u+np.uint32(0x7fff)+((u>>16)&1))>>16).astype("<u2").tobytes()
def sha(p):
 with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def chunks(g,t,shape,mode):
 if mode=="direct":
  a=g.tensor_bytes(t)
  for off in range(0,len(a),8<<20):yield a[off:off+(8<<20)].tobytes()
 elif mode=="bf16_f32":
  yield bf16_words(g.read_direct(t))
 else:
  src=gguf_matrix(g,t,shape)
  for start in range(0,shape[0],2048):
   yield bf16_words(src.values(start*shape[1],min(shape[0],start+2048)*shape[1]).numpy())
def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument("--base",type=Path,required=True,help="Existing Muse artifact with DFlash2")
 parser.add_argument("--gguf",type=Path,required=True,help="Muse DFlash2 GGUF")
 parser.add_argument("--output",type=Path,required=True,help="New artifact (never overwrites)")
 args=parser.parse_args()
 replace(args.base,args.gguf,args.output)

def replace(BASE,GGUF,OUT):
 started=time.monotonic()
 if OUT.exists() or Path(str(OUT)+'.conversion.json').exists():raise FileExistsError(OUT)
 with GGUFFile(GGUF) as g, Artifact(BASE) as a:
  d=a.directory; c=d.components["dflash2"]["config"]
  if c.get("architectures") != ["MuseGlimmerDFlash2"]:
   raise ValueError("Expected Muse Glimmer DFlash2 component")
  m=g.kv
  pairs={"block_count":"num_hidden_layers","embedding_length":"hidden_size","feed_forward_length":"intermediate_size","attention.head_count":"num_attention_heads","attention.head_count_kv":"num_key_value_heads","attention.key_length":"head_dim","block_size":"block_size","conv_kernel_size":"conv_kernel_size","conv_group_size":"conv_group_size","selector_rank":"selector_rank","selector_top_k":"selector_top_k","attention.sliding_window":"sliding_window"}
  if m["general.architecture"]!="dflash" or m["tokenizer.ggml.mask_token_id"]!=c["mask_token_id"]:raise ValueError("GGUF architecture or mask token mismatch")
  for field,key in pairs.items():
   if m["dflash."+field]!=c[key]:raise ValueError((field,m["dflash."+field],c[key]))
  if list(m["dflash.target_layers"])!=c["target_layer_ids"]:raise ValueError("target layer mismatch")
  replacements={}; new_specs={}; uses=deepcopy(list(d.uses))
  for p,b in d.bindings.items():
   if not p.startswith("dflash2/"):continue
   oid=b["object"]; old=a.by_id[oid]; t=source_name(p); info=g.info(t)
   if tuple(info.shape)!=old.shape:raise ValueError((p,info.shape,old.shape))
   if oid in replacements:raise ValueError("DFlash2 object unexpectedly shared: "+oid)
   if info.type_id==TYPE_F32:
    mode="bf16_f32"; fmt="bf16"; layout="contiguous_le_v1"
   elif info.type_id in BLOCK_FORMATS and "codebook" in p:
    mode="bf16_quant"; fmt="bf16"; layout="contiguous_le_v1"
   elif info.type_id in BLOCK_FORMATS:
    mode="direct"; fmt=BLOCK_FORMATS[info.type_id].name; layout="gguf_blocks_v1"
   else:raise ValueError((p,info.type_name))
   replacements[oid]=(t,old.shape,mode)
   new_specs[oid]=TensorSpec(oid,old.shape,fmt,layout)
   if mode=="direct":
    for u in uses:
     if u["parameter"]==p:
      u["activation_policy"]="AllowA8"; u.pop("auxiliaries",None)
  if len(replacements)!=6+15*c["num_hidden_layers"] or set(g.tensors)!={v[0] for v in replacements.values()}:raise ValueError("DFlash2 tensor set mismatch")
  all_specs=[new_specs.get(o.id) or spec(o,o.id) for o in a.objects]
  transformation={"type":"replace_muse_dflash2_gguf","parent_artifact_id":a.artifact_id.hex(),"gguf":GGUF.name,"gguf_sha256":sha(GGUF),"codebooks":"GGUF blocks decoded to BF16, required by Muse runtime","rope":"direct row layout verified versus Meta drafter"}
  print(json.dumps(transformation),flush=True)
  hashes={}
  with ArtifactWriter(OUT,all_specs,version=4,components=d.components,bindings=d.bindings,uses=uses,metadata=d.metadata,provenance={**d.provenance,"dflash2_replacement":transformation}) as w:
   for o in a.objects:
    it=chunks(g,*replacements[o.id]) if o.id in replacements else a.iter_object(o.id)
    hs=hashlib.sha256()
    def feed():
     for x in it:hs.update(x);yield x
    w.write_object(o.id,feed()); hashes[o.id]=hs.hexdigest()
  with Artifact(OUT) as b:
   if b.directory.components!=d.components or b.directory.bindings!=d.bindings:raise ValueError("Artifact metadata changed")
   for o in b.objects:
    hs=hashlib.sha256()
    for x in b.iter_object(o.id):hs.update(x)
    if hs.hexdigest()!=hashes[o.id]:raise ValueError("Object verification failed: "+o.id)
   report={"artifact_id":b.artifact_id.hex(),"file":OUT.name,"bytes":OUT.stat().st_size,"replaced_objects":len(replacements),"verified_objects":len(hashes),"file_sha256":sha(OUT),"transformation":transformation,"elapsed_s":time.monotonic()-started}
  Path(str(OUT)+".conversion.json").write_text(json.dumps(report,indent=2))
  print(json.dumps(report),flush=True)
 return report
if __name__=="__main__":main()
