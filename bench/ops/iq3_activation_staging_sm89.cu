// Isolated SM89 prototype: production MMQ kernel arithmetic, activation staging only.
#include "ggml-cuda/mmq.cuh"
#include <cuda_runtime.h>
#include <cuda_fp16.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <random>
#include <stdexcept>
#include <vector>

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
extern "C" void ggml_abort(const char* file,int line,const char* fmt,...){std::fprintf(stderr,"%s:%d: ",file,line);va_list a;va_start(a,fmt);std::vfprintf(stderr,fmt,a);va_end(a);std::fputc('\n',stderr);std::abort();}
static void check(cudaError_t e){if(e!=cudaSuccess)throw std::runtime_error(cudaGetErrorString(e));}
template<class T> struct Buffer{
 T* p=nullptr; size_t n;
 explicit Buffer(size_t size):n(size){check(cudaMalloc(&p,n*sizeof(T)));}
 ~Buffer(){if(p)cudaFree(p);}
 Buffer(const Buffer&)=delete; Buffer& operator=(const Buffer&)=delete;
};
struct Event{cudaEvent_t e;Event(){check(cudaEventCreate(&e));}~Event(){cudaEventDestroy(e);}};
template<ggml_type type,int variant> void launch(int rows,int k,int cols,const char* x,const int* y,float* out,float* fixup,int sm,size_t shared){
 constexpr int J=128;
 constexpr int qk=ggml_cuda_type_traits<type>::qk;
 const auto cfg=ggml_cuda_mmq_get_config(type,J,false,890);
 const int rt=(rows+cfg.I-1)/cfg.I,ct=(cols+J-1)/J,tiles=rt*ct;
 const int waves=(tiles+sm-1)/sm,blocks=(100LL*tiles/(sm*waves)>=90)?tiles:sm;
 const bool split=cfg.stream_k&&tiles%blocks!=0;
 auto one=init_fastdiv_values(1),fd=init_fastdiv_values(k/qk),ntx=init_fastdiv_values(ct);
 const dim3 threads(32,cfg.nthreads/32,1);
 auto grid=cfg.stream_k?dim3(blocks,1,1):dim3(rt,ct,1);
 mul_mat_q<type,J,false,GGML_PREC_Q8,float,false,variant><<<grid,threads,shared>>>(
  x,y,nullptr,nullptr,out,split?fixup:nullptr,nullptr,fd,rows,cols,k/qk,cols,rows,one,one,0,0,0,one,one,0,0,0,ntx);
 check(cudaGetLastError());
 if(split){
  mul_mat_q_stream_k_fixup<type,J,false,GGML_PREC_Q8,float,false><<<dim3(blocks,cfg.I/32,1),dim3(32,cfg.nthreads/64,1)>>>(
   nullptr,nullptr,out,fixup,fd,rows,cols,rows,one,0,one,0,ntx);
  check(cudaGetLastError());
 }
}
template<ggml_type type> void test(int rows,int k,int cols,const cudaDeviceProp& prop){
 constexpr int J=128;
 constexpr int bs=ggml_cuda_type_traits<type>::bs,qk=ggml_cuda_type_traits<type>::qk;
 auto cfg=ggml_cuda_mmq_get_config(type,J,false,890);
 if(cfg.type!=type||rows%cfg.I||k%256||cols%J)throw std::runtime_error("invalid full-tile geometry");
 const size_t base=mmq_get_nbytes_shared(cfg,890);
 const size_t extra=GGML_PAD(J*sizeof(block_q8_1_mmq),cfg.nthreads*sizeof(int));
 const size_t staged=base+extra;
 if(staged>prop.sharedMemPerBlockOptin){std::cout<<"SKIP shared "<<staged<<"\n";return;}
 check(cudaFuncSetAttribute(mul_mat_q<type,J,false,GGML_PREC_Q8,float,false,0>,cudaFuncAttributeMaxDynamicSharedMemorySize,int(base)));
 check(cudaFuncSetAttribute(mul_mat_q<type,J,false,GGML_PREC_Q8,float,false,-1>,cudaFuncAttributeMaxDynamicSharedMemorySize,int(staged)));
 std::mt19937 rng(20261201);
 std::vector<char> weights(size_t(rows)*(k/qk)*bs);
 for(auto& c:weights)c=char(rng()&255);
 for(size_t i=0;i<weights.size();i+=bs){__half scale=__float2half(0.01f);std::memcpy(weights.data()+i,&scale,2);}
 std::vector<block_q8_1_mmq> act(size_t(k/128)*cols+128);
 for(auto& v:act){for(auto& d:v.d4)d=.002f;for(auto& q:v.qs)q=int(rng()%255)-127;}
 const size_t elems=size_t(rows)*cols;
 Buffer<char> dx(weights.size());Buffer<block_q8_1_mmq> dy(act.size());
 Buffer<float> a(elems),b(elems),fixup(size_t(prop.multiProcessorCount)*cfg.I*J);
 check(cudaMemcpy(dx.p,weights.data(),weights.size(),cudaMemcpyHostToDevice));
 check(cudaMemcpy(dy.p,act.data(),act.size()*sizeof(act[0]),cudaMemcpyHostToDevice));
 auto run=[&](bool alt){
   if(alt)launch<type,-1>(rows,k,cols,dx.p,reinterpret_cast<int*>(dy.p),b.p,fixup.p,prop.multiProcessorCount,staged);
   else launch<type,0>(rows,k,cols,dx.p,reinterpret_cast<int*>(dy.p),a.p,fixup.p,prop.multiProcessorCount,base);
 };
 run(false);run(true);check(cudaDeviceSynchronize());
 std::vector<float> ca(elems),cb(elems);
 check(cudaMemcpy(ca.data(),a.p,elems*sizeof(float),cudaMemcpyDeviceToHost));
 check(cudaMemcpy(cb.data(),b.p,elems*sizeof(float),cudaMemcpyDeviceToHost));
 for(size_t i=0;i<elems;i++)if(!std::isfinite(ca[i])||!std::isfinite(cb[i])||std::memcmp(&ca[i],&cb[i],4))throw std::runtime_error("nonfinite or different output at "+std::to_string(i));
 // Warm both paths, then alternate; timings include stream-k fixup where selected.
 Event start,stop;std::vector<float> ta,tb;
 Buffer<unsigned char> flush(128u*1024u*1024u);
 for(int i=0;i<12;i++){
  for(int j=0;j<2;j++){
   bool alt=(i+j)%2;
   check(cudaMemset(flush.p,i,flush.n));check(cudaEventRecord(start.e));run(alt);check(cudaEventRecord(stop.e));check(cudaEventSynchronize(stop.e));
   float ms;check(cudaEventElapsedTime(&ms,start.e,stop.e));(alt?tb:ta).push_back(ms);
  }
 }
 std::sort(ta.begin(),ta.end());std::sort(tb.begin(),tb.end());
 float x=(ta[5]+ta[6])*.5f,y=(tb[5]+tb[6])*.5f;
 std::cout<<"type="<<int(type)<<" rows="<<rows<<" k="<<k<<" cols="<<cols<<" base_shared="<<base<<" staged_shared="<<staged<<" exact="<<elems<<" base_ms="<<x<<" staged_ms="<<y<<" gain_pct="<<(x/y-1)*100<<" base_min="<<ta.front()<<" base_max="<<ta.back()<<" staged_min="<<tb.front()<<" staged_max="<<tb.back()<<std::endl;
}
int main(){
 try{
  cudaDeviceProp prop;check(cudaGetDeviceProperties(&prop,0));
  if(prop.major!=8||prop.minor!=9)throw std::runtime_error("SM89 only");
  for(int cols:{128,1024,4096}){
   test<GGML_TYPE_IQ3_S>(17408,5120,cols,prop);
   test<GGML_TYPE_IQ3_XXS>(17408,5120,cols,prop);
   test<GGML_TYPE_IQ3_S>(5120,17408,cols,prop);
   test<GGML_TYPE_IQ3_XXS>(5120,17408,cols,prop);
  }
 }catch(const std::exception& e){std::cerr<<e.what()<<std::endl;return 1;}
}
