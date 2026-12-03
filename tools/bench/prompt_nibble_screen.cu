#include "prompt_nibble_candidate.cuh"
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#include <vector>

using namespace ninfer::ops;
#define CHECK(call) do { auto err=(call); if(err!=cudaSuccess) throw std::runtime_error(cudaGetErrorString(err)); } while(0)

template<class T> struct Buffer {
    T* p=nullptr;
    size_t n;
    explicit Buffer(size_t count):n(count){CHECK(cudaMalloc(&p,n*sizeof(T)));}
    ~Buffer(){if(p)cudaFree(p);}
    Buffer(const Buffer&)=delete;
};
__device__ unsigned mix(unsigned x) {
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; return x^(x>>16);
}
__global__ void oracle(unsigned* errors) {
    unsigned i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i>=16u*65536u)return;
    const unsigned half=i&65535u;
    if((half&0x7c00u)==0x7c00u)return;
    const unsigned n=i>>16;
    const unsigned scale=half|((half^0x8000u)<<16);
    unsigned codes=0;
    for(unsigned r=0;r<8;++r) codes|=((n+r)&15u)<<(4*r);
    unsigned old[4],next[4];
    causal_i4_value_quad_fragments(codes,scale,old);
    screen_i4_fragments(codes,scale,next);
    for(int r=0;r<4;++r) if(old[r]!=next[r])atomicAdd(errors,1);
}
__global__ void init_bytes(std::int8_t* p,size_t n,unsigned seed) {
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=gridDim.x*blockDim.x)
        p[i]=static_cast<std::int8_t>(mix(static_cast<unsigned>(i)+seed)&255u);
}
__global__ void init_half(__half* p,size_t n,bool stress,unsigned seed) {
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=gridDim.x*blockDim.x) {
        const unsigned r=mix(static_cast<unsigned>(i)+seed);
        p[i]=__float2half_rn(stress? (i%127==0?65504.0f:float(1+r%256)):float(1+r%257)/2048.0f);
    }
}
__global__ void init_query(__nv_bfloat16* p,size_t n) {
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=gridDim.x*blockDim.x)
        p[i]=__float2bfloat16_rn(float(int(mix(static_cast<unsigned>(i)+91)%257)-128)/256.0f);
}
__global__ void check_output(const __nv_bfloat16* a,const __nv_bfloat16* b,size_t n,unsigned* errors) {
    for(size_t i=blockIdx.x*blockDim.x+threadIdx.x;i<n;i+=gridDim.x*blockDim.x) {
        const auto x=__bfloat16_as_ushort(a[i]),y=__bfloat16_as_ushort(b[i]);
        if(x!=y||(x&0x7f80u)==0x7f80u)atomicAdd(errors,1);
    }
}

