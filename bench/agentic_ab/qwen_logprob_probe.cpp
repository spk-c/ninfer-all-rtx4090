// Native Qwen greedy trace using the public Engine API; diagnostic only.
#include "ninfer/engine.h"
#include <fstream>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <string>
#include <vector>
int main(int argc,char** argv){
 using namespace ninfer;
 if(argc!=5){std::cerr<<"usage: probe ARTIFACT K PROMPT OUT\n";return 2;}
 try{
  const auto k=std::stoul(argv[2]);
  EngineOptions o;
  o.artifact_path=argv[1];o.max_context=196608;
  o.kv_capacity=KvCapacityPolicy::explicit_capacity(227008);
  o.prefill_chunk=4096;o.max_concurrency=1;
  o.kv_cache=KvCacheStorage::RotatedInt8KeyInt4ValueGroup64;
  o.gdn_state_fp16=std::getenv("ROADMAP_GDN_FP32")==nullptr;o.enable_vision=true;o.vision_residency=VisionResidency::Overlay;
  o.context_cache.mode=ContextCacheMode::Hybrid;
  o.context_cache.host_cache_budget_bytes=24ULL<<30;
  o.context_cache.kv_lease_growth=true;
  o.structured_output=true;
  if(std::getenv("ROADMAP_GRAPH_OFF"))o.cuda_graph_mode=CudaGraphMode::Off;
  o.speculative.backend=k?SpeculativeBackend::DFlash2:SpeculativeBackend::None;
  o.speculative.draft_tokens=static_cast<unsigned>(k);
  o.speculative.ngram_draft_tokens=0;
  Engine engine(o);
  std::ifstream in(argv[3],std::ios::binary);
  if(!in)throw std::runtime_error("prompt open failed");
  const std::string prompt((std::istreambuf_iterator<char>(in)),{});
  auto ids=engine.tokenize_text(prompt,false);
  std::ofstream out(argv[4]);
  out<<std::setprecision(9)<<"prompt "<<ids.size()<<"\n";
  RequestOptions r;
  r.execution.requested_output_tokens=256;
  r.execution.sampling.temperature=0.0F;r.execution.sampling.seed=42;
  r.execution.allow_prefix_reuse=false;r.stop.include_model_defaults=false;
  for(bool logprobs:{false,true}){
   r.execution.logprobs=logprobs;
   auto g=engine.generate(engine.prepare_tokens(ids),r);
   if(g.generated_token_ids.size()!=256)throw std::runtime_error("output budget not met");
   out<<"run "<<logprobs<<" "<<g.content_logprobs.size()<<"\n";
   for(auto id:g.generated_token_ids)out<<id<<" ";
   out<<"\n";
   for(auto& row:g.content_logprobs){
    out<<"lp "<<row.id<<" "<<row.logprob;
    for(size_t j=0;j<row.top_ids.size()&&row.top_ids[j]>=0;++j)out<<" "<<row.top_ids[j]<<":"<<row.top_values[j];
    out<<"\n";
   }
   out.flush();
  }
  std::cout<<"OK prompt "<<ids.size()<<"\n";
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