void run(int width,int context,bool stress) {
    constexpr int H=24,KV=4,D=256;
    using Shape=CausalPromptI8FastShape<8,true,false>;
    using Meta=PagedKVBatchMetadata<false>;
    constexpr auto control=causal_attention_prompt_i8_fast_kernel<CausalD256H24Kv4,Meta,8,true,KvKeyCoding::Int8,false,false>;
    constexpr auto candidate=screen_prompt_nibble_kernel<CausalD256H24Kv4,Meta,8,true,KvKeyCoding::Int8,false,false>;
    CHECK(cudaFuncSetAttribute(control,cudaFuncAttributeMaxDynamicSharedMemorySize,Shape::SmemBytes));
    CHECK(cudaFuncSetAttribute(candidate,cudaFuncAttributeMaxDynamicSharedMemorySize,Shape::SmemBytes));
    const int pages=(context+width+63)/64;
    const size_t keys=size_t(pages)*64*KV;
    const size_t elems=size_t(width)*H*D;
    Buffer<std::int8_t> k(keys*D),v(keys*D/2);
    Buffer<__half> ks(keys*4),vs(keys*8);
    Buffer<__nv_bfloat16> q(elems),a(elems),b(elems);
    Buffer<int> table(pages),pos(width),row(1);
    Buffer<unsigned> errors(1);
    std::vector<int> ht(pages),hp(width);
    std::iota(ht.begin(),ht.end(),0);
    std::mt19937 rng(89);
    std::shuffle(ht.begin(),ht.end(),rng);
    std::iota(hp.begin(),hp.end(),context);
    CHECK(cudaMemcpy(table.p,ht.data(),ht.size()*sizeof(int),cudaMemcpyHostToDevice));
    CHECK(cudaMemcpy(pos.p,hp.data(),hp.size()*sizeof(int),cudaMemcpyHostToDevice));
    CHECK(cudaMemset(row.p,0,sizeof(int)));
    init_bytes<<<256,256>>>(k.p,k.n,11);
    init_bytes<<<256,256>>>(v.p,v.n,71);
    init_half<<<256,256>>>(ks.p,ks.n,false,42);
    init_half<<<256,256>>>(vs.p,vs.n,stress,52);
    init_query<<<256,256>>>(q.p,q.n);
    CHECK(cudaGetLastError());
    const Meta meta{table.p,nullptr,row.p,pages};
    const dim3 grid((width+Shape::Br-1)/Shape::Br,H);
    auto launch=[&](bool next) {
        if(next)candidate<<<grid,Shape::Threads,Shape::SmemBytes>>>(q.p,k.p,v.p,ks.p,vs.p,meta,pos.p,0.0625f,b.p,width,nullptr,nullptr);
        else control<<<grid,Shape::Threads,Shape::SmemBytes>>>(q.p,k.p,v.p,ks.p,vs.p,meta,pos.p,0.0625f,a.p,width,nullptr,nullptr);
        CHECK(cudaGetLastError());
    };
    launch(false);launch(true);
    CHECK(cudaMemset(errors.p,0,sizeof(unsigned)));
    check_output<<<256,256>>>(a.p,b.p,elems,errors.p);
    CHECK(cudaGetLastError());
    unsigned bad;
    CHECK(cudaMemcpy(&bad,errors.p,sizeof(bad),cudaMemcpyDeviceToHost));
    std::cout<<"parity,"<<width<<','<<context<<','<<stress<<','<<elems<<','<<bad<<std::endl;
    if(bad)throw std::runtime_error("kernel output differs or nonfinite");
    if(stress||width!=4096)return;
    cudaEvent_t begin,end;
    CHECK(cudaEventCreate(&begin));CHECK(cudaEventCreate(&end));
    auto measure=[&](bool next){
        CHECK(cudaEventRecord(begin));launch(next);CHECK(cudaEventRecord(end));
        CHECK(cudaEventSynchronize(end));float ms;
        CHECK(cudaEventElapsedTime(&ms,begin,end));return ms;
    };
    for(int i=0;i<3;++i){measure(false);measure(true);}
    std::vector<float>x,y;
    for(int rep=0;rep<15;++rep){
        float old,fast;
        if(rep%2==0){old=measure(false);fast=measure(true);}
        else{fast=measure(true);old=measure(false);}
        x.push_back(old);y.push_back(fast);
        std::cout<<"sample,"<<width<<','<<context<<','<<rep<<','<<old<<','<<fast<<'\n';
    }
    std::sort(x.begin(),x.end());std::sort(y.begin(),y.end());
    std::cout<<"summary,"<<width<<','<<context<<','<<x[7]<<','<<y[7]<<std::endl;
    CHECK(cudaEventDestroy(begin));CHECK(cudaEventDestroy(end));
}

int main(){
    try{
        cudaDeviceProp prop{};
        CHECK(cudaGetDeviceProperties(&prop,0));
        if(prop.major!=8||prop.minor!=9)throw std::runtime_error("SM89 required");
        Buffer<unsigned> errors(1);
        CHECK(cudaMemset(errors.p,0,sizeof(unsigned)));
        oracle<<<4096,256>>>(errors.p);
        CHECK(cudaGetLastError());
        unsigned bad;
        CHECK(cudaMemcpy(&bad,errors.p,sizeof(bad),cudaMemcpyDeviceToHost));
        std::cout<<"nibble_oracle,1015808,"<<bad<<std::endl;
        if(bad)throw std::runtime_error("nibble conversion mismatch");
        run(129,65,false);run(129,65,true);run(257,1023,true);
        for(int context:{0,28672,126976,192512})run(4096,context,false);
        return 0;
    } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
